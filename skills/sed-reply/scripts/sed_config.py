#!/usr/bin/env python3
"""Единый конфиг СЭД: читает .env из корня проекта sed-assistant (или os.environ).

Проект: sed-assistant. Секреты НЕ хранятся в коде.

Позиционирование:
  SED_USER / SED_PASS — NTLM-учётка СЭД (обязательны). Фамилия/имя для поиска
  пользователей в FieldsService берутся из логина автоматически (см. sed_tasks.myself):
  SED_USER_ID заполняется сам при первом живом вызове и кэшируется в ~/.sed-assistant/user.json.
  SED_SIGNER / SED_EXECUTOR / SED_EXECUTOR_FULL / SED_EXECUTOR_PHONE — дефолты
  персональных полей для писем (опции CLI их перекрывают).

Поиск .env: $SED_ASSISTANT_ENV, затем корень проекта (по маркерам .env.example или skills/),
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


def _env(name, default=""):
    return os.environ.get(name, default)


SED_USER = _env("SED_USER")
SED_PASS = _env("SED_PASS")
# ID пользователя в SharePoint/EOS: пусто = автораспознать по логину (sed_tasks.myself),
# результат кэшируется в ~/.sed-assistant/user.json. Ручной SED_USER_ID в .env перекрывает всё.
SED_USER_ID = _env("SED_USER_ID")
# Кэш писем/файлов. По умолчанию — папка sed рядом с проектом sed-assistant; иначе ~/workspace/sed.
_parents = Path(__file__).resolve().parents
_PROJECT_ROOT = _parents[1] if len(_parents) > 1 else Path.home()
_DEFAULT_CACHE = str(_PROJECT_ROOT / "sed") if (_PROJECT_ROOT / "skills").is_dir() else str(Path.home() / "workspace" / "sed")
SED_CACHE_DIR = _env("SED_CACHE_DIR", _DEFAULT_CACHE)
OSTROVA_DB_PASS = _env("OSTROVA_DB_PASS")

# Персональные значения для писем — ТОЛЬКО из .env или опций CLI/opts.json.
# Дефолтов с фамилиями в коде нет: пусто = скрипт попросит значение явно (require).
SED_SIGNER = _env("SED_SIGNER")              # "Фамилия:логин" подписанта
SED_EXECUTOR = _env("SED_EXECUTOR")          # "Фамилия:логин" исполнителя
SED_EXECUTOR_FULL = _env("SED_EXECUTOR_FULL")      # ФИО исполнителя для бланка
SED_EXECUTOR_PHONE = _env("SED_EXECUTOR_PHONE")    # телефон исполнителя для бланка
# Согласование (approve.py): "Фамилия|подсказка,Фамилия|подсказка" — подсказка опциональна.
SED_APPROVE_STAGE1 = _env("SED_APPROVE_STAGE1")
SED_APPROVE_STAGE2 = _env("SED_APPROVE_STAGE2")
SED_APPROVE_DAYS = _env("SED_APPROVE_DAYS", "1")
SED_APPROVE_LOCK = _env("SED_APPROVE_LOCK", "sequential")  # sequential | parallel


def require(name, value, hint=""):
    """Вернуть value или упасть с понятной подсказкой, где задать персональное значение."""
    if not value:
        raise SystemExit(f"Не задано {name}. Укажите в .env (см. .env.example) или опцией CLI/opts.json."
                         + (f" Подсказка: {hint}" if hint else ""))
    return value
