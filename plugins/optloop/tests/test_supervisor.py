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
import optloop_config as config
import optloop_docker as docker
import optloop_supervisor as supervisor
from supervisor_support import atomic_json, repository_lock, lock_is_held, tail_text, SupervisorBusy


class SupervisorTests(unittest.TestCase):
    def test_goal_persists_and_preserves_custom_prompt(self):
        with tempfile.TemporaryDirectory() as root:
            repo = Path(root)
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            supervisor.cmd_goal(repo, "Reduce p95 latency without changing output semantics.")
            cfg = config.load_config(repo)
            cfg["execution"]["claude_prompt"] = "Measure the import path."
            prompt = config.agent_prompt_text(cfg)
            self.assertIn("Reduce p95 latency", prompt)
            self.assertIn("Measure the import path.", prompt)
            self.assertIn("durable state", prompt)
            with repository_lock(config.state_paths(repo)["runner_lock"]):
                with self.assertRaises(SupervisorBusy):
                    supervisor.cmd_goal(repo, "Different goal")
            self.assertIn("Reduce p95 latency", config.load_config(repo)["research"]["objective"])

    def test_resume_preserves_research_evidence(self):
        with tempfile.TemporaryDirectory() as root:
            repo = Path(root)
            state = repo / ".optloop-runtime" / "state.json"
            atomic_json(state, {"stop_requested": True, "accepted_count": 7, "next_action": "review blocker"})
            supervisor.cmd_resume(repo)
            self.assertEqual(json.loads(state.read_text()), {"stop_requested": False,
                            "accepted_count": 7, "next_action": "review blocker"})

    def test_pause_status_is_distinct_from_worker_failure(self):
        self.assertEqual(docker.resolve_worker_state_from_logs("alive", [
            "[t] cycle_start container=a", "[t] research_paused container=a"]), "research_paused")
        self.assertEqual(docker.resolve_worker_state_from_logs("alive", [
            "[t] research_paused container=a", "[t] cycle_start container=a"]), "alive")
        self.assertEqual(docker.resolve_worker_state_from_logs("missing", [
            "[t] research_paused container=a"]), "missing")

    def test_default_container_user_matches_nonroot_host(self):
        cfg = copy.deepcopy(config.DEFAULT_CONFIG)
        with patch.object(docker.os, "getuid", return_value=1234), patch.object(docker.os, "getgid", return_value=2345):
            self.assertEqual(docker.runtime_user(cfg), "1234:2345")
        cfg["execution"]["user"] = "1000:1000"
        self.assertEqual(docker.runtime_user(cfg), "1000:1000")

    def test_worker_paths_agree_across_bind_mount(self):
        repo = Path("/host/project")
        container = "sample-worker"
        for host, inside in (
            (config.worker_log_host_path(repo, container), config.worker_log_container_path(container)),
            (config.worker_pid_host_path(repo, container), config.worker_pid_container_path(container)),
            (config.worker_prompt_host_path(repo), config.worker_prompt_container_path()),
        ):
            self.assertEqual(Path(inside).relative_to("/workspace"), host.relative_to(repo))
        self.assertEqual(config.worker_log_host_path(repo, container).name, "agent-worker-sample-worker.log")

    def test_project_identity_includes_path(self):
        with tempfile.TemporaryDirectory() as root:
            a = Path(root) / "a" / "project"
            b = Path(root) / "b" / "project"
            self.assertNotEqual(config.runtime_container_name(a), config.runtime_container_name(b))
            self.assertNotEqual(config.default_project_image(a), config.default_project_image(b))

    def test_unowned_container_is_never_removed(self):
        with tempfile.TemporaryDirectory() as root:
            repo = Path(root)
            with patch.object(docker, "run", return_value=subprocess.CompletedProcess([], 0, "abc another-project\n", "")) as run:
                with self.assertRaises(config.OptLoopError):
                    docker.remove_owned_container(repo, "same-name")
                self.assertEqual(run.call_count, 1)

    def test_owned_container_removed_by_id(self):
        with tempfile.TemporaryDirectory() as root:
            repo = Path(root)
            result = subprocess.CompletedProcess([], 0, f"abc {config.repo_key(repo)}\n", "")
            with patch.object(docker, "run", return_value=result) as run:
                docker.remove_owned_container(repo, "owned-name")
                self.assertEqual(run.call_args_list[-1].args[0], ["docker", "rm", "-f", "abc"])

    def test_parallel_shared_workspace_is_rejected(self):
        cfg = copy.deepcopy(config.DEFAULT_CONFIG)
        cfg["loop"]["parallel_candidates"] = 2
        with self.assertRaises(config.OptLoopError):
            config.validate_config(cfg)

    def test_corrupt_config_fails_closed(self):
        with tempfile.TemporaryDirectory() as root:
            repo = Path(root)
            path = config.state_paths(repo)["config"]
            path.parent.mkdir()
            path.write_text("{not valid", encoding="utf-8")
            with self.assertRaises(config.OptLoopError):
                config.load_config(repo)
            self.assertEqual(path.read_text(encoding="utf-8"), "{not valid")

    def test_lock_contention_and_release(self):
        with tempfile.TemporaryDirectory() as root:
            lock = Path(root) / "runner.lock"
            with repository_lock(lock):
                self.assertTrue(lock_is_held(lock))
                with self.assertRaises(SupervisorBusy):
                    with repository_lock(lock):
                        self.fail("acquired a second lock")
            self.assertFalse(lock_is_held(lock))
            self.assertTrue(lock.exists())

    def test_failed_atomic_write_preserves_previous_json(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "state.json"
            atomic_json(path, {"value": 1})
            with self.assertRaises(ValueError):
                atomic_json(path, {"value": float("nan")})
            self.assertEqual(json.loads(path.read_text()), {"value": 1})
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_tail_reads_only_bounded_recent_data(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "log"
            path.write_text("old\n" * 10000 + "last-a\nlast-b\n")
            self.assertEqual(tail_text(path, max_lines=2, max_bytes=128), "last-a\nlast-b\n")

    def test_git_excludes_runtime_artifacts(self):
        with tempfile.TemporaryDirectory() as root:
            repo = Path(root)
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            config.ensure_git_excludes(repo)
            config.ensure_git_excludes(repo)
            for name in (".optloop/config.json", ".optloop-runtime/state.json"):
                proc = subprocess.run(["git", "-C", str(repo), "check-ignore", name],
                                      capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, name)

    def test_image_builder_never_manages_containers(self):
        builder = SCRIPTS.parent / "bin" / "optloop-init"
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            fake = root / "docker"
            calls = root / "calls"
            fake.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$DOCKER_CALLS"\ncase "$1" in image) exit 1;; build) exit 0;; *) exit 97;; esac\n')
            fake.chmod(0o755)
            env = {**os.environ, "PATH": str(root) + os.pathsep + os.environ["PATH"],
                   "DOCKER_CALLS": str(calls), "OPTLOOP_IMAGE_TAG": "test-image:local",
                   "CLAUDE_PROJECT_DIR": str(root), "OPTLOOP_DOCKERFILE_PATH": ""}
            subprocess.run(["bash", str(builder)], env=env, check=True, capture_output=True)
            self.assertTrue(any(line.startswith("build ") for line in calls.read_text().splitlines()))
            self.assertFalse(any(line.startswith(("run ", "rm ", "stop ", "start ")) for line in calls.read_text().splitlines()))


if __name__ == "__main__":
    unittest.main()
