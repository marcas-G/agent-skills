"""Docker container ownership and worker process management."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

from supervisor_support import tail_text

from optloop_config import (
    OptLoopError,
    state_paths,
    worker_pid_host_path,
    worker_prompt_host_path,
    worker_log_host_path,
    worker_pid_container_path,
    worker_prompt_container_path,
    worker_log_container_path,
    repo_key,
    sanitize_name,
    auto_start_claude,
    claude_command,
    claude_skip_permissions,
    claude_restart_delay_sec,
    auth_precheck_mode,
    claude_prompt_text,
    runtime_container_names,
    run,
)
from optloop_auth import (
    passthrough_env_values,
)


def docker_available() -> bool:
    try:
        proc = run(["docker", "info"], check=False)
        return proc.returncode == 0
    except Exception:
        return False


def docker_image_exists(image: str) -> bool:
    try:
        proc = run(["docker", "image", "inspect", image], check=False)
    except Exception:
        return False
    return proc.returncode == 0


def docker_container_state(name: str) -> str:
    try:
        proc = run(["docker", "inspect", "-f", "{{.State.Status}}", name], check=False)
    except Exception:
        return "docker-unavailable"
    if proc.returncode != 0:
        return "missing"
    return (proc.stdout or "").strip() or "unknown"


def trim_text(value: str, max_len: int) -> str:
    if len(value) <= max_len:
        return value
    return value[: max_len - 3] + "..."


def _last_matching_index(lines: list[str], predicate) -> int:
    for idx in range(len(lines) - 1, -1, -1):
        if predicate(lines[idx]):
            return idx
    return -1


def resolve_worker_state_from_logs(base_state: str, recent_lines: list[str]) -> str:
    if base_state != "alive":
        return base_state
    if not recent_lines:
        return base_state

    lower_lines = [line.lower() for line in recent_lines]
    last_pause = _last_matching_index(lower_lines, lambda line: " research_paused container=" in line)
    last_start = _last_matching_index(lower_lines, lambda line: " cycle_start container=" in line)
    if last_pause >= 0 and last_pause > last_start:
        return "research_paused"
    auth_markers = ("auth_missing", "auth_required", "not logged in", "please run /login")

    last_auth_issue = _last_matching_index(lower_lines, lambda line: any(marker in line for marker in auth_markers))
    if last_auth_issue < 0:
        return base_state


    last_cycle_end_ok = _last_matching_index(
        lower_lines,
        lambda line: "cycle_end" in line and line.rstrip().endswith("exit_code=0"),
    )
    if last_cycle_end_ok >= 0 and last_cycle_end_ok > last_auth_issue:
        return base_state

    return "auth_missing"


def collect_claude_processes(repo: Path, container_name: str) -> list[Dict[str, str]]:
    if not container_name:
        return []
    if not docker_available():
        return []
    if docker_container_state(container_name) != "running":
        return []

    container_id = owned_container_id(repo, container_name)
    if not container_id:
        return []
    proc = run(
        [
            "docker",
            "exec",
            container_id,
            "sh",
            "-c",
            "ps -eo pid,ppid,etime,args --no-headers",
        ],
        check=False,
    )
    if proc.returncode != 0:
        return []

    rows: list[Dict[str, str]] = []
    for raw in (proc.stdout or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        parts = line.split(None, 3)
        if len(parts) < 4:
            continue
        pid, ppid, etime, args = parts
        lower_args = args.lower()
        if "claude" not in lower_args and "anthropic" not in lower_args:
            continue
        rows.append({
            "container": container_name,
            "pid": pid,
            "ppid": ppid,
            "etime": etime,
            "command": args,
        })

    rows.sort(key=lambda row: int(row["pid"]) if row["pid"].isdigit() else 0)
    return rows


def collect_claude_processes_for_containers(repo: Path, container_names: list[str]) -> list[Dict[str, str]]:
    all_rows: list[Dict[str, str]] = []
    for name in container_names:
        all_rows.extend(collect_claude_processes(repo, name))
    all_rows.sort(key=lambda row: (row.get("container", ""), int(row["pid"]) if row["pid"].isdigit() else 0))
    return all_rows


def list_runtime_containers(repo: Path) -> list[str]:
    proc = run(["docker", "ps", "-a", "--filter", f"label=optloop.project_key={repo_key(repo)}",
                "--format", "{{.Names}}"], check=True)
    return sorted(name.strip() for name in proc.stdout.splitlines() if name.strip())


def owned_container_id(repo: Path, name: str) -> Optional[str]:
    proc = run(["docker", "inspect", "-f", '{{.Id}} {{index .Config.Labels "optloop.project_key"}}', name],
               check=False)
    fields = (proc.stdout or "").strip().split()
    if proc.returncode == 0 and len(fields) == 2 and fields[1] == repo_key(repo):
        return fields[0]
    return None


def reject_legacy_containers(repo: Path) -> None:
    # Previous releases named containers by basename and shared the repository mount.
    # Do not adopt or destroy them automatically.
    proc = run(["docker", "ps", "-a", "--format", "{{.Names}}"], check=True)
    legacy = f"optloop-{sanitize_name(repo.name)}"
    for name in proc.stdout.splitlines():
        if name != legacy and not (name.startswith(legacy + "-") and name[len(legacy)+1:].isdigit()):
            continue
        mounts = run(["docker", "inspect", "-f", "{{json .Mounts}}", name], check=True)
        for mount in json.loads(mounts.stdout):
            if mount.get("Type") == "bind" and Path(mount["Source"]).resolve() == repo.resolve():
                raise OptLoopError(f"Legacy container {name} still exists for this repository; stop and remove it with the old release before upgrading")


def remove_owned_container(repo: Path, name: str) -> None:
    container_id = owned_container_id(repo, name)
    if not container_id:
        raise OptLoopError(f"Refusing to remove container without project ownership: {name}")
    run(["docker", "rm", "-f", container_id], check=True)
    worker_pid_host_path(repo, name).unlink(missing_ok=True)


def ensure_worker_prompt_file(repo: Path, cfg: Dict[str, Any]) -> Path:
    prompt_path = worker_prompt_host_path(repo)
    prompt_path.parent.mkdir(parents=True, exist_ok=True)
    prompt_text = claude_prompt_text(cfg).strip() + "\n"
    current = ""
    if prompt_path.exists():
        current = prompt_path.read_text(encoding="utf-8", errors="replace")
    if current != prompt_text:
        prompt_path.write_text(prompt_text, encoding="utf-8")
    return prompt_path


def probe_claude_worker(repo: Path, container_name: str) -> Dict[str, Any]:
    container_id = owned_container_id(repo, container_name)
    if not container_id:
        return {"container": container_name, "supervisor_state": "not-owned-or-missing",
                "supervisor_pid": "", "log_file": "", "last_log": ""}
    pid_path = worker_pid_container_path(container_name)
    check_script = (
        "set -eu\n"
        "PIDFILE=\"$OPTLOOP_WORKER_PIDFILE\"\n"
        "if [ -s \"$PIDFILE\" ]; then\n"
        "  PID=\"$(cat \"$PIDFILE\" 2>/dev/null || true)\"\n"
        "  if [ -n \"$PID\" ] && kill -0 \"$PID\" 2>/dev/null; then\n"
        "    echo \"alive:$PID\"\n"
        "    exit 0\n"
        "  fi\n"
        "  if [ -n \"$PID\" ]; then\n"
        "    echo \"stale:$PID\"\n"
        "    exit 0\n"
        "  fi\n"
        "fi\n"
        "echo \"missing\"\n"
    )
    proc = run(
        [
            "docker",
            "exec",
            "-e",
            f"OPTLOOP_WORKER_PIDFILE={pid_path}",
            container_id,
            "sh",
            "-c",
            check_script,
        ],
        check=False,
    )
    line = (proc.stdout or "").strip()
    state = "missing"
    pid = ""
    if line.startswith("alive:"):
        state = "alive"
        pid = line.split(":", 1)[1].strip()
    elif line.startswith("stale:"):
        state = "stale"
        pid = line.split(":", 1)[1].strip()
    elif line:
        state = line

    last_line = ""
    recent_lines: list[str] = []
    log_host = worker_log_host_path(repo, container_name)
    if log_host.exists():
        lines = tail_text(log_host, max_lines=80).splitlines()
        if lines:
            last_line = trim_text(lines[-1], 140)
            recent_lines = lines[-80:]

    state = resolve_worker_state_from_logs(state, recent_lines)

    return {
        "container": container_name,
        "supervisor_state": state,
        "supervisor_pid": pid,
        "log_file": str(log_host),
        "last_log": last_line,
    }


def ensure_claude_worker(repo: Path, cfg: Dict[str, Any], container_name: str) -> Dict[str, Any]:
    container_id = owned_container_id(repo, container_name)
    if not container_id:
        raise OptLoopError(f"Refusing to execute in unowned container: {container_name}")
    ensure_worker_prompt_file(repo, cfg)
    command = claude_command(cfg)
    restart_delay = claude_restart_delay_sec(cfg)
    skip_permissions = "1" if claude_skip_permissions(cfg) else "0"
    precheck_mode = auth_precheck_mode(cfg)

    pid_host = worker_pid_host_path(repo, container_name)
    pid_host.parent.mkdir(parents=True, exist_ok=True)
    log_host = worker_log_host_path(repo, container_name)
    log_host.parent.mkdir(parents=True, exist_ok=True)


    exec_cmd = [
        "docker",
        "exec",
        "-w",
        "/workspace",
        "-e",
        f"OPTLOOP_WORKER_CONTAINER={container_name}",
        "-e",
        f"OPTLOOP_WORKER_PIDFILE={worker_pid_container_path(container_name)}",
        "-e",
        f"OPTLOOP_WORKER_LOGFILE={worker_log_container_path(container_name)}",
        "-e",
        f"OPTLOOP_PROMPT_FILE={worker_prompt_container_path()}",
        "-e",
        f"OPTLOOP_CLAUDE_COMMAND={command}",
        "-e",
        f"OPTLOOP_CLAUDE_RESTART_DELAY_SEC={restart_delay}",
        "-e",
        f"OPTLOOP_CLAUDE_SKIP_PERMISSIONS={skip_permissions}",
        "-e",
        f"OPTLOOP_AUTH_PRECHECK_MODE={precheck_mode}",
        "-e",
        "CLAUDE_PROJECT_DIR=/workspace",
    ]
    worker_env = passthrough_env_values(cfg)
    for key in worker_env:
        exec_cmd += ["-e", key]
    exec_cmd += [container_id, "sh", "/opt/optloop-home/.claude/worker_loop.sh"]

    run(exec_cmd, check=True, env={**os.environ, **worker_env})
    return probe_claude_worker(repo, container_name)


def ensure_claude_workers(repo: Path, cfg: Dict[str, Any], container_names: list[str]) -> Dict[str, Dict[str, Any]]:
    if not auto_start_claude(cfg):
        return {}
    workers: Dict[str, Dict[str, Any]] = {}
    for name in container_names:
        workers[name] = ensure_claude_worker(repo, cfg, name)
    return workers


def runtime_user(cfg: Dict[str, Any]) -> str:
    """Use the invoking non-root POSIX identity for writable bind mounts by default."""
    explicit = str(cfg["execution"].get("user", "")).strip()
    if explicit:
        return explicit
    if hasattr(os, "getuid") and os.getuid() != 0:
        return f"{os.getuid()}:{os.getgid()}"
    # Preserve the image's non-root user for a root host unless configured explicitly.
    return ""


def ensure_runtime_container(repo: Path, cfg: Dict[str, Any], name: str) -> str:
    if cfg["execution"].get("mode") != "docker":
        return "local"
    if not docker_available():
        raise OptLoopError("Docker is not available")

    image = str(cfg["execution"].get("image", "optloop-worker:latest"))
    if not docker_image_exists(image):
        raise OptLoopError(f"Docker image not found: {image}")

    paths = state_paths(repo)
    state = docker_container_state(name)
    if state == "docker-unavailable":
        raise OptLoopError("Cannot inspect Docker container state")
    if state != "missing" and not owned_container_id(repo, name):
        raise OptLoopError(f"Container name collision: {name}; refusing to adopt unowned container")

    runtime_cfg = cfg.get("runtime", {})
    runtime_container_home = str(
        runtime_cfg.get("container_home", "/opt/optloop-home")
    ).strip()
    runtime_home_host = paths["runtime_home"]

    workspace = str(
        cfg["execution"].get("container_workspace", "/workspace")
    ).strip()


    if state == "running":
        return name
    if state != "missing":
        remove_owned_container(repo, name)
    worker_pid_host_path(repo, name).unlink(missing_ok=True)

    cmd = [
        "docker", "run", "-d",
        "--name", name,
        "--label", f"optloop.project_key={repo_key(repo)}",
        "--init",
        "-w", workspace,
        "-e", f"HOME={runtime_container_home}",
        "-e", f"PYTHONPATH={workspace}:{workspace}/src",
        "-v", f"{repo}:{workspace}",
        "-v", f"{runtime_home_host}:{runtime_container_home}",
    ]

    network_mode = str(cfg["execution"].get("network_mode", "bridge")).strip()
    if network_mode:
        cmd += ["--network", network_mode]

    cpus = str(cfg["execution"].get("cpus", "")).strip()
    if cpus:
        cmd += ["--cpus", cpus]

    memory = str(cfg["execution"].get("memory", "")).strip()
    if memory:
        cmd += ["--memory", memory]

    pids_limit = str(cfg["execution"].get("pids_limit", "")).strip()
    if pids_limit:
        cmd += ["--pids-limit", pids_limit]

    user_value = runtime_user(cfg)
    if user_value:
        cmd += ["--user", user_value]

    worker_env = passthrough_env_values(cfg)
    for key in worker_env:
        cmd += ["-e", key]


    extra_run_args = cfg["execution"].get("extra_run_args", [])
    if isinstance(extra_run_args, list):
        cmd += [str(x) for x in extra_run_args]

    cmd += [image, "sleep", "infinity"]
    run(cmd, check=True, env={**os.environ, **worker_env})
    container_id = owned_container_id(repo, name)
    if not container_id:
        raise OptLoopError("Created container could not be verified")
    # Fail before invoking a paid model when the workspace or private runtime is unwritable.
    probe = run(["docker", "exec", container_id, "sh", "-c",
                 'test -w /workspace && test -w /workspace/.optloop/logs && '
                 'test -w /workspace/.optloop/runtime/workers && '
                 'test -r "$HOME/.claude/settings.json" && test -w "$HOME/.claude"'], check=False)
    if probe.returncode != 0:
        remove_owned_container(repo, name)
        raise OptLoopError("Worker cannot read/write bind mounts; check execution.user and host directory permissions")
    return name


def ensure_runtime_containers(repo: Path, cfg: Dict[str, Any]) -> list[str]:
    if cfg["execution"].get("mode") != "docker":
        return ["local"]

    desired = runtime_container_names(repo, cfg)
    for name in desired:
        ensure_runtime_container(repo, cfg, name)

    existing = list_runtime_containers(repo)
    extras = [name for name in existing if name not in desired]
    for name in extras:
        remove_owned_container(repo, name)

    return desired


def stop_runtime_containers(repo: Path) -> None:
    if not docker_available():
        raise OptLoopError("Docker unavailable; container cleanup could not be verified")
    for name in list_runtime_containers(repo):
        remove_owned_container(repo, name)
