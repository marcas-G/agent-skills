"""Worker runtime assets and explicitly configured authentication."""
from __future__ import annotations

from optloop_adapters import agent_name, agent_home, env_names
import filecmp
import json
import os
from pathlib import Path
import shutil
from typing import Any, Dict, Optional

from optloop_config import (
    RUNTIME_TEMPLATE_DIR,
    RESEARCH_TEMPLATE_DIR,
    OptLoopError,
    state_paths,
    write_json,
    load_config,
)


def sync_tree_overlay(src: Path, dst: Path) -> None:
    if not src.exists():
        return
    dst.mkdir(parents=True, exist_ok=True)
    for item in src.iterdir():
        if item.name == "__pycache__" or item.suffix == ".pyc":
            continue
        target = dst / item.name
        if item.is_dir():
            sync_tree_overlay(item, target)
        else:
            if not target.exists() or not filecmp.cmp(item, target, shallow=False):
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, target)


def copy_user_settings_into_runtime(repo: Path, cfg: Optional[Dict[str, Any]] = None, overwrite: bool = False) -> None:
    paths = state_paths(repo)

    user_settings = resolve_settings_host_path(cfg)
    if user_settings is None:
        return
    runtime_settings = paths["runtime_claude_dir"] / "settings.json"

    runtime_settings.parent.mkdir(parents=True, exist_ok=True)

    if runtime_settings.exists() and not overwrite:
        return

    shutil.copy2(user_settings, runtime_settings)


def detect_host_claude_settings_path() -> Optional[Path]:
    env_path = os.environ.get("CLAUDE_SETTINGS_PATH", "").strip()
    if env_path:
        candidate = Path(env_path).expanduser()
        if candidate.exists() and candidate.is_file():
            return candidate.resolve()

    homes: list[Path] = [Path.home()]
    env_home = os.environ.get("HOME", "").strip()
    if env_home:
        candidate_home = Path(env_home).expanduser()
        if candidate_home not in homes:
            homes.append(candidate_home)

    for home in homes:
        candidates = [
            home / ".claude" / "settings.json",
            home / ".claude" / "setting.json",
        ]
        for candidate in candidates:
            if candidate.exists() and candidate.is_file():
                return candidate.resolve()
    return None


def configured_settings_path_candidates(raw_path: str) -> list[Path]:
    raw = str(raw_path).strip()
    if not raw:
        return []

    variants: list[str] = [raw]
    slash_fixed = raw.replace("\\", "/")
    if slash_fixed not in variants:
        variants.append(slash_fixed)

    if slash_fixed.startswith("home/"):
        prefixed = f"/{slash_fixed}"
        if prefixed not in variants:
            variants.append(prefixed)

    candidates: list[Path] = []
    seen: set[str] = set()
    for item in variants:
        try:
            p = Path(item).expanduser()
        except Exception:
            continue
        key = str(p)
        if key in seen:
            continue
        seen.add(key)
        candidates.append(p)
    return candidates


def resolve_settings_host_path(cfg: Optional[Dict[str, Any]] = None) -> Optional[Path]:
    if cfg is not None:
        execution = cfg.get("execution", {})
        configured = str(execution.get("settings_host_path", "")).strip()
        if configured:
            for candidate in configured_settings_path_candidates(configured):
                if candidate.exists() and candidate.is_file():
                    return candidate.resolve()
    return detect_host_claude_settings_path()


def resolve_host_claude_dir(cfg: Optional[Dict[str, Any]] = None) -> Optional[Path]:
    candidates: list[Path] = []
    settings = resolve_settings_host_path(cfg)
    if settings is not None:
        candidates.append(settings.parent)

    homes: list[Path] = [Path.home()]
    env_home = os.environ.get("HOME", "").strip()
    if env_home:
        env_home_path = Path(env_home).expanduser()
        if env_home_path not in homes:
            homes.append(env_home_path)
    for home in homes:
        candidates.append(home / ".claude")

    seen: set[str] = set()
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
        except Exception:
            continue
        key = str(resolved)
        if key in seen:
            continue
        seen.add(key)
        if resolved.exists() and resolved.is_dir():
            return resolved
    return None


