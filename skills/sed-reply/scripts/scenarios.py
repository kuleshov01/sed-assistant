#!/usr/bin/env python3
"""Загрузчик сценариев писем СЭД из templates/scenarios/*.json.

Сценарий = именованный профиль письма под тип задачи:
  раздел СЭД, подписант, исполнитель (+ФИО/телефон для бланка), бланк DOCX,
  маршрут согласования (этапы: пользователи, порядок sequential/parallel, дни).

Персональных дефолтов в коде нет: null в сценарии = взять из .env (SED_SIGNER/
SED_EXECUTOR*) или спросить пользователя; approval=null = маршрут согласования
уточнить у пользователя перед запуском. Файлы на "_" (напр. _example.json) — эталоны.

Формат:
  {"name": "...", "description": "...", "when": "...",
   "section": "mincifr", "signer": "Фамилия:логин"|null,
   "executor": "Фамилия:логин"|null, "executor_full": "..."|null,
   "executor_phone": "..."|null, "blank": "templates/blank-mincifr.docx",
   "approval": {"stages": [{"users": [{"surname": "...", "hint": "..."|null}],
                             "lock": "sequential"|"parallel", "days": 1}]} | null,
   "ask_before_create": ["..."], "notes": "..."}
"""
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve()
ROOTS = []
_env_root = os.environ.get("SED_ASSISTANT_ROOT") or os.environ.get("SED_SCENARIOS_DIR")
if _env_root:
    p = Path(_env_root).expanduser()
    ROOTS.append(p if p.name == "scenarios" else p / "templates" / "scenarios")
# идём вверх от файла скрипта до корня проекта (templates/scenarios + skills/ или .env.example)
for parent in [HERE.parent, *HERE.parents]:
    cand = parent / "templates" / "scenarios"
    if cand.is_dir() and ((parent / "skills").is_dir() or (parent / ".env.example").exists()):
        if cand not in ROOTS:
            ROOTS.append(cand)
        break
for cand in [Path.cwd() / "templates" / "scenarios",
             Path.home() / "workspace" / "sed-assistant" / "templates" / "scenarios"]:
    if cand.is_dir() and cand not in ROOTS:
        ROOTS.append(cand)


def list_scenarios():
    """Доступные сценарии: {имя: путь}. Файлы на "_" игнорируются."""
    out = {}
    for root in ROOTS:
        for p in sorted(root.glob("*.json")):
            if p.name.startswith("_"):
                continue
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                continue
            name = data.get("name") or p.stem
            out.setdefault(name, p)
    return out


def load_scenario(name):
    """Сценарий по имени (без .json) или None, если не найден."""
    name = name.removesuffix(".json")
    for root in ROOTS:
        p = root / f"{name}.json"
        if p.is_file():
            return json.loads(p.read_text(encoding="utf-8"))
    # поиск по полю "name" внутри файлов
    for nm, p in list_scenarios().items():
        if nm == name:
            return json.loads(p.read_text(encoding="utf-8"))
    return None


def describe(name, data):
    """Человекочитаемая сводка сценария для сухого прогона."""
    lines = [f"Сценарий: {name} — {data.get('description','')}",
             f"  Когда: {data.get('when','')}",
             f"  Раздел: {data.get('section','?')} | Бланк: {data.get('blank','?')}"]
    lines.append(f"  Подписант: {data.get('signer') or 'уточнить (.env SED_SIGNER или вручную)'}"
                 f" | Исполнитель: {data.get('executor') or 'уточнить (.env SED_EXECUTOR или вручную)'}")
    ap = data.get("approval")
    if not ap:
        lines.append("  Согласование: маршрут не задан — уточнить у пользователя")
    else:
        for i, st in enumerate(ap.get("stages", []), 1):
            users = ", ".join(u.get("surname", "?") + (f" [{u['hint']}]" if u.get("hint") else "")
                              for u in st.get("users", []))
            lines.append(f"  Этап {i}: {users} | {st.get('lock','sequential')} | {st.get('days','?')} дн.")
    ask = data.get("ask_before_create") or []
    if ask:
        lines.append("  Уточнить перед созданием: " + "; ".join(ask))
    return "\n".join(lines)
