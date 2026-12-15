# Commission Tree — REST API для дерева поручений

## ⚠️ PITFALLS (все обнаружены на практике)

1. **ListId НЕ хардкодить!** У каждого web свой список. Берётся из `_parse_card_meta(html)['ListId']`. Пример: `/Docs35/Internal35-02` → `e2aac808-...`, `/Docs91/In-Out91-01` → `a881cb95-...`.

2. **WebUrl из meta — относительный!** `meta['WebUrl']` = `/Docs35/Internal35-02`. Для REST нужен полный URL: `'https://sed.admsakhalin.ru' + web_url`. НЕ `urljoin(SITE_URL, web_url)` — SITE_URL содержит `/RM-User`.

3. **TaskUniqueId ≠ ID!** `ID` = SP GUID (для personaltransfer.ashx), `TaskUniqueId` = EOS GUID (ДРУГОЙ!). Берём из `MyWorkspaceExecute` URL: `re.search(r'TaskId=([a-f0-9-]+)', exec_url)`.

4. **Originator ≠ Author:** `Originator` = кто поручил (UI: «Автор д.лицо»), `Author` = кто создал SP элемент. Для дерева — Originator.

5. **EosParentID содержит NBSP** (`\xa0`): `"21\xa01414"`. CAML: `.replace('\xa0', '')`.

6. **LicenseUser поля НЕ в CAML ViewFields!** Originator и Controller — тип LicenseUser (EOS-специфичный). Их включение в ViewFields → 0 results (silent failure). AssignedTo — тип User (стандартный SP) — работает в CAML, но возвращает `AssignedToId` (число). Единственный способ получить Originator/AssignedTo полные имена — per-item FieldValuesAsText запрос. См. `references/caml-field-types.md`.

7. **DispForm НЕ работает!** Использовать `personaltransfer.ashx` + `_parse_card_meta()`.

8. **TreeIndex — НЕ иерархический!** У всех items одного документа (один EosParentID) TreeIndex **одинаковый** — это ID "темы/потока", а не позиция в дереве. Prefix matching по TreeIndex даёт ложную иерархию. Правильный подход: иерархия через фамилии Originator ↔ AssignedTo (см. архитектуру v2.2).

9. **NTLM sessions НЕ thread-safe.** Нельзя параллелить FVT-запросы через ThreadPoolExecutor — JSON decode error. Только последовательные (~0.1 сек/шт с keep-alive). 22 items ≈ 2 сек.

10. **`$batch` endpoint возвращает 403.** Попытка запаковать N FVT-запросов в один `$batch` POST → 403 Forbidden. Нужен form digest, но даже с ним — 403. Только по одному FVT за раз.

11. **REST `$select=Originator` не работает.** Originator (LicenseUser) не входит в стандартные поля REST items endpoint — `KeyError: 'd'` при `$select=Originator`. Только через FieldValuesAsText.

## Архитектура (v2.2 — группировка по Originator)

**Пять функций, от тяжёлой к лёгкой:**

| Функция | Запросы | Время | Что возвращает |
|---------|---------|-------|----------------|
| `_fetch_tree_data(guid, card_html=None)` | card* + FVT + digest + CAML + N×FVT | ~5-15 сек | Полные данные + `fvt_map` с Originator/AssignedTo для каждого item |
| `_fetch_eos_parent_id(web_url, list_id, item_id)` | 1 FVT | ~1 сек | `(EosParentID, Originator, Controller, AssignedTo)` tuple |
| `_fetch_tree_by_eosid(web_url, list_id, eos_parent_id, ..., skip_fvt=False)` | digest + CAML (+ опц. N×FVT) | ~3 сек (skip) / ~5 сек (FVT) | tree_nodes[] + `fvt_map{}`. `skip_fvt=True` → без имён (для tree-check) |
| `_check_tree_changed(eos_parent_id, web_url, list_id, old_snapshot)` | digest + 1 CAML (skip_fvt) | ~3 сек | True/False (сравнивает {id, state, assigned_id} со snapshot) |
| `_render_tree(td, fvt=None, highlight_id=None)` | 0 (чистый рендер) | мгновенно | Markdown-дерево с группировкой по (title, originator) |

