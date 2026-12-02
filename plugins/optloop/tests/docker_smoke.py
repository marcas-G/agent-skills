"""Exercise the real Docker supervisor with a local fake CLI; no model calls."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

PLUGIN = Path(__file__).resolve().parents[1]
CLI = PLUGIN / "scripts" / "optloop.py"


def wait_for(predicate, process, seconds=65):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise AssertionError(f"Supervisor exited early: {process.returncode}")
        if predicate():
            return
        time.sleep(0.5)
    raise AssertionError("Timed out waiting for worker state")


def main():
    with tempfile.TemporaryDirectory(prefix="optloop-smoke-") as temp:
        repo = Path(temp)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        # Remove any inherited provider credentials from the test process.
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("ANTHROPIC_", "CLAUDE_", "OPENAI_"))}
        env["HOME"] = str(repo / "host-home")
        Path(env["HOME"]).mkdir()
        def cli(*args):
            return subprocess.run([sys.executable, str(CLI), *args], cwd=repo, env=env,
                                  check=True, capture_output=True, text=True, timeout=45)
        cli("init")
        cfg_path = repo / ".optloop" / "config.json"
        cfg = json.loads(cfg_path.read_text())
        cfg["execution"].update(image="python:3.11-slim", claude_command="/workspace/fake-claude",
                                auth_precheck_mode="off", passthrough_env=[], network_mode="none",
                                claude_skip_permissions=False, claude_restart_delay_sec=1)
        cfg["loop"]["sleep_between_iterations_sec"] = 1
        cfg_path.write_text(json.dumps(cfg))
        fake = repo / "fake-claude"
        fake.write_text("""#!/bin/sh
set -eu
if [ "$1" = "--help" ]; then echo "usage: fake-claude -p prompt"; exit 0; fi
test "$1" = "-p"
test -r "$HOME/.claude/settings.json"
case "$2" in *"Smoke objective"*) ;; *) exit 91;; esac
python3 "$HOME/.claude/skills/optloop-core/scripts/ensure_runtime_layout.py"
python3 - <<'PY'
import json
from pathlib import Path
p = Path(".optloop-runtime/state.json")
state = json.loads(p.read_text())
state["stop_requested"] = True
state["next_action"] = "fake worker finished"
p.write_text(json.dumps(state))
with Path("worker-calls.txt").open("a") as f:
    f.write("called\\n")
PY
""")
        fake.chmod(0o755)
        cli("goal", "Smoke objective")
        log = repo / "test-supervisor.log"
        with log.open("w") as out:
            proc = subprocess.Popen([sys.executable, "-u", str(CLI), "start"], cwd=repo,
                                    env=env, stdout=out, stderr=subprocess.STDOUT)
            try:
                status_path = repo / ".optloop" / "status.json"
                def paused():
                    try:
                        return json.loads(status_path.read_text()).get("phase") == "research_paused"
                    except (OSError, ValueError):
                        return False
                wait_for(paused, proc)
                self_status = json.loads(cli("status", "--json").stdout)
                assert self_status["research_pause_requested"] is True
                assert self_status["runtime_container_count"] == 1
                assert (repo / "worker-calls.txt").read_text().splitlines() == ["called"]
                cli("stop")
                proc.wait(timeout=15)
                assert proc.returncode == 0
                stopped = json.loads(cli("status", "--json").stdout)
                assert not stopped["runner_alive"]
                assert stopped["runtime_container_count"] == 0
                cli("resume")
                state = json.loads((repo / ".optloop-runtime" / "state.json").read_text())
                assert state["stop_requested"] is False
                assert state["next_action"] == "fake worker finished"
            except BaseException:
                print(log.read_text(errors="replace"), file=sys.stderr)
                for path in (repo / ".optloop" / "logs").glob("claude-worker-*.log"):
                    print(path.read_text(errors="replace"), file=sys.stderr)
                raise
            finally:
                if proc.poll() is None:
                    try:
                        cli("stop")
                    finally:
                        if proc.poll() is None:
                            proc.terminate()
                        proc.wait(timeout=20)
    print("PASS: real Docker worker lifecycle, objective, pause, stop and resume")


if __name__ == "__main__":
    main()
