#!/usr/bin/env python3
"""Единый конфиг СЭД: читает .env из корня проекта sed-assistant (или os.environ).

Проект: sed-assistant. Секреты НЕ хранятся в коде: SED_USER / SED_PASS / SED_USER_ID,
OSTROVA_DB_PASS задаются в .env (см. .env.example в корне репозитория).

Поиск .env: $SED_ASSISTANT_ENV, затем корень проекта (два уровня вверх от lib/ или scripts/),
затем ~/workspace/sed-assistant/.env.
"""
import os
from pathlib import Path


def _load_env_file():
    cands = []
    if os.environ.get("SED_ASSISTANT_ENV"):
        cands.append(Path(os.environ["SED_ASSISTANT_ENV"]))
    here = Path(__file__).resolve()
    for parent in here.parents:
        cands.append(parent / ".env")
        if (parent / ".env.example").exists() or (parent / "skills").is_dir():
            break
    cands.append(Path.home() / "workspace" / "sed-assistant" / ".env")
    for p in cands:
        if p.is_file():
            for line in p.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
            return p
    return None


ENV_FILE = _load_env_file()

SED_USER = os.environ.get("SED_USER", "")
SED_PASS = os.environ.get("SED_PASS", "")
SED_USER_ID = os.environ.get("SED_USER_ID", "")
OSTROVA_DB_PASS = os.environ.get("OSTROVA_DB_PASS", "")
SED_CACHE_DIR = os.environ.get("SED_CACHE_DIR", str(Path.home() / "workspace" / "sed"))