**\* `card_html=None`** — если передан (из `_last_card_html`), карточка не грузится повторно. Экономия ~5 сек.

**Per-item FVT:** `_fetch_tree_by_eosid(skip_fvt=False)` делает FVT-запрос для каждого tree item → получает `Originator` (кто создал поручение) и `AssignedTo` (полное ФИО исполнителя). Результат сохраняется в `fvt_map[item_id]`. С keep-alive: ~0.1 сек/шт, 22 items ≈ 2 сек.

**`_render_tree(td)` v2.2 — группировка + иерархия по фамилиям:**
1. **Группировка:** items с одинаковым `(title, originator_short)` → один узел. Все исполнители показываются списком (не отдельными узлами). Например: Борисов назначил 11 человек → один узел с 11 строками `→ ФИО | срок | статус`.
2. **Иерархия:** для каждого узла ищется родитель — группа, где один из исполнителей (`assigned_name`) совпадает по **фамилии** с `originator_short` текущего узла. Root = Originator совпадает с `root_originator` из FVT корневого item.
3. **StateId иконка узла** = худший (самый активный) статус среди исполнителей.
4. `highlight_id` → ⭐ рядом с конкретным item (основная задача).

**`fvt` parameter** — FVT корневого элемента (для заголовка: DocLink, ParentInfo). Если None, заголовок пропускается. Используется и в `cmd_tree()` (интерактивный вывод), и в `_download_one_task()` (сохранение в .md).

**Паттерн tree-check при sync** (не нужна карточка, `skip_fvt=True`):
```python
# Из индекса берём сохранённые eos_parent_id, web_url, task_list_id
# old_snapshot = [{'id': 7680, 'state': '101', 'assigned_id': 13238}, ...]
# _fetch_tree_by_eosid(skip_fvt=True) — digest + CAML only, без N×FVT (~3 сек)
changed = _check_tree_changed(cached['eos_parent_id'], cached['web_url'], 
                              cached['task_list_id'], cached.get('tree_snapshot', []))
if changed:
    # Полная перезагрузка задачи через _download_one_task()
    # _fetch_tree_by_eosid(skip_fvt=False) — с FVT для имён
```

## Sync: tree-check логика

### Полная логика sync

```
1. fetch_tab() → все активные задачи (GUID, state_id, reg_num, title)
   ~3-5 сек

2. Для каждой задачи:
   ├─ НОВАЯ (GUID нет в индексе)
   │  → _download_one_task(): detail + _fetch_tree_data + _render_tree
   │  → сохраняет .md, eos_parent_id, tree_snapshot в индекс
   │  ~15-20 сек
   │
   ├─ ИЗМЕНЁННАЯ (state_id ≠ кэш)
   │  → то же что НОВАЯ
   │  ~15-20 сек
   │
   └─ БЕЗ ИЗМЕНЕНИЙ (state_id = кэш)
      ├─ Есть eos_parent_id → _check_tree_changed() (~3 сек)
      │  ├─ Изменилось → _download_one_task() (~15-20 сек)
      │  └─ Не изменилось → skip
      │
      └─ Нет eos_parent_id → _fetch_tree_data() (~20 сек)
         → сохраняет eos_parent_id + tree_snapshot для будущих sync'ов
         ⚠️ Может упасть из-за WAF (см. ниже)

3. Пропавшие из tab → архив (compact карточка)
```

### WAF проблема при первом sync без eos

Когда в индексе нет `eos_parent_id`, sync вызывает `_fetch_tree_data(guid)` — это загружает HTML-карточку через `personaltransfer.ashx` (~5-10 сек), потом FVT + CAML. При 9 задачах подряд — это 9 × ~20 сек = ~3 мин, и WAF блокирует ~5 из 9 запросов.

**Текущее поведение:** задачи без eos пропускаются при sync, получат eos при следующем sync или при `refresh N`. Не критично — tree-check начнёт работать после 2-3 sync'ов.

**TODO:** заменить на лёгкий REST-запрос по TaskUniqueId (без загрузки карточки) — тогда ~3 сек на задачу, без WAF проблем. Попытка `GET items?$filter=TaskUniqueId eq guid'...'` вернула 400 — нужно исправить формат.

## REST API Pattern

