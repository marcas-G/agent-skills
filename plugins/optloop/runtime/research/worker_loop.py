#!/usr/bin/env python3
"""Provider-neutral worker lifecycle inside the selected Docker container."""
from __future__ import annotations

from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

SHARED = Path(__file__).resolve().parent
SCRIPTS = SHARED / "skills" / "optloop-core" / "scripts"
sys.path.insert(0, str(SCRIPTS))
from ensure_runtime_layout import ensure_layout
from research_context import render_context, pause_requested


def load_spec():
    spec = json.loads((SHARED / "worker.json").read_text(encoding="utf-8"))
    if spec.get("agent") not in {"claude", "codex", "gemini", "opencode"}:
        raise ValueError("invalid agent")
    if not isinstance(spec.get("argv"), list) or not spec["argv"] or not all(
        isinstance(a, str) and a for a in spec["argv"]
    ):
        raise ValueError("invalid worker argv")
    if spec.get("prompt_mode") not in {"argument", "stdin"}:
        raise ValueError("invalid prompt transport")
    return spec


def pidfile():
    return Path(os.environ["OPTLOOP_WORKER_PIDFILE"])


def lock_path():
    return pidfile().with_suffix(".lock")


def read_pid():
    try:
        value = int(pidfile().read_text(encoding="utf-8").strip())
        return value if value > 0 else None
    except (OSError, ValueError):
        return None


def probe():
    lock_path().parent.mkdir(parents=True, exist_ok=True)
    with lock_path().open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            pid = read_pid()
            print(f"alive:{pid}" if pid else "starting")
            return 0
    print("missing")
    return 0


def start():
    pidfile().parent.mkdir(parents=True, exist_ok=True)
    with lock_path().open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(f"already:{read_pid() or ''}")
            return 0
        spec = load_spec()
        if not shutil.which(spec["argv"][0]):
            print("Configured agent executable is missing from the image", file=sys.stderr)
            return 2
        log_path = Path(os.environ["OPTLOOP_WORKER_LOGFILE"])
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as log:
            proc = subprocess.Popen(
                [sys.executable, "-u", str(Path(__file__).resolve()), "run", str(lock.fileno())],
                stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                start_new_session=True, pass_fds=(lock.fileno(),),
            )
            tmp = pidfile().with_suffix(".pid.tmp")
            tmp.write_text(str(proc.pid), encoding="utf-8")
            os.replace(tmp, pidfile())
            print(f"started:{proc.pid}")
    # Closing the launcher descriptor leaves the lock held by the worker.
    return 0


def marker(event, suffix=""):
    ts = datetime.now(timezone.utc).isoformat()
    name = os.environ.get("OPTLOOP_WORKER_CONTAINER", "worker")
    print(f"[{ts}] {event} container={name}{suffix}", flush=True)


def credentials_detected(spec):
    """Heuristic only; the selected CLI is the authentication authority."""
    if any(os.environ.get(key) for key in spec.get("credential_env", [])):
        return True
    home = Path.home()
    candidates = {
        "claude": (".claude/.credentials.json", ".claude/credentials.json", ".claude/auth.json",
                   ".config/claude/auth.json", ".config/claude-code/auth.json"),
        "codex": (".codex/auth.json",),
        "gemini": (".gemini/oauth_creds.json",),
        "opencode": (".local/share/opencode/auth.json",),
    }
    if spec["agent"] == "claude":
        try:
            values = json.loads((home / ".claude/settings.json").read_text(encoding="utf-8")).get("env", {})
            if any(values.get(key) for key in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")):
                return True
        except (OSError, ValueError, AttributeError):
            pass
    return any((home / name).is_file() for name in candidates[spec["agent"]])


def session_prompt(root):
    operator = Path(os.environ["OPTLOOP_PROMPT_FILE"]).read_text(encoding="utf-8").strip()
    if not operator:
        raise ValueError("empty operator prompt")
    instructions = (SHARED / "instructions.md").read_text(encoding="utf-8")
    skills = ", ".join(sorted(path.parent.name for path in (SHARED / "skills").glob("*/SKILL.md")))
    return (
        operator + "\n\n" + instructions
        + "\n\nResearch skill library: $HOME/.optloop/skills/<skill>/SKILL.md. "
        + "Read relevant skills and use their optional scripts directly. Available: " + skills
        + "\n\n" + render_context(root, limit=6)
    )


def invoke(spec, prompt):
    if spec["prompt_mode"] == "stdin":
        result = subprocess.run(spec["argv"], input=prompt, text=True, check=False)
    else:
        result = subprocess.run([*spec["argv"], prompt], stdin=subprocess.DEVNULL, check=False)
    return result.returncode


def run_worker(lock_fd):
    # The inherited descriptor owns the lock for the lifetime of this process.
    os.set_inheritable(lock_fd, False)
    root = Path.cwd().resolve()
    spec = load_spec()
    ensure_layout(root)
    marker("worker_ready", " agent=" + spec["agent"])
    delay = max(1, int(spec["restart_delay"]))
    failures = 0
    paused = False
    while True:
        if pause_requested(root):
            if not paused:
                marker("research_paused")
            paused = True
            time.sleep(5)
            continue
        paused = False
        if spec["auth_precheck"] != "off" and not credentials_detected(spec):
            marker("auth_missing" if spec["auth_precheck"] == "strict" else "auth_precheck_unmet")
            if spec["auth_precheck"] == "strict":
                time.sleep(60)
                continue
        try:
            prompt = session_prompt(root)
            marker("cycle_start")
            rc = invoke(spec, prompt)
            marker("cycle_end", f" exit_code={rc}")
        except (OSError, ValueError) as exc:
            # Do not emit argv, credential values or the full prompt on failure.
            marker("worker_error", " error_type=" + type(exc).__name__)
            rc = 1
        failures = 0 if rc == 0 else min(6, failures + 1)
        time.sleep(delay if not failures else min(300, delay * (2 ** failures)))


def main():
    if len(sys.argv) == 2 and sys.argv[1] == "probe":
        return probe()
    if len(sys.argv) == 2 and sys.argv[1] == "start":
        return start()
    if len(sys.argv) == 3 and sys.argv[1] == "run":
        run_worker(int(sys.argv[2]))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
