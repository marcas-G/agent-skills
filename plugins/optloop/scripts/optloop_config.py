"""Configuration, repository identity, paths and command execution."""
from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
from typing import Any, Dict, Optional

from supervisor_support import atomic_json
from optloop_adapters import agent_name, env_names




RUNTIME_TEMPLATE_DIR = Path(__file__).resolve().parents[1] / "runtime" / "claude-home"
RESEARCH_TEMPLATE_DIR = RUNTIME_TEMPLATE_DIR.parent / "research"


DEFAULT_CONFIG: Dict[str, Any] = {
    "research": {"objective": ""},
    "loop": {
        "parallel_candidates": 1,
        "sleep_between_iterations_sec": 5,
        "history_interval_sec": 300,
    },
    "runtime": {
        "container_home": "/opt/optloop-home",
        "copy_user_settings": False,
        "overwrite_user_settings": True,
        "copy_user_auth": False,
        "overwrite_user_auth": False,
    },
    "execution": {
        "mode": "docker",
        "agent": "claude",
        "agent_command": "",
        "agent_model": "",
        "agent_allow_full_access": None,
        "image": "optloop-worker:latest",
        "auto_start_claude": True,  # legacy fallback for auto_start_agent
        "claude_command": "claude",
        "claude_skip_permissions": True,
        "auth_precheck_mode": "warn",
        "claude_restart_delay_sec": 15,
        "claude_prompt": "",
        "network_mode": "bridge",
        "container_workspace": "/workspace",
        "cpus": "2",
        "memory": "4g",
        "pids_limit": 512,
        "user": "",
        "settings_host_path": "",
        "settings_container_path": "/opt/optloop-home/.claude/settings.json",
        "passthrough_env": None,
        "extra_run_args": [],
    },
}


class OptLoopError(RuntimeError):
    pass


DEFAULT_AGENT_AUTORUN_PROMPT = (
    "Run one autonomous repository optimization work session in /workspace.\n"
    "Use durable state under .optloop-runtime as the source of truth.\n"
    "Use the supplied research instructions and continuity context.\n"
    "Do not ask for human input.\n"
    "Complete one coherent step, persist evidence and state, then exit."
)


def state_paths(repo: Path) -> Dict[str, Path]:
    base = repo / ".optloop"
    runtime_root = base / "runtime"
    runtime_home = runtime_root / "home"
    runtime_claude_dir = runtime_home / ".claude"
    return {
        "base": base,
        "config": base / "config.json",
        "status": base / "status.json",
        "live": base / "live.ndjson",
        "history": base / "history",
        "worktrees": base / "worktrees",
        "benchmarks": base / "benchmarks",
        "logs": base / "logs",
        "notes": base / "README.md",
        "runner_pid": base / "runner.pid",
        "runner_lock": base / "runner.lock",
        "stop": base / "STOP",
        "runtime_root": runtime_root,
        "runtime_home": runtime_home,
        "runtime_claude_dir": runtime_claude_dir,
    }


def worker_runtime_dir(repo: Path) -> Path:
    return state_paths(repo)["runtime_root"] / "workers"


def worker_pid_host_path(repo: Path, container_name: str) -> Path:
    return worker_runtime_dir(repo) / f"{container_name}.pid"


def worker_prompt_host_path(repo: Path) -> Path:
    return state_paths(repo)["runtime_root"] / "agent_prompt.txt"


def worker_log_host_path(repo: Path, container_name: str) -> Path:
    return state_paths(repo)["logs"] / f"agent-worker-{container_name}.log"


def worker_pid_container_path(container_name: str) -> str:
    return f"/workspace/.optloop/runtime/workers/{container_name}.pid"


def worker_prompt_container_path() -> str:
    return "/workspace/.optloop/runtime/agent_prompt.txt"


def worker_log_container_path(container_name: str) -> str:
    return f"/workspace/{worker_log_host_path(Path('.'), container_name).as_posix()}"


def write_json(path: Path, data: Any) -> None:
    atomic_json(path, data)


def read_json(path: Path, default: Optional[Any] = None) -> Any:
    if not path.exists():
        return copy.deepcopy(default)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return copy.deepcopy(default)


