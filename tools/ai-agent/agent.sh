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
tools="Read,Grep,Glob"
allow="[]"
if [[ "$skill" == implement || "$skill" == revise ]]; then
    tools="$tools,Edit,Write"
    allow="$(printf '["Edit(/%s/repo/pv_inverter/**)","Edit(/%s/repo/pv-inverter*.yaml)","Edit(/%s/repo/docs/**)","Edit(/%s/repo/tests/**)"]' "$job" "$job" "$job" "$job")"
fi
claude -p "/$skill" \
    --model "$model" \
    --max-turns "$turns" \
    --tools "$tools" \
    --permission-mode dontAsk \
    --settings "{\"permissions\":{\"allow\":$allow,\"blockReadsOutsideWorkingDirectories\":true,\"blockWritesOutsideWorkingDirectories\":true}}" \
    --setting-sources project \
    --strict-mcp-config \
    --no-session-persistence \
    --output-format json \
    --json-schema "$schema" </dev/null >"$job/$skill.json"
