"""ShiritaiBot Plugin API v2 integration for OneTHU (Tsinghua campus assistant).

Strictly imports only from ``shiritaibot.api`` and delegates all campus protocol
work to the local ``onethu`` CLI (reusing its session, daemon, and security boundary).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any

from shiritaibot.api import (
    Context,
    ExternalEvent,
    MessageEvent,
    MessageType,
    Permission,
    Plugin,
    PluginSettings,
    PublicError,
    ToolContext,
    brief,
    hook,
)

from .client import OneTHUClient, OneTHUClientError

_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _clean_text(value: Any, limit: int = 240) -> str:
    if value is None:
        return ""
    text = _HTML_TAG_RE.sub(" ", str(value))
    text = " ".join(text.split())
    return text[:limit]


def _parse_iso_dt(raw: Any) -> datetime | None:
    if not raw:
        return None
    if isinstance(raw, (int, float)):
        ts = float(raw)
        if ts > 1e12:
            ts /= 1000.0
        try:
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        except (OSError, OverflowError, ValueError):
            return None
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return None
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(text)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def _item_id(item: dict[str, Any], prefix: str) -> str:
    for key in ("id", "uid", "homeworkId", "noticeId", "leafId", "leafTypeId"):
        val = item.get(key)
        if val is not None and str(val).strip():
            return f"{prefix}:{val}"
    fingerprint = json.dumps(
        {
            "title": item.get("title") or item.get("name"),
            "course": item.get("courseName") or item.get("courseId"),
            "due": item.get("deadline") or item.get("dueDate") or item.get("date"),
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    digest = hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()[:16]
    return f"{prefix}:{digest}"


class OneTHUPlugin(Plugin):
    """Bridge OneTHU campus services into ShiritaiBot tools, commands, and proactive engine."""

    def __init__(self, context: Context, config: PluginSettings):
        super().__init__(context, config)
        self.client = OneTHUClient(
            cli_path=config["cli_path"],
            connection_mode=config["connection_mode"],
            data_dir=config["data_dir"],
            endpoint=config["endpoint"],
            timeout_seconds=config["timeout_seconds"],
            max_output_chars=config["max_output_chars"],
        )
        self._poll_task: asyncio.Task[None] | None = None

    async def initialize(self):
        proactive_cfg = self.config["proactive"]
        allow_mutations = bool(self.config["allow_mutations"])

        if allow_mutations:
            self.context.register_tool(
                "onethu_mutate",
                (
                    "执行 OneTHU 写操作（如新建/修改日程、取消已有预约、GitLab 评论、"
                    "发送邮件等；禁止自动提交场馆/图书馆/空间预约）。调用前请先用 onethu_commands 和 "
                    "onethu_schema 确认参数。仅限主人在私聊中使用。"
                ),
                {
                    "type": "object",
                    "properties": {
                        "operation": {
                            "type": "string",
                            "description": "操作名，例如 cal.add、library.book、gitlab.comment",
                        },
                        "args": {
                            "type": "array",
                            "description": "位置参数数组，须严格符合 onethu_schema 返回的定义",
                            "items": {},
                        },
                    },
                    "required": ["operation"],
                    "additionalProperties": False,
                },
                self._tool_mutate,
                risk="sensitive",
            )

        if proactive_cfg["enabled"]:
            self._poll_task = asyncio.create_task(self._poll_loop())

        self.logger.log(
            self.t(
                "started",
                mode=self.config["connection_mode"],
                mutations="on" if allow_mutations else "off",
                proactive="on" if proactive_cfg["enabled"] else "off",
            )
        )

    async def terminate(self):
        if self._poll_task is not None:
            self._poll_task.cancel()
            await asyncio.gather(self._poll_task, return_exceptions=True)
            self._poll_task = None

    # ------------------------------------------------------------------
    # Guards
    # ------------------------------------------------------------------

    def _require_owner_private(self, ctx: ToolContext) -> None:
        if not ctx.owner or ctx.group:
            raise PublicError(self.t("owner_private_only"))

    # ------------------------------------------------------------------
    # LLM Tools (Tools for Everything)
    # ------------------------------------------------------------------

    @hook.llm_tool("onethu_status", risk="safe", chat=True)
    async def onethu_status(self, ctx: ToolContext):
        """查看本机 OneTHU CLI、后台常驻进程与清华校园账号的登录状态。"""
        self._require_owner_private(ctx)
        try:
            data = await self.client.status()
            return self.client.compact_result(data)
        except OneTHUClientError as exc:
            raise PublicError(str(exc)) from exc

    @hook.llm_tool("onethu_commands", risk="safe")
    async def onethu_commands(self, ctx: ToolContext, namespace: str = ""):
        """列出 OneTHU 支持的校园服务操作。

        常用命名空间：learn（网络学堂）、yuketang（雨课堂）、info（课表/成绩/考试/截止/空教室/新闻）、
        cal（日程）、card（校园卡）、dorm（宿舍电费）、library/libroom/kongjian（图书馆与空间）、
        venue（体育场馆）、mail（清华邮箱）、cloud（清华云盘）、gitlab（清华 GitLab）、xk/coursex（选课与课程）。

        Args:
            namespace(string): 可选，按命名空间筛选（如 "learn"、"info"、"yuketang"）；留空返回全部命名空间摘要
        """
        self._require_owner_private(ctx)
        include_mutations = bool(self.config["allow_mutations"])
        try:
            items = await self.client.list_commands(
                namespace, include_mutations=include_mutations
            )
        except OneTHUClientError as exc:
            raise PublicError(str(exc)) from exc

        if namespace.strip():
            return {"namespace": namespace.strip(), "count": len(items), "operations": items}

        grouped: dict[str, list[str]] = {}
        for item in items:
            ns, method = item["name"].split(".", 1)
            suffix = " [W]" if item["mutation"] else ""
            grouped.setdefault(ns, []).append(f"{method}{suffix}")
        return {
            "total": len(items),
            "namespaces": grouped,
            "tip": "传入 namespace 参数可查看各操作详细说明，或调用 onethu_schema 查看具体参数。",
        }

    @hook.llm_tool("onethu_schema", risk="safe")
    async def onethu_schema(self, ctx: ToolContext, operation: str):
        """查询某个 OneTHU 操作的精确参数定义（JSON Schema）。

        Args:
            operation(string): 操作名，格式为 namespace.method，例如 "learn.homework" 或 "cal.agenda"
        """
        self._require_owner_private(ctx)
        try:
            data = await self.client.schema(operation)
            return self.client.compact_result(data)
        except OneTHUClientError as exc:
            raise PublicError(str(exc)) from exc

    @hook.llm_tool("onethu_query", risk="safe")
    async def onethu_query(
        self,
        ctx: ToolContext,
        operation: str,
        args: list | None = None,
    ):
        """调用任意 OneTHU 只读查询操作（自动拦截写操作）。

        Args:
            operation(string): 只读操作名，例如 "learn.courses"、"info.deadlines"、"info.schedule"、"card.info"、"yuketang.courses"
            args(array): 可选，位置参数数组，须与 onethu_schema 定义一致，默认为空数组 []
        """
        self._require_owner_private(ctx)
        try:
            data = await self.client.call_readonly(operation, args or [])
            return self.client.compact_result(data)
        except OneTHUClientError as exc:
            raise PublicError(str(exc)) from exc

    @hook.llm_tool("onethu_campus_digest", risk="safe", chat=True)
    async def onethu_campus_digest(self, ctx: ToolContext):
        """一次性汇总清华校园近期概览：即将截止的作业/日程、今日起日程、校园卡与宿舍电费状态。"""
        self._require_owner_private(ctx)

        async def _safe_fetch(op: str, op_args: list[Any] | None = None) -> Any:
            try:
                return await self.client.call_readonly(op, op_args or [])
            except OneTHUClientError as exc:
                return {"error": str(exc)}

        deadlines, agenda, card, dorm = await asyncio.gather(
            _safe_fetch("info.deadlines"),
            _safe_fetch("cal.agenda"),
            _safe_fetch("card.info"),
            _safe_fetch("dorm.eleRemainder"),
        )
        return self.client.compact_result(
            {
                "deadlines": deadlines,
                "agenda": agenda,
                "card": card,
                "dorm_electricity": dorm,
            }
        )

    async def _tool_mutate(self, ctx: ToolContext, args: dict[str, Any]) -> Any:
        self._require_owner_private(ctx)
        operation = str(args.get("operation") or "")
        op_args = args.get("args") or []
        try:
            data = await self.client.call_mutation(operation, op_args)
            return self.client.compact_result(data)
        except OneTHUClientError as exc:
            raise PublicError(str(exc)) from exc

    # ------------------------------------------------------------------
    # Slash Commands (/onethu ...)
    # ------------------------------------------------------------------

    @hook.command_group("onethu")
    def onethu_cmd(self):
        """OneTHU 清华校园助手快捷指令"""

    @hook.permission(Permission.OWNER)
    @hook.message_type(MessageType.PRIVATE)
    @onethu_cmd.command("status")
    async def cmd_status(self, event: MessageEvent):
        """查看 OneTHU 连接与登录状态：/onethu status"""
        try:
            data = await self.client.status()
        except OneTHUClientError as exc:
            raise PublicError(str(exc)) from exc

        if isinstance(data, dict):
            session = data.get("session") if isinstance(data.get("session"), dict) else {}
            connected = data.get("connected")
            session_status = session.get("status")
            if session_status is not None:
                logged_in = f"{session_status} (connected={connected})"
            else:
                logged_in = str(
                    data.get("loggedIn")
                    or data.get("authenticated")
                    or connected
                    or data.get("ok")
                )
            username = (
                session.get("username")
                or data.get("username")
                or data.get("account")
                or "-"
            )
            return self.t(
                "status_ok",
                cli=self.config["cli_path"],
                logged_in=logged_in,
                username=str(username),
                mode=self.config["connection_mode"],
            )
        return f"{self.t('status_header')}: {brief(data, 300)}"

    @hook.permission(Permission.OWNER)
    @hook.message_type(MessageType.PRIVATE)
    @onethu_cmd.command("ddl")
    async def cmd_ddl(self, event: MessageEvent):
        """查看近期截止事项：/onethu ddl"""
        try:
            data = await self.client.call_readonly("info.deadlines", [])
        except OneTHUClientError as exc:
            raise PublicError(str(exc)) from exc

        items = data if isinstance(data, list) else (data.get("items") if isinstance(data, dict) else [])
        if not items:
            return self.t("no_deadlines")

        lines = [self.t("deadlines_header", count=len(items))]
        for item in items[:15]:
            if not isinstance(item, dict):
                continue
            title = _clean_text(item.get("title") or item.get("name"), 60)
            course = _clean_text(item.get("courseName") or item.get("source"), 30)
            due = _clean_text(item.get("deadline") or item.get("dueDate") or item.get("time"), 32)
            prefix = f"[{course}] " if course else ""
            lines.append(f"- {prefix}{title} ({due})" if due else f"- {prefix}{title}")
        return "\n".join(lines)

    @hook.permission(Permission.OWNER)
    @hook.message_type(MessageType.PRIVATE)
    @onethu_cmd.command("courses")
    async def cmd_courses(self, event: MessageEvent):
        """查看当前学期网络学堂课程：/onethu courses"""
        try:
            data = await self.client.call_readonly("learn.courses", [])
        except OneTHUClientError as exc:
            raise PublicError(str(exc)) from exc

        items = data if isinstance(data, list) else (data.get("courses") if isinstance(data, dict) else [])
        if not items:
            return self.t("no_courses")

        lines = [self.t("courses_header", count=len(items))]
        for course in items[:25]:
            if not isinstance(course, dict):
                continue
            name = _clean_text(course.get("name") or course.get("chineseName") or course.get("title"), 60)
            teacher = _clean_text(course.get("teacherName") or course.get("teacher"), 24)
            lines.append(f"- {name}" + (f"（{teacher}）" if teacher else ""))
        return "\n".join(lines)

    @hook.permission(Permission.OWNER)
    @hook.message_type(MessageType.PRIVATE)
    @onethu_cmd.command("poll")
    async def cmd_poll(self, event: MessageEvent):
        """立即执行一次主动巡检：/onethu poll"""
        try:
            baseline_count, emitted = await self.run_proactive_check()
        except OneTHUClientError as exc:
            raise PublicError(str(exc)) from exc
        if baseline_count is not None:
            return self.t("poll_baseline_done", count=baseline_count)
        return self.t("poll_done", emitted=emitted)

    # ------------------------------------------------------------------
    # Proactive Engine Polling
    # ------------------------------------------------------------------

    async def _poll_loop(self) -> None:
        interval = max(300, int(self.config["proactive"]["poll_interval_seconds"]))
        while True:
            try:
                await self.run_proactive_check()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.logger.warning(self.t("poll_failed", reason=f"{type(exc).__name__}: {exc}"))
            await asyncio.sleep(interval)

    async def run_proactive_check(self) -> tuple[int | None, int]:
        """Run one poll cycle.

        Returns ``(baseline_count, 0)`` on first-ever baseline run, or
        ``(None, emitted_count)`` on normal runs.
        """
        proactive_cfg = self.config["proactive"]
        remind_hours = max(1, int(proactive_cfg["remind_before_hours"]))
        initialized = bool(await self.get_kv_data("baseline_initialized", False))
        seen_ids: set[str] = set(await self.get_kv_data("seen_ids", []))
        reminded_ids: set[str] = set(await self.get_kv_data("reminded_ids", []))

        discovered: list[tuple[str, str, str, dict[str, Any], datetime | None]] = []

        if proactive_cfg["watch_deadlines"]:
            raw = await self.client.call_readonly("info.deadlines", [])
            items = raw if isinstance(raw, list) else (raw.get("items") if isinstance(raw, dict) else [])
            for item in items or []:
                if not isinstance(item, dict):
                    continue
                uid = _item_id(item, "ddl")
                title = _clean_text(item.get("title") or item.get("name"), 80)
                course = _clean_text(item.get("courseName") or item.get("source"), 40)
                due_dt = _parse_iso_dt(
                    item.get("deadline") or item.get("dueDate") or item.get("endTime")
                )
                payload = {
                    "course": course,
                    "title": title,
                    "deadline": due_dt.isoformat() if due_dt else _clean_text(item.get("deadline"), 40),
                    "submitted": item.get("submitted"),
                }
                discovered.append((uid, "onethu.deadline", f"[{course}] {title}" if course else title, payload, due_dt))

        if proactive_cfg["watch_learn_notices"]:
            courses = await self.client.call_readonly("learn.courses", [])
            for course in (courses if isinstance(courses, list) else [])[:15]:
                if not isinstance(course, dict) or not course.get("id"):
                    continue
                cid = str(course["id"])
                cname = _clean_text(course.get("name") or course.get("chineseName"), 40)
                notices = await self.client.call_readonly("learn.notifications", [cid])
                for notice in (notices if isinstance(notices, list) else [])[:10]:
                    if not isinstance(notice, dict):
                        continue
                    uid = _item_id(notice, f"notice:{cid}")
                    title = _clean_text(notice.get("title"), 80)
                    payload = {
                        "course": cname,
                        "course_id": cid,
                        "title": title,
                        "publisher": _clean_text(notice.get("publisher"), 30),
                        "publish_time": _clean_text(notice.get("publishTime"), 40),
                        "excerpt": _clean_text(notice.get("content"), 240),
                    }
                    discovered.append((uid, "onethu.notice", f"[{cname}] 新公告：{title}", payload, None))

        if proactive_cfg["watch_yuketang"]:
            try:
                yk = await self.client.call_readonly("yuketang.homework", ["", 30])
            except OneTHUClientError:
                yk = None
            yk_items = yk.get("items") if isinstance(yk, dict) else (yk if isinstance(yk, list) else [])
            for item in yk_items or []:
                if not isinstance(item, dict):
                    continue
                uid = _item_id(item, "ykt")
                title = _clean_text(item.get("title") or item.get("name"), 80)
                course = _clean_text(item.get("classroomName") or item.get("courseName"), 40)
                due_dt = _parse_iso_dt(item.get("deadline") or item.get("endTime"))
                payload = {
                    "course": course,
                    "title": title,
                    "deadline": due_dt.isoformat() if due_dt else _clean_text(item.get("deadline"), 40),
                    "status": _clean_text(item.get("status"), 30),
                }
                discovered.append((uid, "onethu.yuketang", f"[雨课堂/{course}] {title}" if course else f"[雨课堂] {title}", payload, due_dt))

        if not initialized:
            all_ids = sorted(seen_ids | {uid for uid, *_ in discovered})[-2000:]
            await self.put_kv_data("seen_ids", all_ids)
            await self.put_kv_data("baseline_initialized", True)
            return len(discovered), 0

        emitted = 0
        now = datetime.now(timezone.utc)
        for uid, kind, title, payload, due_dt in discovered:
            if uid not in seen_ids:
                seen_ids.add(uid)
                await self.context.emit(
                    ExternalEvent(
                        source=self.name,
                        kind=f"{kind}.new",
                        dedup_key=f"new:{uid}",
                        title=title,
                        payload=payload,
                        urgency="normal",
                    )
                )
                emitted += 1

            if due_dt is not None and not payload.get("submitted"):
                hours_left = (due_dt - now).total_seconds() / 3600.0
                rem_key = f"soon:{uid}:{remind_hours}h"
                if 0 < hours_left <= remind_hours and rem_key not in reminded_ids:
                    reminded_ids.add(rem_key)
                    await self.context.emit(
                        ExternalEvent(
                            source=self.name,
                            kind=f"{kind}.soon",
                            dedup_key=rem_key,
                            title=f"临近截止（剩余 {hours_left:.1f} 小时）：{title}",
                            payload={**payload, "hours_left": round(hours_left, 1)},
                            urgency="high",
                        )
                    )
                    emitted += 1

        await self.put_kv_data("seen_ids", sorted(seen_ids)[-2000:])
        await self.put_kv_data("reminded_ids", sorted(reminded_ids)[-2000:])
        return None, emitted
