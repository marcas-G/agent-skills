# OptLoop

Version: 0.5.1 (cross-platform package distribution)

OptLoop keeps a selected Docker-hosted agent CLI running across bounded research sessions. The outer Python supervisor owns process and container lifecycle; the worker owns research decisions, experiments, evidence and handoffs. It is not a promise that every attempt improves the project.

## Quick start

Install the complete package using one of the host installation options below, or use the plugin's `bin/optloop` directly in a target Git repository. Requires Linux, macOS or WSL, Python 3.9+, Bash, Docker and valid credentials for the selected agent.

```bash
optloop agent codex           # choose claude, codex, gemini, or opencode; default claude
optloop init                  # prepare/validate configuration and runtime assets
optloop goal "Reduce request latency without changing output semantics"
optloop launch                # detached supervisor; initialization may still be pending
optloop status
optloop logs latest
optloop stop
```

`optloop start` runs the supervisor in the foreground. The native `optloop-start-loop` control skill invokes the detached launcher. Skill identifiers now match their directory names; older short Claude slash-command names may change after updating. `doctor` is diagnostic, not an initializer. `reset` clears outer supervisor state, logs and copied runtime home after stopping, but preserves `.optloop-runtime/` research evidence and does not reset Git.

## Host installation

The host controls the supervisor; the worker runs the selected agent inside Docker. They need not be the same platform. Install the entire OptLoop package, not individual control skills.

- Claude Code: `/plugin marketplace add marcas-G/shim`, then `/plugin install optloop@shim`.
- Codex: `codex plugin marketplace add marcas-G/shim`, then install OptLoop in a supported local plugin interface.
- Gemini CLI: clone Shim, then `gemini extensions install ./shim/plugins/optloop`.
- Other local agents: use the complete checkout and `bash /absolute/path/to/shim/plugins/optloop/bin/optloop`. To use the short command in a terminal, add the complete package's `bin/` directory to PATH. Do not copy only the launcher.

Native control skills resolve the package root by walking up from their installed SKILL.md path, not from the target project's path. If the package is missing, report the missing dependency rather than downloading or launching anything automatically.

## Agent platforms

| Runtime | Non-interactive interface | Typical environment credentials |
|---|---|---|
| Claude Code | `claude -p` | `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` |
| Codex CLI | `codex exec` (prompt via stdin) | `OPENAI_API_KEY` or `CODEX_API_KEY` |
| Gemini CLI | `gemini -p` | `GEMINI_API_KEY` or `GOOGLE_API_KEY` |
| OpenCode v2 | `opencode run --standalone` | Provider-specific API keys |

Set `optloop agent NAME` while stopped. With no argument it shows the selection. The default Dockerfile installs only the selected CLI. Its image label records the selected runtime and switching the agent invalidates the default-image cache. Set `execution.image` to an existing custom image if needed; ensure that image contains the selected executable and required utilities.

The portable research instructions, skills, statistical tools and handoff state are shared by every platform. Claude Code retains its native plugin, skills and optional subagent definitions; other worker CLIs use the common research prompt and tools. Codex and Gemini also have native host installation manifests. OpenCode uses the standalone host CLI. Native subagent mapping for non-Claude runtimes is not implemented. These are CLI adapters, not API-provider wrappers.

Configuration in `.optloop/config.json`:

- `execution.agent`: selected runtime.
- `execution.agent_command`: optional single executable path/name (not a shell command).
- `execution.agent_model`: optional platform-specific model ID.
- `execution.agent_allow_full_access`: explicitly opt in to the platform's unattended broad-permission mode when using a trusted disposable workspace. New non-Claude runtimes default to narrower permissions (Codex workspace-write, Gemini auto-edit, OpenCode native permission policy). Claude retains its legacy permission default for compatibility. Do not assume all operations are allowed by the narrower mode, especially in nested Docker sandboxes. Full-access modes weaken the agent's internal safeguards; Docker is not a complete boundary for untrusted code.
- `execution.passthrough_env`: null uses the selected adapter's default credential/environment allowlist; an explicit list overrides it. API credentials must be set by the operator. Non-Claude platforms do not automatically copy host auth/config files.
- `execution.agent_prompt`, `execution.agent_restart_delay_sec`, `execution.auto_start_agent`: platform-neutral settings; legacy `claude_*` keys remain fallback settings.

Switching platforms resets the executable/model/permission overrides and the credential allowlist to defaults for the new selection, but preserves the objective and research evidence. Custom image settings remain unchanged. Separate persistent homes are used for each runtime; inactive homes are masked within the broad workspace mount. This limits accidental cross-platform credential exposure but does not make a hostile workspace safe. Manually provision platform-native authentication or configuration in the selected worker home if necessary. Review `optloop doctor` and `optloop status` for the current selection. Authentication prechecks are heuristics; the CLI itself decides whether credentials work.

