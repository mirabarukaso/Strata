"""Portable Chat host, shared history, and per-model defaults stay inside the output folder."""

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PROFILE = REPO / "profile-configuration"
if str(PROFILE) not in sys.path:
    sys.path.insert(0, str(PROFILE))

import portable_host  # noqa: E402
import portable_store  # noqa: E402
import portable_tools  # noqa: E402


class PortableChatStore(unittest.TestCase):
    def test_history_is_shared_and_defaults_stay_with_each_model(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            (root / "models" / "alpha").mkdir(parents=True)
            (root / "models" / "beta").mkdir(parents=True)
            (root / "models" / "alpha" / "config.json").write_text(
                json.dumps({"model_name": "alpha", "args": ["--max-context", "32768"]}),
                encoding="utf-8",
            )
            (root / "models" / "beta" / "config.json").write_text(
                json.dumps({"model_name": "beta", "args": ["--max-context", "8192"]}),
                encoding="utf-8",
            )
            store = portable_store.Store(root)
            alpha = store.save_defaults("alpha", {"system_prompt": "alpha prompt", "sampling": {"temperature": 0.2}})
            beta = store.save_defaults("beta", {"system_prompt": "beta prompt", "sampling": {"temperature": 0.9}})
            self.assertEqual(alpha["system_prompt"], "alpha prompt")
            self.assertEqual(alpha["sampling"]["temperature"], 0.2)
            self.assertEqual(alpha["sampling"]["top_p"], 0.95)
            self.assertEqual(alpha["sampling"]["top_k"], 20)
            self.assertIsNone(alpha["sampling"]["min_p"])
            self.assertIsNone(alpha["reasoning_budget_tokens"])
            self.assertEqual(store.load_defaults("beta")["system_prompt"], "beta prompt")
            self.assertNotEqual(alpha["sampling"]["temperature"], beta["sampling"]["temperature"])
            chat = store.new_chat("alpha")
            user = store.add_node(chat, role="user", content="design this", parent=None, model="alpha")
            store.add_node(chat, role="assistant", content="draft", parent=user["id"], model="alpha")
            chat["model"] = "beta"
            store.save_chat(chat)
            chat["nodes"][chat["current"]]["timings"] = {"predicted_n": 4, "predicted_ms": 100, "predicted_per_second": 40.0}
            store.save_chat(chat)
            loaded = store.public_chat(store.load_chat(chat["id"]))
            self.assertEqual([item["content"] for item in loaded["messages"]], ["design this", "draft"])
            self.assertEqual(loaded["messages"][1]["timings"]["predicted_per_second"], 40.0)
            self.assertEqual(store.decode_speed("alpha"), 40.0)
            self.assertIsNone(store.decode_speed("beta"))
            store.record_speed("alpha", {"predicted_n": 8, "predicted_ms": 200})
            self.assertEqual(store.decode_speed("alpha"), 40.0)
            listed = {item["label"]: item for item in store.list_models()}
            self.assertEqual(listed["alpha"]["decode_tok_s"], 40.0)
            self.assertIsNone(listed["beta"]["decode_tok_s"])
            self.assertEqual(loaded["model"], "beta")
            self.assertTrue((root / "chats" / f"{chat['id']}.json").is_file())
            self.assertFalse((root / "models" / "alpha" / "chats").exists())

    def test_chat_stays_in_ram_until_flush(self):
        with tempfile.TemporaryDirectory() as raw:
            store = portable_store.Store(Path(raw))
            store.chat_flush_s = 60
            chat = store.new_chat("alpha")
            path = Path(raw) / "chats" / f"{chat['id']}.json"
            chat["title"] = "held in ram"
            store.save_chat(chat, flush=False)
            self.assertEqual(store.load_chat(chat["id"])["title"], "held in ram")
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["title"], "New chat")
            listed = store.list_chats()
            self.assertEqual(listed[0]["title"], "held in ram")
            store.flush_chat(chat["id"])
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["title"], "held in ram")

    def test_paths_cannot_leave_the_output_folder(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw) / "out"
            root.mkdir()
            store = portable_store.Store(root)
            with self.assertRaises(ValueError):
                store.model_home("../escape")
            with self.assertRaises(ValueError):
                portable_store.inside(root, root.parent / "outside.txt")
            ui = store.save_ui({"font_size": "l", "max_width": 720, "port": 58080, "access": "lan"})
            self.assertEqual(ui["font_size"], "l")
            self.assertEqual(ui["port"], 58080)
            self.assertEqual(ui["access"], "lan")
            self.assertTrue((root / "ui.json").is_file())

    def test_page_and_host_do_not_use_browser_storage(self):
        web = PROFILE / "web"
        for path in web.rglob("*"):
            if path.suffix.lower() not in {".js", ".html", ".css"}:
                continue
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("localStorage", text, path.name)
            self.assertNotIn("indexedDB", text, path.name)
            self.assertNotIn("serve/web", text, path.name)
        page = (web / "index.html").read_text(encoding="utf-8")
        script = (web / "app.js").read_text(encoding="utf-8")
        self.assertIn('data-page="models"', page)
        self.assertIn('data-page="api"', page)
        self.assertIn('data-page="skills"', page)
        self.assertLess(page.find('data-page="skills"'), page.find('data-page="chat"'))
        self.assertIn("page-skills", page)
        self.assertIn("chat-skills", page)
        self.assertIn("skill-import", page)
        self.assertIn("Add from folder", page)
        self.assertIn("attach-skill-btn", page)
        self.assertIn("Choose skill", page)
        self.assertIn("pendingSkills", script)
        self.assertIn("data-pick-skill", script)
        self.assertIn("write-root-add", page)
        self.assertIn("Add folder", page)
        self.assertIn("Write folders", page)
        self.assertIn('class="switch-row"', script)
        self.assertIn('group.enabled ? "On" : "Off"', script)
        self.assertIn("/inference/v1", page)
        self.assertIn("api-key-on", page)
        self.assertIn("Require API key", page)
        self.assertIn("ctx-dial", page)
        self.assertIn("settings-nav", page)
        self.assertIn("Sampling &amp; Penalties", page)
        self.assertIn("Environment", page)
        self.assertIn("Tools", page)
        self.assertIn("MCP is unavailable offline", page)
        self.assertNotIn("set-mcp-on", page + script)
        self.assertNotRegex(page, r'<(?:script|link|img)\b[^>]*(?:src|href)="(?:https?:)?//')
        self.assertIn("Skills", page)
        self.assertIn("About", page)
        self.assertIn("1.1.0", page)
        self.assertIn("about-backends", page)
        self.assertIn("Add model", page)
        self.assertIn("data-model-del", script)
        self.assertIn("/api/models", script)
        self.assertIn("https://github.com/mirabarukaso/Strata", page)
        self.assertIn("docs/PORTABLE.md", page)
        self.assertIn("page-model-settings", page)
        self.assertIn("loaded-model", page)
        self.assertIn("Strata Portable", page)
        self.assertIn("chat-params", page)
        self.assertNotIn('class="mark"', page)
        self.assertIn("font-size", page)
        self.assertIn("drop-mask", page)
        self.assertIn("preview-layer", page)
        self.assertIn("preview-close", page)
        self.assertIn("live-stats", page)
        self.assertIn("gauge-speeds", page)
        self.assertIn('class="dark"', page)
        self.assertNotIn("picker-btn", page)
        self.assertNotIn("set-font", page)
        self.assertNotIn("cli-pane", page)
        self.assertNotIn("/api/cli", script)
        self.assertIn("text/event-stream", script)
        self.assertIn("tok/s", script)
        self.assertIn("Average decode speed", script)
        self.assertIn("data-model-settings", script)
        self.assertIn("ondrop", script)
        self.assertIn("encodeURIComponent", script)
        self.assertIn("data-att-remove", script)
        self.assertIn("openPreview", script)
        self.assertIn("data-edit-box", script)
        self.assertIn("details class=\"thinking\"", script)
        self.assertNotIn('prompt("Edit message"', script)
        self.assertIn("openChatParams", script)
        markdown = (web / "markdown.js").read_text(encoding="utf-8")
        self.assertIn("md-table", markdown)
        self.assertIn("katex", page)
        self.assertTrue((web / "vendor" / "katex" / "dist" / "katex.min.js").is_file())
        host = (PROFILE / "portable_host.py").read_text(encoding="utf-8")
        self.assertTrue((PROFILE / "portable_tools.py").is_file())
        self.assertIn("/api/backends", host)
        self.assertIn("check_backends", host)
        self.assertIn("127.0.0.1", host)
        self.assertIn("/inference/v1", host)
        self.assertIn("/api/context", host)
        self.assertIn("return_progress", host)
        self.assertIn("/metrics", host)
        self.assertIn("text/event-stream", host)
        self.assertNotIn("load_model(last)", host)
        self.assertNotIn("stdout\": subprocess.PIPE", host)
        self.assertNotIn("CREATE_NO_WINDOW", host.split("def _start_serve")[1].split("def _health")[0])

    def test_offline_load_ignores_legacy_mcp_settings_but_keeps_local_tools(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            runtime = portable_host.Runtime(root)
            old = {"enabled": True, "mcp_enabled": True, "mcp_servers": {"old": {"url": "https://example.invalid"}}}
            runtime.store.tools_path().write_text(json.dumps(old), encoding="utf-8")
            saved = runtime.store.save_tools({"workspace": str(root), "mcp_servers": {}})
            self.assertEqual(saved["mcp_servers"], old["mcp_servers"])
            public = portable_tools.public_tools(saved)
            self.assertFalse(public["mcp_enabled"])
            self.assertEqual(public["mcp_servers"], {})
            self.assertNotIn("mcp", [group["key"] for group in public["groups"]])
            (root / "serve").mkdir(exist_ok=True)
            (root / "serve/server.py").touch()
            with mock.patch.object(portable_host, "prepared_python", return_value=Path(sys.executable)), \
                    mock.patch.object(portable_host, "next_port", return_value=18080), \
                    mock.patch.object(portable_host.subprocess, "Popen") as start, \
                    mock.patch.object(runtime, "_health", return_value=True), \
                    mock.patch.object(runtime, "_health_body", return_value={}), \
                    mock.patch.object(runtime, "_serve_json", side_effect=AssertionError("MCP status request")):
                start.return_value.poll.return_value = None
                runtime._start_serve("demo", root / "config.json")
                cmd = start.call_args.args[0]
                self.assertIn("--offline", cmd)
                self.assertEqual(cmd[cmd.index("--host") + 1], "127.0.0.1")
                self.assertNotIn("--mcp-config", cmd)
                self.assertFalse((root / "mcp-config.json").exists())
                self.assertTrue(runtime.mcp_status()["offline"])
                body = runtime._chat_tools_body({"strata_mcp": True})
                self.assertNotIn("strata_mcp", body)
                self.assertTrue(body["tools"])
                self.assertNotIn("strata_mcp", portable_host.api_request_body({"strata_mcp": True}, "demo"))

    def test_apply_defaults_fills_missing_request_fields(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            (root / "models" / "alpha").mkdir(parents=True)
            (root / "models" / "alpha" / "config.json").write_text("{}", encoding="utf-8")
            runtime = portable_host.Runtime(root)
            runtime.store.save_defaults(
                "alpha",
                {
                    "system_prompt": "be brief",
                    "reasoning_budget_tokens": 1024,
                    "sampling": {"temperature": 0.72, "top_k": 40, "penalty_last_n": 1024},
                },
            )
            body = runtime.apply_defaults({"messages": [{"role": "user", "content": "hi"}]}, "alpha")
            self.assertEqual(body["messages"][0]["role"], "system")
            self.assertEqual(body["messages"][0]["content"], "be brief")
            self.assertEqual(body["temperature"], 0.72)
            self.assertEqual(body["top_k"], 40)
            self.assertEqual(body["repeat_last_n"], 1024)
            self.assertEqual(body["reasoning_budget_tokens"], 1024)
            kept = runtime.apply_defaults(
                {"messages": [{"role": "system", "content": "keep"}, {"role": "user", "content": "hi"}], "temperature": 0.1},
                "alpha",
            )
            self.assertEqual(kept["messages"][0]["content"], "keep")
            self.assertEqual(kept["temperature"], 0.1)
            blank = runtime.store.save_defaults(
                "alpha",
                {"reasoning_budget_tokens": "", "sampling": {"temperature": "", "top_p": "", "top_k": "", "min_p": ""}},
            )
            self.assertEqual(blank["sampling"]["temperature"], 1.0)
            self.assertEqual(blank["sampling"]["top_p"], 0.95)
            self.assertEqual(blank["sampling"]["top_k"], 20)
            self.assertIsNone(blank["sampling"]["min_p"])
            self.assertIsNone(blank["reasoning_budget_tokens"])
            omitted = runtime.apply_defaults({"messages": [{"role": "user", "content": "hi"}]}, "alpha")
            self.assertEqual(omitted["temperature"], 1.0)
            self.assertNotIn("min_p", omitted)
            self.assertNotIn("reasoning_budget_tokens", omitted)
            raw = runtime.apply_defaults({"prompt": "hi"}, "alpha", stream=None, chat=False)
            self.assertNotIn("messages", raw)
            self.assertEqual(raw["temperature"], 1.0)
            self.assertNotIn("stream", raw)
            api_body = portable_host.api_request_body(
                {"messages": [{"role": "user", "content": "hi"}], "max_tokens": 16},
                "alpha",
            )
            self.assertEqual(api_body["model"], "alpha")
            self.assertEqual(api_body["messages"], [{"role": "user", "content": "hi"}])
            self.assertEqual(api_body["max_tokens"], 16)
            self.assertNotIn("temperature", api_body)
            self.assertNotIn("reasoning_effort", api_body)
            self.assertNotIn("system_prompt", api_body)

    def test_write_permission_appends_folders_to_system_prompt(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            (root / "models" / "alpha").mkdir(parents=True)
            (root / "models" / "alpha" / "config.json").write_text("{}", encoding="utf-8")
            runtime = portable_host.Runtime(root)
            runtime.store.save_defaults("alpha", {"system_prompt": "be brief"})
            quiet = runtime.apply_defaults({"messages": [{"role": "user", "content": "hi"}]}, "alpha")
            self.assertEqual(quiet["messages"][0]["content"], "be brief")
            runtime.store.save_tools(
                {
                    "enabled": True,
                    "always_allow": ["write_file", "edit_file"],
                    "write_roots": ["tool-out", "notes"],
                }
            )
            opened = runtime.apply_defaults({"messages": [{"role": "user", "content": "hi"}]}, "alpha")
            content = opened["messages"][0]["content"]
            self.assertTrue(content.startswith("be brief\n\n"))
            self.assertIn(f"Tool workspace: {root.resolve()}", content)
            self.assertIn(str((root / "tool-out").resolve()), content)
            self.assertIn(str((root / "notes").resolve()), content)
            kept = runtime.apply_defaults(
                {"messages": [{"role": "system", "content": "custom rules"}, {"role": "user", "content": "hi"}]},
                "alpha",
            )
            kept_text = kept["messages"][0]["content"]
            self.assertTrue(kept_text.startswith("custom rules\n\n"))
            self.assertIn("Write folders:", kept_text)
            again = runtime.apply_defaults(kept, "alpha")
            self.assertEqual(again["messages"][0]["content"].count("Write folders:"), 1)
            runtime.store.save_tools({"always_allow": ["read_file"], "disabled": ["write_file", "edit_file"]})
            closed = runtime.apply_defaults({"messages": [{"role": "user", "content": "hi"}]}, "alpha")
            self.assertEqual(closed["messages"][0]["content"], "be brief")

    def test_chat_turn_sends_files_before_text(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            (root / "models" / "alpha").mkdir(parents=True)
            (root / "models" / "alpha" / "config.json").write_text("{}", encoding="utf-8")
            runtime = portable_host.Runtime(root)
            runtime.store.save_defaults("alpha", {"system_prompt": "rules first"})
            note = runtime.store.save_attachment("note.txt", b"FILE_BODY")
            chat = runtime.store.new_chat("alpha")
            user = runtime.store.add_node(
                chat,
                role="user",
                content="ask after the file",
                parent=None,
                model="alpha",
                extra={"attachments": [note]},
            )
            runtime.store.add_node(chat, role="assistant", content="", parent=user["id"], model="alpha")
            body = runtime.apply_defaults({"messages": runtime.messages_for(chat)[:-1]}, "alpha")
            self.assertEqual(body["messages"][0], {"role": "system", "content": "rules first"})
            parts = body["messages"][1]["content"]
            self.assertEqual(parts[0]["text"], "note.txt:\nFILE_BODY")
            self.assertEqual(parts[1]["text"], "ask after the file")
            script = (PROFILE / "web" / "app.js").read_text(encoding="utf-8")
            self.assertIn('${atts ? `<div class="msg-atts">${atts}</div>` : ""}${body}', script)

    def test_inference_routes_and_model_list(self):
        self.assertEqual(portable_host.inference_target("/inference/v1/chat/completions"), "/v1/chat/completions")
        self.assertEqual(portable_host.inference_target("/inference/props"), "/props")
        self.assertEqual(portable_host.inference_target("/inference/anthropic/v1/messages"), "/v1/messages")
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            (root / "models" / "alpha").mkdir(parents=True)
            (root / "models" / "alpha" / "config.json").write_text(
                json.dumps({"model_name": "Alpha", "args": ["--max-context", "8192"]}),
                encoding="utf-8",
            )
            runtime = portable_host.Runtime(root)
            listed = runtime.openai_models()
            self.assertEqual(listed["data"][0]["id"], "alpha")
            self.assertEqual(listed["data"][0]["context_length"], 8192)
            self.assertEqual(listed["data"][0]["architecture"]["input_modalities"], ["text"])
            self.assertIn("temperature", listed["data"][0]["supported_parameters"])
            self.assertEqual(listed["data"][0]["top_provider"]["max_completion_tokens"], 2048)
            self.assertEqual(runtime.openai_model("Alpha")["id"], "alpha")
            self.assertIsNone(runtime.openai_model("missing"))
            self.assertIn("/inference/v1", runtime.inference_banner())
            self.assertTrue(portable_host.api_needs_key("/inference/v1/models"))
            self.assertFalse(portable_host.api_needs_key("/health"))
            self.assertFalse(portable_host.api_needs_key("/api/state"))
            ui = runtime.store.save_ui({"api_key_on": True})
            self.assertTrue(ui["api_key_on"])
            self.assertTrue(ui["api_key"].startswith("sk-strata-"))
            first = ui["api_key"]
            rotated = runtime.store.save_ui({"api_key_rotate": True})
            self.assertNotEqual(rotated["api_key"], first)
            self.assertEqual(runtime.resolve_model("Alpha"), "alpha")
            self.assertEqual(runtime.host_props()["total_slots"], 1)
            runtime.loaded = "alpha"
            runtime.context = 8192
            props = runtime.public_props()
            self.assertEqual(props["model"], "alpha")
            self.assertEqual(props["model_alias"], "alpha")
            runtime.loaded = ""
            runtime.context = None
            stats = runtime.context_stats()
            self.assertEqual(stats["total"], 8192)
            self.assertEqual(stats["used"], 0)
            stats = runtime.context_stats("alpha")
            self.assertEqual(stats["total"], 8192)
            self.assertEqual(stats["live"]["state"], "idle")
            self.assertEqual(stats["timings"], {})
            saved = runtime.store.save_attachment("note.txt", b"hello file")
            self.assertEqual(saved["kind"], "file")
            self.assertTrue(saved["url"].startswith("/api/attachments/"))
            public = runtime.store.public_attachment(saved)
            self.assertNotIn("path", public)
            named = runtime.store.save_attachment("笔记.txt", "你好".encode("utf-8"))
            self.assertEqual(named["name"], "笔记.txt")
            self.assertEqual(named["kind"], "file")
            runtime.store.remove_attachment(named["id"])
            self.assertIsNone(runtime.store.attachment_file(named["id"]))
            with self.assertRaises(RuntimeError):
                runtime.require_loaded()
            load = runtime.store.load_model_settings("alpha")
            self.assertEqual(load["context"], 8192)
            saved = runtime.store.save_model_settings("alpha", {"context": 4096, "kv": "int8", "prefill": "auto", "load_mmproj": False})
            self.assertEqual(saved["context"], 4096)
            self.assertEqual(saved["kv"], "int8")
            sized = runtime.store.save_model_settings("alpha", {"context": "256K"})
            self.assertEqual(sized["context"], 262144)
            million = runtime.store.save_model_settings("alpha", {"context": "1M"})
            self.assertEqual(million["context"], 1048576)
            cfg = json.loads((root / "models" / "alpha" / "config.json").read_text(encoding="utf-8"))
            self.assertEqual(cfg["args"][cfg["args"].index("--max-context") + 1], "1048576")
            tools = runtime.store.save_tools({"enabled": True, "mcp_enabled": False, "disabled": ["exec_shell_command"]})
            self.assertIn("exec_shell_command", tools["disabled"])
            skills = runtime.store.save_skills({"skills": [{"name": "Brief", "instructions": "Keep answers short.", "enabled": True}]})
            self.assertEqual(skills["skills"][0]["name"], "Brief")
            self.assertTrue((root / "skills" / "brief" / "SKILL.md").is_file())
            self.assertIn("Keep answers short.", runtime.store.skills_prompt())

    def test_chat_skills_stay_with_the_conversation(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            (root / "models" / "alpha").mkdir(parents=True)
            (root / "models" / "alpha" / "config.json").write_text("{}", encoding="utf-8")
            runtime = portable_host.Runtime(root)
            runtime.store.save_defaults("alpha", {"system_prompt": "rules first"})
            saved = runtime.store.save_skills(
                {
                    "skills": [
                        {"name": "Brief", "instructions": "Keep answers short.", "enabled": False},
                        {"name": "Notes", "instructions": "Write short notes.", "enabled": False},
                    ]
                }
            )
            by_name = {item["name"]: item["id"] for item in saved["skills"]}
            self.assertNotIn("Keep answers short.", runtime.store.skills_prompt())
            self.assertIn("Keep answers short.", runtime.store.skills_prompt([by_name["Brief"]]))
            self.assertNotIn("missing-skill", runtime.store.skills_prompt(["missing-skill"]))
            chat = runtime.store.new_chat("alpha")
            self.assertEqual(chat.get("skills"), [])
            runtime.store.merge_chat_skills(chat, [by_name["Brief"], "missing-skill"])
            runtime.store.save_chat(chat)
            loaded = runtime.store.load_chat(chat["id"])
            self.assertEqual(loaded["skills"], [by_name["Brief"]])
            self.assertEqual(runtime.store.public_chat(loaded)["skills"], [by_name["Brief"]])
            body = runtime.apply_defaults(
                {"messages": [{"role": "user", "content": "hi"}]},
                "alpha",
                chat_skills=loaded["skills"],
            )
            self.assertIn("Keep answers short.", body["messages"][0]["content"])
            self.assertNotIn("Write short notes.", body["messages"][0]["content"])
            runtime.store.merge_chat_skills(loaded, [by_name["Notes"]])
            later = runtime.apply_defaults(
                {"messages": [{"role": "user", "content": "again"}]},
                "alpha",
                chat_skills=loaded["skills"],
            )
            self.assertIn("Keep answers short.", later["messages"][0]["content"])
            self.assertIn("Write short notes.", later["messages"][0]["content"])
            api_body = runtime.apply_defaults({"messages": [{"role": "user", "content": "hi"}]}, "alpha", chat=False)
            self.assertNotIn("Keep answers short.", json.dumps(api_body))

    def test_skill_folders_and_skill_md_import(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw) / "out"
            root.mkdir()
            store = portable_store.Store(root)
            (root / "skills.json").write_text(
                json.dumps({"skills": [{"id": "old", "name": "Brief", "instructions": "Keep answers short.", "enabled": True}]}),
                encoding="utf-8",
            )
            migrated = store.skills()
            self.assertEqual(migrated["skills"][0]["name"], "Brief")
            self.assertTrue((root / "skills" / "brief" / "SKILL.md").is_file())
            source = Path(raw) / "notes"
            source.mkdir()
            (source / "SKILL.md").write_text(
                "---\nname: notes\ntitle: Notes\ndescription: How notes are written\n---\n\nWrite short notes.\n",
                encoding="utf-8",
            )
            (source / "guide.txt").write_text("example", encoding="utf-8")
            imported = store.import_skill_folder(str(source))
            names = [item["name"] for item in imported["skills"]]
            self.assertIn("Notes", names)
            self.assertTrue((root / "skills" / "notes" / "guide.txt").is_file())
            prompt = store.skills_prompt()
            self.assertIn("Write short notes.", prompt)
            self.assertIn(str(root / "skills" / "notes"), prompt)
            pack = Path(raw) / "pack"
            one = pack / "alpha-skill"
            two = pack / "beta-skill"
            one.mkdir(parents=True)
            two.mkdir(parents=True)
            (one / "SKILL.md").write_text("---\nname: alpha-skill\ndescription: Alpha\n---\n\nAlpha body.\n", encoding="utf-8")
            (two / "SKILL.md").write_text("---\nname: beta-skill\ndescription: Beta\n---\n\nBeta body.\n", encoding="utf-8")
            packed = store.import_skill_folder(str(pack))
            folders = {item["id"] for item in packed["skills"]}
            self.assertIn("alpha-skill", folders)
            self.assertIn("beta-skill", folders)

    def test_loopback_inference_ignores_proxies_and_refuses_redirects(self):
        seen = []

        class Redirect(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.path)
                self.send_response(302 if self.path == "/health" else 200)
                self.send_header("Location", "/elsewhere")
                self.end_headers()

        with ThreadingHTTPServer(("127.0.0.1", 0), Redirect) as httpd, tempfile.TemporaryDirectory() as raw:
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            try:
                host = portable_host.Runtime(Path(raw))
                with mock.patch.dict(os.environ, {"http_proxy": "http://127.0.0.1:1", "no_proxy": ""}), \
                        mock.patch.object(urllib.request.ProxyHandler, "proxy_open", side_effect=AssertionError("proxy")):
                    self.assertIsNone(host._health_body(httpd.server_port))
                self.assertEqual(seen, ["/health"])
            finally:
                httpd.shutdown()

    def test_host_catalog_banner_and_api_key(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            (root / "models" / "alpha").mkdir(parents=True)
            (root / "models" / "alpha" / "config.json").write_text(
                json.dumps({"model_name": "Alpha", "args": ["--max-context", "8192"]}),
                encoding="utf-8",
            )
            (root / "web").mkdir()
            (root / "web" / "index.html").write_text("<html>chat</html>", encoding="utf-8")
            portable_host.RUNTIME = portable_host.Runtime(root)
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), portable_host.Handler)
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{httpd.server_address[1]}"

            def fetch(path, headers=None, method="GET", body=None):
                req = urllib.request.Request(base + path, data=body, method=method, headers=headers or {})
                try:
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        return resp.status, resp.headers.get("Content-Type"), resp.read()
                except urllib.error.HTTPError as exc:
                    return exc.code, exc.headers.get("Content-Type"), exc.read()

            try:
                code, kind, raw_body = fetch("/inference")
                self.assertEqual(code, 200)
                self.assertIn("text/plain", kind)
                self.assertIn("/inference/v1/models", raw_body.decode("utf-8"))
                code, _, raw_body = fetch("/inference/v1/models/alpha")
                self.assertEqual(code, 200)
                self.assertEqual(json.loads(raw_body.decode("utf-8"))["id"], "alpha")
                code, _, _ = fetch("/")
                self.assertEqual(code, 200)
                portable_host.RUNTIME.store.save_ui({"api_key_on": True})
                key = portable_host.RUNTIME.store.ui()["api_key"]
                code, _, raw_body = fetch("/inference/v1/models")
                self.assertEqual(code, 401)
                code, _, raw_body = fetch("/inference/v1/models", {"Authorization": "Bearer " + key})
                self.assertEqual(code, 200)
                code, _, _ = fetch("/inference/v1/models", {"x-api-key": key})
                self.assertEqual(code, 200)
                code, _, _ = fetch("/health")
                self.assertEqual(code, 200)
                code, _, raw_body = fetch("/")
                self.assertEqual(code, 200)
                self.assertIn(b"chat", raw_body)
                code, _, _ = fetch("/api/state")
                self.assertEqual(code, 200)
            finally:
                httpd.shutdown()
                httpd.server_close()
                portable_host.RUNTIME = None

    def test_launcher_fields_follow_the_engine(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            home = root / "models" / "muse"
            home.mkdir(parents=True)
            mmproj = root / "mmproj.gguf"
            mmproj.write_bytes(b"mmproj")
            (home / "config.json").write_text(
                json.dumps(
                    {
                        "exe": "engines/glimmer/strata-glimmer.exe",
                        "portable_core": "glimmer",
                        "portable_program": "strata-glimmer",
                        "arch": "muse-glimmer",
                        "model_name": "muse",
                        "args": ["--model", "muse.gguf", "--ctx", "8192", "--kv", "auto", "--mmproj", str(mmproj), "--vision-mode", "gpu"],
                        "glimmer_mmproj": str(mmproj),
                    }
                ),
                encoding="utf-8",
            )
            (home / "profile.json").write_text(
                json.dumps({"core": "glimmer", "model": "muse.gguf", "mmproj": str(mmproj), "vision": "gpu"}),
                encoding="utf-8",
            )
            store = portable_store.Store(root)
            listed = store.list_models()[0]
            self.assertEqual(listed["program"], "strata-glimmer")
            self.assertIn("strata-glimmer.exe", listed["launcher"])
            self.assertTrue(listed["vision"])
            load = store.load_model_settings("muse")
            self.assertEqual(load["program"], "strata-glimmer")
            self.assertNotIn("prefill", load["fields"])
            self.assertIn("q8_0", load["kv_choices"])
            self.assertNotIn("int8", load["kv_choices"])
            self.assertEqual(load["vision_style"], "mmproj")
            with self.assertRaises(ValueError):
                store.save_model_settings("muse", {"kv": "int8"})
            saved = store.save_model_settings("muse", {"context": "256K", "kv": "q8_0", "load_mmproj": True, "mmproj": str(mmproj), "vision": "cpu"})
            self.assertEqual(saved["context"], 262144)
            self.assertEqual(saved["kv"], "q8_0")
            cfg = json.loads((home / "config.json").read_text(encoding="utf-8"))
            self.assertIn("--ctx", cfg["args"])
            self.assertNotIn("--max-context", cfg["args"])
            self.assertNotIn("--prefill", cfg["args"])
            self.assertEqual(cfg["args"][cfg["args"].index("--vision-mode") + 1], "cpu")
            page = (PROFILE / "web" / "index.html").read_text(encoding="utf-8")
            script = (PROFILE / "web" / "app.js").read_text(encoding="utf-8")
            self.assertIn("ms-launcher", page)
            self.assertIn("256K, 1M, or a token count", page)
            self.assertIn("item.program", script)
            self.assertIn("load.fields", script)
            self.assertIn("formatContext(load.context)", script)
            self.assertIn("dataset.unavailable", script)
            self.assertIn("showModelSettingsSection(state.modelSettingsSection)", script)

    def test_mtp_setting_stays_with_the_launcher(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            qwen = root / "models" / "qwen4"
            qwen.mkdir(parents=True)
            runtime = qwen / "prepare" / "mtp-rt"
            runtime.mkdir(parents=True)
            (runtime / "dense.bin").write_bytes(b"mtp")
            (qwen / "config.json").write_text(
                json.dumps(
                    {
                        "exe": "engines/q4-lite/strata.exe",
                        "portable_core": "q4-lite",
                        "arch": "qwen4exp_q4_lite",
                        "model_name": "qwen4",
                        "args": ["--native", "trunk.gguf", "--max-context", "8192", "--prefill", "auto", "--kv", "int8", "--spec", "2"],
                        "qwen4_mtp": "models/qwen4/prepare/mtp-rt",
                        "qwen4_mtp_mode": "auto",
                        "qwen4_mtp_spec": 2,
                    }
                ),
                encoding="utf-8",
            )
            (qwen / "profile.json").write_text(json.dumps({"core": "q4-lite", "mtp": "auto"}), encoding="utf-8")
            muse = root / "models" / "muse"
            muse.mkdir(parents=True)
            (muse / "config.json").write_text(
                json.dumps(
                    {
                        "exe": "engines/glimmer/strata-glimmer.exe",
                        "portable_core": "glimmer",
                        "arch": "muse-glimmer",
                        "model_name": "muse",
                        "args": ["--model", "muse.gguf", "--ctx", "8192", "--kv", "auto"],
                    }
                ),
                encoding="utf-8",
            )
            (muse / "profile.json").write_text(json.dumps({"core": "glimmer", "mtp": "off"}), encoding="utf-8")
            nemo = root / "models" / "nemo"
            nemo.mkdir(parents=True)
            model = root / "nemo.gguf"
            model.write_bytes(b"gguf")
            (nemo / "config.json").write_text(
                json.dumps(
                    {
                        "exe": "engines/nemochonk/strata-nemochonk.exe",
                        "portable_core": "nemochonk",
                        "arch": "nemochonk",
                        "model_name": "nemo",
                        "args": ["--model", str(model), "--ctx", "8192", "--mtp", "0"],
                    }
                ),
                encoding="utf-8",
            )
            (nemo / "profile.json").write_text(json.dumps({"core": "nemochonk", "model": str(model), "mtp": "off"}), encoding="utf-8")
            store = portable_store.Store(root)
            qwen_load = store.load_model_settings("qwen4")
            self.assertTrue(qwen_load["has_mtp"])
            self.assertIn("mtp", qwen_load["fields"])
            self.assertIn("spec", qwen_load["fields"])
            saved = store.save_model_settings("qwen4", {"mtp": "on", "spec": "2", "load_mmproj": False})
            self.assertEqual(saved["mtp"], "on")
            self.assertTrue(saved["has_mtp"])
            cfg = json.loads((qwen / "config.json").read_text(encoding="utf-8"))
            self.assertEqual(cfg["qwen4_mtp_mode"], "on")
            self.assertEqual(json.loads((qwen / "profile.json").read_text(encoding="utf-8"))["mtp"], "on")
            off = store.save_model_settings("qwen4", {"mtp": "off", "load_mmproj": False})
            self.assertEqual(off["mtp"], "off")
            self.assertTrue(off["has_mtp"])
            self.assertEqual(json.loads((qwen / "config.json").read_text(encoding="utf-8"))["qwen4_mtp_mode"], "off")
            muse_load = store.load_model_settings("muse")
            self.assertFalse(muse_load["has_mtp"])
            self.assertNotIn("mtp", muse_load["fields"])
            self.assertNotIn("spec", muse_load["fields"])
            self.assertNotIn("prefill", muse_load["fields"])
            ignored = store.save_model_settings("muse", {"mtp": "on", "load_mmproj": False})
            self.assertFalse(ignored["has_mtp"])
            self.assertNotIn("qwen4_mtp_mode", json.loads((muse / "config.json").read_text(encoding="utf-8")))
            self.assertEqual(json.loads((muse / "profile.json").read_text(encoding="utf-8"))["mtp"], "off")
            nemo_load = store.load_model_settings("nemo")
            self.assertTrue(nemo_load["has_mtp"])
            self.assertIn("mtp", nemo_load["fields"])
            self.assertNotIn("spec", nemo_load["fields"])
            self.assertEqual(nemo_load["mtp"], "off")
            nemo_saved = store.save_model_settings("nemo", {"mtp": "on", "load_mmproj": False})
            self.assertEqual(nemo_saved["mtp"], "on")
            nemo_cfg = json.loads((nemo / "config.json").read_text(encoding="utf-8"))
            self.assertEqual(nemo_cfg["args"][nemo_cfg["args"].index("--mtp") + 1], "1")
            self.assertEqual(json.loads((nemo / "profile.json").read_text(encoding="utf-8"))["mtp"], "on")

    def test_thinking_modes_default_effort_and_template_parse(self):
        qwen = (REPO / "terminal" / "tests" / "data" / "qwen4" / "chat_template.jinja").read_text(encoding="utf-8")
        parsed = portable_store.parse_thinking_modes(qwen)
        ids = [item["id"] for item in parsed["levels"]]
        self.assertEqual(ids[0], "default")
        self.assertIn("low", ids)
        self.assertIn("high", ids)
        self.assertIn("xhigh", ids)
        self.assertIn("off", ids)
        self.assertNotIn("image", ids)
        self.assertTrue(all(item["tokens"] is None for item in parsed["levels"]))
        custom = portable_store.parse_thinking_modes(
            "{%- set reasoning_effort = reasoning_effort | default('high') -%}\n"
            "{%- if reasoning_effort not in ('low', 'medium', 'high', 'xhigh') -%}\n"
            "{%- set budget_map = {'low': 1024, 'medium': 4096, 'high': 8192} -%}\n"
        )
        by_id = {item["id"]: item for item in custom["levels"]}
        self.assertEqual(custom["default"], "high")
        self.assertEqual(by_id["low"]["tokens"], 1024)
        self.assertEqual(by_id["medium"]["label"], "Med · 4096")
        self.assertTrue(by_id["xhigh"]["unlimited"])
        self.assertIn("unlimited", by_id["xhigh"]["label"])
        fallback = portable_store.parse_thinking_modes("no effort here")
        self.assertEqual([item["id"] for item in fallback["levels"]], ["default", "low", "medium", "high", "xhigh"])
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            home = root / "models" / "alpha"
            (home / "tokenizer").mkdir(parents=True)
            (home / "config.json").write_text("{}", encoding="utf-8")
            (home / "tokenizer" / "chat_template.jinja").write_text(qwen, encoding="utf-8")
            runtime = portable_host.Runtime(root)
            saved = runtime.store.save_defaults("alpha", {"reasoning_effort": "default"})
            self.assertEqual(saved["reasoning_effort"], "default")
            body = runtime.apply_defaults({"messages": [{"role": "user", "content": "hi"}]}, "alpha")
            self.assertNotIn("reasoning_effort", body)
            runtime.store.save_defaults("alpha", {"reasoning_effort": "low"})
            kept = runtime.apply_defaults({"messages": [{"role": "user", "content": "hi"}]}, "alpha")
            self.assertEqual(kept["reasoning_effort"], "low")
            modes = runtime.store.thinking_modes("alpha")
            self.assertIn("xhigh", [item["id"] for item in modes["levels"]])

    def test_load_chat_template_and_upload_history(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            home = root / "models" / "alpha"
            (home / "tokenizer").mkdir(parents=True)
            (home / "config.json").write_text(
                json.dumps({"portable_core": "flash-next", "args": ["--max-context", "8192"]}),
                encoding="utf-8",
            )
            (home / "profile.json").write_text(json.dumps({"core": "flash-next", "model": str(root / "model.gguf")}), encoding="utf-8")
            default_template = home / "tokenizer" / "chat_template.jinja"
            default_template.write_text("default-template", encoding="utf-8")
            custom = root / "custom.jinja"
            custom.write_text("custom-template", encoding="utf-8")
            store = portable_store.Store(root)
            load = store.load_model_settings("alpha")
            self.assertIn("chat_template", load["fields"])
            saved = store.save_model_settings("alpha", {"chat_template": str(custom), "load_mmproj": False})
            self.assertEqual(saved["chat_template"], str(custom.resolve()))
            self.assertEqual(default_template.read_text(encoding="utf-8"), "custom-template")
            cleared = store.save_model_settings("alpha", {"chat_template": "", "load_mmproj": False})
            self.assertEqual(cleared["chat_template"], "")
            self.assertEqual(default_template.read_text(encoding="utf-8"), "default-template")
            note = root / "note.txt"
            note.write_text("hello", encoding="utf-8")
            store.remember_upload_path(note)
            attached = store.attach_from_history(str(note))
            self.assertEqual(attached["name"], "note.txt")
            note.unlink()
            with self.assertRaises(FileNotFoundError):
                store.attach_from_history(str(note))
            for index in range(12):
                path = root / f"f{index}.txt"
                path.write_text(str(index), encoding="utf-8")
                store.remember_upload_path(path)
            self.assertEqual(len(store.upload_history()), 10)
            self.assertEqual(store.upload_history()[0]["name"], "f11.txt")
            page = (PROFILE / "web" / "index.html").read_text(encoding="utf-8")
            script = (PROFILE / "web" / "app.js").read_text(encoding="utf-8")
            self.assertIn("ms-template", page)
            self.assertIn("data-effort=\"default\"", page)
            self.assertIn("attach-history", page)
            self.assertIn("attach-history-wrap", page)
            self.assertIn("/api/thinking-modes/", script)
            self.assertIn("/api/pick-attachments", script)
            self.assertIn("/api/attachments/from-path", script)
            self.assertIn("armConfirmDelete", script)
            self.assertIn("confirm-icon", script)
            self.assertIn("That file is no longer available.", script)
            self.assertNotIn('chat-params").addEventListener("focusout"', script)
            host = (PROFILE / "portable_host.py").read_text(encoding="utf-8")
            self.assertIn("/api/thinking-modes/", host)
            self.assertIn("/api/upload-history", host)
            self.assertIn("file is no longer available", host)

    def test_tool_writes_use_allowlist_and_keep_program_files(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            (root / "portable").mkdir()
            (root / "web").mkdir()
            (root / "skills" / "brief").mkdir(parents=True)
            (root / "portable" / "portable_tools.py").write_text("print('host')\n", encoding="utf-8")
            (root / "web" / "app.js").write_text("console.log(1)\n", encoding="utf-8")
            (root / "START.bat").write_text("@echo off\n", encoding="utf-8")
            (root / "tools.json").write_text("{}\n", encoding="utf-8")
            (root / "skills" / "brief" / "SKILL.md").write_text("Keep notes.\n", encoding="utf-8")
            store = portable_store.Store(root)
            settings = store.tools()
            self.assertEqual(settings["write_roots"], [])
            runtime = type("Runtime", (), {"loaded": "", "context": None, "vision": False})()

            def run(name, arguments, current=None):
                return portable_tools.run_tool(
                    name,
                    arguments,
                    root=root,
                    store=store,
                    runtime=runtime,
                    settings=current or settings,
                )

            read = run("read_file", {"path": "portable/portable_tools.py"})
            self.assertIn("print('host')", read)
            wrote = run("write_file", {"path": "tool-out/note.txt", "content": "hello"})
            self.assertTrue(wrote.startswith("wrote "))
            self.assertEqual((root / "tool-out" / "note.txt").read_text(encoding="utf-8"), "hello")
            edited = run("edit_file", {"path": "tool-out/note.txt", "old_string": "hello", "new_string": "notes"})
            self.assertTrue(edited.startswith("edited "))
            self.assertEqual((root / "tool-out" / "note.txt").read_text(encoding="utf-8"), "notes")

            blocked = {
                "portable/portable_tools.py": "outside the write folders",
                "web/app.js": "outside the write folders",
                "skills/brief/SKILL.md": "outside the write folders",
                "START.bat": "outside the write folders",
                "tool-out/../portable/hack.py": "outside the write folders",
            }
            for path, needle in blocked.items():
                result = run("write_file", {"path": path, "content": "bad"})
                self.assertIn(needle, result, path)
            self.assertEqual((root / "portable" / "portable_tools.py").read_text(encoding="utf-8"), "print('host')\n")
            self.assertEqual((root / "START.bat").read_text(encoding="utf-8"), "@echo off\n")

            wide = dict(settings)
            wide["write_roots"] = [str(root)]
            for path in ("portable/portable_tools.py", "web/app.js", "START.bat", "tools.json"):
                result = run("write_file", {"path": path, "content": "bad"}, wide)
                self.assertIn("protected program file", result, path)
            allowed_skill = dict(settings)
            allowed_skill["write_roots"] = ["skills"]
            skill_write = run("write_file", {"path": "skills/brief/extra.txt", "content": "ok"}, allowed_skill)
            self.assertTrue(skill_write.startswith("wrote "))
            self.assertEqual((root / "skills" / "brief" / "extra.txt").read_text(encoding="utf-8"), "ok")

            saved = store.save_tools({"write_roots": "skills\nnotes\n"})
            self.assertEqual(saved["write_roots"], ["skills", "notes"])
            page = portable_tools.public_tools(saved)
            self.assertEqual(page["write_roots"], ["skills", "notes"])

            escaped = run("write_file", {"path": "tool-out/../web/app.js", "content": "bad"})
            self.assertTrue(escaped.startswith("error: "))
            self.assertEqual((root / "web" / "app.js").read_text(encoding="utf-8"), "console.log(1)\n")

            work = Path(raw) / "work"
            work.mkdir()
            scoped = dict(settings)
            scoped["workspace"] = str(work)
            scoped["write_roots"] = ["notes"]
            scoped_write = run("write_file", {"path": "notes/a.txt", "content": "in-work"}, scoped)
            self.assertTrue(scoped_write.startswith("wrote "))
            self.assertEqual((work / "notes" / "a.txt").read_text(encoding="utf-8"), "in-work")
            outside_root = run("write_file", {"path": str(root / "tool-out" / "from-work.txt"), "content": "bad"}, scoped)
            self.assertIn("outside the tool workspace", outside_root)
            escaped_work = run("write_file", {"path": "notes/../../web/app.js", "content": "bad"}, scoped)
            self.assertTrue(escaped_work.startswith("error: "))

            alias = root / "tool-out" / "alias"
            target = root / "portable"
            linked = False
            try:
                alias.symlink_to(target, target_is_directory=True)
                linked = True
            except OSError:
                if os.name == "nt":
                    linked = os.system(f'cmd /c mklink /J "{alias}" "{target}" >nul') == 0 and alias.exists()
            try:
                if linked:
                    aliased = run("write_file", {"path": "tool-out/alias/portable_tools.py", "content": "bad"})
                    self.assertTrue(aliased.startswith("error: "))
                    self.assertEqual((root / "portable" / "portable_tools.py").read_text(encoding="utf-8"), "print('host')\n")
            finally:
                if alias.exists() or alias.is_symlink():
                    try:
                        alias.unlink()
                    except OSError:
                        os.rmdir(alias)

    def test_startup_check_records_backend_type_and_version(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            folder = root / "engines" / "glimmer"
            folder.mkdir(parents=True)
            (folder / "BUILD.json").write_text(
                json.dumps(
                    {
                        "core": "glimmer",
                        "program": "strata-glimmer",
                        "exe": "strata-glimmer.exe",
                        "cuda_arch": "75",
                        "backend": "cuda",
                        "geometry": "",
                    }
                ),
                encoding="utf-8",
            )
            (folder / "strata-glimmer.exe").write_bytes(b"exe")
            done = mock.Mock(returncode=0, stdout="strata-glimmer 0.1.99 (muse-glimmer)\n", stderr="")
            with mock.patch.object(portable_host.subprocess, "run", return_value=done):
                data = portable_host.check_backends(root)
            self.assertEqual(data["backends"][0]["core"], "glimmer")
            self.assertEqual(data["backends"][0]["program"], "strata-glimmer")
            self.assertEqual(data["backends"][0]["version"], "strata-glimmer 0.1.99 (muse-glimmer)")
            self.assertTrue(data["backends"][0]["ok"])
            saved = json.loads((root / "state" / "backends.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["backends"][0]["cuda_arch"], "75")

    def test_delete_model_removes_only_the_output_folder(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            source = root / "weights" / "alpha.gguf"
            source.parent.mkdir()
            source.write_bytes(b"gguf")
            home = root / "models" / "alpha"
            home.mkdir(parents=True)
            (home / "config.json").write_text("{}", encoding="utf-8")
            (home / "profile.json").write_text(json.dumps({"model": str(source)}), encoding="utf-8")
            runtime = portable_host.Runtime(root)
            runtime.remove_model("alpha")
            self.assertFalse(home.exists())
            self.assertTrue(source.is_file())
            self.assertEqual(source.read_bytes(), b"gguf")