def load_settings_json(settings_path: Optional[Path]) -> Any:
    if settings_path is None:
        return None
    try:
        return json.loads(settings_path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return None


def extract_settings_env_values(settings_path: Optional[Path]) -> Dict[str, str]:
    data = load_settings_json(settings_path)
    if not isinstance(data, dict):
        return {}
    env_block = data.get("env")
    if not isinstance(env_block, dict):
        return {}

    values: Dict[str, str] = {}
    for k, v in env_block.items():
        name = str(k).strip()
        if not name:
            continue
        if isinstance(v, str):
            value = v.strip()
        elif isinstance(v, (int, float, bool)):
            value = str(v).strip()
        else:
            continue
        if not value:
            continue
        values[name] = value
    return values


def _extract_setting_value_by_keys(
    data: Any,
    env_keys: list[str],
    normalized_keys: set[str],
    exact_upper_keys: set[str],
) -> Optional[str]:
    if isinstance(data, dict):
        env_block = data.get("env")
        if isinstance(env_block, dict):
            for env_key in env_keys:
                value = env_block.get(env_key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
                if isinstance(value, (int, float, bool)):
                    text = str(value).strip()
                    if text:
                        return text
        for k, v in data.items():
            key_text = str(k).strip()
            key_norm = key_text.replace("-", "_").lower()
            if key_norm in normalized_keys or key_text.upper() in exact_upper_keys:
                if isinstance(v, str) and v.strip():
                    return v.strip()
                if isinstance(v, (int, float, bool)):
                    text = str(v).strip()
                    if text:
                        return text
            found = _extract_setting_value_by_keys(v, env_keys, normalized_keys, exact_upper_keys)
            if found:
                return found
        return None
    if isinstance(data, list):
        for item in data:
            found = _extract_setting_value_by_keys(item, env_keys, normalized_keys, exact_upper_keys)
            if found:
                return found
    return None


def extract_anthropic_auth_token_from_settings(settings_path: Optional[Path]) -> Optional[str]:
    data = load_settings_json(settings_path)
    return _extract_setting_value_by_keys(
        data,
        env_keys=["ANTHROPIC_AUTH_TOKEN", "anthropic_auth_token"],
        normalized_keys={"anthropic_auth_token", "anthropicauthtoken"},
        exact_upper_keys={"ANTHROPIC_AUTH_TOKEN"},
    )


def detect_host_auth_artifacts() -> list[Path]:
    home = Path.home()
    explicit = [
        home / ".claude" / ".credentials.json",
        home / ".claude" / "credentials.json",
        home / ".claude" / "auth.json",
        home / ".config" / "claude" / "auth.json",
        home / ".config" / "claude" / "credentials.json",
        home / ".config" / "claude-code" / "auth.json",
        home / ".config" / "claude-code" / "credentials.json",
        home / ".config" / "@anthropic-ai" / "claude-code" / "auth.json",
        home / ".config" / "@anthropic-ai" / "claude-code" / "credentials.json",
    ]

    candidate_dirs = [
        home / ".claude",
        home / ".config" / "claude",
        home / ".config" / "claude-code",
        home / ".config" / "@anthropic-ai" / "claude-code",
    ]
    patterns = [".credentials.json", "credentials.json", "auth.json"]

    seen: set[str] = set()
    found: list[Path] = []

    def add(path: Path) -> None:
        try:
            resolved = path.resolve()
        except Exception:
            return
        key = str(resolved)
        if key in seen:
            return
        if not resolved.exists() or not resolved.is_file():
            return
        seen.add(key)
        found.append(resolved)

    for path in explicit:
        add(path)

    for base in candidate_dirs:
        if not base.exists() or not base.is_dir():
            continue
        for pattern in patterns:
            for path in sorted(base.glob(pattern)):
                add(path)

    return sorted(found, key=lambda p: str(p))


def detect_host_claude_auth_files() -> Dict[str, Path]:
    home = Path.home()
    files: Dict[str, Path] = {}
    for path in detect_host_auth_artifacts():
        key = path.name
        try:
            rel = path.relative_to(home)
            key = str(rel)
        except Exception:
            key = path.name
        files[key] = path
    return files


def copy_user_auth_into_runtime(repo: Path, overwrite: bool = False) -> None:
    paths = state_paths(repo)
    auth_files = detect_host_auth_artifacts()
    if not auth_files:
        return

    host_home = Path.home().resolve()
    runtime_home = paths["runtime_home"]
    runtime_claude_dir = paths["runtime_claude_dir"]
    runtime_claude_dir.mkdir(parents=True, exist_ok=True)
    runtime_home.mkdir(parents=True, exist_ok=True)

    for source in auth_files:
        copied = False
        try:
            rel = source.relative_to(host_home)
            target = runtime_home / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            if overwrite or not target.exists():
                shutil.copy2(source, target)
            copied = True
        except Exception:
            copied = False

        # Compatibility fallback: keep common auth filenames in $HOME/.claude/.
        basename = source.name
        if basename in {".credentials.json", "credentials.json", "auth.json"}:
            fallback = runtime_claude_dir / basename
            if overwrite or not fallback.exists():
                shutil.copy2(source, fallback)
            copied = True

        if not copied:
            fallback_generic = runtime_claude_dir / basename
            if overwrite or not fallback_generic.exists():
                shutil.copy2(source, fallback_generic)


def ensure_runtime_pack(repo: Path, cfg: Optional[Dict[str, Any]] = None) -> None:
    cfg = cfg or load_config(repo)
    home = agent_home(repo, cfg)
    shared = home / ".optloop"
    sync_tree_overlay(RESEARCH_TEMPLATE_DIR, shared)
    if agent_name(cfg) != "claude":
        return
    native = home / ".claude"
    native.mkdir(parents=True, exist_ok=True)
    for item in RUNTIME_TEMPLATE_DIR.iterdir():
        if item.name == "settings.json" and (native / item.name).exists():
            continue
        if item.is_dir():
            sync_tree_overlay(item, native / item.name)
        else:
            shutil.copy2(item, native / item.name)
    # Native discovery is a distribution copy; shared research files have one source.
    sync_tree_overlay(RESEARCH_TEMPLATE_DIR / "skills", native / "skills")
    shutil.copy2(RESEARCH_TEMPLATE_DIR / "instructions.md", native / "CLAUDE.md")
    runtime_cfg = cfg["runtime"]
    if runtime_cfg.get("copy_user_settings", False):
        copy_user_settings_into_runtime(repo, cfg=cfg,
                                        overwrite=runtime_cfg.get("overwrite_user_settings", True))
    settings_path = native / "settings.json"
    settings = json.loads(settings_path.read_text(encoding="utf-8"))
    if not isinstance(settings, dict):
        raise OptLoopError(f"Invalid worker settings: {settings_path}")
    bundled_hooks = json.loads((RUNTIME_TEMPLATE_DIR / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    settings["hooks"] = bundled_hooks["hooks"]
    write_json(settings_path, settings)
    if runtime_cfg.get("copy_user_auth", False):
        copy_user_auth_into_runtime(repo, overwrite=runtime_cfg.get("overwrite_user_auth", False))


def passthrough_env_values(cfg: Dict[str, Any]) -> Dict[str, str]:
    settings_path = resolve_settings_host_path(cfg) if agent_name(cfg) == "claude" else None
    settings_auth_token = extract_anthropic_auth_token_from_settings(settings_path)
    settings_env_values = extract_settings_env_values(settings_path)
    values: Dict[str, str] = {}
    for key in env_names(cfg):
        name = str(key).strip()
        if not name:
            continue
        value = os.environ.get(name)
        if value:
            values[name] = value
            continue
        if name in settings_env_values and settings_env_values[name]:
            values[name] = settings_env_values[name]
            continue
        if name == "ANTHROPIC_AUTH_TOKEN" and settings_auth_token:
            values[name] = settings_auth_token
    return values


def passthrough_env_presence(cfg: Dict[str, Any]) -> Dict[str, bool]:
    presence: Dict[str, bool] = {}
    values = passthrough_env_values(cfg)
    for key in env_names(cfg):
        name = str(key).strip()
        if not name:
            continue
        presence[name] = name in values and bool(values[name])
    return presence


def passthrough_env_sources(cfg: Dict[str, Any]) -> Dict[str, str]:
    settings_path = resolve_settings_host_path(cfg) if agent_name(cfg) == "claude" else None
    settings_auth_token = extract_anthropic_auth_token_from_settings(settings_path)
    settings_env_values = extract_settings_env_values(settings_path)
    sources: Dict[str, str] = {}
    for key in env_names(cfg):
        name = str(key).strip()
        if not name:
            continue
        if os.environ.get(name):
            sources[name] = "environment"
            continue
        if name in settings_env_values and settings_env_values[name]:
            sources[name] = "settings_env"
            continue
        if name == "ANTHROPIC_AUTH_TOKEN" and settings_auth_token:
            sources[name] = "settings_file"
            continue
        sources[name] = "missing"
    return sources