References: [Claude Code CLI](https://code.claude.com/docs/en/cli-reference), [Codex non-interactive mode](https://developers.openai.com/codex/noninteractive), [Gemini headless mode](https://geminicli.com/docs/cli/headless/), [OpenCode CLI](https://opencode.ai/docs/cli/commands).

## Supervisor architecture

`scripts/optloop.py` is the CLI entrypoint. The host implementation is split into configuration/paths (`optloop_config.py`), runtime assets/authentication (`optloop_auth.py`), Docker ownership and workers (`optloop_docker.py`), observation/history (`optloop_observation.py`), and lifecycle commands (`optloop_supervisor.py`). The provider-neutral worker loop is `runtime/research/worker_loop.py`. `scripts/optloop_adapters.py` maps platform-specific argv, credential allowlists, and private-home paths. The worker passes the shared research instructions, objective and bounded historical context to every fresh session, without relying on vendor session IDs.

A non-root POSIX host defaults to its own numeric UID/GID for the container to keep bind mounts and private runtime files writable. Override with `execution.user` when necessary. Root hosts keep the image's default identity unless explicitly configured; prepare writable mounts for a non-root worker. Startup verifies access before launching the model. A custom image must support the configured user, Python, Bash/sh, Git and process utilities.

## Ownership and concurrency

One supervisor per repository is enforced by a POSIX advisory lock. Containers use a repository-path hash and an ownership label; cleanup requires that label and operates on the inspected container ID. Only the Python supervisor creates/removes containers. The image builder does not manage containers. Stop requests are cooperative: a 30-second lock wait can time out while a Docker command or image build is in progress. Never interpret a timeout as successful cleanup. Use status/logs and repeat stop if necessary.

**One writable research workspace, one worker.** Multiple containers previously shared the same Git tree and runtime state; this was not safe parallel candidate isolation. Set `loop.parallel_candidates=1`. Configurations requesting more fail explicitly. Real parallelism requires separate workspaces and state plus a single promotion authority, and is not yet implemented.

The host heartbeat count is not the number of optimization attempts. Actual accepted/rejected/active work comes from `.optloop-runtime/`. Full diagnostic snapshots are throttled by `loop.history_interval_sec` (default 300 seconds). Logs are still retained on disk; tail reads are bounded.

## Research objective

`optloop goal` shows the saved objective. `optloop goal "..."` updates it only while the supervisor is stopped; the goal is stored as `research.objective` in `.optloop/config.json` and included in every new worker session. Without an explicit goal, the worker must infer and record a provisional objective from repository evidence. A goal change does not erase research history; comparisons made under a different scope must be revalidated. Additional `execution.agent_prompt` text (legacy `execution.claude_prompt`) supplements rather than replaces the core handoff prompt.

### Research continuity and pause

The worker receives a compact read-only summary of recent attempt evidence on session start. Use `research_context.py --query 'term'` inside the worker to retrieve matching history. Original attempt records remain authoritative; no additional memory database is introduced.

The optional `comparison_protocol.py` tool fingerprints explicitly declared evaluation files and scope. Matching fingerprints do not establish that execution conditions or correctness are identical. The statistical gate supports independent or matched-pair bootstrap and relative or absolute improvement thresholds.

If the objective is achieved, continuing would be unsafe, or an operator decision is required, the coordinating worker may record the reason and set `stop_requested: true` in its durable research state. The worker then pauses between sessions rather than launching another model call. This is a cooperative session-boundary pause, not interruption of an active call. The supervisor and container remain available. To resume, run `optloop stop`, review the blocker/goal, then `optloop resume` and `optloop launch`. A normal stop or reset does not clear this durable research pause.

Bundled Claude subagents inherit the selected parent model. They are optional investigation and implementation helpers; only the coordinating worker owns accepted-state promotion.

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
    "agent": "codex",
    "auto_start_agent": true,
    "agent_command": "",
    "agent_model": "",
    "agent_allow_full_access": false,
    "auth_precheck_mode": "warn",
    "agent_restart_delay_sec": 15,
    "passthrough_env": null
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

Tests cover statistical acceptance, bundled runtime paths, supervisor lock/atomic state and ownership checks. CI includes adapter contract tests, real Docker lifecycle tests using fake CLIs for all four platforms (no model calls), and independent jobs that build each selected real CLI image and inspect its CLI. Authenticated model execution, tool permissions, long-duration behavior and research effectiveness require separate live tests. Do not infer those results from credential-free checks.
