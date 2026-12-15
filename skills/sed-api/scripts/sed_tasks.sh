#!/usr/bin/env bash
# sed_tasks.sh — СЭД задачи через ListViewDataJSON API
# Usage: sed_tasks.sh [tab|active|done|all|overdue|new|tt33|tt41|tt24]

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
exec python3 "$SCRIPT_DIR/sed_tasks.py" "$@"
