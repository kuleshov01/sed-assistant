#!/usr/bin/env python3
"""sed_tasks.py — СЭД задачи через ListViewDataJSON API

Usage:
    sed_tasks.py [tab|sync|cached|show|refresh|active|done|all|overdue|new|detail]

tab      = вкладка «Активные» (StateId=100,101, дефолт) — живой запрос к СЭД
sync     = синхронизировать с локальным кэшем (new tasks → detail+tree → .md)
cached   = показать список задач из кэша (мгновенно, без API)
show N   = показать задачу из кэша по номеру или рег.№ (мгновенно)
refresh N = принудительно перезагрузить задачу в кэш
tabjson  = вкладка «Активные» как JSON
active   = DateCompleted IS NULL (в работе, НЕ через StateId!)
done     = DateCompleted IS NOT NULL (завершённые, НЕ через StateId!)
all      = все задачи (1-я страница)
overdue  = просроченные (представление)
new      = новые по категориям (7 запросов)
ttN      = фильтр по TaskTypeId=N
detail N = открыть карточку задачи N из tab (1-based), скачать вложения, извлечь текст
detail --id GUID = открыть по GUID
done <номер|рег№> "текст" [--date-fact DD.MM.YYYY HH:MM] = закрыть задачу (авто: ознакомление/поручение)
ack <номер|рег№> [--comment "текст"] = ознакомиться (TaskTypeId=40)
complete <номер|рег№> [--yes] "текст" [--date-fact DD.MM.YYYY HH:MM] = завершить поручение
"""

import sys
import os
import json
import re
import subprocess
import urllib.parse
import zipfile
import tempfile
from datetime import datetime, timedelta
import io
import contextlib
import shutil

try:
    import requests
    from requests_ntlm import HttpNtlmAuth
    import urllib3
    urllib3.disable_warnings()
    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False

try:
    import fitz  # PyMuPDF
    HAS_PYMUPDF = True
except ImportError:
    HAS_PYMUPDF = False

# --- Config ---
SITE_URL = "https://sed.admsakhalin.ru/RM-User"
WEB_ID = "4b825f18-e28c-4704-aec3-63b190081d51"
LIST_ID = "eacd2ab0-226d-4ffc-9052-22be599f530b"
VIEW_ID = "dee74081-4f6f-4f07-bf37-a194b8df3c38"
try:
    from sed_config import SED_USER as USER, SED_PASS as PASS, SED_USER_ID as _ENV_USER_ID, SED_CACHE_DIR as _CACHE_DIR_CFG
except ImportError:  # standalone запуск из другой папки
    import sys as _sys
    _sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from sed_config import SED_USER as USER, SED_PASS as PASS, SED_USER_ID as _ENV_USER_ID, SED_CACHE_DIR as _CACHE_DIR_CFG

# --- автоопределение ID текущего пользователя по логину/паролю ---
# SharePoint/EOS ID (SPUserID, напр. 17268) нужен для CAML-фильтров «мои задачи» и
# personaltransfer-ссылок. Получаем через FieldsService.SearchUsersForField по логину:
# фамилия берётся из логина (логин вида i.s.sidorov -> "Сидоров"), точное совпадение — по Description.
# Результат кэшируется в ~/.sed-assistant/user.json. Ручной SED_USER_ID в .env перекрывает авто.
_USER_ID_CACHE_FILE = os.path.join(os.path.expanduser("~"), ".sed-assistant", "user.json")
_myself_cache = {}


def _load_myself_cache():
    global _myself_cache
    if _myself_cache:
        return _myself_cache
    try:
        _myself_cache = json.load(open(_USER_ID_CACHE_FILE, encoding="utf-8"))
    except Exception:
        _myself_cache = {}
    return _myself_cache


