#!/bin/bash
set -euo pipefail

skill="$1"
model="$2"
turns="$3"

CLAUDE_CODE_OAUTH_TOKEN="$(cat /run/secrets/claude_token)"
export CLAUDE_CODE_OAUTH_TOKEN
schema="$(python -c 'import json,sys; print(json.dumps(json.load(open("/opt/ai-agent/schemas.json"))[sys.argv[1]]))' "$skill")"
job="${AGENT_JOB:-/job}"
cd "$job/repo"
claude -p "/$skill" \
    --model "$model" \
    --max-turns "$turns" \
    --tools "Read,Grep,Glob" \
    --permission-mode dontAsk \
    --settings '{"permissions":{"blockReadsOutsideWorkingDirectories":true,"blockWritesOutsideWorkingDirectories":true}}' \
    --setting-sources project \
    --strict-mcp-config \
    --no-session-persistence \
    --output-format json \
    --json-schema "$schema" </dev/null >"$job/$skill.json"
