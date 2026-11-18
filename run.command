#!/bin/bash
set -eu

project="$(cd -- "$(dirname -- "$0")" && pwd)"
workspace="$(cd -- "$project/../.." && pwd)"
python="$project/.venv/bin/python"

if [ ! -x "$python" ]; then
    python="$workspace/work/olx-runtime/bin/python"
fi
if [ ! -x "$python" ]; then
    printf '%s\n' "Сначала установи зависимости по инструкции в README.md." >&2
    exit 1
fi

if [ -d "$workspace/work/olx-huggingface/hub" ]; then
    export HF_HOME="${HF_HOME:-$workspace/work/olx-huggingface}"
    if [ "$#" -eq 0 ] && [ -f "$HF_HOME/hub/models--mlx-community--Qwen3-1.7B-4bit/refs/main" ]; then
        export HF_HUB_OFFLINE="${HF_HUB_OFFLINE:-1}"
    fi
fi
export PYTHONDONTWRITEBYTECODE=1

if [ "${1:-}" = "--terminal" ]; then
    shift
    exec "$python" "$project/bot.py" "$@"
fi
exec "$python" "$project/server.py" "$@"
