#!/usr/bin/env bash
# sed_tasks.sh — СЭД задачи через ListViewDataJSON API
# Usage: sed_tasks.sh [tab|sync|cached|show|refresh|active|done|all|overdue|new|whoami|...]
# Интерпретатор: первый, у которого есть requests-ntlm (SED_PYTHON перекрывает).
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PY="${SED_PYTHON:-}"
if [ -z "$PY" ]; then
  for cand in python3.14 python3.13 python3 python /usr/bin/python3; do
    if command -v "$cand" >/dev/null 2>&1 && "$cand" -c "import requests_ntlm" >/dev/null 2>&1; then PY="$cand"; break; fi
  done
fi
[ -z "$PY" ] && PY=python3
exec "$PY" "$SCRIPT_DIR/sed_tasks.py" "$@"
