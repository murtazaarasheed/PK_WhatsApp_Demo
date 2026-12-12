#!/bin/bash
# Continuous Pakistan demo builder (plan §7.4). Started by launchd at 02:00 and every 6 hours, or from the dashboard.
cd "$(dirname "$0")" || exit 1
mkdir -p logs
if pgrep -f "pk_pipeline run" >/dev/null; then exit 0; fi  # already running
CAF=""
if command -v caffeinate >/dev/null; then CAF="caffeinate -i"; fi
# claude -p must never see an API key: Pro login only (plan §7.5). builder.py strips them again on every call.
exec env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN -u ANTHROPIC_BASE_URL -u CLAUDE_CODE_USE_BEDROCK \
  -u CLAUDE_CODE_USE_VERTEX $CAF "${PYTHON:-python3}" -m pk_pipeline run >> "logs/pk-run-$(date +%F).log" 2>&1
