#!/bin/sh
# Start one worker supervisor in the current container. No host lifecycle operations.
set -eu
mkdir -p "$(dirname "$OPTLOOP_WORKER_PIDFILE")" "$(dirname "$OPTLOOP_WORKER_LOGFILE")"
if [ -s "$OPTLOOP_WORKER_PIDFILE" ]; then
  OLD_PID="$(cat "$OPTLOOP_WORKER_PIDFILE" 2>/dev/null || true)"
  if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null; then
    echo "already:$OLD_PID"
    exit 0
  fi
fi
(
  set +e
  export CLAUDE_PROJECT_DIR=/workspace
  HAS_PROMPT=0
  HAS_SKIP=0
  if command -v "$OPTLOOP_CLAUDE_COMMAND" >/dev/null 2>&1; then
    if "$OPTLOOP_CLAUDE_COMMAND" --help 2>/dev/null | grep -q -- ' -p'; then HAS_PROMPT=1; fi
    if "$OPTLOOP_CLAUDE_COMMAND" --help 2>/dev/null | grep -q -- '--dangerously-skip-permissions'; then HAS_SKIP=1; fi
  fi
  PAUSED=0
  while true; do
    TS="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    if python3 "$HOME/.claude/skills/optloop-core/scripts/research_context.py" --pause-check; then
      if [ "$PAUSED" -eq 0 ]; then echo "[$TS] research_paused container=$OPTLOOP_WORKER_CONTAINER" >>"$OPTLOOP_WORKER_LOGFILE"; fi
      PAUSED=1
      sleep 15
      continue
    fi
    PAUSED=0
    AUTH_READY=0
    if [ -n "${ANTHROPIC_AUTH_TOKEN:-}${ANTHROPIC_API_KEY:-}" ]; then AUTH_READY=1; fi
    if [ "$AUTH_READY" -ne 1 ] && [ -f "$HOME/.claude/settings.json" ] && grep -qiE 'anthropic[_-]*auth[_-]*token' "$HOME/.claude/settings.json" 2>/dev/null; then AUTH_READY=1; fi
    if [ "$AUTH_READY" -ne 1 ]; then
      for AUTH_DIR in "$HOME/.claude" "$HOME/.config/claude" "$HOME/.config/claude-code" "$HOME/.config/@anthropic-ai/claude-code"; do
        if [ -d "$AUTH_DIR" ] && find "$AUTH_DIR" -maxdepth 4 -type f \( -name '*auth*.json' -o -name '*credential*.json' -o -name '*token*.json' \) | grep -q .; then
          AUTH_READY=1
          break
        fi
      done
    fi
    if [ "$AUTH_READY" -ne 1 ]; then
      if [ "$OPTLOOP_AUTH_PRECHECK_MODE" = "strict" ]; then
        echo "[$TS] auth_missing container=$OPTLOOP_WORKER_CONTAINER hint='credentials unavailable; strict precheck blocks execution'" >>"$OPTLOOP_WORKER_LOGFILE"
        sleep 60
        continue
      fi
      if [ "$OPTLOOP_AUTH_PRECHECK_MODE" = "warn" ]; then
        echo "[$TS] auth_precheck_unmet container=$OPTLOOP_WORKER_CONTAINER hint='proceeding without hard auth precheck'" >>"$OPTLOOP_WORKER_LOGFILE"
      fi
    fi
    if ! command -v "$OPTLOOP_CLAUDE_COMMAND" >/dev/null 2>&1; then
      echo "[$TS] missing_claude_command container=$OPTLOOP_WORKER_CONTAINER cmd=$OPTLOOP_CLAUDE_COMMAND" >>"$OPTLOOP_WORKER_LOGFILE"
      sleep 30
      continue
    fi
    if [ "$HAS_PROMPT" -ne 1 ]; then
      echo "[$TS] claude_prompt_mode_unsupported container=$OPTLOOP_WORKER_CONTAINER" >>"$OPTLOOP_WORKER_LOGFILE"
      sleep 30
      continue
    fi
    PROMPT_TEXT="$(cat "$OPTLOOP_PROMPT_FILE" 2>/dev/null || true)"
    if [ -z "$PROMPT_TEXT" ]; then PROMPT_TEXT='Continue repository optimization in /workspace using durable state under .optloop-runtime.'; fi
    echo "[$TS] cycle_start container=$OPTLOOP_WORKER_CONTAINER" >>"$OPTLOOP_WORKER_LOGFILE"
    if [ "$OPTLOOP_CLAUDE_SKIP_PERMISSIONS" = "1" ] && [ "$HAS_SKIP" -eq 1 ]; then
      "$OPTLOOP_CLAUDE_COMMAND" --dangerously-skip-permissions -p "$PROMPT_TEXT" >>"$OPTLOOP_WORKER_LOGFILE" 2>&1
      RC="$?"
    else
      "$OPTLOOP_CLAUDE_COMMAND" -p "$PROMPT_TEXT" >>"$OPTLOOP_WORKER_LOGFILE" 2>&1
      RC="$?"
    fi
    TS_END="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "[$TS_END] cycle_end container=$OPTLOOP_WORKER_CONTAINER exit_code=$RC" >>"$OPTLOOP_WORKER_LOGFILE"
    if [ "$RC" -ne 0 ] && tail -n 80 "$OPTLOOP_WORKER_LOGFILE" | grep -qi 'not logged in'; then
      echo "[$TS_END] auth_required container=$OPTLOOP_WORKER_CONTAINER hint='provide credentials required by current model provider or run /login'" >>"$OPTLOOP_WORKER_LOGFILE"
      sleep 60
      continue
    fi
    sleep "$OPTLOOP_CLAUDE_RESTART_DELAY_SEC"
  done
) >/dev/null 2>&1 &
NEW_PID="$!"
echo "$NEW_PID" > "$OPTLOOP_WORKER_PIDFILE"
echo "started:$NEW_PID"
