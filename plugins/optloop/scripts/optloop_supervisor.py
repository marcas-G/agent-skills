"""Supervisor lifecycle and operator commands."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
from typing import Any, Dict, Optional

from supervisor_support import repository_lock, lock_is_held
from optloop_adapters import agent_name, PLATFORMS

from optloop_config import (
    RUNTIME_TEMPLATE_DIR,
    OptLoopError,
    state_paths,
    worker_runtime_dir,
    write_json,
    read_json,
    append_live,
    load_config,
    save_config,
    ensure_git_excludes,
    validate_config,
    sanitize_name,
    default_project_image,
    positive_int,
    target_parallel_containers,
    auto_start_agent,
    run,
    read_pidfile,
    pid_is_alive,
)
from optloop_auth import (
    resolve_settings_host_path,
    ensure_runtime_pack,
)
from optloop_docker import (
    docker_image_exists,
    docker_container_state,
    reject_legacy_containers,
    ensure_agent_workers,
    ensure_runtime_containers,
    stop_runtime_containers,
)
from optloop_observation import (
    set_status,
    parse_non_negative_int,
    runtime_progress_snapshot,
    runtime_log,
    write_text,
    capture_iteration_history,
)


def init_repo(repo: Path) -> None:
    paths = state_paths(repo)
    paths["base"].mkdir(parents=True, exist_ok=True)
    paths["history"].mkdir(parents=True, exist_ok=True)
    paths["worktrees"].mkdir(parents=True, exist_ok=True)
    paths["benchmarks"].mkdir(parents=True, exist_ok=True)
    paths["logs"].mkdir(parents=True, exist_ok=True)
    worker_runtime_dir(repo).mkdir(parents=True, exist_ok=True)

    cfg = load_config(repo)
    execution_cfg = cfg.setdefault("execution", {})
    if execution_cfg.get("image") in {None, "", "optloop-worker:latest", f"optloop-{sanitize_name(repo.name)}:local"}:
        execution_cfg["image"] = default_project_image(repo)
    host_settings = resolve_settings_host_path(cfg) if agent_name(cfg) == "claude" else None
    if host_settings is not None:
        execution_cfg["settings_host_path"] = str(host_settings)
    validate_config(cfg)
    ensure_git_excludes(repo)
    ensure_runtime_pack(repo, cfg)
    save_config(repo, cfg)

    if not paths["status"].exists():
        write_json(paths["status"], {
            "phase": "idle",
            "iteration": 0,
            "accepted_total": 0,
            "rejected_total": 0,
            "active_candidates": {},
            "execution_mode": cfg["execution"]["mode"],
            "target_parallel_containers": target_parallel_containers(cfg),
            "runtime_containers": [],
            "runtime_container_count": 0,
            "container_workers": {},
        })

    if not paths["live"].exists():
        paths["live"].write_text("", encoding="utf-8")

    if not paths["notes"].exists():
        paths["notes"].write_text(
            "# optloop working state\n\nThis directory is managed by the optloop plugin.\n",
            encoding="utf-8",
        )

    print(f"initialized {paths['base']}")


def handle_signal_factory(repo: Path):
    def _handler(signum: int, frame: Any) -> None:
        stop_path = state_paths(repo)["stop"]
        stop_path.parent.mkdir(parents=True, exist_ok=True)
        stop_path.touch()
    return _handler


def loop(repo: Path) -> None:
    paths = state_paths(repo)
    with repository_lock(paths["runner_lock"]):
        if paths["stop"].exists():
            raise OptLoopError("Pending stop marker; run optloop stop before starting")
        previous = read_pidfile(paths["runner_pid"])
        if previous and previous != os.getpid() and pid_is_alive(previous):
            raise OptLoopError("Possible legacy supervisor is running; stop it with the previous version first")
        paths["runner_pid"].write_text(str(os.getpid()), encoding="utf-8")
        signal.signal(signal.SIGTERM, handle_signal_factory(repo))
        signal.signal(signal.SIGINT, handle_signal_factory(repo))
        try:
            run_supervisor(repo)
        except Exception as exc:
            previous_status = read_json(paths["status"], {})
            if not isinstance(previous_status, dict) or previous_status.get("phase") != "cleanup_failed":
                set_status(repo, phase="failed", last_reason=str(exc))
            raise
        finally:
            paths["runner_pid"].unlink(missing_ok=True)


def run_supervisor(repo: Path) -> None:
    init_repo(repo)
    cfg = load_config(repo)
    target_parallel = target_parallel_containers(cfg)
    sleep_sec = positive_int(cfg["loop"].get("sleep_between_iterations_sec", 5), default=5, minimum=1, maximum=3600)
    initial_progress = runtime_progress_snapshot(repo)
    previous_status = read_json(state_paths(repo)["status"], {})
    iteration = parse_non_negative_int(previous_status.get("iteration"), default=0)
    history_interval = positive_int(cfg["loop"].get("history_interval_sec", 300), 300, 1, 86400)
    last_history = None
    set_status(
        repo,
        phase="starting",
        execution_mode=cfg["execution"]["mode"],
        iteration=iteration,
        accepted_total=initial_progress["accepted_total"],
        rejected_total=initial_progress["rejected_total"],
        active_candidates=initial_progress["active_candidates"],
        target_parallel_containers=target_parallel,
    )
    runtime_log(
        "runner_started",
        pid=os.getpid(),
        execution_mode=cfg["execution"]["mode"],
        target_parallel_containers=target_parallel,
        sleep_between_iterations_sec=sleep_sec,
    )
    append_live(
        repo,
        {
            "event": "runner_started",
            "pid": os.getpid(),
            "execution_mode": cfg["execution"]["mode"],
            "target_parallel_containers": target_parallel,
        },
    )
    stop_file = state_paths(repo)["stop"]
    try:
        if not stop_file.exists():
            reject_legacy_containers(repo)
            # Recover orphan workers under this project lock before applying new configuration.
            stop_runtime_containers(repo)
            image = cfg["execution"]["image"]
            if image == default_project_image(repo):
                build_env = {**os.environ, "CLAUDE_PROJECT_DIR": str(repo), "OPTLOOP_IMAGE_TAG": image,
                             "OPTLOOP_AGENT": agent_name(cfg)}
                run(["bash", str(RUNTIME_TEMPLATE_DIR.parents[1] / "bin" / "optloop-init")],
                    cwd=repo, env=build_env, capture=False, timeout_sec=1800)
            elif not docker_image_exists(image):
                raise OptLoopError(f"Configured custom image does not exist: {image}")
        while not stop_file.exists():
            iteration += 1
            container_names: list[str] = []
            states: Dict[str, str] = {}
            worker_statuses: Dict[str, Dict[str, Any]] = {}
            phase = "runtime_degraded"
            reason = "unknown"
            try:
                container_names = ensure_runtime_containers(repo, cfg)
                states = {name: docker_container_state(name) for name in container_names}
                worker_statuses = ensure_agent_workers(repo, cfg, container_names)
                worker_state_map = {name: worker_statuses.get(name, {}).get("supervisor_state", "unknown") for name in container_names}
                workers_healthy = (bool(container_names) and all(state == "running" for state in states.values())
                                   and (not auto_start_agent(cfg) or all(state in {"alive", "research_paused"} for state in worker_state_map.values())))
                paused = workers_healthy and bool(worker_state_map) and all(
                    state == "research_paused" for state in worker_state_map.values())
                phase = "research_paused" if paused else ("runtime_active" if workers_healthy else "runtime_degraded")
                reason = "worker paused after session; inspect durable research state" if paused else (
                    "runtime container healthy" if workers_healthy else "agent worker not alive")
                progress = runtime_progress_snapshot(repo)
                set_status(
                    repo,
                    phase=phase,
                    iteration=iteration,
                    accepted_total=progress["accepted_total"],
                    rejected_total=progress["rejected_total"],
                    active_candidates=progress["active_candidates"],
                    execution_mode=cfg["execution"]["mode"],
                    runtime_container=container_names[0] if container_names else "",
                    runtime_containers=container_names,
                    runtime_states=states,
                    runtime_container_count=len(container_names),
                    target_parallel_containers=target_parallel,
                    container_workers=worker_statuses,
                    last_reason=reason,
                )
                runtime_log(
                    "runtime_heartbeat",
                    iteration=iteration,
                    container_count=len(container_names),
                    containers=container_names,
                    states=states,
                    worker_states=worker_state_map,
                    phase=phase,
                )
                append_live(
                    repo,
                    {
                        "event": "runtime_heartbeat",
                        "iteration": iteration,
                        "accepted_total": progress["accepted_total"],
                        "rejected_total": progress["rejected_total"],
                        "active_candidates": progress["active_candidates"],
                        "containers": container_names,
                        "states": states,
                        "worker_states": worker_state_map,
                        "phase": phase,
                        "container_count": len(container_names),
                    },
                )
                if last_history is None or time.monotonic() - last_history >= history_interval:
                    capture_iteration_history(
                        repo,
                        iteration=iteration,
                        phase=phase,
                        reason=reason,
                        container_names=container_names,
                        states=states,
                        worker_statuses=worker_statuses,
                    )
                    last_history = time.monotonic()
            except Exception as exc:
                err = str(exc).strip() or exc.__class__.__name__
                reason = err
                progress = runtime_progress_snapshot(repo)
                set_status(
                    repo,
                    phase="runtime_degraded",
                    iteration=iteration,
                    accepted_total=progress["accepted_total"],
                    rejected_total=progress["rejected_total"],
                    active_candidates=progress["active_candidates"],
                    execution_mode=cfg["execution"]["mode"],
                    target_parallel_containers=target_parallel,
                    last_reason=err,
                )
                runtime_log("runtime_error", iteration=iteration, error=err)
                append_live(
                    repo,
                    {
                        "event": "runtime_error",
                        "iteration": iteration,
                        "error": err,
                        "accepted_total": progress["accepted_total"],
                        "rejected_total": progress["rejected_total"],
                        "active_candidates": progress["active_candidates"],
                    },
                )
                if last_history is None or time.monotonic() - last_history >= history_interval:
                    capture_iteration_history(
                        repo,
                        iteration=iteration,
                        phase="runtime_degraded",
                        reason=reason,
                        container_names=container_names,
                        states=states,
                        worker_statuses=worker_statuses,
                    )
                    last_history = time.monotonic()
            for _ in range(sleep_sec):
                if stop_file.exists():
                    break
                time.sleep(1)
    finally:
        try:
            stop_runtime_containers(repo)
        except Exception as exc:
            set_status(repo, phase="cleanup_failed", last_reason=str(exc))
            raise
        if stop_file.exists():
            try:
                stop_file.unlink()
            except OSError:
                pass
        set_status(
            repo,
            phase="stopped",
            iteration=iteration,
            last_reason="supervisor stopped",
            runtime_containers=[],
            runtime_container_count=0,
            container_workers={},
        )
        runtime_log("runner_stopped", iteration=iteration)
        append_live(repo, {"event": "runner_stopped"})


def cmd_init(repo: Path) -> None:
    with repository_lock(state_paths(repo)["runner_lock"]):
        init_repo(repo)


def cmd_start(repo: Path) -> None:
    loop(repo)


def cmd_agent(repo: Path, name: Optional[str] = None) -> None:
    if name is None:
        print(agent_name(load_config(repo)))
        return
    with repository_lock(state_paths(repo)["runner_lock"]):
        cfg = load_config(repo)
        if name not in PLATFORMS:
            raise OptLoopError("Unknown agent: " + name)
        if name != agent_name(cfg):
            execution = cfg["execution"]
            execution.update(agent=name, agent_command="", agent_model="",
                             agent_allow_full_access=None, passthrough_env=None)
            cfg["runtime"]["copy_user_settings"] = False
            cfg["runtime"]["copy_user_auth"] = False
            validate_config(cfg)
            ensure_git_excludes(repo)
            save_config(repo, cfg)
    print(f"Selected agent: {name}. Research objective and evidence preserved.")

def cmd_goal(repo: Path, objective: Optional[str] = None) -> None:
    # The goal belongs to the operator, not to an individual worker session.
    if objective is None:
        print(load_config(repo)["research"]["objective"] or "(No explicit objective configured)")
        return
    if not objective.strip():
        raise OptLoopError("Objective cannot be empty")
    with repository_lock(state_paths(repo)["runner_lock"]):
        cfg = load_config(repo)
        cfg["research"]["objective"] = objective.strip()
        validate_config(cfg)
        ensure_git_excludes(repo)
        save_config(repo, cfg)
    print("Objective saved. Existing research evidence is preserved; revalidate comparisons if the scope changed.")


def cmd_resume(repo: Path) -> None:
    # Clear only the explicit pause flag. Do not discard evidence or infer a new objective.
    with repository_lock(state_paths(repo)["runner_lock"]):
        path = repo / ".optloop-runtime" / "state.json"
        if not path.is_file():
            raise OptLoopError("No research state to resume")
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise OptLoopError("Cannot resume corrupt research state; reconcile it first") from exc
        if not isinstance(state, dict) or not isinstance(state.get("stop_requested"), bool):
            raise OptLoopError("Invalid research state; reconcile stop_requested first")
        if state["stop_requested"]:
            state["stop_requested"] = False
            write_json(path, state)
    print("Research pause cleared. Run optloop launch to resume using existing evidence.")


def stop_locked(repo: Path) -> None:
    """Caller owns the repository lock; leave STOP in place on cleanup failure."""
    paths = state_paths(repo)
    previous = read_pidfile(paths["runner_pid"])
    if previous and previous != os.getpid() and pid_is_alive(previous):
        raise OptLoopError("Possible legacy supervisor is running; stop it with the previous version first")
    stop_runtime_containers(repo)
    paths["runner_pid"].unlink(missing_ok=True)
    set_status(repo, phase="stopped", last_reason="stop requested",
               runtime_containers=[], runtime_container_count=0, container_workers={})


def cmd_stop(repo: Path) -> None:
    paths = state_paths(repo)
    paths["base"].mkdir(parents=True, exist_ok=True)
    paths["stop"].touch()
    with repository_lock(paths["runner_lock"], timeout=30):
        stop_locked(repo)
        paths["stop"].unlink(missing_ok=True)
    print("stopped")


def cmd_launch(repo: Path) -> None:
    paths = state_paths(repo)
    if lock_is_held(paths["runner_lock"]):
        raise OptLoopError("OptLoop supervisor is already running")
    validate_config(load_config(repo))
    paths["logs"].mkdir(parents=True, exist_ok=True)
    with (paths["logs"] / "controller.out").open("a", encoding="utf-8") as log:
        proc = subprocess.Popen([sys.executable, "-u", str(Path(__file__).with_name("optloop.py")), "start"], cwd=repo,
                                stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                start_new_session=True)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise OptLoopError("Supervisor failed to launch; see .optloop/logs/controller.out")
        if read_pidfile(paths["runner_pid"]) == proc.pid and lock_is_held(paths["runner_lock"]):
            print(f"Supervisor started pid={proc.pid}; initialization and worker readiness are pending")
            return
        time.sleep(0.1)
    raise OptLoopError("Supervisor readiness not confirmed; check status and controller log")


def cmd_reset(repo: Path) -> None:
    paths = state_paths(repo)
    paths["base"].mkdir(parents=True, exist_ok=True)
    paths["stop"].touch()
    with repository_lock(paths["runner_lock"], timeout=30):
        stop_locked(repo)
        for key in ("runner_pid", "status", "live"):
            paths[key].unlink(missing_ok=True)
        for key in ("history", "logs", "runtime_root"):
            path = paths[key]
            if path.exists():
                shutil.rmtree(path)
        init_repo(repo)
        set_status(repo, phase="idle", last_reason="supervisor state reset; research state preserved")
        paths["stop"].unlink(missing_ok=True)
    print("Supervisor state reset; .optloop-runtime research evidence preserved")
