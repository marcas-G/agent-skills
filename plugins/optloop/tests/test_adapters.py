import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import optloop_adapters as adapters
import optloop_config as config
import optloop_auth as auth
import optloop_supervisor as supervisor
import optloop_observation as observation
from supervisor_support import atomic_json, repository_lock, SupervisorBusy


class AdapterTests(unittest.TestCase):
    def config(self, name):
        cfg = copy.deepcopy(config.DEFAULT_CONFIG)
        cfg["execution"]["agent"] = name
        return cfg

    def test_all_platform_invocations(self):
        cases = {
            "claude": (["claude", "--dangerously-skip-permissions", "-p"], "argument"),
            "codex": (["codex", "exec", "--sandbox", "workspace-write", "-"], "stdin"),
            "gemini": (["gemini", "--approval-mode", "auto_edit", "-p"], "argument"),
            "opencode": (["opencode", "run", "--standalone"], "argument"),
        }
        for name, expected in cases.items():
            with self.subTest(name=name):
                cfg = self.config(name)
                config.validate_config(cfg)
                self.assertEqual(adapters.invocation(cfg), expected)
                self.assertEqual(adapters.worker_spec(cfg, 15, "off")["argv"], expected[0])

    def test_nonclaude_bypass_is_explicit(self):
        for name, flag in (("codex", "--dangerously-bypass-approvals-and-sandbox"),
                           ("gemini", "yolo"), ("opencode", "--auto")):
            cfg = self.config(name)
            self.assertFalse(adapters.allow_full_access(cfg))
            self.assertNotIn(flag, adapters.invocation(cfg)[0])
            cfg["execution"]["agent_allow_full_access"] = True
            self.assertIn(flag, adapters.invocation(cfg)[0])

    def test_model_and_command_are_argv_elements(self):
        cfg = self.config("codex")
        cfg["execution"].update(agent_command="/custom/codex", agent_model="model-name")
        args, mode = adapters.invocation(cfg)
        self.assertEqual(args[0], "/custom/codex")
        self.assertEqual(args[-3:], ["--model", "model-name", "-"])
        self.assertEqual(mode, "stdin")

    def test_invalid_platform_and_options_fail(self):
        for patch_values in ({"agent": "missing"}, {"agent_model": 42},
                             {"agent_allow_full_access": "false"}, {"passthrough_env": "SECRET"}):
            cfg = self.config("codex")
            cfg["execution"].update(patch_values)
            with self.assertRaises(config.OptLoopError):
                config.validate_config(cfg)

    def test_provider_specific_environment(self):
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "claude-value",
                                     "OPENAI_API_KEY": "codex-value",
                                     "GEMINI_API_KEY": "gemini-value"}, clear=True):
            cfg = self.config("codex")
            with patch.object(auth, "resolve_settings_host_path", side_effect=AssertionError("Claude config read")):
                self.assertEqual(auth.passthrough_env_values(cfg), {"OPENAI_API_KEY": "codex-value"})
            cfg = self.config("gemini")
            self.assertEqual(auth.passthrough_env_values(cfg), {"GEMINI_API_KEY": "gemini-value"})

    def test_switch_preserves_research_and_refuses_live_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            supervisor.cmd_goal(repo, "Improve throughput")
            state = repo / ".optloop-runtime/state.json"
            atomic_json(state, {"accepted_count": 2, "stop_requested": False})
            supervisor.cmd_agent(repo, "codex")
            cfg = config.load_config(repo)
            self.assertEqual(adapters.agent_name(cfg), "codex")
            self.assertEqual(cfg["research"]["objective"], "Improve throughput")
            self.assertEqual(json.loads(state.read_text())["accepted_count"], 2)
            self.assertNotIn("ANTHROPIC_API_KEY", adapters.env_names(cfg))
            with repository_lock(config.state_paths(repo)["runner_lock"]):
                with self.assertRaises(SupervisorBusy):
                    supervisor.cmd_agent(repo, "gemini")

    def test_doctor_reports_selected_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            cfg = self.config("codex")
            config.save_config(repo, cfg)
            with patch.object(observation, "docker_available", return_value=False), \
                 patch.object(observation, "docker_container_state", return_value="missing"), \
                 patch.object(observation, "docker_image_exists", return_value=False), \
                 patch.object(observation, "run", return_value=subprocess.CompletedProcess([], 0, "", "")), \
                 patch("builtins.print") as output:
                observation.cmd_doctor(repo)
                result = json.loads(output.call_args.args[0])
                self.assertEqual(result["agent"], "codex")
                self.assertEqual(result["agent_command"], "codex")
                self.assertFalse(result["agent_allow_full_access"])

    def test_shared_assets_and_native_claude_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            for name in adapters.PLATFORMS:
                cfg = self.config(name)
                auth.ensure_runtime_pack(repo, cfg)
                home = adapters.agent_home(repo, cfg)
                self.assertTrue((home / ".optloop/worker_loop.py").is_file())
                self.assertTrue((home / ".optloop/instructions.md").is_file())
                self.assertTrue((home / ".optloop/skills/optloop-core/SKILL.md").is_file())
                self.assertEqual((home / ".claude/agents").is_dir(), name == "claude")
                if name == "claude":
                    self.assertTrue((home / ".claude/skills/optloop-core/SKILL.md").is_file())


if __name__ == "__main__":
    unittest.main()