def _save_myself_cache(data):
    global _myself_cache
    _myself_cache = dict(data)
    try:
        os.makedirs(os.path.dirname(_USER_ID_CACHE_FILE), exist_ok=True)
        json.dump(_myself_cache, open(_USER_ID_CACHE_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    except Exception:
        pass


def myself(force=False):
    """Текущий пользователь СЭД: {id, key, login, surname, source}.

    Источники по приоритету: SED_USER_ID из .env -> кэш ~/.sed-assistant/user.json ->
    живой SearchUsersForField по логину (фамилия из логина, напр. логин i.s.sidorov -> Сидоров).
    force=True — переспросить сервер. Бросает RuntimeError, если не нашлось.
    """
    if not force and _ENV_USER_ID:
        return {"id": str(_ENV_USER_ID), "key": "", "login": USER, "surname": "", "source": "env"}
    c = _load_myself_cache()
    if not force and c.get("id") and c.get("login") == USER.split("\\")[-1]:
        return c
    login = USER.split("\\")[-1].strip()
    surname = login.split(".")[-1].capitalize() if "." in login else login.capitalize()
    hits = search_users(surname, prefer_login=login)
    if not hits:
        hits = search_users(login, prefer_login=login)
    if not hits:
        raise RuntimeError(f"myself: пользователь {USER!r} не найден через SearchUsersForField "
                           f"(surname={surname!r}); задайте SED_USER_ID вручную в .env")
    e = hits[0]
    ed = e.get("EntityData") or {}
    uid = str(ed.get("SPUserID") or "")
    if not uid:
        raise RuntimeError(f"myself: у {USER!r} нет SPUserID в ответе SearchUsersForField: {e!r}")
    data = {"id": uid, "key": e.get("Key", ""), "login": login, "surname": surname, "source": "search"}
    _save_myself_cache(data)
    return data


def search_users(key, prefer_login=None, web=None, list_id=None, field_id=None, session=None):
    """SearchUsersForField на RM-User (web/list по умолчанию как в задачах).

    prefer_login — оставить только сущности, чей Description содержит логин.
    """
    s = session or _requests_session()
    payload = {
        "webId": web or WEB_ID, "listId": list_id or LIST_ID,
        "FieldId": field_id or "7e37b420-8357-4c38-9be0-7ede20ceb6cb",  # Executors
        "key": key, "InfoSearch": None, "docGroup": 4374, "userSearchMode": 0,
        "camlSearch": "", "camlSearchEmpty": "",
    }
    r = s.post(f"{SITE_URL}/_layouts/15/eos/FieldsService.asmx/SearchUsersForField", json=payload,
               headers={"Content-Type": "application/json; charset=UTF-8",
                        "X-Requested-With": "XMLHttpRequest", "Accept": "application/json"}, timeout=60)
    r.raise_for_status()
    out = r.json().get("d") or []
    if prefer_login:
        out = [e for e in out if prefer_login in (e.get("Description") or "")]
    return out


def user_id():
    """SPUserID текущего пользователя (авто по логину, кэш)."""
    return myself()["id"]
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
ENDPOINT = f"{SITE_URL}/_layouts/15/eos/ListViewDataJSON.ashx"
_last_card_html = None  # reused by _download_one_task to avoid double card fetch

TT_NAMES = {
    "24": "Согласование",
    "25": "Утверждение",
    "30": "Утверждение поручения",
    "33": "Исполнение поручения",
    "34": "Контроль исполнения",
    "40": "Ознакомление",
    "41": "Рассмотрение",
}


def curl_post(url, data=None):
    """POST с NTLM авторизацией."""
    cmd = [
        "curl", "-s", "--ntlm", "-u", f"{USER}:{PASS}",
        "-H", f"User-Agent: {UA}",
        "--connect-timeout", "30", "-m", "90", "-k",
    ]
    if data:
        cmd += ["-X", "POST", "-d", data]
    cmd.append(url)
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.stdout


def base_caml():
    """Базовый фильтр — только мои задачи."""
    return (
        "<Where>"
        "<And>"
        f"<Eq><FieldRef ID='8da94021-6f83-4bae-b955-280aea0fae12' />"
        f"<Value Type='Text'>0</Value></Eq>"
        f"<Eq><FieldRef ID='200eaffd-0522-4603-8284-1ddad1f00950' />"
        f"<Value Type='User'>{user_id()}</Value></Eq>"
        "</And>"
        "</Where>"
    )


def build_caml(state_id=None, task_type_id=None, open_only=False, closed_only=False):
    """Построить CAML запрос с фильтрами.
    open_only=True: задачи где DateCompleted IS NULL (надёжнее StateId=103)
    closed_only=True: задачи где DateCompleted IS NOT NULL (надёжнее StateId=104)
    ВАЖНО: StateId в индексе EOS не обновляется при закрытии!
    """
    conditions = []

    # Базовый фильтр (user + isTask)
    conditions.append(
        "<And>"
        f"<Eq><FieldRef ID='8da94021-6f83-4bae-b955-280aea0fae12' />"
        f"<Value Type='Text'>0</Value></Eq>"
        f"<Eq><FieldRef ID='200eaffd-0522-4603-8284-1ddad1f00950' />"
        f"<Value Type='User'>{user_id()}</Value></Eq>"
        "</And>"
    )

    if open_only:
        conditions.append(
            "<IsNull><FieldRef Name='DateCompleted' /></IsNull>"
        )
    elif closed_only:
        conditions.append(
            "<IsNotNull><FieldRef Name='DateCompleted' /></IsNotNull>"
        )
    elif state_id is not None:
        conditions.append(
            f"<Eq><FieldRef Name='StateId' />"
            f"<Value Type='Number'>{state_id}</Value></Eq>"
        )

    if task_type_id is not None:
        conditions.append(
            f"<Eq><FieldRef Name='TaskTypeId' />"
            f"<Value Type='Number'>{task_type_id}</Value></Eq>"
        )

    # Собираем через And: если 3 условия — And(And(a,b),c)
    if len(conditions) == 1:
        inner = conditions[0]
    elif len(conditions) == 2:
        inner = f"<And>{conditions[0]}{conditions[1]}</And>"
    else:
        # And(And(And(a,b),c),d) etc.
        inner = conditions[0]
        for cond in conditions[1:]:
            inner = f"<And>{inner}{cond}</And>"

    return f"<Query><Where>{inner}</Where></Query>"


def fetch_tasks(state_id=None, task_type_id=None, view_id=None, open_only=False, closed_only=False):
    """Получить задачи через API.
    open_only=True: незакрытые (DateCompleted IS NULL)
    closed_only=True: завершённые (DateCompleted IS NOT NULL)
    """
    if view_id:
        # Используем готовое представление
        params = (
            f"SiteUrl={urllib.parse.quote(SITE_URL)}"
            f"&WebId={WEB_ID}&ListId={LIST_ID}&ViewId={view_id}"
            f"&AsAdmin=true&CTXID=0&LCID=1049&DataSource=2"
        )
        url = f"{ENDPOINT}?{params}"
        raw = curl_post(url, data="")
    else:
        caml = build_caml(state_id=state_id, task_type_id=task_type_id, open_only=open_only, closed_only=closed_only)
        encoded_query = urllib.parse.quote(caml)
        params = (
            f"SiteUrl={urllib.parse.quote(SITE_URL)}"
            f"&WebId={WEB_ID}&ListId={LIST_ID}&ViewId={VIEW_ID}"
            f"&AsAdmin=true&CTXID=0&LCID=1049&DataSource=2"
        )
        url = f"{ENDPOINT}?{params}"
        raw = curl_post(url, data=f"Query={encoded_query}")

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        print(f"ERROR: Не удалось распарсить ответ: {raw[:200]}", file=sys.stderr)
        return {"Row": []}


def clean(value):
    """Убрать префикс \d+;# из значения."""
    if not value:
        return ""
    return re.sub(r"^\d+;#", "", str(value))


def parse_date(s):
    """Parse DD.MM.YYYY HH:MM to datetime."""
    if not s or s == "null":
        return None
    try:
        return datetime.strptime(s[:16], "%d.%m.%Y %H:%M")
    except (ValueError, IndexError):
        return None


def _parse_created(raw):
    """Parse ISO Created (2026-07-06T03:38:05Z) → local DD.MM HH:MM (+11 Sakhalin)."""
    if not raw:
        return ""
    try:
        raw = raw.replace("Z", "+00:00")
        dt = datetime.fromisoformat(raw)
        dt = dt + timedelta(hours=11)
        return dt.strftime("%d.%m %H:%M")
    except (ValueError, IndexError):
        return ""


def format_tasks(data):
    """Вывести задачи в виде markdown-таблицы, разбив на просроченные и в срок."""
    rows = data.get("Row", [])
    if not rows:
        print("Нет задач.")
        return

    now = datetime.now()
    overdue = []
    ontime = []

    for r in rows:
        tt = str(r.get("TaskTypeId", "?"))
        due = r.get("DueDate") or ""
        reg = clean(r.get("MyWorkspaceDocLookup_RegNumber", ""))
        title = clean(r.get("Title") or r.get("MyWorkspaceDocLookup_Title") or "")
        created = _parse_created(r.get("Created", ""))
        guid = _task_guid(r)

        tt_name = TT_NAMES.get(tt, f"Тип{tt}")
        task = {"tt": tt_name, "due": due, "reg": reg, "title": title, "created": created, "guid": guid}

        dt = parse_date(due)
        if dt and dt < now:
            overdue.append(task)
        else:
            ontime.append(task)

    overdue.sort(key=lambda x: parse_date(x["due"]) or datetime.min)
    ontime.sort(key=lambda x: parse_date(x["due"]) or datetime.min)

    if overdue:
        print(f"## ПРОСРОЧЕННЫЕ ({len(overdue)})")
        print()
        print("| № | Тип | Срок | Назначена | Рег.№ | Тема |")
        print("|---|-----|------|-----------|-------|------|")
        for i, t in enumerate(overdue, 1):
            reg_link = f"[{t['reg']}]({_sed_link(t['guid'])})" if t['guid'] and t['reg'] else t['reg']
            print(f"| {i} | {t['tt']} | {t['due'][:16]} | {t['created']} | {reg_link} | {t['title']} |")
        print()

    if ontime:
        print(f"## В СРОК ({len(ontime)})")
        print()
        print("| № | Тип | Срок | Назначена | Рег.№ | Тема |")
        print("|---|-----|------|-----------|-------|------|")
        for i, t in enumerate(ontime, 1):
            due_str = t["due"][:16] if t["due"] else "—"
            reg_link = f"[{t['reg']}]({_sed_link(t['guid'])})" if t['guid'] and t['reg'] else t['reg']
            print(f"| {i} | {t['tt']} | {due_str} | {t['created']} | {reg_link} | {t['title']} |")
        print()

    print(f"**Всего: {len(rows)} задач**")


def fetch_tab():
    """Вкладка Активные — StateId IN (100, 101)."""
    caml = (
        "<Query><Where>"
        "<And>"
          "<And>"
            "<Eq><FieldRef ID='8da94021-6f83-4bae-b955-280aea0fae12' />"
            "<Value Type='Text'>0</Value></Eq>"
            "<Eq><FieldRef ID='200eaffd-0522-4603-8284-1ddad1f00950' />"
            "<Value Type='User'>{user_id()}</Value></Eq>"
          "</And>"
          "<Or>"
            "<Eq><FieldRef Name='StateId' /><Value Type='Number'>100</Value></Eq>"
            "<Eq><FieldRef Name='StateId' /><Value Type='Number'>101</Value></Eq>"
          "</Or>"
        "</And>"
        "</Where></Query>"
    )
    encoded_query = urllib.parse.quote(caml)
    params = (
        f"SiteUrl={urllib.parse.quote(SITE_URL)}"
        f"&WebId={WEB_ID}&ListId={LIST_ID}&ViewId={VIEW_ID}"
        f"&AsAdmin=true&CTXID=0&LCID=1049&DataSource=2"
    )
    url = f"{ENDPOINT}?{params}"
    raw = curl_post(url, data=f"Query={encoded_query}")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        print(f"ERROR: {raw[:200]}", file=sys.stderr)
        return {"Row": []}


def cmd_tab():
    """Вкладка Активные — StateId IN (100, 101)."""
    data = fetch_tab()
    format_tasks(data)


def cmd_active():
    """Незакрытые задачи (DateCompleted IS NULL) — надёжнее StateId=103."""
    data = fetch_tasks(open_only=True)
    format_tasks(data)


def cmd_completed():
    """Завершённые задачи (DateCompleted IS NOT NULL) — надёжнее StateId=104."""
    data = fetch_tasks(closed_only=True)
    format_tasks(data)


def cmd_all():
    """Все задачи (1-я страница)."""
    data = fetch_tasks()
    format_tasks(data)


def cmd_overdue():
    """Просроченные — через готовое представление."""
    overdue_view = "9b1bc7f9-52eb-4b85-95fe-18e1b202f5a7"
    data = fetch_tasks(view_id=overdue_view)
    format_tasks(data)


def cmd_new():
    """Новые по категориям — 7 запросов."""
    import time
    types = [
        ("33", "Исполнение поручения"),
        ("41", "Рассмотрение"),
        ("40", "Ознакомление"),
        ("24", "Согласование"),
        ("25", "Утверждение"),
        ("30", "Утверждение поручения"),
        ("34", "Контроль исполнения"),
    ]
    for tt_id, tt_name in types:
        data = fetch_tasks(state_id=100, task_type_id=int(tt_id))
        rows = data.get("Row", [])
        if rows:
            print(f"### {tt_name} ({len(rows)})")
            format_tasks(data)
            print()
            time.sleep(1)


def cmd_tt(tt_id):
    """Фильтр по TaskTypeId."""
    data = fetch_tasks(task_type_id=int(tt_id))
    format_tasks(data)


def _requests_session():
    """Сессия requests с NTLM (нужна для personaltransfer.ashx — curl не работает)."""
    if not HAS_REQUESTS:
        print("ERROR: pip install requests-ntlm", file=sys.stderr)
        sys.exit(1)
    s = requests.Session()
    s.trust_env = False  # прокси ломает доступ к СЭД
    s.auth = HttpNtlmAuth(USER, PASS)
    s.verify = False
    s.headers["User-Agent"] = UA
    return s


def _extract_wpq(html, ctx_name):
    """Извлечь ListData из window['WPQ2FormCtx'] = {...} в HTML."""
    pattern = rf"window\['{ctx_name}'\]\s*=\s*"
    m = re.search(pattern, html)
    if not m:
        return None
    start = m.end()
    depth, json_start = 0, -1
    for j in range(start, min(len(html), start + 200000)):
        if html[j] == "{":
            if json_start == -1:
                json_start = j
            depth += 1
        elif html[j] == "}":
            depth -= 1
            if depth == 0 and json_start > -1:
                try:
                    return json.loads(html[json_start : j + 1]).get("ListData", {})
                except (json.JSONDecodeError, ValueError):
                    return None
    return None


def _extract_docfile_info(html):
    """Найти путь к DocFile и site из HTML карточки."""
    # Ищем: "Folder":"/Docs42/Internal42/DocFile/4847/13105"
    # JSON содержит экранированные слэши: \\/Docs42\\/Internal42\\/...
    m = re.search(r'"Folder"\s*:\s*"([^"]+)"', html)
    if m:
        folder_path = m.group(1).replace("\\/", "/")
        if "DocFile" not in folder_path:
            return None
        parts = folder_path.split("/")
        # /DocsXX/SiteName/DocFile/FolderId/ItemId
        # parts = ['', 'Docs42', 'Internal42', 'DocFile', '4847', '13105']
        if len(parts) >= 6:
            site = parts[1]  # Docs42
            subsite = parts[2]  # Internal42
            docfile_rel = "/".join(parts[:6])  # /Docs42/Internal42/DocFile/4847/13105
            return site, subsite, docfile_rel
    return None


def _get_attachments(session, site, subsite, docfile_rel):
    """Получить список файлов через SP REST API.
       Returns list of dicts with: name, size, url, version (UIVersionLabel), modified (TimeLastModified).
    """
    # /Docs42/Internal42/_api/web/GetFolderByServerRelativeUrl('/Docs42/Internal42/DocFile/4847/13105')/Files
    api_url = f"https://sed.admsakhalin.ru/{site}/{subsite}/_api/web/GetFolderByServerRelativeUrl('{docfile_rel}')/Files"
    r = session.get(api_url, 
        headers={'Accept': 'application/json;odata=verbose'}, timeout=30)
    if r.status_code != 200:
        return []

    try:
        data = r.json()
        files = data['d'].get('results', [])
        result = []
        for f in files:
            result.append({
                "name": f.get('Name', ''),
                "size": f.get('Length', 0),
                "url": f.get('ServerRelativeUrl', ''),
                "version": f.get('UIVersionLabel', '1.0'),
                "modified": str(f.get('TimeLastModified', '')),
            })
        return result
    except Exception:
        # Atom XML fallback
        text = r.text
        names = re.findall(r"<d:Name>([^<]+)</d:Name>", text)
        sizes = re.findall(r"<d:Length[^>]*>([^<]+)</d:Length>", text)
        urls = re.findall(r"<d:ServerRelativeUrl>([^<]+)</d:ServerRelativeUrl>", text)
        result = []
        for n, s, u in zip(names, sizes, urls):
            result.append({"name": n, "size": int(s), "url": u, "version": "1.0", "modified": ""})
        return result


def _download_file(session, server_rel_url, local_path):
    """Скачать файл с сервера."""
    url = f"https://sed.admsakhalin.ru{server_rel_url}"
    r = session.get(url, timeout=60)
    if r.status_code != 200:
        print(f"  ERROR: download {r.status_code}", file=sys.stderr)
        return False
    with open(local_path, "wb") as f:
        f.write(r.content)
    return True


def _extract_docx_text(path):
    """Извлечь текст из DOCX."""
    try:
        z = zipfile.ZipFile(path)
        text_parts = []
        for name in sorted(z.namelist()):
            if name.endswith(".xml") and ("document" in name.lower() or "word/" in name.lower()):
                content = z.read(name).decode("utf-8", errors="replace")
                clean = re.sub(r"<[^>]+>", " ", content)
                clean = re.sub(r"\s+", " ", clean).strip()
                if clean:
                    text_parts.append(clean)
        z.close()
        return "\n".join(text_parts)
    except Exception as e:
        return f"[ERROR: {e}]"


def _ocr_page(img_path):
    """Распознать текст со скана через tesseract (русский + английский)."""
    try:
        import pytesseract
        from PIL import Image
        img = Image.open(img_path)
        text = pytesseract.image_to_string(img, lang="rus+eng")
        return text.strip()
    except Exception as e:
        return f"[OCR error: {e}]"


def _extract_pdf_text(path):
    """Извлечь текст из PDF. Если скан — OCR через tesseract."""
    if not HAS_PYMUPDF:
        return "[ERROR: pip install pymupdf]"

    doc = fitz.open(path)
    full_text = ""
    has_images_only = True

    for page in doc:
        text = page.get_text().strip()
        if text:
            has_images_only = False
            full_text += text + "\n"

    doc.close()

    if full_text.strip():
        return full_text.strip()

    # Скан — OCR через tesseract
    if has_images_only:
        doc = fitz.open(path)
        ocr_text = ""
        for i, page in enumerate(doc):
            pix = page.get_pixmap(dpi=200)
            img_path = path.replace(".pdf", f"_page{i+1}.png")
            pix.save(img_path)
            page_text = _ocr_page(img_path)
            if page_text:
                ocr_text += f"\n--- Страница {i+1} ---\n{page_text}\n"
        doc.close()
        if ocr_text.strip():
            return ocr_text.strip()
        return "[ERROR: OCR не извлёк текст]"


    return ""


def _resolve_task(task_ref):
    """Найти задачу по номеру (1-based) или рег. номеру из таба.

    Returns dict: {row, task_id, title, reg_num, due_date, task_type_id} или None.
    """
    raw = fetch_tab()
    all_rows = raw.get("Row", [])
    if not all_rows:
        print("ERROR: не удалось получить список задач", file=sys.stderr)
        return None

    now = datetime.now()
    overdue = []
    ontime = []
    for r in all_rows:
        due = r.get("DueDate") or ""
        dt = parse_date(due)
        if dt and dt < now:
            overdue.append(r)
        else:
            ontime.append(r)
    overdue.sort(key=lambda x: parse_date(x.get("DueDate") or "") or datetime.min)
    ontime.sort(key=lambda x: parse_date(x.get("DueDate") or "") or datetime.min)
    ordered = overdue + ontime

    # Попробовать как число (номер из списка)
    try:
        task_num = int(task_ref)
        idx = task_num - 1
        if 1 <= task_num <= len(ordered):
            row = ordered[idx]
        else:
            raise ValueError
    except ValueError:
        # Ищем по рег. номеру в табе
        row = None
        for r in all_rows:
            rn = clean(r.get("MyWorkspaceDocLookup_RegNumber", ""))
            if rn and rn.lower() == task_ref.lower():
                row = r
                break
        if not row:
            # Частичное совпадение
            for r in all_rows:
                rn = clean(r.get("MyWorkspaceDocLookup_RegNumber", ""))
                if rn and task_ref.lower() in rn.lower():
                    row = r
                    break
        if not row:
            print(f"ERROR: задача «{task_ref}» не найдена", file=sys.stderr)
            return None

    exec_url = row.get("MyWorkspaceExecute", "")
    task_id = None
    if exec_url:
        m = re.search(r'TaskId=([a-f0-9-]+)', exec_url)
        if m:
            task_id = m.group(1)
    if not task_id:
        task_id = row.get("TaskUniqueId") or row.get("ID") or row.get("ows_ID")
    if not task_id:
        print("ERROR: не удалось найти TaskId", file=sys.stderr)
        return None

    title = row.get("Title") or row.get("ows_Title") or "?"
    due_date = row.get("DueDate", "")
    reg_num = clean(row.get("MyWorkspaceDocLookup_RegNumber", ""))
    task_type_id = str(row.get("TaskTypeId", ""))

    return {"row": row, "task_id": task_id, "title": title, "reg_num": reg_num,
            "due_date": due_date, "task_type_id": task_type_id}


def cmd_done(task_ref=None, text=None, date_fact=None, confirm=False):
    """Закрыть задачу — автовыбор типа: Ознакомление или Поручение.

    Определяет TaskTypeId из таба:
    - 40 (Ознакомление) → DispFormDocCheckMark, текст как комментарий
    - остальные (Поручение) → SubmitForm + RenewStatusHandler2, текст как отчёт

    Args:
        task_ref: номер задачи (1-based) или рег. номер
        text: обязательный текст комментария/отчёта
        date_fact: дата факта для поручений (DD.MM.YYYY HH:MM), авто если None
        confirm: --yes для поручений
    """
    if not task_ref:
        print("ERROR: укажите номер или рег. номер задачи", file=sys.stderr)
        sys.exit(1)
    if not text:
        print("ERROR: укажите текст комментария", file=sys.stderr)
        print("Формат: done <номер|рег№> [--yes] \"текст\" [--date-fact DD.MM.YYYY HH:MM]", file=sys.stderr)
        sys.exit(1)

    resolved = _resolve_task(task_ref)
    if not resolved:
        sys.exit(1)

    tt_id = resolved["task_type_id"]
    if tt_id == "40":
        print(f"📋 {resolved['title']} — Ознакомление")
        cmd_ack(task_ref=task_ref, comment=text)
    else:
        print(f"📋 {resolved['title']} — Поручение")
        cmd_complete(task_ref=task_ref, report_text=text, date_fact=date_fact, confirm=True)


def cmd_ack(task_ref=None, comment="Ознакомлен"):
    """Ознакомиться с задачей — отправить форму CheckMark с комментарием.

    Для Ознакомления (TaskTypeId=40): personaltransfer → DispFormDocCheckMark.aspx → POST.

    Args:
        task_ref: номер задачи из списка tab (1-based) или рег. номер (4.01-100-од)
        comment: текст комментария (по умолчанию "Ознакомлен")
    """
    session = _requests_session()

    if not task_ref:
        print("ERROR: укажите номер или рег. номер задачи", file=sys.stderr)
        sys.exit(1)

    resolved = _resolve_task(task_ref)
    if not resolved:
        sys.exit(1)
    task_id = resolved["task_id"]

    # Step 1: GET карточку задачи через personaltransfer (устанавливает сессию)
    card_url = f'{SITE_URL}/_layouts/15/Eos/personaltransfer.ashx?TaskId={task_id}&Mode=Execute'
    print(f"Открываю карточку (TaskId={task_id})...")
    r1 = session.get(card_url, timeout=60)
    if r1.status_code != 200:
        print(f"ERROR: не удалось открыть карточку (HTTP {r1.status_code})", file=sys.stderr)
        sys.exit(1)

    html = r1.text

    # Step 2: Извлечь URL DispFormDocCheckMark.aspx из HTML карточки
    m_disp = re.search(r'(DispFormDocCheckMark\.aspx\?[^"\'\\s>]+)', html)
    if not m_disp:
        print("ERROR: DispFormDocCheckMark не найден — это не задача Ознакомления?", file=sys.stderr)
        sys.exit(1)

    disp_rel = m_disp.group(1).replace('&amp;', '&')
    disp_url = f'{SITE_URL}/Lists/EosSystemForm/{disp_rel}'
    print(f"Открываю форму ознакомления...")

    # Step 3: GET DispFormDocCheckMark — свежий __VIEWSTATE / __EVENTVALIDATION
    r_disp = session.get(disp_url, timeout=60)
    if r_disp.status_code != 200:
        print(f"ERROR: не удалось загрузить форму ознакомления (HTTP {r_disp.status_code})", file=sys.stderr)
        sys.exit(1)

    disp_html = r_disp.text

    # Extract ALL hidden fields из DispFormDocCheckMark
    hidden = re.findall(r'<input[^>]*type="hidden"[^>]*name="([^"]*)"[^>]*value="([^"]*)"', disp_html)
    if not hidden:
        print("ERROR: не удалось извлечь поля формы", file=sys.stderr)
        sys.exit(1)

    # Find ButtonSave и TextComments
    btn_save = re.search(r'name="([^"]*ProxyFormCheckMarkAction[^"]*ButtonSave)"', disp_html)
    if not btn_save:
        btn_save = re.search(r'name="([^"]*ButtonSave)"', disp_html)
    txt_comments = re.search(r'name="([^"]*ProxyFormCheckMarkAction[^"]*TextComments)"', disp_html)
    if not txt_comments:
        txt_comments = re.search(r'name="([^"]*TextComments)"', disp_html)

    if not btn_save or not txt_comments:
        print("ERROR: форма Ознакомления не содержит ButtonSave/TextComments", file=sys.stderr)
        sys.exit(1)

    # Step 4: POST на DispFormDocCheckMark — ВСЕ hidden + комментарий + кнопка
    data = {n: v for n, v in hidden}
    data[txt_comments.group(1)] = comment
    data[btn_save.group(1)] = 'Сохранить'

    print(f"Отправляю ознакомление (комментарий: «{comment}»)...")
    r2 = session.post(disp_url, data=data, timeout=60, allow_redirects=False,
                       headers={'Referer': disp_url, 'Content-Type': 'application/x-www-form-urlencoded'})

    if r2.status_code == 302:
        print(f"✅ Ознакомление выполнено")
    elif r2.status_code == 200 and 'Ошибка' in r2.text[:3000]:
        print("⚠️ Ошибка при отправке", file=sys.stderr)
    else:
        title = re.search(r'<title>([^<]+)</title>', r2.text)
        print(f"Ответ: {r2.status_code}, title: {title.group(1).strip() if title else '?'}")


def _parse_card_meta(html):
    """Извлечь ItemWeb, ItemList, ItemId, UniqueId, ContentTypeId, WebUrl из карточки задачи.

    На странице много ctx блоков (10+). Нужен тот, где ListTemplateType=107 (CommissionTask).
    ItemId берётся из ItemID= в URL (ctx.itemId может отсутствовать).
    UniqueId может отсутствовать в HTML — тогда нужен REST API вызов.
    """
    meta = {}

    # ItemId from ItemID= in URL (most reliable)
    m_item = re.search(r'ItemID=(\d+)', html)
    if m_item:
        meta['ItemId'] = int(m_item.group(1))

    # ListId: primary — from DispFormCommissionTask URL (ItemWeb=...&ItemList=...)
    m_url = re.search(r'ItemWeb=([a-f0-9-]+)&ItemList=([a-f0-9-]+)&ItemID=(\d+)', html)
    if m_url:
        meta['WebId'] = m_url.group(1)
        meta['ListId'] = m_url.group(2)

    # ListId fallback: find ctx block with ListTemplateType = 107 (CommissionTask)
    if not meta.get('ListId'):
        m_ct = re.search(
            r"ctx\.listName\s*=\s*'(\{[^}]+\})'.{0,3000}?ctx\.ListTemplateType\s*=\s*107",
            html, re.DOTALL)
        if m_ct:
            meta['ListId'] = m_ct.group(1)

    # WebUrl: from WebAttributes JSON (most reliable)
    m_web = re.search(r'"WebUrl"\s*:\s*"(/Docs[^"]+)"', html)
    if m_web:
        meta['WebUrl'] = m_web.group(1)
    # Fallback: ctx.webUrl
    if not meta.get('WebUrl'):
        m_web2 = re.search(r"ctx\.webUrl\s*=\s*'([^']+)'", html)
        if m_web2:
            meta['WebUrl'] = m_web2.group(1)
    # Fallback: extract from DocFile paths like /Docs42/OG42
    if not meta.get('WebUrl'):
        docfile = re.findall(r'(/Docs\d+/[A-Za-z]+)\d*\s', html)
        if docfile:
            for p in docfile:
                if all(x not in p for x in ['Protocol', '/SK', '/NPA']):
                    meta['WebUrl'] = p
                    break

    # UniqueId — first non-zero match
    for m_uid in re.finditer(r'"UniqueId"\s*:\s*"([a-f0-9-]+)"', html):
        if m_uid.group(1) != '00000000-0000-0000-0000-000000000000':
            meta['UniqueId'] = m_uid.group(1)
            break

    # ContentTypeId — prefer ItemContentTypeId
    m_ctid = re.search(r'"ItemContentTypeId"\s*:\s*"(0x[0-9A-Fa-f]+)"', html)
    if not m_ctid:
        m_ctid = re.search(r'"ContentTypeId"\s*:\s*"(0x[0-9A-Fa-f]+)"', html)
    if m_ctid:
        meta['ContentTypeId'] = m_ctid.group(1)

    return meta


def _get_unique_id_via_rest(session, web_url, list_id, item_id):
    """Получить UniqueId и ContentTypeId через REST API если нет в HTML."""
    rest_url = (f"https://sed.admsakhalin.ru{web_url}"
                f"/_api/web/lists/getbyid(guid'{list_id}')/items({item_id})"
                f"?$select=Id,UniqueId,ContentTypeId")
    r = session.get(rest_url, headers={'Accept': 'application/json;odata=verbose'}, timeout=30)
    if r.status_code == 200:
        d = r.json().get('d', {})
        return d.get('UniqueId', ''), d.get('ContentTypeId', '')
    return '', ''


def cmd_complete(task_ref=None, report_text="Исполнено.", date_fact=None, confirm=False):
    """Завершить поручение через SubmitForm.ashx + RenewStatusHandler2.

    Args:
        task_ref: номер задачи (1-based) или рег. номер (4.01-100-од, ПСО-9334/26)
        report_text: текст отчёта об исполнении (если "Исполнено." — берётся из диалога)
        date_fact: дата факта в формате DD.MM.YYYY HH:MM (если None — автоматика)
            Автоматика:
            - --date-fact указан → использовать его
            - просрочена (DueDate < now) → DueDate - 1 минута (уложиться в срок)
            - не просрочена → сегодня (now)
    """
    session = _requests_session()

    if not task_ref:
        print("ERROR: укажите номер или рег. номер задачи", file=sys.stderr)
        sys.exit(1)

    resolved = _resolve_task(task_ref)
    if not resolved:
        sys.exit(1)
    row = resolved["row"]
    task_id = resolved["task_id"]
    title = resolved["title"]
    due_date = resolved["due_date"]
    reg_num = resolved["reg_num"]

    # Show what we're about to complete
    print(f"📋 Задача: {title}")
    if reg_num:
        print(f"   Рег.№: {reg_num}")
    if due_date:
        print(f"   Срок: {due_date}")
    print(f"   Отчёт: {report_text}")
    if date_fact:
        print(f"   Дата факта: {date_fact}")

    # Шаг 1: открыть карточку для получения метаданных
    card_url = f'{SITE_URL}/_layouts/15/Eos/personaltransfer.ashx?TaskId={task_id}&Mode=Execute'
    print(f"Открываю карточку: {title}")
    r1 = session.get(card_url, timeout=60)
    if r1.status_code != 200:
        print(f"ERROR: не удалось открыть карточку (HTTP {r1.status_code})", file=sys.stderr)
        sys.exit(1)

    meta = _parse_card_meta(r1.text)
    if not meta.get('ListId') or not meta.get('ItemId'):
        print("ERROR: не удалось извлечь ListId/ItemId из карточки", file=sys.stderr)
        sys.exit(1)

    list_id = meta['ListId']
    item_id = meta['ItemId']
    web_id = meta.get('WebId', '')  # ParentWebId — для DoGetMethodClientDialog
    unique_id = meta.get('UniqueId', '')
    ct_id = meta.get('ContentTypeId', '')
    web_url = meta.get('WebUrl', '')

    # Шаг 2: получить диалог (pre-filled даты, WebUrl, ContentTypeId)
    svc_url = f'{SITE_URL}/_layouts/15/eos/CommonServiceJS.asmx'
    inner = json.dumps({
        "ItemWeb": web_id or list_id,  # WebId из DispForm URL
        "ItemList": list_id,
        "ItemId": str(item_id),
        "Action": 1,
        "Role": 0
    })
    dlg_body = json.dumps({"data": {
        "ClassNameDialog": "ESCRSD2",
        "ClassNameRequest": "ESCRSD2GD",
        "Data": inner,
        "CultureId": 1049
    }})
    r2 = session.post(f'{svc_url}/DoGetMethodClientDialog', data=dlg_body.encode('utf-8'),
                      headers={'Content-Type': 'application/json; charset=UTF-8',
                               'X-Requested-With': 'XMLHttpRequest',
                               'Accept': '*/*'}, timeout=30)
    resp2 = r2.json()
    d2 = resp2.get('d', resp2)
    if d2.get('IsError'):
        print(f"ERROR: диалог не получен: {d2.get('Message')}", file=sys.stderr)
        sys.exit(1)

    # Извлечь данные из диалога — более надёжный источник чем HTML карточки
    dlg_data = d2.get('Data', {})
    cfc = dlg_data.get('ClientFormContext', {})
    ctx = cfc.get('Context', {})
    list_data = ctx.get('ListData', {})
    web_attrs = ctx.get('WebAttributes', {})

    # WebUrl из диалога (если не нашли в HTML)
    if not web_url and web_attrs.get('WebUrl'):
        web_url = web_attrs['WebUrl']
    if not web_url:
        web_url = '/Docs101/Internal101-02'

    # ContentTypeId из диалога (если не нашли в HTML)
    if not ct_id:
        ct_id = ctx.get('ItemContentTypeId', '')

    # UniqueId — fallback через REST если не нашли
    if not unique_id:
        rest_uid, rest_ct = _get_unique_id_via_rest(session, web_url, list_id, item_id)
        if rest_uid: unique_id = rest_uid
        if not ct_id and rest_ct: ct_id = rest_ct

    # Pre-filled даты и текст отчёта из диалога
    dlg_date_completed = list_data.get('DateCompleted') or ''
    dlg_report_date = list_data.get('ReportDate') or ''
    dlg_report_text = list_data.get('ReportText') or ''
    dlg_doc_reply = list_data.get('DocReplyLink') or ''

    # --- Определяем сценарий ---
    has_doc_reply = bool(dlg_doc_reply and (isinstance(dlg_doc_reply, dict) or (isinstance(dlg_doc_reply, str) and dlg_doc_reply.strip())))
    doc_desc = ""
    if isinstance(dlg_doc_reply, dict):
        doc_desc = dlg_doc_reply.get('Description', '') or dlg_doc_reply.get('Text', '')

    if has_doc_reply:
        # Сценарий 1: есть привязанный документ — всё из диалога, только факт = дата отчёта
        date_completed = dlg_report_date  # факт = дата отчёта
        report_date = dlg_report_date
        report_text = dlg_report_text  # отчёт из диалога
        print(f"[Авто] Привязан документ: {doc_desc}")
        print(f"[Авто] Факт = дата отчёта: {date_completed}")
    else:
        # Сценарий 2: нет документа — автоматика даты факта
        report_date = dlg_report_date
        if date_fact:
            # Явно указана через --date-fact
            date_completed = date_fact
        elif due_date:
            try:
                from dateutil.parser import parse as dp
                dt_due = dp(due_date, dayfirst=True)
                now_ts = datetime.now()
                if dt_due < now_ts:
                    # Просрочена — DueDate минус 1 минута, уложиться в срок
                    dt_completed = dt_due - timedelta(minutes=1)
                    date_completed = dt_completed.strftime('%d.%m.%Y %H:%M')
                    print(f"[Авто] Просрочена → факт = срок-1мин: {date_completed}")
                else:
                    # Не просрочена — закрываем текущим временем
                    date_completed = now_ts.strftime('%d.%m.%Y %H:%M')
                    print(f"[Авто] В срок → факт = сейчас: {date_completed}")
            except Exception:
                date_completed = due_date
        else:
            date_completed = dlg_date_completed or report_date
        if report_text == "Исполнено." and dlg_report_text:
            report_text = dlg_report_text

    print(f"📋 Сводка перед завершением:")
    print(f"   Задача: {title}")
    if reg_num:
        print(f"   Рег.№: {reg_num}")
    if due_date:
        print(f"   Срок: {due_date}")
    print(f"   Дата факта: {date_completed}")
    print(f"   Дата отчёта: {report_date}")
    print(f"   Отчёт: {report_text}")
    if doc_desc:
        print(f"   Док-ответ: {doc_desc}")
    print(f"   WebUrl: {web_url}")
    print()

    # Требуется явное подтверждение через --yes
    if not confirm:
        print("⚠️  Добавьте --yes для подтверждения отправки.")
        return

    # Шаг 3: SubmitForm
    submit_url = f'https://sed.admsakhalin.ru{web_url}/_layouts/15/eos/SubmitForm.ashx'

    # DocReplyLink: сериализовать как JSON если это dict
    if isinstance(dlg_doc_reply, dict):
        doc_reply_val = json.dumps(dlg_doc_reply, ensure_ascii=False)
    elif dlg_doc_reply:
        doc_reply_val = dlg_doc_reply
    else:
        doc_reply_val = ""

    form_context = {
        "Type": 1,
        "FormID": "EosClientForm",
        "ListId": list_id,
        "HandlerClass": "Eos.SharePoint.Common.FormSubmit.RenewStatusHandler2",
        "formValues": [
            {"ErrorMessage": "", "FieldName": "DateCompleted", "FieldValue": date_completed, "HasException": False},
            {"ErrorMessage": "", "FieldName": "ReportDate", "FieldValue": report_date, "HasException": False},
            {"ErrorMessage": "", "FieldName": "ReportText", "FieldValue": report_text, "HasException": False},
            {"ErrorMessage": "", "FieldName": "DocReplyLink", "FieldValue": doc_reply_val, "HasException": False},
            {"ErrorMessage": "", "FieldName": "ContentTypeId", "FieldValue": ct_id, "HasException": False}
        ],
        "itemID": item_id,
        "UniqueId": unique_id,
        "IsDialog": False,
        "AdditionalControls": {
            "AttachmentControl": '{"DeleteFiles":[],"EnableFileType":false,"Files":[],"AdditionalFilesWithFileType":{},"FakeFiles":[]}',
            "DeletedFiles": "[]",
            "RefreshAllTasks": "false",
            "RefreshAllTasksDateEdit": "false",
            "TasksId": "null",
            "NeedAskDate": "false",
            "RenewStatusAction": "1"
        }
    }

    r3 = session.post(submit_url,
                      data={"NameFormContext": json.dumps(form_context, ensure_ascii=False)},
                      headers={'X-Requested-With': 'XMLHttpRequest', 'Accept': '*/*',
                               'Origin': 'https://sed.admsakhalin.ru',
                               'Referer': f'https://sed.admsakhalin.ru/RM-User/EosMyWorkspacePages/TaskRecord/TaskRecordDefault.aspx'},
                      timeout=30)
    try:
        resp3 = r3.json()
        if resp3.get('Valid'):
            print("✅ Поручение завершено")
        else:
            print(f"⚠️ Ответ: {json.dumps(resp3, ensure_ascii=False)}")
    except Exception:
        print(f"Ответ: {r3.status_code} — {r3.text[:300]}")


def cmd_detail(task_id=None, task_num=None, files_only=False):
    """Открыть карточку задачи, скачать вложения, извлечь текст.

    Args:
        task_id: GUID задачи
        task_num: номер задачи из списка tab (1-based)
    """
    session = _requests_session()

    # Если передан номер — найти TaskId из вкладки Активные
    if task_num and not task_id:
        data = fetch_tab()
        rows = data.get("Row", [])

        # Сортировка: просроченные сначала (как в tab)
        from datetime import datetime, timedelta as _dt
        now = _dt.now()
        overdue = [r for r in rows if (parse_date(r.get("DueDate") or "") or _dt.max) < now]
        ontime = [r for r in rows if (parse_date(r.get("DueDate") or "") or _dt.max) >= now]
        overdue.sort(key=lambda x: parse_date(x.get("DueDate") or "") or _dt.min)
        ontime.sort(key=lambda x: parse_date(x.get("DueDate") or "") or _dt.min)
        ordered = overdue + ontime

        idx = int(task_num) - 1
        if idx < 0 or idx >= len(ordered):
            print(f"ERROR: номер {task_num} вне диапазона (всего {len(ordered)} задач)", file=sys.stderr)
            sys.exit(1)
        row = ordered[idx]
        exec_url = row.get("MyWorkspaceExecute", "")
        m = re.search(r'TaskId=([a-f0-9-]+)', exec_url) if exec_url else None
        task_id = m.group(1) if m else row.get("TaskUniqueId") or row.get("ID", "")
        # Выводим краткую инфо о задаче
        tt = TT_NAMES.get(str(row.get("TaskTypeId", "?")), "?")
        reg = clean(row.get("MyWorkspaceDocLookup_RegNumber", ""))
        title = clean(row.get("Title") or row.get("MyWorkspaceDocLookup_Title", ""))
        due = row.get("DueDate") or "—"
        print(f"**Задача {task_num}: [{tt}] {reg} — {title}**")
        print(f"Срок: {due[:16] if due else '—'}")
        print()

    if not task_id:
        print("ERROR: укажите task_id или task_num", file=sys.stderr)
        sys.exit(1)

    # 1. Скачать карточку задачи
    card_url = f"{SITE_URL}/_layouts/15/Eos/personaltransfer.ashx?TaskId={task_id}&Mode=Execute"
    print(f"Загружаю карточку задачи...")
    r = session.get(card_url, timeout=60)
    if r.status_code != 200 or len(r.content) < 1000:
        print(f"ERROR: карточка не загружена (status={r.status_code}, size={len(r.content)})", file=sys.stderr)
        sys.exit(1)

    html = r.content.decode("utf-8", errors="replace")
    global _last_card_html
    _last_card_html = html  # save for _download_one_task to reuse

    # 2. Извлечь данные задачи и документа
    task_data = _extract_wpq(html, "WPQ2FormCtx")
    doc_data = _extract_wpq(html, "WPQ7FormCtx")

    if task_data:
        print("### Поручение")
        body = clean(task_data.get("Body", "") or task_data.get("Title", ""))
        originator = clean(task_data.get("Originator", ""))
        assigned = clean(task_data.get("AssignedToEos", ""))
        due_date = task_data.get("DueDate", "")
        is_main = task_data.get("IsMain", "")
        if body:
            print(f"{body}")
        if originator:
            print(f"\n**Автор:** {originator}")
        if assigned:
            print(f"**Исполнитель:** {assigned}")
        if due_date:
            print(f"**Срок:** {due_date}")
        if is_main:
            print(f"**Основная:** {is_main}")

    if doc_data:
        print("\n### Документ")
        annotation = clean(doc_data.get("Annotation", ""))
        dept = clean(doc_data.get("DepartmentLink", ""))
        signed = clean(doc_data.get("SignedBy", ""))
        executors = clean(doc_data.get("Executors", ""))
        reg_num = clean(doc_data.get("RegNumber", ""))
        reg_date = clean(doc_data.get("RegDate", ""))
        if annotation:
            print(f"**Тема:** {annotation}")
        if reg_num:
            print(f"**Рег.№:** {reg_num}")
        if reg_date:
            print(f"**Дата:** {reg_date}")
        if dept:
            print(f"**От кого:** {dept}")
        if signed:
            print(f"**Подписал:** {signed}")
        if executors:
            print(f"**Исполнители:** {executors}")

    # 3. Найти и скачать вложения
    docfile_info = _extract_docfile_info(html)
    if docfile_info:
        site, subsite, docfile_rel = docfile_info
        print(f"\n### Вложения")
        attachments = _get_attachments(session, site, subsite, docfile_rel)
        if not attachments:
            print("  (нет файлов)")

        # Кэш в /tmp/sed_files/ — файлы живут между запусками
        cachedir = "/tmp/sed_files"
        os.makedirs(cachedir, exist_ok=True)

        for att in attachments:
            name = att["name"]
            size_kb = int(att["size"]) / 1024
            local_path = os.path.join(cachedir, name)
            # Не скачивать повторно если файл уже есть
            if not os.path.exists(local_path):
                _download_file(session, att["url"], local_path)
            # Viewer + download ссылки с URL-encoded кириллицей
            from urllib.parse import quote
            viewer_url = f"https://viewer.proxydomain.ru/?file=" + quote(local_path, safe='')
            dl_url = f"https://hermes.proxydomain.ru/api/media?path=" + quote(local_path, safe='') + "&download=1"
            print(f"  - [{name}]({viewer_url}) ({size_kb:.0f} КБ)")
            print(f"    📥 [скачать]({dl_url})")

            # Извлечь текст (если не --files-only)
            if files_only:
                continue

            if name.lower().endswith((".docx",)):
                text = _extract_docx_text(local_path)
                if text and not text.startswith("[ERROR"):
                    print(f"\n### Содержание ({name})")
                    print(text[:6000])
                    if len(text) > 6000:
                        print(f"\n... (обрезано, всего {len(text)} символов)")
            elif name.lower().endswith((".pdf",)):
                text = _extract_pdf_text(local_path)
                if text and not text.startswith("[ERROR"):
                    print(f"\n### Содержание ({name})")
                    print(text[:6000])
                    if len(text) > 6000:
                        print(f"\n... (обрезано, всего {len(text)} символов)")
                elif text:
                    print(f"  {text}")
            elif name.lower().endswith((".doc",)):
                print(f"  (.doc — нужен LibreOffice для конвертации, пропускаю)")

    else:
        print("\n(не удалось найти вложения)")


def cmd_tab_json():
    """Вывести tab как JSON (для парсинга скриптами)."""
    data = fetch_tab()
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _fetch_tree_data(task_guid, card_html=None):
    """Fetch tree data for a task given its GUID. Returns dict with keys:
       item_id, web_url, task_list_id, eos_parent_id, tree_nodes (list), 
       root_originator, root_controller, root_assigned.
       Or None if not available.
       If card_html provided, skips loading card (saves ~5s).
    """
    import time as _time
    
    # 1. Parse card meta (either from provided HTML or fetch)
    if card_html:
        meta = _parse_card_meta(card_html)
    else:
        session = _requests_session()
        card_url = f"{SITE_URL}/_layouts/15/Eos/personaltransfer.ashx?TaskId={task_guid}&Mode=Execute"
        r = session.get(card_url, timeout=60)
        if r.status_code != 200 or len(r.content) < 1000:
            return None
        meta = _parse_card_meta(r.text)
    
    item_id = meta.get('ItemId')
    web_url = meta.get('WebUrl', '')
    task_list_id = meta.get('ListId', '')
    if web_url and not web_url.startswith('http'):
        web_url = 'https://sed.admsakhalin.ru' + web_url
    if not item_id:
        return None

    eos_parent_id, root_originator, root_controller, root_assigned = _fetch_eos_parent_id(web_url, task_list_id, item_id)
    if not eos_parent_id:
        return None

    return _fetch_tree_by_eosid(web_url, task_list_id, eos_parent_id, item_id,
                                root_originator, root_controller, root_assigned)


def _fetch_eos_parent_id(web_url, task_list_id, item_id):
    """Get EosParentID + root names from FieldValuesAsText for one item.
       Returns (eos_parent_id, originator, controller, assigned).
    """
    session = _requests_session()
    r = session.get(f"{web_url}/_api/web/lists('{task_list_id}')/items({int(item_id)})/FieldValuesAsText",
        headers={'Accept': 'application/json;odata=verbose'}, timeout=15)
    if r.status_code != 200:
        return None, '', '', ''
    d = r.json()['d']
    eos = str(d.get('EosParentID', '')).replace('\xa0', '').strip() or None
    return eos, d.get('Originator', ''), d.get('Controller', ''), d.get('AssignedTo', '')


def _fetch_tree_by_eosid(web_url, task_list_id, eos_parent_id, item_id=None,
                          root_originator='', root_controller='', root_assigned='',
                          skip_fvt=False):
    """Fetch tree nodes by EosParentID. Returns dict or None.
       root names are passed in (from _fetch_eos_parent_id) to avoid duplicate FVT.
       skip_fvt=True: return raw items without Originator (for _check_tree_changed).
    """
    session = _requests_session()

    # Digest
    r = session.post(f"{web_url}/_api/contextinfo",
        headers={'Accept': 'application/json;odata=verbose'}, timeout=15)
    digest = r.json()['d']['GetContextWebInformation']['FormDigestValue']

    # CAML getitems — no Originator (not available via CAML)
    # CommissionTaskId = parent item ID for hierarchy
    caml = f'<View><Query><Where><Eq><FieldRef Name="EosParentID" /><Value Type="Text">{eos_parent_id}</Value></Eq></Where></Query><ViewFields><FieldRef Name="ID" /><FieldRef Name="Title" /><FieldRef Name="TreeIndex" /><FieldRef Name="DueDate" /><FieldRef Name="AssignedTo" /><FieldRef Name="StateId" /><FieldRef Name="TaskTypeId" /><FieldRef Name="IsMain" /><FieldRef Name="CommissionTaskId" /><FieldRef Name="Created" /></ViewFields><RowLimit>200</RowLimit></View>'

    r = session.post(f"{web_url}/_api/web/lists('{task_list_id}')/getitems",
        headers={
            'Accept': 'application/json;odata=verbose',
            'Content-Type': 'application/json;odata=verbose',
            'X-RequestDigest': digest
        },
        json={'query': {'__metadata': {'type': 'SP.CamlQuery'}, 'ViewXml': caml}},
        timeout=30)
    items = r.json().get('d', {}).get('results', [])

    tree_nodes = [
        {
            'id': item['ID'],
            'title': str(item.get('Title', '')).strip(),
            'tree_index': str(item.get('TreeIndex', '')),
            'state': str(item.get('StateId', '')),
            'assigned_id': item.get('AssignedToId', ''),
            'parent_id': int(item.get('CommissionTaskId', 0)) if item.get('CommissionTaskId') else None,
            'is_main': str(item.get('IsMain', '')).lower() in ('да', 'yes', 'true', '1'),
            'due': str(item.get('DueDate', ''))[:10] if item.get('DueDate') else '',
            'created': str(item.get('Created', ''))[:16] if item.get('Created') else '',
            'task_type': str(item.get('TaskTypeId', '')),
        }
        for item in items[:200]
    ]

    # Fetch Originator + AssignedTo (full name) from FVT for each item
    fvt_map = {}
    if not skip_fvt:
        for item in items:
            iid = item['ID']
            try:
                r = session.get(f"{web_url}/_api/web/lists('{task_list_id}')/items({iid})/FieldValuesAsText",
                    headers={'Accept': 'application/json;odata=verbose'}, timeout=15)
                d = r.json()['d']
                fvt_map[iid] = {
                    'originator': d.get('Originator', ''),
                    'assigned_to': d.get('AssignedTo', ''),
                }
            except Exception:
                fvt_map[iid] = {'originator': '', 'assigned_to': ''}

    return {
        'web_url': web_url,
        'task_list_id': task_list_id,
        'eos_parent_id': eos_parent_id,
        'item_id': item_id or '',
        'root_originator': root_originator,
        'root_controller': root_controller,
        'root_assigned': root_assigned,
        'tree_nodes': tree_nodes,
        'fvt_map': fvt_map,
    }


def _check_files_changed(web_url, file_docfile_rel, old_versions):
    """Quick check if any file changed since last sync. Returns True if changed.
       Uses cached web_url + docfile_rel to query Files endpoint (1 request).
    """
    if not file_docfile_rel or not web_url or not old_versions:
        return False
    
    # Extract site/subsite from docfile_rel: /DocsXX/SiteName/DocFile/...
    parts = file_docfile_rel.split('/')
    if len(parts) < 6:
        return False
    site = parts[1]
    subsite = parts[2]
    
    session = _requests_session()
    atts = _get_attachments(session, site, subsite, file_docfile_rel)
    if not atts:
        return False
    
    # Build current versions dict
    cur = {a['name']: (a.get('version', '1.0'), a.get('size', 0)) for a in atts}
    old = {v['name']: (v.get('version', '1.0'), v.get('size', 0)) for v in old_versions}
    
    if set(cur.keys()) != set(old.keys()):
        return True  # file added/removed
    
    for name in cur:
        if cur[name] != old[name]:
            return True  # version or size changed
    
    return False



def _check_tree_changed(eos_parent_id, web_url, task_list_id, old_snapshot):
    """Quick check if tree changed since last sync. Returns True if changed.
       Only needs web_url + task_list_id + eos_parent_id (no card loading).
    """
    if not eos_parent_id or not web_url or not task_list_id:
        return False
    
    td = _fetch_tree_by_eosid(web_url, task_list_id, eos_parent_id, skip_fvt=True)
    if not td:
        return False
    
    new_nodes = td['tree_nodes']
    
    # Build dicts for comparison
    old_by_id = {n['id']: n for n in old_snapshot}
    new_by_id = {n['id']: n for n in new_nodes}
    
    # Quick checks
    if set(old_by_id.keys()) != set(new_by_id.keys()):
        return True  # nodes added/removed
    
    for nid in old_by_id:
        old_n = old_by_id[nid]
        new_n = new_by_id.get(nid, {})
        if old_n.get('state') != new_n.get('state'):
            return True  # state changed
        if old_n.get('assigned_id') != new_n.get('assigned_id'):
            return True  # reassigned
    
    return False


def _render_tree(td, fvt=None, highlight_id=None):
    """Render tree from _fetch_tree_data / _fetch_tree_by_eosid result.
       Uses CommissionTaskId for parent-child hierarchy.
       Groups items by (parent_id, title, originator) — one node per task with multiple assignees.
    """
    tree_nodes = td['tree_nodes']
    fvt_map = td.get('fvt_map', {})
    item_id = td.get('item_id', '')
    root_originator = td.get('root_originator', '')
    highlight_id = int(highlight_id) if highlight_id else (int(item_id) if item_id else None)

    lines = []

    # Header from FVT
    if fvt:
        doc_link = fvt.get('DocLink', '').strip()
        parent_info = fvt.get('ParentInfo', '').strip()
        lines.append(f"## Дерево поручений — {doc_link}")
        if parent_info:
            lines.append(f"*{parent_info}*\n")

    if not tree_nodes:
        lines.append("_Дерево недоступно_")
        return '\n'.join(lines)

    def state_icon(state):
        s = str(state).lower() if state else ''
        if 'заверш' in s or s == '104': return '✅'
        if 'исполнении' in s or s in ('100', '101'): return '🔄'
        if 'не начато' in s or s == '102': return '⬜'
        if 'контрол' in s or s == '103': return '⚠️'
        return '📋'

    def state_text(state):
        s = str(state).strip()
        m = {'100': 'На исполнении', '101': 'На исполнении', '102': 'Не начато', '103': 'На контроле', '104': 'Завершено'}
        if s in m: return m[s]
        if 'завершен' in s.lower(): return 'Завершено'
        if 'исполнении' in s.lower(): return 'На исполнении'
        if 'не начато' in s.lower(): return 'Не начато'
        if 'контрол' in s.lower(): return 'На контроле'
        return s

    def short_name(full):
        if not full: return ''
        return full.split(' - ')[0].strip() if ' - ' in full else full.strip()

    # Build item → group map and group items by (parent_id, title, originator_short)
    groups = {}
    item_to_group = {}  # item_id → group_key

    for node in tree_nodes:
        iid = node['id']
        fv = fvt_map.get(iid, {})
        orig = fv.get('originator', '')
        at_name = short_name(fv.get('assigned_to', ''))
        orig_short = short_name(orig)
        title_norm = node['title'].strip()
        pid = node.get('parent_id')

        key = (pid, title_norm, orig_short)

        if key not in groups:
            groups[key] = {
                'parent_id': pid,
                'title': title_norm,
                'originator': orig,
                'originator_short': orig_short,
                'created': node.get('created', ''),
                'due': node.get('due', ''),
                'assignees': [],
            }
        groups[key]['assignees'].append({
            'id': iid,
            'assigned_name': at_name,
            'state': node['state'],
            'is_main': node.get('is_main', False),
        })
        item_to_group[iid] = key

    # Build group hierarchy using CommissionTaskId
    # Find parent group for each group by checking if parent_id belongs to another group
    group_parent = {}
    group_depth = {}

    def calc_depth(key, visited=None):
        if key in group_depth:
            return group_depth[key]
        if visited is None:
            visited = set()
        if key in visited:
            return 0
        visited.add(key)

        g = groups[key]
        pid = g['parent_id']

        if not pid:
            # Root level
            group_depth[key] = 0
            return 0

        # Find which group contains the parent item
        parent_key = item_to_group.get(pid)
        if parent_key and parent_key != key:
            group_parent[key] = parent_key
            group_depth[key] = calc_depth(parent_key, visited) + 1
        else:
            # Parent not found in any group — root level
            group_depth[key] = 0
        return group_depth[key]

    for key in groups:
        calc_depth(key)

    # Render groups sorted by depth, created, title
    state_order = {'101': 0, '100': 1, '102': 2, '103': 3, '104': 4}
    sorted_keys = sorted(groups.keys(), key=lambda k: (group_depth[k], groups[k]['created'], k[1]))

    for key in sorted_keys:
        g = groups[key]
        depth = group_depth[key]
        indent = '  ' * depth

        # Worst (most active) state among assignees
        worst = min(g['assignees'], key=lambda a: state_order.get(a['state'], 5))
        si = state_icon(worst['state'])

        line = f"{indent}{si} **{g['title'][:100]}**"
        if g['created']:
            line += f"  ({g['created'][:10]})"
        if g['originator_short']:
            line += f"\n{indent}  *Автор: {g['originator_short']}*"

        for a in sorted(g['assignees'], key=lambda a: state_order.get(a['state'], 5)):
            st = state_text(a['state'])
            main = ' ⭐' if a.get('is_main') else ''
            hl = ' ⭐' if (highlight_id and a['id'] == highlight_id) else ''
            tag = main or hl
            due_str = g['due'] if g['due'] else '—'
            a_name = a['assigned_name'] or "—"
            line += f"\n{indent}  → {a_name} | {due_str} | {st}{tag}"

        lines.append(line)

    return '\n'.join(lines)


def cmd_tree(task_num):
    """Показать дерево поручений для задачи N из tab."""
    tab_data = fetch_tab()
    if not tab_data or 'Row' not in tab_data:
        print("ERROR: не удалось загрузить вкладку", file=sys.stderr)
        sys.exit(1)
    rows = tab_data['Row']
    if task_num < 1 or task_num > len(rows):
        print(f"ERROR: номер задачи должен быть 1..{len(rows)}", file=sys.stderr)
        sys.exit(1)
    row = rows[task_num - 1]
    exec_url = row.get('MyWorkspaceExecute', '')
    m = re.search(r'TaskId=([a-f0-9-]+)', exec_url) if exec_url else None
    task_guid = m.group(1) if m else row.get('ID') or row.get('TaskUniqueId') or ''

    if not task_guid:
        print("ERROR: у задачи нет GUID", file=sys.stderr)
        sys.exit(1)

    td = _fetch_tree_data(task_guid)
    if not td:
        print("ERROR: не удалось загрузить дерево", file=sys.stderr)
        sys.exit(1)

    # Get FVT for header (DocLink, ParentInfo) — reuse session from _fetch_tree_data
    session = _requests_session()
    r = session.get(f"{td['web_url']}/_api/web/lists('{td['task_list_id']}')/items({int(td['item_id'])})/FieldValuesAsText",
        headers={'Accept': 'application/json;odata=verbose'}, timeout=15)
    fvt = r.json()['d'] if r.status_code == 200 else {}

    print(_render_tree(td, fvt=fvt, highlight_id=td['item_id']))



# === LOCAL CACHE SYSTEM ===
CACHE_DIR = _CACHE_DIR_CFG
FILES_DIR = os.path.join(CACHE_DIR, "files")
ACTIVE_DIR = os.path.join(CACHE_DIR, "active")
ARCHIVE_DIR = os.path.join(CACHE_DIR, "archive")
INDEX_FILE = os.path.join(CACHE_DIR, "_index.json")
TAB_CACHE = os.path.join(CACHE_DIR, "_tab.md")


def _load_index():
    """Load _index.json from cache."""
    if os.path.exists(INDEX_FILE):
        with open(INDEX_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {"_meta": {"order": [], "synced_at": ""}}


def _save_index(index):
    """Save _index.json."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    with open(INDEX_FILE, 'w', encoding='utf-8') as f:
        json.dump(index, f, ensure_ascii=False, indent=2)


def _safe_filename(reg_num, title=""):
    """Create safe filename from reg number."""
    name = reg_num.replace("/", "-").replace("\\", "-").strip() if reg_num else ""
    if not name:
        name = (title or "untitled")[:60]
    name = re.sub(r'[<>:"|?*\n\r]', '', name).strip('. ')
    if not name:
        name = "task"
    return name + ".md"


def _get_ordered_tasks():
    """Get tab tasks sorted overdue first (same logic as format_tasks)."""
    data = fetch_tab()
    rows = data.get("Row", [])
    if not rows:
        return []
    now = datetime.now()
    overdue = []
    ontime = []
    for r in rows:
        due = r.get("DueDate") or ""
        dt = parse_date(due)
        if dt and dt < now:
            overdue.append(r)
        else:
            ontime.append(r)
    overdue.sort(key=lambda x: parse_date(x.get("DueDate") or "") or datetime.min)
    ontime.sort(key=lambda x: parse_date(x.get("DueDate") or "") or datetime.min)
    return overdue + ontime


def _task_guid(row):
    """Extract task GUID from a row dict."""
    exec_url = row.get("MyWorkspaceExecute", "")
    m = re.search(r'TaskId=([a-f0-9-]+)', exec_url) if exec_url else None
    return m.group(1) if m else row.get("TaskUniqueId") or row.get("ID", "")


def _sed_link(guid):
    """Return SED URL for a task GUID."""
    if not guid:
        return ""
    return f"{SITE_URL}/_layouts/15/Eos/personaltransfer.ashx?TaskId={guid}&Mode=Execute"


def _raw_task_num_for_guid(guid):
    """Find raw 1-based index in tab rows for a GUID (cmd_tree uses raw order)."""
    data = fetch_tab()
    rows = data.get("Row", [])
    for i, row in enumerate(rows):
        if _task_guid(row) == guid:
            return i + 1
    return None


def _task_file_dir(reg_num):
    """Return the per-task files subdirectory: files/<reg_num_slug>/."""
    slug = reg_num.replace('/', '-')
    return os.path.join(FILES_DIR, slug)


def _copy_files_to_permanent(reg_num):
    """Copy newly downloaded files from /tmp/sed_files to per-task subdirectory.
       Skips PNG — OCR renders are temporary, text goes to .md.
    """
    src_dir = "/tmp/sed_files"
    if not os.path.isdir(src_dir):
        return
    dst_dir = _task_file_dir(reg_num)
    os.makedirs(dst_dir, exist_ok=True)
    for fname in os.listdir(src_dir):
        if fname.lower().endswith('.png'):
            continue  # skip OCR renders
        src = os.path.join(src_dir, fname)
        dst = os.path.join(dst_dir, fname)
        if os.path.isfile(src) and not os.path.exists(dst):
            shutil.copy2(src, dst)


def _delete_task_files(reg_num):
    """Delete per-task files subdirectory and its contents."""
    task_dir = _task_file_dir(reg_num)
    if os.path.isdir(task_dir):
        shutil.rmtree(task_dir)


def _rewrite_paths(text, reg_num):
    """Replace /tmp/sed_files paths with per-task permanent cache paths."""
    task_dir = _task_file_dir(reg_num)
    tmp_enc = urllib.parse.quote("/tmp/sed_files", safe='')
    task_enc = urllib.parse.quote(task_dir, safe='')
    text = text.replace(tmp_enc, task_enc)
    text = text.replace("/tmp/sed_files", task_dir)
    return text


def _download_one_task(guid, task_num, reg_num, title, state_id, due_date, tt_name, force_redownload=False):
    """Download detail + tree for one task, save to cache. Returns (md_path, info_dict).
       If force_redownload=True, deletes old files so cmd_detail re-downloads them.
    """
    if force_redownload:
        _delete_task_files(reg_num)

    # Clean /tmp/sed_files/ from stale files before cmd_detail
    # to prevent _copy_files_to_permanent from picking up garbage
    tmp_dir = "/tmp/sed_files"
    if os.path.isdir(tmp_dir):
        shutil.rmtree(tmp_dir)

    # Capture detail output
    detail_buf = io.StringIO()
    with contextlib.redirect_stdout(detail_buf):
        cmd_detail(task_id=guid)
    detail_text = detail_buf.getvalue()

    # Fetch tree using _fetch_tree_data — reuse card HTML from cmd_detail (saves ~5s)
    tree_text = ""
    tree_metadata = {}
    tree_snapshot = []
    try:
        card_html = _last_card_html  # set by cmd_detail above
        td = _fetch_tree_data(guid, card_html=card_html)
        if td and td.get('tree_nodes'):
            tree_metadata = {
                'eos_parent_id': td['eos_parent_id'],
                'web_url': td['web_url'],
                'task_list_id': td['task_list_id'],
                'item_id': td['item_id'],
            }
            # Save snapshot for tree-check: {id, state, assigned_id}
            tree_snapshot = [
                {'id': n['id'], 'state': n['state'], 'assigned_id': n['assigned_id']}
                for n in td['tree_nodes']
            ]
            # Render tree text — use doc metadata from detail for header
            fvt_for_tree = {
                'DocLink': reg_num,
                'ParentInfo': '',
            }
            tree_text = _render_tree(td, fvt=fvt_for_tree)
    except Exception:
        pass

    # Copy files to permanent dir and rewrite paths
    _copy_files_to_permanent(reg_num)
    detail_text = _rewrite_paths(detail_text, reg_num)
    tree_text = _rewrite_paths(tree_text, reg_num)

    # Build file_versions snapshot from card HTML (docfile path + file list)
    file_versions = []
    file_docfile_rel = ''
    try:
        card_html = _last_card_html
        if card_html:
            docfile_info = _extract_docfile_info(card_html)
            if docfile_info:
                site, subsite, docfile_rel = docfile_info
                file_docfile_rel = docfile_rel
                sess = _requests_session()
                atts = _get_attachments(sess, site, subsite, docfile_rel)
                file_versions = [
                    {"name": a["name"], "version": a.get("version", "1.0"), "size": a.get("size", 0)}
                    for a in atts
                ]
    except Exception:
        pass

    # Save .md with frontmatter
    filename = _safe_filename(reg_num, title)
    md_path = os.path.join(ACTIVE_DIR, filename)
    os.makedirs(ACTIVE_DIR, exist_ok=True)

    md_content = f"""---
guid: {guid}
task_num: {task_num}
reg_num: "{reg_num}"
title: "{title}"
state_id: {state_id}
due_date: "{due_date}"
task_type: "{tt_name}"
synced_at: "{datetime.now().isoformat()}"
---

{detail_text.strip()}

{tree_text.strip()}
"""
    with open(md_path, 'w', encoding='utf-8') as f:
        f.write(md_content)

    info = {
        "file": os.path.relpath(md_path, CACHE_DIR),
        "guid": guid,
        "reg_num": reg_num,
        "title": title,
        "state_id": state_id,
        "due_date": due_date,
        "task_type": tt_name,
        "synced_at": datetime.now().isoformat(),
        "task_num": task_num,
    }
    # Add tree metadata for future tree-check
    info.update(tree_metadata)
    if tree_snapshot:
        info["tree_snapshot"] = tree_snapshot
    # Add file versions for file-check
    if file_versions:
        info["file_versions"] = file_versions
    if file_docfile_rel:
        info["file_docfile_rel"] = file_docfile_rel

    return md_path, info


def cmd_sync():
    """Синхронизировать активные задачи с локальным кэшем.
    
    Сравнивает текущий tab с кэшем. Новые задачи — полный detail+tree→.md.
    Изменённые (state_id) — перезагружает. Пропавшие — в архив.
    """
    os.makedirs(CACHE_DIR, exist_ok=True)
    os.makedirs(ACTIVE_DIR, exist_ok=True)
    os.makedirs(FILES_DIR, exist_ok=True)

    index = _load_index()
    ordered = _get_ordered_tasks()

    if not ordered:
        print("Нет активных задач.")
        # Still save tab cache
        with open(TAB_CACHE, 'w', encoding='utf-8') as f:
            f.write("Нет задач.\n")
        index["_meta"] = {"order": [], "synced_at": datetime.now().isoformat()}
        _save_index(index)
        return

    new_count = 0
    updated_count = 0
    skipped = 0
    active_guids = set()

    for i, row in enumerate(ordered):
        guid = _task_guid(row)
        if not guid:
            continue
        active_guids.add(guid)

        state_id = row.get("StateId", "")
        due_date = row.get("DueDate", "")
        reg_num = clean(row.get("MyWorkspaceDocLookup_RegNumber", ""))
        title = clean(row.get("Title") or row.get("MyWorkspaceDocLookup_Title") or "")
        tt_id = str(row.get("TaskTypeId", "?"))
        tt_name = TT_NAMES.get(tt_id, f"Тип{tt_id}")
        task_num = i + 1

        # Check cache
        if guid in index:
            cached = index[guid]
            if cached.get("state_id") == state_id:
                skipped += 1
                # Tree-check: state_id didn't change, but tree might have
                if cached.get("eos_parent_id"):
                    # Full tree-check with snapshot comparison
                    try:
                        tree_changed = _check_tree_changed(
                            cached["eos_parent_id"],
                            cached.get("web_url", ""),
                            cached.get("task_list_id", ""),
                            cached.get("tree_snapshot", [])
                        )
                        if tree_changed:
                            print(f"  🔄 дерево изменилось: {reg_num}")
                            _, info = _download_one_task(guid, task_num, reg_num, title, state_id, due_date, tt_name)
                            index[guid] = info
                            skipped -= 1
                            updated_count += 1
                            continue  # already reloaded, skip file-check
                    except Exception:
                        pass  # non-fatal, skip tree check on error
                elif not cached.get("eos_parent_id"):
                    # First sync for this task — fetch eos_parent_id only (no card reload)
                    try:
                        td = _fetch_tree_data(guid)
                        if td:
                            cached["eos_parent_id"] = td["eos_parent_id"]
                            cached["web_url"] = td["web_url"]
                            cached["task_list_id"] = td["task_list_id"]
                            cached["item_id"] = td["item_id"]
                            cached["tree_snapshot"] = [
                                {"id": n["id"], "state": n["state"], "assigned_id": n["assigned_id"]}
                                for n in td["tree_nodes"]
                            ]
                    except Exception:
                        pass  # non-fatal

                # File-check: verify file versions haven't changed (1 request)
                if cached.get("file_docfile_rel") and cached.get("file_versions"):
                    try:
                        files_changed = _check_files_changed(
                            cached.get("web_url", ""),
                            cached["file_docfile_rel"],
                            cached["file_versions"]
                        )
                        if files_changed:
                            print(f"  📄 файл изменён: {reg_num}")
                            _, info = _download_one_task(guid, task_num, reg_num, title, state_id, due_date, tt_name, force_redownload=True)
                            index[guid] = info
                            skipped -= 1
                            updated_count += 1
                            continue
                    except Exception:
                        pass  # non-fatal
                continue
            updated_count += 1
        else:
            new_count += 1

        # Download
        print(f"[sync] {task_num}/{len(ordered)}: {reg_num} — {title[:50]}")
        try:
            _, info = _download_one_task(guid, task_num, reg_num, title, state_id, due_date, tt_name)
            index[guid] = info
        except Exception as e:
            print(f"  ⚠️ Ошибка: {e}")
            # Still add to index so we don't retry every sync
            index[guid] = {
                "file": "", "guid": guid, "reg_num": reg_num, "title": title,
                "state_id": state_id, "due_date": due_date, "task_type": tt_name,
                "synced_at": datetime.now().isoformat(), "task_num": task_num,
                "error": str(e),
            }
            continue

    # Archive tasks no longer in active tab — compact summary only
    archived = 0
    for guid, info in list(index.items()):
        if guid.startswith("_"):
            continue
        if guid not in active_guids and "archived_at" not in info:
            old_path = os.path.join(CACHE_DIR, info["file"])
            reg_num = info.get("reg_num", "")
            title = info.get("title", "")
            task_type = info.get("task_type", "")
            due_date = info.get("due_date", "")

            # Extract key fields from full .md for compact archive
            summary_body = title
            originator = ""
            dept = ""
            body_text = ""
            report_text = ""

            if os.path.exists(old_path):
                with open(old_path, 'r', encoding='utf-8') as f:
                    md = f.read()
                # Parse frontmatter
                if md.startswith("---"):
                    fm_end = md.find("---", 3)
                    if fm_end > 0:
                        fm_block = md[3:fm_end]
                        for line in fm_block.strip().split("\n"):
                            if line.startswith("title:"):
                                summary_body = line.split(":", 1)[1].strip().strip('"')
                # Extract from detail output
                # Author
                m_auth = re.search(r'\*\*Автор:\*\*\s*(.+)', md)
                if m_auth:
                    originator = m_auth.group(1).strip().split("#")[0].strip().split(",")[0].strip()
                # Department
                m_dept = re.search(r'\*\*От кого:\*\*\s*(.+)', md)
                if m_dept:
                    dept = m_dept.group(1).strip()
                # Body (text of assignment) — first paragraph after "Поручение"
                m_body = re.search(r'### Поручение\s*\n(.+?)(?:\n\*\*|### |\n---)', md, re.DOTALL)
                if m_body:
                    body_text = m_body.group(1).strip()[:500]
                # Report text
                m_report = re.search(r'\*\*Отчёт:\*\*\s*(.+)', md)
                if m_report:
                    report_text = m_report.group(1).strip()

            # Write compact summary to archive
            arc_filename = _safe_filename(reg_num, title)
            arc_path = os.path.join(ARCHIVE_DIR, arc_filename)
            if os.path.exists(arc_path):
                base, ext = os.path.splitext(arc_path)
                arc_path = f"{base}_{guid[:8]}{ext}"
            os.makedirs(ARCHIVE_DIR, exist_ok=True)

            compact = f"""# {reg_num} — {summary_body}

- **Тип:** {task_type}
- **Срок:** {due_date or "—"}
- **Автор:** {originator}
- **От кого:** {dept}
- **Поручение:** {body_text or summary_body}
- **Результат:** {report_text or "—"}
- **Архивировано:** {datetime.now().strftime("%d.%m.%Y %H:%M")}
"""
            with open(arc_path, 'w', encoding='utf-8') as f:
                f.write(compact)

            # Delete full .md and associated cached files
            if os.path.exists(old_path):
                os.remove(old_path)

            # Update index — compact entry
            info.update({
                "file": os.path.relpath(arc_path, CACHE_DIR),
                "archived_at": datetime.now().isoformat(),
                "originator": originator,
                "dept": dept,
            })
            archived += 1

    # Save tab output for instant "cached" command
    tab_buf = io.StringIO()
    with contextlib.redirect_stdout(tab_buf):
        format_tasks({"Row": ordered})
    with open(TAB_CACHE, 'w', encoding='utf-8') as f:
        f.write(tab_buf.getvalue())

    # Save index with order
    index["_meta"] = {
        "order": [_task_guid(r) for r in ordered if _task_guid(r)],
        "synced_at": datetime.now().isoformat(),
    }
    _save_index(index)

    print(f"\n✅ Синхронизация: +{new_count} новых, ~{updated_count} обновлённых, ⏭ {skipped} без изменений, 📦 {archived} в архив")


def cmd_cached():
    """Показать список задач из кэша (мгновенно, без API)."""
    if not os.path.exists(TAB_CACHE):
        print("Кэш пуст. Запустите `sed_tasks.sh sync`.", file=sys.stderr)
        sys.exit(1)
    index = _load_index()
    synced_at = index.get("_meta", {}).get("synced_at", "?")
    with open(TAB_CACHE, 'r', encoding='utf-8') as f:
        print(f"<!-- из кэша ({synced_at}) -->")
        print(f.read(), end='')


def cmd_show(task_ref):
    """Показать задачу из кэша по номеру или рег. номеру (мгновенно).
    
    show 3           — по номеру из списка
    show Исх-3.44-316/26  — по рег. номеру
    """
    index = _load_index()
    guid = None

    # Try as number
    try:
        task_num = int(task_ref)
        order = index.get("_meta", {}).get("order", [])
        if 1 <= task_num <= len(order):
            guid = order[task_num - 1]
        else:
            raise ValueError
    except ValueError:
        # Try as reg number
        for g, info in index.items():
            if g.startswith("_"):
                continue
            if info.get("reg_num") == task_ref:
                guid = g
                break
        if not guid:
            # Try partial match
            for g, info in index.items():
                if g.startswith("_"):
                    continue
                if task_ref.lower() in info.get("reg_num", "").lower():
                    guid = g
                    break

    if not guid or guid not in index:
        print(f"Задача «{task_ref}» не найдена в кэше.", file=sys.stderr)
        sys.exit(1)

    info = index[guid]
    md_path = os.path.join(CACHE_DIR, info["file"])
    if not os.path.exists(md_path):
        print(f"Файл кэша не найден: {info['file']}", file=sys.stderr)
        print(f"Запустите `sed_tasks.sh refresh {task_ref}` для обновления.", file=sys.stderr)
        sys.exit(1)

    with open(md_path, 'r', encoding='utf-8') as f:
        file_content = f.read()

    # Strip frontmatter
    if file_content.startswith("---"):
        end = file_content.find("---", 3)
        if end > 0:
            file_content = file_content[end + 3:].strip()

    synced_at = info.get("synced_at", "?")
    print(f"<!-- из кэша ({synced_at}) -->")
    sed_url = _sed_link(guid)
    if sed_url:
        print(f"🔗 [Открыть в СЭД]({sed_url})")
        print()
    print(file_content)


def cmd_refresh(task_ref):
    """Принудительно перезагрузить задачу в кэш."""
    index = _load_index()

    guid = None
    try:
        task_num = int(task_ref)
        ordered = _get_ordered_tasks()
        if 1 <= task_num <= len(ordered):
            guid = _task_guid(ordered[task_num - 1])
    except ValueError:
        for g, info in index.items():
            if g.startswith("_"):
                continue
            if info.get("reg_num") == task_ref:
                guid = g
                break

    if not guid:
        # Try to find in current tab
        ordered = _get_ordered_tasks()
        for i, row in enumerate(ordered):
            reg = clean(row.get("MyWorkspaceDocLookup_RegNumber", ""))
            if reg == task_ref or task_ref in (clean(row.get("Title") or "") or ""):
                guid = _task_guid(row)
                task_num = i + 1
                break

    if not guid:
        print(f"Задача «{task_ref}» не найдена.", file=sys.stderr)
        sys.exit(1)

    # Get task metadata from tab
    ordered = _get_ordered_tasks()
    row = None
    for r in ordered:
        if _task_guid(r) == guid:
            row = r
            break
    
    if not row:
        print(f"Задача не найдена в текущем tab.", file=sys.stderr)
        sys.exit(1)

    # Remove old cache entry
    if guid in index:
        old_path = os.path.join(CACHE_DIR, index[guid]["file"])
        if os.path.exists(old_path):
            os.remove(old_path)
        del index[guid]

    # Download
    i = ordered.index(row) + 1
    reg_num = clean(row.get("MyWorkspaceDocLookup_RegNumber", ""))
    title = clean(row.get("Title") or row.get("MyWorkspaceDocLookup_Title") or "")
    state_id = row.get("StateId", "")
    due_date = row.get("DueDate", "")
    tt_id = str(row.get("TaskTypeId", "?"))
    tt_name = TT_NAMES.get(tt_id, f"Тип{tt_id}")

    print(f"[refresh] {reg_num} — {title[:50]}")
    _delete_task_files(reg_num)
    _, info = _download_one_task(guid, i, reg_num, title, state_id, due_date, tt_name)
    index[guid] = info
    _save_index(index)
    print(f"✅ Задача обновлена в кэше.")


def cmd_search(query):
    """Поиск по архиву и активным задачам по текстовому запросу.
    
    search стоимость ИИ
    search Острова-65
    """
    query_lower = query.lower()
    results = []
    
    # Search in active tasks
    if os.path.isdir(ACTIVE_DIR):
        for fname in sorted(os.listdir(ACTIVE_DIR)):
            if not fname.endswith(".md"):
                continue
            fpath = os.path.join(ACTIVE_DIR, fname)
            with open(fpath, 'r', encoding='utf-8') as f:
                content = f.read()
            if query_lower in content.lower():
                # Extract first line (title from frontmatter or markdown)
                first_line = ""
                for line in content.split("\n"):
                    line = line.strip()
                    if line and not line.startswith("---") and not line.startswith("guid:") and not line.startswith("task_num:"):
                        first_line = line
                        break
                results.append(("📋", first_line, fpath))
    
    # Search in archive
    if os.path.isdir(ARCHIVE_DIR):
        for fname in sorted(os.listdir(ARCHIVE_DIR)):
            if not fname.endswith(".md"):
                continue
            fpath = os.path.join(ARCHIVE_DIR, fname)
            with open(fpath, 'r', encoding='utf-8') as f:
                content = f.read()
            if query_lower in content.lower():
                first_line = content.split("\n")[0].strip()
                results.append(("📦", first_line, fpath))
    
    if not results:
        print(f"По запросу «{query}» ничего не найдено.")
        return
    
    print(f"Найдено {len(results)} результатов по запросу «{query}»:\n")
    for icon, title, fpath in results:
        rel = os.path.relpath(fpath, CACHE_DIR)
        print(f"{icon} {title}")
        print(f"   📁 {rel}\n")


def main():
    global session
    cmd = sys.argv[1] if len(sys.argv) > 1 else "tab"

    if cmd == "tab":
        cmd_tab()
    elif cmd == "tabjson":
        cmd_tab_json()
    elif cmd == "detail":
        # detail <task_num> [--files-only] — номер из tab (1-based)
        # detail --id <GUID> [--files-only] — по GUID
        files_only = "--files-only" in sys.argv
        if len(sys.argv) > 2:
            arg = sys.argv[2]
            if arg == "--id" and len(sys.argv) > 3:
                cmd_detail(task_id=sys.argv[3], files_only=files_only)
            elif arg == "--files-only" and len(sys.argv) > 3:
                try:
                    cmd_detail(task_num=int(sys.argv[3]), files_only=True)
                except ValueError:
                    print(f"ERROR: укажите номер задачи", file=sys.stderr)
                    sys.exit(1)
            else:
                try:
                    cmd_detail(task_num=int(arg), files_only=files_only)
                except ValueError:
                    print("ERROR: укажите номер задачи", file=sys.stderr)
                    sys.exit(1)
    elif cmd == "sync":
        cmd_sync()
    elif cmd == "cached":
        cmd_cached()
    elif cmd == "show":
        if len(sys.argv) > 2:
            cmd_show(task_ref=sys.argv[2])
        else:
            print("ERROR: укажите номер или рег.номер задачи", file=sys.stderr)
            sys.exit(1)
    elif cmd == "search":
        if len(sys.argv) > 2:
            cmd_search(query=" ".join(sys.argv[2:]))
        else:
            print("ERROR: укажите поисковый запрос", file=sys.stderr)
            sys.exit(1)
    elif cmd == "refresh":
        if len(sys.argv) > 2:
            for arg in sys.argv[2:]:
                try:
                    cmd_refresh(task_ref=str(int(arg)))
                except ValueError:
                    print(f"ERROR: номер задачи должен быть числом: {arg}", file=sys.stderr)
                    sys.exit(1)
        else:
            print("ERROR: укажите номер задачи для refresh", file=sys.stderr)
            sys.exit(1)
    elif cmd == "active":
        cmd_active()
    elif cmd == "done":
        if len(sys.argv) > 2:
            d_ref = sys.argv[2]
            d_text = None
            df = None
            args = sys.argv[3:]
            i = 0
            while i < len(args):
                if args[i] == "--date-fact" and i + 1 < len(args):
                    df = args[i + 1]
                    i += 2
                elif not args[i].startswith("--"):
                    d_text = " ".join(args[i:])
                    break
                else:
                    i += 1
            cmd_done(task_ref=d_ref, text=d_text, date_fact=df)
        else:
            print("ERROR: укажите номер или рег. номер задачи", file=sys.stderr)
            print("Формат: done <номер|рег№> \"текст\" [--date-fact DD.MM.YYYY HH:MM]", file=sys.stderr)
            sys.exit(1)
    elif cmd == "all":
        cmd_all()
    elif cmd == "overdue":
        cmd_overdue()
    elif cmd == "new":
        cmd_new()
    elif cmd == "tree":
        if len(sys.argv) > 2:
            for arg in sys.argv[2:]:
                try:
                    cmd_tree(task_num=int(arg))
                except ValueError:
                    print(f"ERROR: номер задачи должен быть числом: {arg}", file=sys.stderr)
                    sys.exit(1)
        else:
            print("ERROR: укажите номер задачи для tree", file=sys.stderr)
            sys.exit(1)
    elif cmd == "completed":
        cmd_completed()
    elif cmd == "ack":
        if len(sys.argv) > 2:
            ack_ref = sys.argv[2]
            ack_comment = "Ознакомлен"
            args = sys.argv[3:]
            i = 0
            while i < len(args):
                if args[i] == "--comment" and i + 1 < len(args):
                    ack_comment = args[i + 1]
                    i += 2
                else:
                    i += 1
            cmd_ack(task_ref=ack_ref, comment=ack_comment)
        else:
            print("ERROR: укажите номер или рег. номер задачи для ack", file=sys.stderr)
            print("Формат: ack <номер|рег№> [--comment \"текст\"]", file=sys.stderr)
            sys.exit(1)
    elif cmd == "complete":
        if len(sys.argv) > 2:
            c_ref = sys.argv[2]
            rt = None
            df = None
            yes = False
            args = sys.argv[3:]
            i = 0
            while i < len(args):
                if args[i] == "--date-fact" and i + 1 < len(args):
                    df = args[i + 1]
                    i += 2
                elif args[i] == "--yes":
                    yes = True
                    i += 1
                elif not args[i].startswith("--"):
                    rt = " ".join(args[i:])
                    break
                else:
                    i += 1
            if not rt:
                print("ERROR: укажите текст отчёта", file=sys.stderr)
                print("Формат: complete <номер|рег№> [--yes] \"текст отчёта\" [--date-fact DD.MM.YYYY HH:MM]", file=sys.stderr)
                sys.exit(1)
            cmd_complete(task_ref=c_ref, report_text=rt, date_fact=df, confirm=yes)
        else:
            print("ERROR: укажите номер или рег. номер задачи", file=sys.stderr)
            print("Формат: complete <номер|рег№> [--yes] [текст отчёта] [--date-fact DD.MM.YYYY HH:MM]", file=sys.stderr)
            sys.exit(1)
    elif cmd == "whoami":
        force = "--refresh" in sys.argv
        me = myself(force=force)
        print(f"ID: {me['id']} | login: {me.get('login','')} | surname: {me.get('surname','')} | source: {me.get('source','')} | key: {me.get('key','')}")
        print(f"Кэш: {_USER_ID_CACHE_FILE}")
    elif cmd == "find":
        if len(sys.argv) > 2:
            cmd_search(" ".join(sys.argv[2:]))
        else:
            print("ERROR: укажите поисковый запрос", file=sys.stderr)
            sys.exit(1)
    else:
        print(f"ERROR: неизвестная команда: {cmd}", file=sys.stderr)
        print("Доступные команды: tab, sync, cached, show, refresh, active, done, completed, all, overdue, new, detail, tree, ack, complete, find", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
