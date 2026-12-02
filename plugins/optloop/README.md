# OptLoop

Version: 0.4.0 (modular supervisor and integration testing)

OptLoop keeps a Docker-hosted Claude Code worker running across bounded research sessions. The outer Python supervisor owns process and container lifecycle; the worker owns research decisions, experiments, evidence and handoffs. It is not a promise that every attempt improves the project.

## Quick start

Install `optloop@shim` in Claude Code, or use the plugin's `bin/optloop` directly in a target Git repository. Requires Linux, macOS or WSL, Python 3.9+, Bash, Docker and an authenticated Claude CLI in the worker image.

```bash
optloop init                  # prepare/validate configuration and runtime assets
optloop goal "Reduce request latency without changing output semantics"
optloop launch                # detached supervisor; initialization may still be pending
optloop status
optloop logs latest
optloop stop
```

`optloop start` runs the supervisor in the foreground. The Claude skill `/optloop:start-loop` invokes the detached launcher. `doctor` is diagnostic, not an initializer. `reset` clears outer supervisor state, logs and copied runtime home after stopping, but preserves `.optloop-runtime/` research evidence and does not reset Git.

## Supervisor architecture

`scripts/optloop.py` is the CLI entrypoint. The host implementation is split into configuration/paths (`optloop_config.py`), runtime assets/authentication (`optloop_auth.py`), Docker ownership and workers (`optloop_docker.py`), observation/history (`optloop_observation.py`), and lifecycle commands (`optloop_supervisor.py`). The worker process loop is an ordinary shell file in the installed runtime, not an embedded Python string.

A non-root POSIX host defaults to its own numeric UID/GID for the container to keep bind mounts and private runtime files writable. Override with `execution.user` when necessary. Root hosts keep the image's default identity unless explicitly configured; prepare writable mounts for a non-root worker. Startup verifies access before launching the model. A custom image must support the configured user, Python, Bash/sh, Git and process utilities.

## Ownership and concurrency

One supervisor per repository is enforced by a POSIX advisory lock. Containers use a repository-path hash and an ownership label; cleanup requires that label and operates on the inspected container ID. Only the Python supervisor creates/removes containers. The image builder does not manage containers. Stop requests are cooperative: a 30-second lock wait can time out while a Docker command or image build is in progress. Never interpret a timeout as successful cleanup. Use status/logs and repeat stop if necessary.

**One writable research workspace, one worker.** Multiple containers previously shared the same Git tree and runtime state; this was not safe parallel candidate isolation. Set `loop.parallel_candidates=1`. Configurations requesting more fail explicitly. Real parallelism requires separate workspaces and state plus a single promotion authority, and is not yet implemented.

The host heartbeat count is not the number of optimization attempts. Actual accepted/rejected/active work comes from `.optloop-runtime/`. Full diagnostic snapshots are throttled by `loop.history_interval_sec` (default 300 seconds). Logs are still retained on disk; tail reads are bounded.

## Research objective

`optloop goal` shows the saved objective. `optloop goal "..."` updates it only while the supervisor is stopped; the goal is stored as `research.objective` in `.optloop/config.json` and included in every new worker session. Without an explicit goal, the worker must infer and record a provisional objective from repository evidence. A goal change does not erase research history; comparisons made under a different scope must be revalidated. Additional `execution.claude_prompt` text supplements rather than replaces the core handoff prompt.

### Research continuity and pause

The worker receives a compact read-only summary of recent attempt evidence on session start. Use `research_context.py --query 'term'` inside the worker to retrieve matching history. Original attempt records remain authoritative; no additional memory database is introduced.

The optional `comparison_protocol.py` tool fingerprints explicitly declared evaluation files and scope. Matching fingerprints do not establish that execution conditions or correctness are identical. The statistical gate supports independent or matched-pair bootstrap and relative or absolute improvement thresholds.

If the objective is achieved, continuing would be unsafe, or an operator decision is required, the coordinating worker may record the reason and set `stop_requested: true` in its durable research state. The worker then pauses between sessions rather than launching another model call. This is a cooperative session-boundary pause, not interruption of an active call. The supervisor and container remain available. To resume, run `optloop stop`, review the blocker/goal, then `optloop resume` and `optloop launch`. A normal stop or reset does not clear this durable research pause.

Subagents inherit the selected parent model. They are optional investigation and implementation helpers; only the coordinating worker owns accepted-state promotion.

## Configuration

```json
{
  "loop": {
    "parallel_candidates": 1,
    "sleep_between_iterations_sec": 5,
    "history_interval_sec": 300
  },
  "runtime": {
    "copy_user_settings": false,
    "copy_user_auth": false
  },
  "execution": {
    "mode": "docker",
    "auto_start_claude": true,
    "claude_command": "claude",
    "claude_skip_permissions": true,
    "auth_precheck_mode": "warn",
    "claude_restart_delay_sec": 15,
    "passthrough_env": ["ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL"]
  }
}
```

The default image is built from the bundled Dockerfile in a minimal build context. Set `execution.image` to use an existing custom image. For an explicit project Dockerfile use `OPTLOOP_DOCKERFILE_PATH` with the default image tag; make sure the build context excludes secrets, .optloop and .optloop-runtime. Build overrides: `OPTLOOP_BASE_IMAGE`, `OPTLOOP_NPM_REGISTRY`, `OPTLOOP_BUILD_RETRIES`, `OPTLOOP_BUILD_NO_CACHE=1`, `OPTLOOP_REBUILD_IMAGE=1`. Stale image reuse after failure requires explicit `OPTLOOP_ALLOW_STALE_IMAGE_ON_BUILD_FAIL=1`.

Worker authentication uses configured environment names from the host or the env section of Claude settings. Whole-host Claude directory mounts are no longer used. Copies of host settings/auth files are opt-in for new configurations. Old copied credentials are not automatically deleted: review existing `.optloop/runtime/home/` and config when upgrading. Environment values are not passed as literal Docker CLI arguments, but Docker administrators and the authorized worker can access container environment. Do not run against an untrusted repository or mount unrelated secrets; the worker has a writable project mount and can execute commands. Docker isolation does not make it a security boundary against all untrusted code. Use an appropriate disposable workspace and least-privilege credentials.

## Durable research

- `.optloop/`: supervisor config, status, PID/lock, STOP marker, logs and periodic history.
- `.optloop-runtime/`: benchmark and review definitions, research attempts, evidence, decisions and handoff state.

Both directories are locally Git-excluded during initialization; already tracked files are not automatically untracked. Keep research protocol fixed while comparing candidates. The bundled independent bootstrap gate is one optional source of statistical evidence, not proof of correctness and not appropriate for every experimental design.

## Upgrade from 0.1.x

Stop the old supervisor and remove its old project containers using the previous release before installing this version. New releases will not adopt or delete unlabeled legacy containers. The default image/container names now include a path hash. Existing config with `parallel_candidates>1`, non-default mount paths or `extra_run_args` must be adjusted explicitly. Existing runtime home/settings and research history are preserved unless you explicitly reset them.

## Verification

Tests cover statistical acceptance, bundled runtime paths, supervisor lock/atomic state and ownership checks. Actual Docker, Claude authentication, resource limits and long-running behavior require integration tests with a real worker. Do not claim those are validated solely because unit tests pass.
