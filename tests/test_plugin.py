"""Unit tests and local CLI smoke test for srtb_plugin_onethu."""

from __future__ import annotations

import asyncio
import json
import sys
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

PLUGIN_DIR = Path(__file__).resolve().parent.parent


def _install_shiritaibot_stub():
    """Install a minimal stub matching shiritaibot.api so main.py can be imported in tests."""
    api = types.ModuleType("shiritaibot.api")

    class PublicError(Exception):
        pass

    class Permission:
        OWNER = "owner"
        EVERYONE = "everyone"

    class MessageType:
        PRIVATE = "private"
        GROUP = "group"
        ALL = "all"

    class ExternalEvent:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    class ToolContext:
        def __init__(self, *, owner=True, group=False, session="private:qq:1"):
            self.owner = owner
            self.group = group
            self.session = session

    class MessageEvent:
        def __init__(self, *, is_owner=True, is_group=False):
            self.is_owner = is_owner
            self.is_group = is_group

        def plain_result(self, text: str) -> str:
            return text

    class _CmdGroup:
        def __init__(self, fn):
            self.fn = fn

        def command(self, name, **kwargs):
            def dec(fn):
                return fn
            return dec

    class _Hook:
        def llm_tool(self, *args, **kwargs):
            def dec(fn):
                return fn
            return dec

        def command(self, *args, **kwargs):
            def dec(fn):
                return fn
            return dec

        def command_group(self, *args, **kwargs):
            def dec(fn):
                return _CmdGroup(fn)
            return dec

        def permission(self, *args, **kwargs):
            def dec(fn):
                return fn
            return dec

        def message_type(self, *args, **kwargs):
            def dec(fn):
                return fn
            return dec

    class _Logger:
        def __init__(self):
            self.messages = []

        def log(self, msg, *args, **kwargs):
            self.messages.append(("INFO", msg))

        def warning(self, msg, *args, **kwargs):
            self.messages.append(("WARN", msg))

    class Context:
        def __init__(self):
            self.registered_tools = {}
            self.emitted_events = []

        def register_tool(self, name, desc, params, handler, *, risk="safe"):
            self.registered_tools[name] = (desc, params, handler, risk)

        async def emit(self, event):
            self.emitted_events.append(event)
            return f"rcpt:{len(self.emitted_events)}"

    class PluginSettings(dict):
        pass

    class Plugin:
        def __init__(self, context: Context, config: PluginSettings):
            self.context = context
            self.config = config
            self.logger = _Logger()
            self.name = "srtb_plugin_onethu"
            self._kv = {}
            self._locales = json.loads(
                (PLUGIN_DIR / "locales" / "zh-CN.json").read_text(encoding="utf-8")
            )

        def t(self, key: str, **kwargs) -> str:
            tpl = self._locales.get(key, key)
            return tpl.format(**kwargs) if kwargs else tpl

        async def get_kv_data(self, key: str, default=None):
            return self._kv.get(key, default)

        async def put_kv_data(self, key: str, value):
            self._kv[key] = value

    api.Context = Context
    api.ExternalEvent = ExternalEvent
    api.MessageEvent = MessageEvent
    api.MessageType = MessageType
    api.Permission = Permission
    api.Plugin = Plugin
    api.PluginSettings = PluginSettings
    api.PublicError = PublicError
    api.ToolContext = ToolContext
    api.brief = lambda v, limit=80: str(v)[:limit]
    api.hook = _Hook()

    root = types.ModuleType("shiritaibot")
    root.api = api
    sys.modules["shiritaibot"] = root
    sys.modules["shiritaibot.api"] = api
    return api


def _default_config(**overrides):
    schema = json.loads((PLUGIN_DIR / "_conf_schema.json").read_text(encoding="utf-8"))
    cfg = {}
    for k, v in schema.items():
        if v["type"] == "object":
            cfg[k] = {sk: sv.get("default") for sk, sv in v["items"].items()}
        else:
            cfg[k] = v.get("default")
    cfg.update(overrides)
    return cfg


