#!/usr/bin/env python3
"""Дайджест всех активных задач СЭД из локального кэша — без API-запросов.

Читает ~/workspace/sed/active/*.md и печатает JSON: рег.№, срок, тип, тема,
от кого, поручение, содержание (усечённое), вложения, ссылка на карточку.
Сортировка по сроку (без срока — в конце).

Использование:
  python3 sed_digest.py                          # все активные
  python3 sed_digest.py --skip "3.27-Вн-269/26"  # исключить рег.№ (через запятую)
  python3 sed_digest.py --chars 800              # лимит символов содержания (def 1500)

Пустой «content» или флаг pdf_text_missing=true = PDF-текст не извлечён при
sync (см. SKILL.md, pitfall про pymupdf) — дозаполняй локально из
~/workspace/sed/files/<reg_num_slug>/, НЕ делая refresh по API.
"""
import argparse
import glob
import json
import os
import re

try:
    from sed_config import SED_CACHE_DIR
except ImportError:
    import sys as _sys
    _sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from sed_config import SED_CACHE_DIR
ACTIVE_DIR = os.path.join(SED_CACHE_DIR, 'active')
BASE = 'https://sed.admsakhalin.ru/RM-User/_layouts/15/Eos/personaltransfer.ashx'


def frontmatter(text):
    try:
        block = text.split('---')[1]
    except IndexError:
        return {}
    out = {}
    for key, val in re.findall(r'^(\w+):\s*"?([^"\n]+)"?\s*$', block, re.M):
        out[key.strip()] = val.strip()
    return out


def section(text, name):
    """Возвращает (имя_источника_в_скобках, тело) секции '### Имя' или ('', '')."""
    m = re.search(r'### ' + name + r'\s*(?:\(([^)]*)\))?\n(.*?)(?=### |\Z)', text, re.S)
    if not m:
        return '', ''
    return (m.group(1) or ''), re.sub(r'[ \t]+', ' ', m.group(2))


def field(block, name):
    """Первое значение из '**Имя:** ...' (обрезает списки исполнителей через ',#')."""
    m = re.search(r'\*\*' + name + r':\*\*\s*([^\n]+)', block)
    if not m:
        return ''
    return m.group(1).strip().split(',#')[0].strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--skip', default='', help='рег.№ через запятую — исключить')
    ap.add_argument('--chars', type=int, default=1500)
    args = ap.parse_args()
    skip = {s.strip() for s in args.skip.split(',') if s.strip()}

    rows = []
    for path in sorted(glob.glob(os.path.join(ACTIVE_DIR, '*.md'))):
        with open(path, encoding='utf-8') as f:
            text = f.read()
        fm = frontmatter(text)
        reg = fm.get('reg_num', '')
        if reg in skip:
            continue
        doc_block, _ = section(text, 'Документ')
        src, content = section(text, 'Содержание')
        _, por = section(text, 'Поручение')
        guid = fm.get('guid', '')
        rows.append({
            'reg': reg,
            'due': fm.get('due_date', ''),
            'type': fm.get('task_type', ''),
            'title': fm.get('title', ''),
            'guid': guid,
            'synced_at': fm.get('synced_at', ''),
            'ot_kogo': field(doc_block, 'От кого'),
            'tema': field(doc_block, 'Тема'),
            'podpisal': field(doc_block, 'Подписал'),
            'poruchenie': re.sub(r'\s+', ' ', por).strip()[:300],
            'content': re.sub(r'\s+', ' ', content).strip()[:args.chars],
            'content_src': src,
            'pdf_text_missing': '[ERROR: pip install pymupdf]' in text,
            'attachments': re.findall(r'\[([^\]]+)\]\(https://viewer', text),
            'link': f'{BASE}?TaskId={guid}&Mode=Execute' if guid else '',
            'file': os.path.basename(path),
        })
    rows.sort(key=lambda r: (r['due'] == '', r['due']))
    print(json.dumps(rows, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