def append_live(repo: Path, payload: Dict[str, Any]) -> None:
    paths = state_paths(repo)
    paths["live"].parent.mkdir(parents=True, exist_ok=True)
    row = {"ts": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), **payload}
    with paths["live"].open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def deep_merge(base: Dict[str, Any], overlay: Dict[str, Any]) -> Dict[str, Any]:
    merged = copy.deepcopy(base)
    for k, v in overlay.items():
        if isinstance(v, dict) and isinstance(merged.get(k), dict):
            merged[k] = deep_merge(merged[k], v)
        else:
            merged[k] = v
    return merged


def load_config(repo: Path) -> Dict[str, Any]:
    path = state_paths(repo)["config"]
    if not path.exists():
        return copy.deepcopy(DEFAULT_CONFIG)
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(cfg, dict):
            raise ValueError("configuration must be an object")
        merged = deep_merge(DEFAULT_CONFIG, cfg)
        for key in ("loop", "runtime", "execution", "research"):
            if not isinstance(merged[key], dict):
                raise ValueError(f"{key} must be an object")
        return merged
    except (OSError, ValueError) as exc:
        raise OptLoopError(f"Invalid configuration {path}: {exc}") from exc


def save_config(repo: Path, cfg: Dict[str, Any]) -> None:
    write_json(state_paths(repo)["config"], cfg)


def ensure_git_excludes(repo: Path) -> None:
    proc = run(["git", "rev-parse", "--git-path", "info/exclude"], cwd=repo, check=True)
    path = Path(proc.stdout.strip())
    if not path.is_absolute():
        path = repo / path
    path.parent.mkdir(parents=True, exist_ok=True)
    current = path.read_text(encoding="utf-8") if path.exists() else ""
    missing = [line for line in ("/.optloop/", "/.optloop-runtime/") if line not in current.splitlines()]
    if missing:
        path.write_text(current.rstrip("\n") + "\n" + "\n".join(missing) + "\n", encoding="utf-8")


def validate_config(cfg: Dict[str, Any]) -> None:
    objective = cfg.get("research", {}).get("objective", "")
    if not isinstance(objective, str) or len(objective) > 16000:
        raise OptLoopError("research.objective must be text of at most 16000 characters")
    if cfg["execution"].get("mode") != "docker":
        raise OptLoopError("Only Docker execution is supported")
    if cfg["loop"].get("parallel_candidates") != 1:
        raise OptLoopError("Shared-workspace parallel workers are unsafe; set loop.parallel_candidates=1")
    if cfg["execution"].get("container_workspace") != "/workspace":
        raise OptLoopError("execution.container_workspace must be /workspace")
    if cfg["runtime"].get("container_home") != "/opt/optloop-home":
        raise OptLoopError("runtime.container_home must be /opt/optloop-home")
    if cfg["execution"].get("extra_run_args"):
        raise OptLoopError("extra_run_args can override ownership and isolation; not supported")
    try:
        name = agent_name(cfg)
    except ValueError as exc:
        raise OptLoopError(str(exc)) from exc
    for key in ("agent_command", "agent_model"):
        if not isinstance(cfg["execution"].get(key, ""), str):
            raise OptLoopError(f"execution.{key} must be text")
    if cfg["execution"].get("agent_allow_full_access") is not None and not isinstance(cfg["execution"]["agent_allow_full_access"], bool):
        raise OptLoopError("agent_allow_full_access must be boolean or null")
    if name != "claude" and any(cfg["runtime"].get(key) for key in ("copy_user_settings", "copy_user_auth")):
        raise OptLoopError("Claude host settings/auth copying is unavailable for other agents")
    keys = env_names(cfg)
    if not isinstance(keys, list) or not all(isinstance(key, str) and key.isidentifier() for key in keys):
        raise OptLoopError("passthrough_env must contain environment variable names")


def repo_key(repo: Path) -> str:
    return hashlib.sha1(str(repo.resolve()).encode("utf-8")).hexdigest()[:12]


def sanitize_name(raw: str) -> str:
    cleaned = []
    last_dash = False
    for ch in raw.lower():
        if ch.isascii() and (ch.isalnum() or ch in {"_", ".", "-"}):
            cleaned.append(ch)
            last_dash = False
        elif not last_dash:
            cleaned.append("-")
            last_dash = True
    value = "".join(cleaned).strip("-")
    return value or "optloop"


def default_project_image(repo: Path) -> str:
    return f"optloop-{sanitize_name(repo.name)[:40]}-{repo_key(repo)}:local"


