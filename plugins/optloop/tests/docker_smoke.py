"""Real Docker lifecycle with a fake CLI for each platform; no model calls."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

PLUGIN = Path(__file__).resolve().parents[1]
CLI = PLUGIN / "scripts" / "optloop.py"
AGENTS = ("claude", "codex", "gemini", "opencode")


def wait_for(predicate, process, seconds=65):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise AssertionError(f"Supervisor exited early: {process.returncode}")
        if predicate():
            return
        time.sleep(0.5)
    raise AssertionError("Timed out waiting for worker state")


def smoke(agent):
    with tempfile.TemporaryDirectory(prefix=f"optloop-{agent}-") as temp:
        repo = Path(temp)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("ANTHROPIC_", "CLAUDE_", "OPENAI_", "CODEX_", "GEMINI_", "GOOGLE_", "OPENCODE_"))}
        env["HOME"] = str(repo / "host-home")
        Path(env["HOME"]).mkdir()
        def cli(*args):
            return subprocess.run([sys.executable, str(CLI), *args], cwd=repo, env=env,
                                  check=True, capture_output=True, text=True, timeout=45)
        cli("agent", agent)
        cli("init")
        cfg_path = repo / ".optloop/config.json"
        cfg = json.loads(cfg_path.read_text())
        cfg["execution"].update(image="python:3.11-slim", agent_command="/workspace/fake-agent",
                                auth_precheck_mode="off", passthrough_env=[], network_mode="none",
                                agent_allow_full_access=False, agent_restart_delay_sec=1)
        cfg["loop"]["sleep_between_iterations_sec"] = 1
        cfg_path.write_text(json.dumps(cfg))
        fake = repo / "fake-agent"
        fake.write_text("""#!/usr/bin/env python3
import json
from pathlib import Path
import sys

agent = """ + repr(agent) + """
args = sys.argv[1:]
if agent == "codex":
    assert args == ["exec", "--sandbox", "workspace-write", "-"], args
    prompt = sys.stdin.read()
else:
    expected = {"claude": ["-p"], "gemini": ["--approval-mode", "auto_edit", "-p"],
                "opencode": ["run", "--standalone"]}[agent]
    assert args[:-1] == expected, args[:-1]
    prompt = args[-1]
assert "Smoke objective" in prompt
assert "Durable optimization context" in prompt
assert "Research skill library" in prompt
assert "historical finding" in prompt
assert (Path.home() / ".optloop/skills/optloop-core/SKILL.md").is_file()
p = Path(".optloop-runtime/state.json")
state = json.loads(p.read_text())
state["stop_requested"] = True
state["next_action"] = "fake worker finished"
p.write_text(json.dumps(state))
with Path("worker-calls.txt").open("a") as f:
    f.write("called\\n")
""")
        fake.chmod(0o755)
        cli("goal", "Smoke objective")
        attempt = repo / ".optloop-runtime/attempts/old"
        attempt.mkdir(parents=True)
        (attempt / "summary.json").write_text('{"hypothesis": "previous", "finding": "historical finding"}')
        log = repo / "test-supervisor.log"
        with log.open("w") as out:
            proc = subprocess.Popen([sys.executable, "-u", str(CLI), "start"], cwd=repo,
                                    env=env, stdout=out, stderr=subprocess.STDOUT)
            try:
                status_path = repo / ".optloop/status.json"
                def paused():
                    try:
                        return json.loads(status_path.read_text()).get("phase") == "research_paused"
                    except (OSError, ValueError):
                        return False
                wait_for(paused, proc)
                status = json.loads(cli("status", "--json").stdout)
                assert status["agent"] == agent
                assert status["research_pause_requested"] is True
                assert status["runtime_container_count"] == 1
                assert (repo / "worker-calls.txt").read_text().splitlines() == ["called"]
                # A second start request must not launch another model.
                time.sleep(2)
                assert (repo / "worker-calls.txt").read_text().splitlines() == ["called"]
                cli("stop")
                proc.wait(timeout=15)
                assert proc.returncode == 0
                stopped = json.loads(cli("status", "--json").stdout)
                assert not stopped["runner_alive"]
                assert stopped["runtime_container_count"] == 0
                cli("resume")
                state = json.loads((repo / ".optloop-runtime/state.json").read_text())
                assert state["stop_requested"] is False
                assert state["next_action"] == "fake worker finished"
                assert (attempt / "summary.json").is_file()
            except BaseException:
                print(log.read_text(errors="replace"), file=sys.stderr)
                for path in sorted((repo / ".optloop/logs").glob("*worker-*.log")):
                    print(f"=== {path.name} ===", file=sys.stderr)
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
    print(f"PASS: {agent} Docker lifecycle, objective/history, pause and resume")


if __name__ == "__main__":
    agents = sys.argv[1:] or AGENTS
    for agent in agents:
        if agent not in AGENTS:
            raise SystemExit("Unknown agent: " + agent)
        smoke(agent)
