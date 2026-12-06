"""Async subprocess client wrapping the local OneTHU CLI.

All commands run via ``asyncio.create_subprocess_exec`` (no shell) so the
ShiritaiBot event loop is never blocked and arguments cannot be shell-injected.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

_OP_RE = re.compile(r"^[a-z][a-zA-Z0-9_-]*\.[a-zA-Z0-9_-]+$")
_NS_RE = re.compile(r"^[a-z][a-zA-Z0-9_-]*$")

# High-privilege local-control namespaces that must never be driven by an LLM tool.
BLOCKED_NAMESPACES = frozenset(
    {"auth", "config", "daemon", "plugins", "im", "agent", "notifications"}
)

# Operations prohibited from bot/plugin automation under OneTHU campus-service protection
# rules (no automated seat/room/venue booking or course sniping).
BLOCKED_OPERATIONS = frozenset(
    {"library.book", "libroom.book", "kongjian.book", "venue.jump"}
)


class OneTHUClientError(RuntimeError):
    """User-facing error raised when an OneTHU CLI call fails."""


@dataclass(slots=True)
class CommandEntry:
    name: str
    description: str
    mutation: bool | None
    parameters: dict[str, Any] | None = None


class OneTHUClient:
    """Thin async wrapper around the ``onethu`` CLI."""

    def __init__(
        self,
        *,
        cli_path: str = "onethu",
        connection_mode: str = "auto",
        data_dir: str = "",
        endpoint: str = "",
        timeout_seconds: int = 45,
        max_output_chars: int = 8000,
    ) -> None:
        self.cli_path = (cli_path or "onethu").strip()
        self.connection_mode = connection_mode or "auto"
        self.data_dir = (data_dir or "").strip()
        self.endpoint = (endpoint or "").strip()
        self.timeout_seconds = max(10, min(int(timeout_seconds), 150))
        self.max_output_chars = max(1000, min(int(max_output_chars), 30000))

        self._catalog_cache: dict[str, CommandEntry] | None = None
        self._catalog_fetched_at: float = 0.0
        self._catalog_ttl: float = 300.0

    def resolve_executable(self) -> str:
        raw = os.path.expanduser(self.cli_path)
        if os.path.sep in raw or (os.path.altsep and os.path.altsep in raw):
            if os.path.isfile(raw) and os.access(raw, os.X_OK):
                return raw
            raise OneTHUClientError(
                f"OneTHU CLI 不存在或不可执行：{raw}。"
                "请在插件配置中修正 cli_path，或通过 OneTHU 桌面端「我的 → OH / OneTHU Harness → OneTHU CLI」重新安装。"
            )
        found = shutil.which(raw)
        if found:
            return found
        if raw in {"onethu", "onethu.cmd"}:
            for candidate in _default_cli_candidates():
                if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                    return candidate
        raise OneTHUClientError(
            f"未找到 `{raw}`（已自动检查 PATH 及 OneTHU 默认安装目录）。\n"
            "• 已有 OneTHU 桌面端：在「我的 → OH / OneTHU Harness → OneTHU CLI」点击一键安装；\n"
            "• 无桌面端：前往 https://github.com/smartThise/OneTHU/releases/latest 下载对应平台 OneTHU-CLI 压缩包（自带 Node 运行时），解压后将路径填入插件配置 cli_path。"
        )

    def _base_flags(self) -> list[str]:
        flags: list[str] = ["--json", "--timeout", str(self.timeout_seconds * 1000)]
        if self.connection_mode == "desktop":
            flags.append("--desktop")
        if self.data_dir:
            flags.extend(["--data-dir", os.path.expanduser(self.data_dir)])
        if self.endpoint:
            parsed = urlparse(self.endpoint)
            if parsed.scheme not in {"http", "https"} or parsed.hostname not in {
                "127.0.0.1",
                "localhost",
                "::1",
            }:
                raise OneTHUClientError(
                    "endpoint 仅允许本机回环地址（如 http://127.0.0.1:8787）。"
                )
            flags.extend(["--endpoint", self.endpoint])
        return flags

    async def _exec(self, subargs: list[str], *, timeout: int | None = None) -> Any:
        exe = self.resolve_executable()
        argv = [exe, *self._base_flags(), *subargs]
        effective_timeout = max(5, min(timeout or self.timeout_seconds, 150))

        try:
            proc = await asyncio.create_subprocess_exec(
                *argv,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except OSError as exc:
            raise OneTHUClientError(f"无法启动 OneTHU CLI：{exc}") from exc

        try:
            stdout_b, stderr_b = await asyncio.wait_for(
                proc.communicate(), timeout=effective_timeout
            )
        except asyncio.TimeoutError as exc:
            proc.kill()
            await proc.wait()
            raise OneTHUClientError(
                f"OneTHU CLI 调用超时（>{effective_timeout}s）。"
            ) from exc
        except asyncio.CancelledError:
            proc.kill()
            await proc.wait()
            raise

        stdout = stdout_b.decode("utf-8", errors="replace").strip()
        stderr = stderr_b.decode("utf-8", errors="replace").strip()

        if proc.returncode != 0:
            detail = _extract_error_message(stderr) or _extract_error_message(stdout)
            detail = detail or f"exit code {proc.returncode}"
            raise OneTHUClientError(f"OneTHU 调用失败：{detail[:400]}")

        if not stdout:
            return None
        try:
            return json.loads(stdout)
        except json.JSONDecodeError:
            return stdout

    async def status(self) -> Any:
        return await self._exec(["status"])

    async def load_catalog(self, *, force: bool = False) -> dict[str, CommandEntry]:
        now = time.monotonic()
        if (
            not force
            and self._catalog_cache is not None
            and (now - self._catalog_fetched_at) < self._catalog_ttl
        ):
            return self._catalog_cache

        raw = await self._exec(["commands"])
        if not isinstance(raw, list):
            raise OneTHUClientError("OneTHU commands 返回格式异常。")

        catalog: dict[str, CommandEntry] = {}
        for item in raw:
            if not isinstance(item, dict):
                continue
            name = item.get("name")
            if not isinstance(name, str) or not _OP_RE.match(name):
                continue
            raw_mutation = item.get("mutation")
            mutation = raw_mutation if isinstance(raw_mutation, bool) else None
            catalog[name] = CommandEntry(
                name=name,
                description=str(item.get("description") or ""),
                mutation=mutation,
                parameters=item.get("parameters")
                if isinstance(item.get("parameters"), dict)
                else None,
            )

        self._catalog_cache = catalog
        self._catalog_fetched_at = now
        return catalog

    async def list_commands(
        self, namespace: str = "", *, include_mutations: bool = False
    ) -> list[dict[str, Any]]:
        ns = namespace.strip()
        if ns and not _NS_RE.match(ns):
            raise OneTHUClientError(f"非法的命名空间名：{ns}")

        catalog = await self.load_catalog()
        out: list[dict[str, Any]] = []
        for entry in sorted(catalog.values(), key=lambda e: e.name):
            entry_ns = entry.name.split(".", 1)[0]
            if entry_ns in BLOCKED_NAMESPACES or entry.name in BLOCKED_OPERATIONS:
                continue
            if ns and entry_ns != ns:
                continue
            if entry.mutation is None:
                continue
            if entry.mutation and not include_mutations:
                continue
            out.append(
                {
                    "name": entry.name,
                    "mutation": entry.mutation,
                    "description": entry.description,
                }
            )
        return out

    async def schema(self, operation: str) -> Any:
        op = self._validate_operation_name(operation)
        return await self._exec(["schema", op])

    async def call_readonly(
        self, operation: str, args: list[Any] | None = None
    ) -> Any:
        op = self._validate_operation_name(operation)
        catalog = await self.load_catalog()
        entry = catalog.get(op)
        if entry is None:
            raise OneTHUClientError(
                f"未找到操作 `{op}`。请先调用 onethu_commands 查看可用操作。"
            )
        if entry.mutation is None:
            raise OneTHUClientError(
                f"操作 `{op}` 缺少有效的只读/写操作标记，已按安全策略拒绝执行。"
            )
        if entry.mutation is not False:
            raise OneTHUClientError(
                f"操作 `{op}` 属于写操作，不能通过只读工具 onethu_query 调用。"
            )
        return await self._call_raw(op, args or [])

    async def call_mutation(
        self, operation: str, args: list[Any] | None = None
    ) -> Any:
        op = self._validate_operation_name(operation)
        catalog = await self.load_catalog()
        entry = catalog.get(op)
        if entry is None:
            raise OneTHUClientError(
                f"未找到操作 `{op}`。请先调用 onethu_commands 查看可用操作。"
            )
        if entry.mutation is None:
            raise OneTHUClientError(
                f"操作 `{op}` 缺少有效的操作类型标记，已按安全策略拒绝执行。"
            )
        # Note: intentionally does NOT pass --confirm; OneTHU CLI enforces its own
        # local automatic-execution policy (`onethu config automatic on/off`).
        return await self._call_raw(op, args or [])

    async def _call_raw(self, operation: str, args: list[Any]) -> Any:
        if not isinstance(args, list):
            raise OneTHUClientError("args 必须是位置参数数组（JSON array）。")
        args_json = json.dumps(args, ensure_ascii=False)
        return await self._exec(["call", operation, "--args", args_json])

    def _validate_operation_name(self, operation: str) -> str:
        op = (operation or "").strip()
        if not _OP_RE.match(op):
            raise OneTHUClientError(
                f"非法的操作名 `{op}`，格式应为 namespace.method（例如 learn.courses）。"
            )
        ns = op.split(".", 1)[0]
        if ns in BLOCKED_NAMESPACES:
            raise OneTHUClientError(
                f"出于安全限制，命名空间 `{ns}` 仅允许本机终端操作，不能由机器人调用。"
            )
        if op in BLOCKED_OPERATIONS:
            raise OneTHUClientError(
                f"依据 OneTHU 校园信息服务保护约定，禁止通过机器人自动提交预约操作 `{op}`。"
            )
        return op

    def compact_result(self, data: Any) -> Any:
        """Bound serialized response size so it never floods the LLM context."""
        serialized = json.dumps(data, ensure_ascii=False)
        if len(serialized) <= self.max_output_chars:
            return data
        return {
            "truncated": True,
            "total_chars": len(serialized),
            "preview": serialized[: self.max_output_chars],
            "hint": "返回内容过长已截断，请缩小查询范围或指定具体 ID。",
        }


def _default_cli_candidates() -> list[str]:
    home = os.path.expanduser("~")
    candidates = [
        os.path.join(home, ".local", "bin", "onethu"),
        "/opt/homebrew/bin/onethu",
        "/usr/local/bin/onethu",
    ]
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates.extend(
            [
                os.path.join(local_app_data, "OneTHU", "bin", "onethu.cmd"),
                os.path.join(local_app_data, "OneTHU", "cli", "bin", "onethu.cmd"),
            ]
        )
    return candidates


def _extract_error_message(text: str) -> str:
    if not text:
        return ""
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            for key in ("error", "message", "detail"):
                val = parsed.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()
                if isinstance(val, dict) and isinstance(val.get("message"), str):
                    return val["message"].strip()
    except json.JSONDecodeError:
        pass
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-1] if lines else ""