def runtime_container_name(repo: Path) -> str:
    return f"optloop-{sanitize_name(repo.name)[:40]}-{repo_key(repo)}"


def positive_int(value: Any, default: int, minimum: int = 1, maximum: int = 64) -> int:
    try:
        parsed = int(value)
    except Exception:
        parsed = default
    if parsed < minimum:
        parsed = minimum
    if parsed > maximum:
        parsed = maximum
    return parsed


def target_parallel_containers(cfg: Dict[str, Any]) -> int:
    loop_cfg = cfg.get("loop", {})
    return positive_int(loop_cfg.get("parallel_candidates", 1), default=1, minimum=1, maximum=64)


def auto_start_agent(cfg: Dict[str, Any]) -> bool:
    execution = cfg.get("execution", {})
    return bool(execution.get("auto_start_agent", execution.get("auto_start_claude", True)))



def agent_restart_delay_sec(cfg: Dict[str, Any]) -> int:
    execution = cfg.get("execution", {})
    return positive_int(execution.get("agent_restart_delay_sec", execution.get("claude_restart_delay_sec", 15)), default=15, minimum=1, maximum=3600)


def auth_precheck_mode(cfg: Dict[str, Any]) -> str:
    execution = cfg.get("execution", {})
    mode = str(execution.get("auth_precheck_mode", "warn")).strip().lower()
    if mode not in {"strict", "warn", "off"}:
        return "warn"
    return mode


def agent_prompt_text(cfg: Dict[str, Any]) -> str:
    execution = cfg.get("execution", {})
    override = str(execution.get("agent_prompt", execution.get("claude_prompt", ""))).strip()
    objective = cfg.get("research", {}).get("objective", "").strip()
    prompt = DEFAULT_AGENT_AUTORUN_PROMPT
    if objective:
        prompt += "\n\nUser-defined research objective (scope and constraints):\n" + objective
    else:
        prompt += "\n\nNo explicit user objective is configured. Infer a provisional research objective from project evidence, persist it and its rationale before evaluating changes. Do not optimize arbitrary proxies."
    if override:
        prompt += "\n\nAdditional operator instructions:\n" + override
    return prompt


def runtime_container_names(repo: Path, cfg: Dict[str, Any]) -> list[str]:
    base = runtime_container_name(repo)
    total = target_parallel_containers(cfg)
    names = [base]
    for idx in range(2, total + 1):
        names.append(f"{base}-{idx}")
    return names


def redact_env_assignment(value: str) -> str:
    if "=" not in value:
        return value
    key, _ = value.split("=", 1)
    return f"{key}=***"


def format_command_for_log(cmd: list[str]) -> str:
    rendered: list[str] = []
    idx = 0
    while idx < len(cmd):
        part = str(cmd[idx])
        if part in {"-e", "--env"}:
            rendered.append(part)
            idx += 1
            if idx < len(cmd):
                rendered.append(redact_env_assignment(str(cmd[idx])))
            idx += 1
            continue
        if part.startswith("--env="):
            _, rhs = part.split("--env=", 1)
            rendered.append(f"--env={redact_env_assignment(rhs)}")
            idx += 1
            continue
        rendered.append(part)
        idx += 1
    return " ".join(rendered)


def run(
    cmd: list[str],
    cwd: Optional[Path] = None,
    check: bool = True,
    capture: bool = True,
    timeout_sec: Optional[int] = 120,
    env: Optional[Dict[str, str]] = None,
) -> subprocess.CompletedProcess[str]:
    command_for_log = format_command_for_log(cmd)
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            text=True,
            capture_output=capture,
            timeout=timeout_sec,
            env=env,
        )
    except subprocess.TimeoutExpired as exc:
        raise OptLoopError(f"Command timed out after {timeout_sec}s: {command_for_log}") from exc
    if check and proc.returncode != 0:
        raise OptLoopError(
            f"Command failed ({proc.returncode}): {command_for_log}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    return proc


def read_pidfile(path: Path) -> Optional[int]:
    try:
        raw = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    except OSError:
        return None
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def pid_is_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def find_repo_root() -> Path:
    proc = subprocess.run(["git", "rev-parse", "--show-toplevel"], text=True, capture_output=True)
    if proc.returncode == 0:
        return Path(proc.stdout.strip())
    raise OptLoopError("OptLoop requires a Git repository")
