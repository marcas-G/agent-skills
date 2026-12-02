"""Agent-specific invocation, environment and runtime paths.

The supervisor manages containers and durable research, not vendor sessions.
"""
from __future__ import annotations

from pathlib import Path

CLAUDE_ENV = (
    "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL",
    "API_TIMEOUT_MS", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL", "ANTHROPIC_DEFAULT_SONNET_MODEL",
    "ANTHROPIC_DEFAULT_OPUS_MODEL", "ANTHROPIC_MODEL",
)
PLATFORMS = {
    "claude": ("claude", "@anthropic-ai/claude-code", CLAUDE_ENV),
    "codex": ("codex", "@openai/codex", ("OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL")),
    "gemini": ("gemini", "@google/gemini-cli", ("GEMINI_API_KEY", "GOOGLE_API_KEY")),
    "opencode": ("opencode", "@opencode/cli", ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_GENERATIVE_AI_API_KEY", "OPENCODE_API_KEY")),
}


def agent_name(cfg):
    value = cfg["execution"].get("agent", "claude")
    if not isinstance(value, str) or value not in PLATFORMS:
        raise ValueError("execution.agent must be one of: " + ", ".join(PLATFORMS))
    return value


def env_names(cfg):
    configured = cfg["execution"].get("passthrough_env")
    if configured is None:
        return list(PLATFORMS[agent_name(cfg)][2])
    return configured


def agent_home(repo: Path, cfg):
    runtime = repo / ".optloop" / "runtime"
    name = agent_name(cfg)
    return runtime / "home" if name == "claude" else runtime / "homes" / name


def agent_command(cfg):
    execution = cfg["execution"]
    name = agent_name(cfg)
    override = execution.get("agent_command", "")
    if name == "claude" and not override:
        override = execution.get("claude_command", "")
    return override.strip() or PLATFORMS[name][0]


def allow_full_access(cfg):
    execution = cfg["execution"]
    explicit = execution.get("agent_allow_full_access")
    if explicit is None:
        return agent_name(cfg) == "claude" and execution.get("claude_skip_permissions", True)
    return explicit


def invocation(cfg):
    """Return an argv prefix; worker appends a single literal prompt argument.

    Codex uses stdin, avoiding command-line prompt expansion and limits.
    """
    name = agent_name(cfg)
    cmd = [agent_command(cfg)]
    model = cfg["execution"].get("agent_model", "").strip()
    full = allow_full_access(cfg)
    if name == "claude":
        if full:
            cmd.append("--dangerously-skip-permissions")
        if model:
            cmd += ["--model", model]
        return cmd + ["-p"], "argument"
    if name == "codex":
        cmd += ["exec"]
        if full:
            cmd += ["--dangerously-bypass-approvals-and-sandbox"]
        else:
            cmd += ["--sandbox", "workspace-write"]
        if model:
            cmd += ["--model", model]
        return cmd + ["-"], "stdin"
    if name == "gemini":
        cmd += ["--approval-mode", "yolo" if full else "auto_edit"]
        if model:
            cmd += ["--model", model]
        return cmd + ["-p"], "argument"
    cmd += ["run", "--standalone"]
    if full:
        cmd.append("--auto")
    if model:
        cmd += ["--model", model]
    return cmd, "argument"


def worker_spec(cfg, restart_delay, precheck):
    argv, prompt_mode = invocation(cfg)
    return {"agent": agent_name(cfg), "argv": argv, "prompt_mode": prompt_mode,
            "restart_delay": restart_delay, "auth_precheck": precheck,
            "credential_env": [key for key in env_names(cfg) if key.endswith(("_KEY", "_TOKEN"))]}
