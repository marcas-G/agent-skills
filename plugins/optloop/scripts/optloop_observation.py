"""Read-only diagnostics, status reporting and history capture."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
import subprocess
import sys
from typing import Any, Dict, Optional

from supervisor_support import lock_is_held, tail_text
from optloop_adapters import agent_name, agent_home, agent_command, allow_full_access

from optloop_config import (
    OptLoopError,
    state_paths,
    worker_log_host_path,
    write_json,
    read_json,
    append_live,
    load_config,
    runtime_container_name,
    positive_int,
    target_parallel_containers,
    auto_start_agent,
    agent_restart_delay_sec,
    auth_precheck_mode,
    runtime_container_names,
    run,
    read_pidfile,
)
from optloop_auth import (
    resolve_settings_host_path,
    resolve_host_claude_dir,
    extract_settings_env_values,
    extract_anthropic_auth_token_from_settings,
    detect_host_claude_auth_files,
    passthrough_env_presence,
    passthrough_env_sources,
)
from optloop_docker import (
    docker_available,
    docker_image_exists,
    docker_container_state,
    trim_text,
    collect_agent_processes_for_containers,
    list_runtime_containers,
    probe_agent_worker,
)


def set_status(repo: Path, **updates: Any) -> Dict[str, Any]:
    paths = state_paths(repo)
    status = read_json(paths["status"], {
        "phase": "idle",
        "iteration": 0,
        "accepted_total": 0,
        "rejected_total": 0,
        "active_candidates": {},
        "execution_mode": "docker",
        "target_parallel_containers": 1,
        "runtime_containers": [],
        "runtime_container_count": 0,
        "container_workers": {},
    })
    if not isinstance(status, dict):
        status = {}
    status.update(updates)
    status["updated_at"] = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    write_json(paths["status"], status)
    return status


def parse_non_negative_int(value: Any, default: int = 0) -> int:
    try:
        parsed = int(value)
    except Exception:
        return default
    if parsed < 0:
        return default
    return parsed


def parse_optional_non_negative_int(value: Any) -> Optional[int]:
    try:
        parsed = int(value)
    except Exception:
        return None
    if parsed < 0:
        return None
    return parsed


def count_json_files(path: Path) -> int:
    if not path.exists() or not path.is_dir():
        return 0
    try:
        return sum(1 for _ in path.rglob("*.json"))
    except Exception:
        return 0


def runtime_progress_snapshot(repo: Path) -> Dict[str, Any]:
    runtime_root = repo / ".optloop-runtime"
    state_path = runtime_root / "state.json"

    accepted_total: Optional[int] = None
    rejected_total: Optional[int] = None
    active_candidates: Dict[str, Any] = {}

    state = read_json(state_path, {})
    if isinstance(state, dict):
        accepted_total = parse_optional_non_negative_int(state.get("accepted_count"))
        rejected_total = parse_optional_non_negative_int(state.get("rejected_count"))

        current_attempt = state.get("current_attempt")
        if isinstance(current_attempt, str) and current_attempt.strip():
            active_candidates[current_attempt.strip()] = {
                "source": "runtime-state",
                "phase": str(state.get("phase", "")).strip() or "unknown",
            }

    if accepted_total is None:
        accepted_total = count_json_files(runtime_root / "accepted")
    if rejected_total is None:
        rejected_total = count_json_files(runtime_root / "rejected")

    return {
        "accepted_total": accepted_total,
        "rejected_total": rejected_total,
        "active_candidates": active_candidates,
    }


def runtime_log(event: str, **fields: Any) -> None:
    ts = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    tail = " ".join(f"{k}={json.dumps(v, ensure_ascii=False)}" for k, v in fields.items())
    if tail:
        print(f"[optloop] {ts} {event} {tail}", flush=True)
    else:
        print(f"[optloop] {ts} {event}", flush=True)


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def tail_file(path: Path, max_lines: int = 400) -> str:
    return tail_text(path, max_lines=max_lines)


def capture_iteration_history(
    repo: Path,
    iteration: int,
    phase: str,
    reason: str,
    container_names: list[str],
    states: Dict[str, str],
    worker_statuses: Dict[str, Dict[str, Any]],
) -> None:
    paths = state_paths(repo)
    history_dir = paths["history"] / f"{iteration:08d}"
    try:
        history_dir.mkdir(parents=True, exist_ok=True)

        worker_states = {
            name: worker_statuses.get(name, {}).get("supervisor_state", "unknown")
            for name in container_names
        }
        summary = {
            "iteration": iteration,
            "captured_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "phase": phase,
            "reason": reason,
            "containers": container_names,
            "states": states,
            "worker_states": worker_states,
            "worker_statuses": worker_statuses,
        }
        write_json(history_dir / "summary.json", summary)
        write_json(history_dir / "status.snapshot.json", read_json(paths["status"], {}))

        git_status = run(
            ["git", "status", "--porcelain", "--untracked-files=all"],
            cwd=repo,
            check=False,
            timeout_sec=30,
        )
        status_text = (git_status.stdout or "") + (git_status.stderr or "")
        if not status_text.strip():
            status_text = "# clean working tree\n"
        write_text(history_dir / "git.status.txt", status_text)

        git_diff = run(
            ["git", "diff", "--", ":(exclude).optloop/**"],
            cwd=repo,
            check=False,
            timeout_sec=60,
        )
        diff_text = git_diff.stdout or ""
        if not diff_text.strip():
            diff_text = "# no unstaged changes\n"
        write_text(history_dir / "git.diff.patch", diff_text)

        git_diff_staged = run(
            ["git", "diff", "--cached", "--", ":(exclude).optloop/**"],
            cwd=repo,
            check=False,
            timeout_sec=60,
        )
        diff_staged_text = git_diff_staged.stdout or ""
        if not diff_staged_text.strip():
            diff_staged_text = "# no staged changes\n"
        write_text(history_dir / "git.diff.staged.patch", diff_staged_text)

        controller_tail = tail_file(paths["logs"] / "controller.out", max_lines=240)
        if controller_tail:
            write_text(history_dir / "controller.tail.log", controller_tail)

        for container_name in container_names:
            worker_log = worker_log_host_path(repo, container_name)
            worker_tail = tail_file(worker_log, max_lines=400)
            if worker_tail:
                write_text(history_dir / f"worker-{container_name}.tail.log", worker_tail)

    except Exception as exc:
        err = str(exc).strip() or exc.__class__.__name__
        runtime_log("history_capture_error", iteration=iteration, error=err)
        try:
            append_live(repo, {"event": "history_capture_error", "iteration": iteration, "error": err})
        except Exception:
            pass


def console_safe_text(text: str) -> str:
    enc = sys.stdout.encoding or "utf-8"
    try:
        text.encode(enc)
        return text
    except Exception:
        return text.encode(enc, errors="replace").decode(enc, errors="replace")


def format_table(headers: list[str], rows: list[list[str]]) -> str:
    normalized: list[list[str]] = []
    for row in rows:
        cells = [str(cell) for cell in row]
        if len(cells) < len(headers):
            cells += [""] * (len(headers) - len(cells))
        normalized.append(cells[: len(headers)])

    widths = [len(h) for h in headers]
    for row in normalized:
        for idx, cell in enumerate(row):
            if len(cell) > widths[idx]:
                widths[idx] = len(cell)

    def border(fill: str = "-") -> str:
        return "+" + "+".join(fill * (w + 2) for w in widths) + "+"

    lines = [
        border("-"),
        "| " + " | ".join(headers[i].ljust(widths[i]) for i in range(len(headers))) + " |",
        border("="),
    ]
    for row in normalized:
        lines.append("| " + " | ".join(row[i].ljust(widths[i]) for i in range(len(headers))) + " |")
    lines.append(border("-"))
    return "\n".join(lines)


def cmd_status(repo: Path, as_json: bool = False) -> None:
    paths = state_paths(repo)
    status = read_json(paths["status"], {})
    if not isinstance(status, dict):
        status = {}
    cfg = load_config(repo)

    execution_mode = str(status.get("execution_mode") or "docker")
    configured_containers = runtime_container_names(repo, cfg)
    status_containers = status.get("runtime_containers")
    has_runtime_container_list = isinstance(status_containers, list)
    runtime_containers: list[str] = []
    if has_runtime_container_list:
        runtime_containers = [str(name).strip() for name in status_containers if str(name).strip()]
    if not has_runtime_container_list and not runtime_containers:
        runtime_containers = [str(status.get("runtime_container") or configured_containers[0])]

    runtime_states: Dict[str, str] = {}
    agent_processes: list[Dict[str, str]] = []
    worker_statuses: Dict[str, Dict[str, Any]] = {}
    stored_workers = status.get("container_workers", {})
    if execution_mode == "docker":
        if docker_available():
            runtime_containers = list_runtime_containers(repo)
            for name in runtime_containers:
                runtime_states[name] = docker_container_state(name)
                worker_statuses[name] = probe_agent_worker(repo, name)
            agent_processes = collect_agent_processes_for_containers(repo, runtime_containers)
        else:
            for name in runtime_containers:
                runtime_states[name] = "docker-unavailable"
                if isinstance(stored_workers, dict):
                    existing = stored_workers.get(name, {})
                    if isinstance(existing, dict) and existing.get("supervisor_state"):
                        worker_statuses[name] = existing
                if name not in worker_statuses:
                    worker_statuses[name] = {
                        "container": name,
                        "supervisor_state": "docker-unavailable",
                        "supervisor_pid": "",
                        "log_file": str(worker_log_host_path(repo, name)),
                        "last_log": "",
                    }
    else:
        for name in runtime_containers:
            runtime_states[name] = "n/a"
            worker_statuses[name] = {
                "container": name,
                "supervisor_state": "n/a",
                "supervisor_pid": "",
                "log_file": str(worker_log_host_path(repo, name)),
                "last_log": "",
            }

    runner_pid = read_pidfile(paths["runner_pid"])
    runner_alive = lock_is_held(paths["runner_lock"])

    target_parallel = positive_int(
        status.get("target_parallel_containers"),
        default=target_parallel_containers(cfg),
        minimum=1,
        maximum=64,
    )

    research = read_json(repo / ".optloop-runtime" / "state.json", {})
    payload = {
        "phase": status.get("phase", "unknown"),
        "agent": agent_name(cfg),
        "research_pause_requested": isinstance(research, dict) and research.get("stop_requested") is True,
        "supervisor_heartbeat_count": status.get("iteration", 0),
        "accepted_total": status.get("accepted_total", 0),
        "rejected_total": status.get("rejected_total", 0),
        "active_candidates": status.get("active_candidates", {}),
        "execution_mode": execution_mode,
        "last_reason": status.get("last_reason", ""),
        "updated_at": status.get("updated_at", ""),
        "runtime_container": runtime_containers[0] if runtime_containers else "",
        "runtime_containers": runtime_containers,
        "runtime_states": runtime_states,
        "runtime_container_count": len(runtime_containers),
        "target_parallel_containers": target_parallel,
        "auto_start_agent": auto_start_agent(cfg),
        "auto_start_claude": auto_start_agent(cfg) if agent_name(cfg) == "claude" else False,
        "container_workers": worker_statuses,
        "runner_pid": runner_pid,
        "runner_alive": runner_alive,
        "agent_processes": agent_processes,
    }

    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return

    active_candidates = payload["active_candidates"]
    if isinstance(active_candidates, dict):
        active_count = str(len(active_candidates))
    elif isinstance(active_candidates, list):
        active_count = str(len(active_candidates))
    else:
        active_count = str(active_candidates)

    summary_rows = [
        ["phase", str(payload["phase"])],
        ["agent", payload["agent"]],
        ["research_pause_requested", str(payload["research_pause_requested"]).lower()],
        ["supervisor_heartbeat_count", str(payload["supervisor_heartbeat_count"])],
        ["accepted_total", str(payload["accepted_total"])],
        ["rejected_total", str(payload["rejected_total"])],
        ["active_candidates", active_count],
        ["target_parallel_containers", str(payload["target_parallel_containers"])],
        ["runtime_container_count", str(payload["runtime_container_count"])],
        ["auto_start_agent", "true" if payload["auto_start_agent"] else "false"],
        ["execution_mode", str(payload["execution_mode"])],
        ["runner_pid", str(payload["runner_pid"] or "-")],
        ["runner_alive", "true" if payload["runner_alive"] else "false"],
        ["last_reason", str(payload["last_reason"] or "-")],
        ["updated_at", str(payload["updated_at"] or "-")],
    ]
    print(format_table(["field", "value"], summary_rows))

    print("")
    container_rows = [
        [name, runtime_states.get(name, "unknown")]
        for name in runtime_containers
    ]
    if not container_rows:
        container_rows = [["-", "no runtime container"]]
    print(format_table(["container", "state"], container_rows))

    print("")
    worker_rows = []
    for name in runtime_containers:
        worker = worker_statuses.get(name, {})
        worker_rows.append(
            [
                name,
                str(worker.get("supervisor_state", "unknown")),
                str(worker.get("supervisor_pid", "") or "-"),
                trim_text(str(worker.get("last_log", "") or "-"), 100),
            ]
        )
    if not worker_rows:
        worker_rows = [["-", "-", "-", "no worker supervisor"]]
    print(format_table(["container", "worker_state", "worker_pid", "last_log"], worker_rows))

    print("")
    if agent_processes:
        process_rows = [
            [
                row.get("container", "-"),
                row["pid"],
                row["ppid"],
                row["etime"],
                trim_text(row["command"], 96),
            ]
            for row in agent_processes
        ]
        print(format_table(["container", "agent_pid", "ppid", "elapsed", "command"], process_rows))
    else:
        print(
            format_table(
                ["container", "agent_pid", "ppid", "elapsed", "command"],
                [["-", "-", "-", "-", "no active agent process"]],
            )
        )


def cmd_doctor(repo: Path) -> None:
    cfg = load_config(repo)
    paths = state_paths(repo)
    runtime_names = runtime_container_names(repo, cfg)
    docker_visible = docker_available()
    runtime_states = {name: docker_container_state(name) for name in runtime_names}
    env_presence = passthrough_env_presence(cfg)
    env_sources = passthrough_env_sources(cfg)
    effective_settings = resolve_settings_host_path(cfg) if agent_name(cfg) == "claude" else None
    effective_host_claude_dir = resolve_host_claude_dir(cfg) if agent_name(cfg) == "claude" else None
    settings_auth_token_present = bool(extract_anthropic_auth_token_from_settings(effective_settings))
    settings_env_keys = sorted(extract_settings_env_values(effective_settings).keys())
    host_auth_files = sorted(detect_host_claude_auth_files().keys()) if agent_name(cfg) == "claude" else []
    home = agent_home(repo, cfg)
    runtime_auth_files = sorted([str(p.relative_to(home)) for p in home.rglob("*auth*.json")] +
                                [str(p.relative_to(home)) for p in home.rglob("*credential*.json")])
    runtime_auth_files = sorted(set(runtime_auth_files))
    if docker_visible:
        worker_states = {name: probe_agent_worker(repo, name) for name in runtime_names}
    else:
        worker_states = {
            name: {
                "container": name,
                "supervisor_state": "docker-unavailable",
                "supervisor_pid": "",
                "log_file": str(worker_log_host_path(repo, name)),
                "last_log": "",
            }
            for name in runtime_names
        }
    info = {
        "repo": str(repo),
        "git_clean": not bool(run(["git", "status", "--porcelain"], cwd=repo, check=True).stdout.strip()),
        "execution_mode": cfg["execution"].get("mode"),
        "docker_visible": docker_visible,
        "agent": agent_name(cfg),
        "agent_command": agent_command(cfg),
        "agent_allow_full_access": allow_full_access(cfg),
        "runtime_pack_present": (agent_home(repo, cfg) / ".optloop").exists(),
        "runtime_home_host": str(agent_home(repo, cfg)),
        "runtime_claude_dir": str(paths["runtime_claude_dir"]),
        "target_parallel_containers": target_parallel_containers(cfg),
        "settings_container_path": cfg["execution"].get("settings_container_path"),
        "runtime_container_name": runtime_names[0] if runtime_names else "",
        "runtime_container_names": runtime_names,
        "runtime_container_states": runtime_states,
        "auto_start_agent": auto_start_agent(cfg),
        "auth_precheck_mode": auth_precheck_mode(cfg),
        "agent_restart_delay_sec": agent_restart_delay_sec(cfg),
        "passthrough_env_present": env_presence,
        "passthrough_env_sources": env_sources,
        "settings_host_path_effective": str(effective_settings) if effective_settings else "",
        "host_claude_dir_effective": str(effective_host_claude_dir) if effective_host_claude_dir else "",
        "settings_contains_anthropic_auth_token": settings_auth_token_present,
        "settings_env_keys": settings_env_keys,
        "host_auth_files_detected": host_auth_files,
        "runtime_auth_files_detected": runtime_auth_files,
        "container_workers": worker_states,
        "worker_image": cfg["execution"].get("image"),
        "worker_image_present": docker_image_exists(str(cfg["execution"].get("image"))),
        "benchmarks": cfg.get("benchmarks", []),
    }
    print(json.dumps(info, indent=2, ensure_ascii=False))


def cmd_logs(repo: Path, mode: str) -> None:
    paths = state_paths(repo)
    log_path = paths["logs"] / "controller.out"
    live_path = paths["live"]
    worker_logs = sorted(paths["logs"].glob("agent-worker-*.log"))
    if not worker_logs:
        worker_logs = sorted(paths["logs"].glob("claude-worker-*.log"))
    if mode == "latest":
        has_controller = log_path.exists()
        has_live = live_path.exists()
        if not has_controller and not has_live and not worker_logs:
            print("No log file found")
            return
        if has_controller:
            print("== controller.out ==")
            controller_text = tail_text(log_path, max_lines=400, max_bytes=20000)
            print(console_safe_text(controller_text))
        else:
            print("== controller.out ==\nNo log file found")

        print("")
        if has_live:
            print("== live.ndjson (last 60 events) ==")
            lines = tail_text(live_path, max_lines=60).splitlines()
            for line in lines[-60:]:
                print(console_safe_text(line))
        else:
            print("== live.ndjson ==\nNo live event file found")

        print("")
        if worker_logs:
            for worker_log in worker_logs:
                print(f"== {worker_log.name} (last 40 lines) ==")
                lines = tail_text(worker_log, max_lines=40).splitlines()
                for line in lines[-40:]:
                    print(console_safe_text(line))
                print("")
        else:
            print("== agent worker logs ==\nNo agent worker log found")
        return
    if mode == "tail":
        if not log_path.exists():
            print("No log file found")
            return
        proc = subprocess.Popen(["tail", "-f", str(log_path)])
        try:
            proc.wait()
        except KeyboardInterrupt:
            proc.terminate()
        return
    raise OptLoopError(f"Unknown logs mode: {mode}")