```python
session = _requests_session()
web_url = 'https://sed.admsakhalin.ru' + meta['WebUrl']  # /Docs35/... → full
list_id = meta['ListId']  # varies per web!
item_id = meta['ItemId']  # int

# FieldValuesAsText — все поля как текст
r = session.get(f"{web_url}/_api/web/lists('{list_id}')/items({item_id})/FieldValuesAsText",
    headers={'Accept': 'application/json;odata=verbose'}, timeout=15)

# Form digest для write operations
r = session.post(f"{web_url}/_api/contextinfo",
    headers={'Accept': 'application/json;odata=verbose'}, timeout=15)
digest = r.json()['d']['GetContextWebInformation']['FormDigestValue']
```

## CAML-запрос всех поручений документа (оптимизированный)

Один запрос с расширенными ViewFields — получает все данные для дерева без N+1 FVT:

```python
caml = f'<View><Query><Where><Eq><FieldRef Name="EosParentID" /><Value Type="Text">{eos_parent_id}</Value></Eq></Where></Query><ViewFields><FieldRef Name="ID" /><FieldRef Name="Title" /><FieldRef Name="TreeIndex" /><FieldRef Name="DueDate" /><FieldRef Name="AssignedTo" /><FieldRef Name="StateId" /><FieldRef Name="TaskTypeId" /><FieldRef Name="IsMain" /><FieldRef Name="Created" /></ViewFields><RowLimit>200</RowLimit></View>'

r = session.post(f"{web_url}/_api/web/lists('{list_id}')/getitems",
    headers={'Accept': 'application/json;odata=verbose',
             'Content-Type': 'application/json;odata=verbose',
             'X-RequestDigest': digest},
    json={"query": {"__metadata": {"type": "SP.CamlQuery"}, "ViewXml": caml}},
    timeout=30)
```

## TreeIndex — НЕ иерархический!

**⚠️ TreeIndex одинаковый у всех items одного документа** (одного EosParentID). Это ID "темы/потока", не позиция в дереве. Prefix matching по TreeIndex даёт ложную иерархию (все узлы на одном уровне).

**Правильная иерархия (v2.2):** строится по совпадению фамилий Originator ↔ AssignedTo. Для каждого узла ищется родительская группа, где один из исполнителей совпадает по фамилии с Originator текущего узла. Root = Originator совпадает с root_originator из FVT корневого item.

## StateId маппинг (число → текст для рендера)

CAML getitems возвращает числовой StateId. `state_text()` маппит в текст:

| StateId | Текст | Иконка |
|---------|-------|--------|
| 100 | На исполнении | 🔄 |
| 101 | На исполнении | 🔄 |
| 102 | Не начато | ⬜ |
| 103 | На контроле | ⚠️ |
| 104 | Завершено | ✅ |

## Ключевые поля FieldValuesAsText

| Поле | Для чего |
|------|----------|
| `Originator` | Кто поручил (UI: «Автор д.лицо») |
| `Author` | Кто создал SP элемент (НЕ путать!) |
| `AssignedTo` | Исполнитель |
| `Controller` | Контролёр |
| `StateId` | Статус |
| `TreeIndex` | Hex-путь parent-child |
| `EosParentID` | Корневой ID документа (NBSP!) |
| `DocLink` | Рег. номер |
| `DueDate` | Срок |
| `Created` | Дата поручения |
| `IsMain` | Основная задача (Да/Нет) |

## 🚧 TODO / Known Issues

1. **~~AssignedToId resolver.~~** ✅ RESOLVED в v2.2 — per-item FVT получает полные имена Originator и AssignedTo. `ID:NNNN` больше не показывается.

2. **Лёгкий REST для ItemId/EosParentID без карточки.** Попытка: `GET items?$filter=TaskUniqueId eq guid'...'&$select=Id,EosParentID` → 400 (InvalidClientQueryException). Нужен другой формат OData guid. Если заработает — первый sync без eos будет ~3 сек/задача вместо ~20 сек с WAF-рисками.

3. **Edge case: одинаковые фамилии.** Если два исполнителя с одинаковой фамилией в разных ветках дерева — алгоритм calc_level может выбрать неправильного родителя. Пока не встречалось на практике, но потенциальная проблема.