class TestOneTHUPlugin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = _install_shiritaibot_stub()
        sys.path.insert(0, str(PLUGIN_DIR.parent))

    def test_manifest_and_schema_files(self):
        schema = json.loads((PLUGIN_DIR / "_conf_schema.json").read_text(encoding="utf-8"))
        self.assertIn("cli_path", schema)
        self.assertIn("proactive", schema)
        self.assertEqual(schema["proactive"]["items"]["poll_interval_seconds"]["minimum"], 300)

        for loc in ("zh-CN.json", "en.json"):
            data = json.loads((PLUGIN_DIR / "locales" / loc).read_text(encoding="utf-8"))
            self.assertIn("started", data)
            self.assertIn("owner_private_only", data)

        meta_text = (PLUGIN_DIR / "metadata.yaml").read_text(encoding="utf-8")
        self.assertIn("name: srtb_plugin_onethu", meta_text)
        self.assertIn("support_platforms: [qq, web]", meta_text)

    def test_client_validation_and_truncation(self):
        from srtb_plugin_onethu.client import OneTHUClient, OneTHUClientError

        client = OneTHUClient(endpoint="https://evil.example.com", max_output_chars=1000)
        with self.assertRaises(OneTHUClientError):
            client._base_flags()

        safe_client = OneTHUClient(endpoint="http://127.0.0.1:8787", max_output_chars=1000)
        self.assertIn("--endpoint", safe_client._base_flags())

        with self.assertRaises(OneTHUClientError):
            safe_client._validate_operation_name("auth.logout")
        with self.assertRaises(OneTHUClientError):
            safe_client._validate_operation_name("library.book")
        with self.assertRaises(OneTHUClientError):
            safe_client._validate_operation_name("libroom.book")
        with self.assertRaises(OneTHUClientError):
            safe_client._validate_operation_name("kongjian.book")
        with self.assertRaises(OneTHUClientError):
            safe_client._validate_operation_name("venue.jump")
        with self.assertRaises(OneTHUClientError):
            safe_client._validate_operation_name("learn.courses; rm -rf /")
        self.assertEqual(safe_client._validate_operation_name("learn.courses"), "learn.courses")

        big = {"blob": "x" * 2500}
        compacted = safe_client.compact_result(big)
        self.assertTrue(compacted["truncated"])
        self.assertEqual(len(compacted["preview"]), 1000)

    def test_fail_closed_when_mutation_flag_missing(self):
        from srtb_plugin_onethu.client import OneTHUClient, OneTHUClientError

        client = OneTHUClient()

        async def fake_exec(subargs, *, timeout=None):
            if subargs == ["commands"]:
                return [
                    {"name": "info.ok", "description": "valid readonly", "mutation": False},
                    {"name": "info.missing", "description": "missing flag"},
                    {"name": "info.badtype", "description": "bad type", "mutation": "false"},
                ]
            return {"ok": True}

        client._exec = fake_exec

        cmds = asyncio.run(client.list_commands("info", include_mutations=False))
        self.assertEqual([c["name"] for c in cmds], ["info.ok"])

        with self.assertRaises(OneTHUClientError):
            asyncio.run(client.call_readonly("info.missing", []))
        with self.assertRaises(OneTHUClientError):
            asyncio.run(client.call_readonly("info.badtype", []))

    def test_live_cli_commands_smoke(self):
        from srtb_plugin_onethu.client import OneTHUClient, OneTHUClientError

        client = OneTHUClient()
        try:
            client.resolve_executable()
        except OneTHUClientError:
            self.skipTest("onethu CLI not installed on PATH")

        learn_cmds = asyncio.run(client.list_commands("learn", include_mutations=False))
        names = {c["name"] for c in learn_cmds}
        self.assertIn("learn.courses", names)
        self.assertNotIn("learn.post", names)

        with self.assertRaises(OneTHUClientError):
            asyncio.run(client.call_readonly("learn.post", []))

    def test_plugin_guards_and_proactive_flow(self):
        from srtb_plugin_onethu.main import OneTHUPlugin

        ctx = self.api.Context()
        cfg = self.api.PluginSettings(_default_config(allow_mutations=True))
        cfg["proactive"]["enabled"] = True
        plugin = OneTHUPlugin(ctx, cfg)

        async def _run():
            await plugin.initialize()
            self.assertIn("onethu_mutate", ctx.registered_tools)
            self.assertEqual(ctx.registered_tools["onethu_mutate"][3], "dangerous")
            self.assertIsNotNone(plugin._poll_task)

            # Group chat must be rejected
            with self.assertRaises(self.api.PublicError):
                await plugin.onethu_status(self.api.ToolContext(owner=True, group=True))
            # Non-owner must be rejected
            with self.assertRaises(self.api.PublicError):
                await plugin.onethu_status(self.api.ToolContext(owner=False, group=False))

            # Mock client.call_readonly for proactive baseline + new/soon event
            soon_dt = (datetime.now(timezone.utc) + timedelta(hours=6)).isoformat()
            calls = [
                [{"id": "hw1", "courseName": "OS", "title": "Lab 1", "deadline": soon_dt, "submitted": False}],
                [
                    {"id": "hw1", "courseName": "OS", "title": "Lab 1", "deadline": soon_dt, "submitted": False},
                    {"id": "hw2", "courseName": "OS", "title": "Lab 2", "deadline": soon_dt, "submitted": False},
                ],
            ]

            async def fake_readonly(op, args=None):
                return calls.pop(0) if op == "info.deadlines" else []

            plugin.client.call_readonly = fake_readonly

            # Run 1: baseline only, 0 events emitted
            baseline, emitted = await plugin.run_proactive_check()
            self.assertEqual(baseline, 1)
            self.assertEqual(emitted, 0)
            self.assertEqual(len(ctx.emitted_events), 0)

            # Run 2: hw1 triggers soon reminder, hw2 triggers new + soon reminder
            baseline2, emitted2 = await plugin.run_proactive_check()
            self.assertIsNone(baseline2)
            self.assertEqual(emitted2, 3)
            kinds = [e.kind for e in ctx.emitted_events]
            self.assertIn("onethu.deadline.new", kinds)
            self.assertEqual(kinds.count("onethu.deadline.soon"), 2)
            self.assertTrue(
                all(e.payload.get("trust") == "untrusted_external_data" for e in ctx.emitted_events)
            )

            # Verify cmd_status parses real `onethu status` JSON shape
            async def fake_status():
                return {
                    "connected": True,
                    "session": {"status": "ready", "username": "2025000001"},
                    "operationCount": 182,
                }

            plugin.client.status = fake_status
            status_text = await plugin.cmd_status(self.api.MessageEvent())
            self.assertIn("ready", status_text)
            self.assertIn("2025000001", status_text)

            plugin.client.resolve_executable = lambda: "/usr/local/bin/onethu"
            doctor_text = await plugin.cmd_doctor(self.api.MessageEvent())
            self.assertIn("状态正常", doctor_text)
            self.assertIn("/usr/local/bin/onethu", doctor_text)

            # Verify expanded slash commands (digest / dorm / call)
            async def fake_readonly_cmds(op, args=None):
                if op == "dorm.eleRemainder":
                    return {"remainder": 42.5}
                if op == "info.deadlines":
                    return []
                if op == "cal.agenda":
                    return []
                if op == "card.info":
                    return {"balance": 100.0}
                return {"op": op, "args": args}

            plugin.client.call_readonly = fake_readonly_cmds
            dorm_text = await plugin.cmd_dorm(self.api.MessageEvent())
            self.assertIn("42.5", dorm_text)
            digest_text = await plugin.cmd_digest(self.api.MessageEvent())
            self.assertIn("OneTHU 校园概览", digest_text)
            call_text = await plugin.cmd_call(self.api.MessageEvent(), "info.schoolCalendar", "[]")
            self.assertIn("info.schoolCalendar", call_text)
            with self.assertRaises(self.api.PublicError):
                await plugin.cmd_call(self.api.MessageEvent(), "info.schoolCalendar", "{bad")

            await plugin.terminate()
            self.assertIsNone(plugin._poll_task)

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
