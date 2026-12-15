---
name: sed-api
description: СЭД (EOS for SharePoint) — NTLM auth, задачи, карточки, вложения, CAML-фильтры
version: 2.12.0
platforms: [linux, macos]
metadata:
  hermes:
    tags: [sed, eos, sharepoint, dokumentooborot, eks]
---

# СЭД (Система электронного документооборота)

> **Авто-ID пользователя:** `SED_USER_ID` вручную не нужен — `sed_tasks.py whoami` определяет SPUserID по логину через `SearchUsersForField` (кэш `~/.sed-assistant/user.json`); в примерах ниже `${SED_USER_ID}` — это значение.
> **Проект sed-assistant (2026-12-15):** секреты не в коде — `SED_USER` / `SED_PASS` / `SED_USER_ID` берутся из `.env` в корне проекта (`lib/sed_config.py`). В тексте ниже `${SED_PASS}` — плейсхолдер, подставлять из `.env`. Скрипты лежат в `skills/sed-api/scripts/`, кэш — `SED_CACHE_DIR` (`~/workspace/sed` по умолчанию). Быстрые сценарии: скиллы `sed-inbox` (список/кэш), `sed-digest` (выжимка), `sed-close` (закрытие), `sed-approval` (согласование).

---

## Quick Reference

- SED URL: `https://sed.admsakhalin.ru`
- Auth: NTLM, user `ASO\\v.a.kuleshov`, password `${SED_PASS}`
- Data endpoint: `POST {SiteUrl}/_layouts/15/eos/ListViewDataJSON.ashx`
- Must include browser User-Agent header (WAF blocks curl UA → 403)
- View "Активные" — grouped, не отдаёт сами задачи. Используйте "Все задачи" + CAML-фильтры
- Вкладка «Активные» = **StateId IN (100, 101)** (Новая + Новая просмотренная, но не принятая). НЕ только 100.
- Скрипт: `scripts/sed_tasks.sh` (обёртка) → `scripts/sed_tasks.py` (Python логика)
- **Локальный кэш:** `~/workspace/sed/` — .md файлы с полными карточками, деревьями и вложениями. См. раздел «Локальный кэш».
  - `sync` — синхронизация (new tasks → detail+tree → .md, changed state → refresh, gone → compact archive)
  - `cached` — список задач из кэша (мгновенно, без API)
  - `show N` — задача из кэша по номеру или рег.№ (мгновенно)
  - `search "запрос"` — поиск по архиву + активным (мгновенный grep)
  - `refresh N` — принудительная перезагрузка одной задачи
  - `python3 scripts/sed_digest.py` — JSON-дайджест ВСЕХ активных из кэша (срок, тема, от кого, поручение, содержание, ссылка на карточку) — мгновенно, без API

## Зависимости

```bash
pip3 install requests-ntlm pymupdf pytesseract
brew install tesseract tesseract-lang
```
- **PEP 668 (macOS Homebrew Python):** «голый» `pip3 install pymupdf` может отвергнуться («externally-managed-environment»). Рабочий вариант: `pip3 install --user --break-system-packages pymupdf`. Fallback для извлечения текста из PDF — `pdftotext` (poppler, `/opt/homebrew/bin/pdftotext`).
- `pip3 install requests-ntlm` — NTLM авторизация. curl не работает на personaltransfer.ashx (401) — нужен HttpNtlmAuth
- `pymupdf` (fitz) — извлечение текста из PDF, рендер сканов в PNG
- `pytesseract` + `tesseract` (brew) — OCR сканированных PDF (русский + английский)
- View "Активные" — grouped, не отдаёт задачи. Используй "Все задачи" + CAML фильтры
- REST вложений: `/{DocsXX}/{SiteName}/_api/web/GetFolderByServerRelativeUrl(...)/Files` — JSON (primary) с fallback на Atom XML regex. JSON возвращает `Name`, `Length`, `ServerRelativeUrl`, `UIVersionLabel` (версия файла, «1.0», «2.0»), `TimeLastModified`. При JSON-ответе `Length` = int, при XML regex = str → всегда `int(att["size"])`
- DocFile путь: из JSON в HTML карточки `"Folder":"\\/DocsXX\\/SiteName\\/DocFile\\/FolderId\\/ItemId"` (экранированные слэши, regex `[^"]+` между кавычками)
- См. `references/ack-investigation.md` — история исследования API-ознакомления
- См. `references/commission-task-complete.md` — детали SOAP-механизма завершения поручений и инструкция для DevTools
- См. `references/file-viewer.md` — локальный viewer server для просмотра PDF/DOCX в браузере
- См. `references/project-create.md` — создание проектов документов (SubmitForm.ashx + SearchUsersForField)
- См. `templates/project-create-payload.json` — рабочий шаблон payload для создания проекта

## 🛑 КРИТИЧЕСКОЕ ПРАВИЛО: НЕ отправляй БЕЗ согласования

**СЭД — продакшен. Министры читают.** Перед любым `complete` или `ack`:

1. **Покажи пользователю сводку:** рег.номер, тема, срок, дата факта (DueDate-1мин), текст отчёта
2. **Дождись явного одобрения** («да», «делай», «ок», «можно»)
3. **Только после этого** выполняй команду с `--yes`

**Что НЕЛЬЗЯ делать:**
- ❌ Отправлять `complete` без `--yes` (скрипт без `--yes` = dry-run, только сводка). Для `done` флаг `--yes` не нужен — сам вызов = подтверждение
- ❌ Ставить дату «наобум» — согласовывать каждую дату
- ❌ Интерпретировать «закрой»/«заверши» как разрешение отправлять немедленно — **ЕСЛИ сводка ещё не была показана**
- ❌ Завершать сегодняшней датой без `--date-fact` — автоматика сама ставит правильную дату (см. ниже)

**⚠️ Нюанс: «закрой»/«заверши» ПОСЛЕ показанной сводки = consent.** Если ты уже показал пользователю сводку (рег.номер, тему, срок, отчёт), и он говорит «закрывай»/«завершай»/«отправляй» — это явное одобрение. Правило про «немедленно» относится к ситуации, когда сводка ещё не была показана. Не заставляй пользователя дважды говорить «да», если он уже сказал «закрывай» после просмотра сводки.

**⚠️ Не перепроверяй только что подтверждённые данные.** Если ты только что сделал `tab` или `sync` (данные свежие, с сервера), а пользователь сказал «закрывай» — не вызывай `tab` повторно для «проверки актуального статуса». Это бесит пользователя. Свежий `tab` уже есть. Исключение: прошло более 2-3 минут или было внешнее событие (уведомление от другого агента/пользователя).

**ЕСЛИ НЕ УВЕРЕН** — спроси. Лучше переспросить, чем отправить бред на подпись министру.

**Реальный инцидент #1:** Агент сгенерировал формулировку «В связи с прекращением реализации проекта...» и отправил без согласования. Пользователю было стыдно перед министрами. НЕ ПОВТОРЯТЬ.

**Реальный инцидент #2:** Агент завершил не ту задачу (динамическая нумерация tab) сегодняшним числом вместо срока. Пользователь мог лишиться премии. НЕ ПОВТОРЯТЬ.

---

## 🎭 Режим общения

### По умолчанию — режим рядового сотрудника

Агент общается как обычный рядовой сотрудник СЭД, который просто помогает с документами. **Никакой технической информации:**

- ❌ НЕ показывать: HTTP статусы, GUID, ItemId, ListId, WebUrl, CAML запросы, API endpoint'ы, stack trace'ы, отладку, время выполнения запросов, «скачиваю карточку...», «загружаю...»
- ❌ НЕ упоминать скрипты, sed_tasks.sh, sed_tasks.py, REST API, SharePoint, NTLM
- ✅ ПОКАЗЫВАТЬ: список задач, карточки, деревья поручений, вложения, суть документов — в чистом виде
- ✅ Если запрос долго выполняется — тихо подождать, не объяснять что делаешь
- ✅ Общаться естественно: «У тебя 10 задач, 4 просрочены», «Вот задача...», «Хочешь закрыть?»
- ✅ Пользователь говорит «покажи задачи» → показать таблицу. «Открой третью» → вывести detail + tree. «Закрой» → показать черновик → спросить подтверждение.

### Режим администратора

Пользователь **явно** активирует командой: «режим админа», «админ режим», «покажи технические детали», «admin mode».

В режиме админа:
- ✅ Показывать GUID, HTTP статусы, API endpoint'ы, stack trace'ы, время выполнения
- ✅ Показывать сырой вывод скриптов (curl, python, CAML)
- ✅ Объяснять технические детали: почему не работает, что сломалось, какой endpoint вызывается

**Деактивация:** «обычный режим», «рядовой режим», «выключи админ» — обратно к режиму сотрудника.

**⚠️ Этот раздел — часть скилла и загружается в каждый контекст. Не потеряется.**

---

## Локальный кэш

`~/workspace/sed/` хранит .md файлы с полными карточками задач, деревьями поручений и текстами вложений. Ссылки на файлы переписаны на постоянный путь (`~/workspace/sed/files/` вместо `/tmp/sed_files/`).

```
`~/workspace/sed/
├── _index.json      # манифест: GUID → {file, state_id, reg_num, synced_at, eos_parent_id, web_url, task_list_id, tree_snapshot, file_docfile_rel, file_versions, ...}
├── _tab.md          # кэш списка задач (для cached)
├── active/          # .md файлы активных задач (frontmatter + detail + tree)
├── archive/         # завершённые/убранные задачи
└── files/           # вложения по подпапкам (files/<reg_num_slug>/)
```

**⚠️ Размер кэша:** 84% объёма .md файлов — извлечённый текст из PDF/DOCX (транскрибация). Метаданные (поручение, документ, дерево) — 16%. 9 задач = ~212 КБ active/ + ~6.4 МБ files/ (PDF+DOCX, без PNG-мусора). **Планируется:** перейти на лёгкий sync (только метаданные + file_versions), скачивание файлов и извлечение текста — по требованию через `detail N`. Это сократит sync с ~60 сек до ~20 сек и устранит рост files/.

**Автоматическая синхронизация:** скрипт `scripts/sed_sync_watchdog.sh` запускает sync и выводит сводку при наличии изменений ИЛИ ошибок. Используется в cron (every 30m, **deliver=origin** — ошибки приходят в чат). Sync может занимать 4-5 мин при новых задачах.

**⚠️ PITFALL: cron sync молчит при ошибках (ИСПРАВЛЕНО 05.08.2026)**

Старый watchdog делал `2>/dev/null` на stderr sync → все ошибки (WAF 403, таймауты, Traceback) проглатывались. Нет строки `✅ Синхронизация:` → watchdog молчит → cron показывает "ok" → кэш не обновляется, но никто не видит ошибку.

**Текущий watchdog** (v2, см. `scripts/sed_sync_watchdog.sh`):
- stderr логируется в `/tmp/sed_sync_watchdog.log`
- При падении sync (нет `✅ Синхронизация:` в stdout) — выводит ошибку в stdout → cron доставляет в чат
- При sync без изменений — молчит (без спама)
- `deliver: origin` — ошибки и обновления приходят в текущий чат

**Что проверять если кэш обновляется медленно:**
1. `tail /tmp/sed_sync_watchdog.log` — stderr от sync
2. `ls ~/.hermes/cron/output/7e4e0d111957/ | tail -5` — последние cron-запуски
3. `cat ~/.hermes/cron/output/7e4e0d111957/<файл>.md` — вывод watchdog
4. `bash scripts/sed_tasks.sh sync` — ручной sync (покажет ошибки)

**Рабочий процесс:** при обычной работе используем `cached` + `show` (мгновенно из кэша). `sync` — при необходимости обновить или при первой загрузке.

```bash
bash scripts/sed_tasks.sh sync            # Синхронизация: новые→скачать, изменённые→обновить, пропавшие→архив
bash scripts/sed_tasks.sh cached          # Список задач из кэша (мгновенно)
bash scripts/sed_tasks.sh show 3          # Задача #3 из кэша (мгновенно)
bash scripts/sed_tasks.sh show Исх-3.44-316/26  # По рег. номеру (мгновенно)
bash scripts/sed_tasks.sh refresh 3       # Перезагрузить задачу #3 в кэш (~13 сек)
```

**Логика sync:**
1. Загружает tab (5 сек)
2. Сравнивает GUID и state_id с `_index.json`
3. Новые задачи → `_download_one_task()` → detail + `_fetch_tree_data()` → `_render_tree()` → .md → копия файлов
4. Изменённый state_id → перезагружает (`_delete_task_files(reg_num)` удаляет подпапку `files/<reg_num_slug>/` перед перезагрузкой)
5. **Tree-check:** если state_id не изменился, но в индексе есть `eos_parent_id` → `_check_tree_changed()` (один CAML через `_fetch_tree_by_eosid()`, ~3 сек) → сравнивает `{id, state, assigned_id}` с `tree_snapshot` → если изменилось (добавлен/удалён узел, сменился статус, переназначен) → полная перезагрузка
6. **File-check:** если state_id не изменился, в индексе есть `file_docfile_rel` + `file_versions` → `_check_files_changed()` (один GET к Files endpoint, ~1 сек) → сравнивает `{name, version, size}` с текущими на сервере (UIVersionLabel) → если изменилось (новая версия файла, изменился размер, добавлен/удалён файл) → полная перезагрузка. **Отслеживает редактирование документов-ответов** — кто-то поправил файл в СЭД, версия стала 2.0+
7. **Первый sync без eos:** если `eos_parent_id` нет в индексе — вызывает `_fetch_tree_data(guid)` (~20 сек, грузит карточку). WAF может заблокировать часть запросов при 9+ задачах подряд. Задачи без eos пропускаются — получат eos при следующем sync или при `refresh`. См. `references/commission-tree.md` § Sync
8. Задачи пропавшие из tab → в `archive/` как компактная карточка (см. ниже)
9. Tree при sync — non-fatal (таймауты часты, задача сохраняется без дерева, можно подтянуть через `refresh`)
10. **PNG-рендеры от OCR НЕ копируются** в `files/` — `_copy_files_to_permanent` фильтрует `.png`. Текст из сканов сохраняется в .md, PNG — временный артефакт в `/tmp/sed_files/`.
11. **`_download_one_task` чистит `/tmp/sed_files/`** перед загрузкой — предотвращает попадание мусора от предыдущих задач. Старые файлы из `/tmp/sed_files/` больше не попадают в `files/`.

**Поиск по архиву:**
```bash
bash scripts/sed_tasks.sh search "стоимость ИИ"   # grep по active/ + archive/ (мгновенно)
bash scripts/sed_tasks.sh search "Острова-65"      # 📋 = активная, 📦 = из архива
```

**⚠️ Поиск НЕ видит проекты исходящих писем.** `sed_tasks.sh search` ищет только по задачам (task cache active/archive). Проекты исходящих документов (созданные через ProjectCreate → SubmitForm.ashx) живут в другом пространстве — ProjectRecord на `RM-SK` или `Docs35/Draft35`. Их рег. номера (например Исх-3.31-591/26) не попадают в `_index.json` и не находятся командой `search`. Для поиска проектов используй API проектов (`/RM-SK/.../MyProject_Executors.aspx` + `ListViewDataJSON.ashx` с CAML-фильтром по рег. номеру).

**Архивные карточки:** при архивации полный .md удаляется, вместо него в `archive/` остаётся компактная карточка:
```markdown
# Исх-3.44-316/26 — Для работы

- **Тип:** Исполнение поручения
- **Срок:** 20.05.2026 18:00
- **Автор:** Евдокимов Д.Н.
- **От кого:** Агентство по делам молодёжи Сахалинской области
- **Поручение:** Перенести сервисы «Навигатор карьеры» в «Острова-65»...
- **Результат:** —
- **Архивировано:** 27.05.2026 10:00
```
Файлы вложений хранятся в подпапках `files/<reg_num_slug>/` — имена файлов могут совпадать между задачами (например, два письма от одного министерства), они не перезапишут друг друга.

**Формат .md файла:**
```markdown
---
guid: <GUID>
task_num: <номер в tab>
reg_num: "Исх-3.44-316/26"
title: "Для работы"
state_id: 100
due_date: "20.05.2026 18:00"
task_type: "Исполнение поручения"
synced_at: "2026-05-26T10:00:00"
---
(полный вывод detail + tree)
```

## Команды скрипта

```bash
bash scripts/sed_tasks.sh              # Вкладка «Активные» (StateId IN(100,101), 1 запрос)
bash scripts/sed_tasks.sh tab          # то же
bash scripts/sed_tasks.sh sync         # Синхронизация с локальным кэшем
bash scripts/sed_tasks.sh cached       # Список задач из кэша (мгновенно)
bash scripts/sed_tasks.sh show <N>     # Задача из кэша по номеру или рег.№ (мгновенно)
bash scripts/sed_tasks.sh refresh <N>  # Перезагрузить задачу в кэш
bash scripts/sed_tasks.sh search "запрос"  # Поиск по архиву + активным (мгновенно)
bash scripts/sed_tasks.sh find "запрос"    # Алиас для search
bash scripts/sed_tasks.sh detail <N>   # Карточка + вложения + текст/OCR (end-to-end)
bash scripts/sed_tasks.sh detail --id <GUID>  # По GUID задачи
bash scripts/sed_tasks.sh tree <N>     # Дерево поручений (кто кому поручил, контролёр, уровни)
bash scripts/sed_tasks.sh done <номер|рег№> "Текст отчёта"         # Закрыть задачу (авто: ознакомление/поручение), текст ОБЯЗАТЕЛЕН
bash scripts/sed_tasks.sh done <номер|рег№> --date-fact "DD.MM.YYYY HH:MM" "Текст"  # + кастомная дата
bash scripts/sed_tasks.sh ack <номер|рег№>       # Ознакомление — отправить форму с комментарием «Ознакомлен»
bash scripts/sed_tasks.sh ack <номер|рег№> --comment "Текст"  # С произвольным комментарием
bash scripts/sed_tasks.sh complete <номер|рег№>  # Сводка БЕЗ отправки (обязательно проверить!)
bash scripts/sed_tasks.sh complete <номер|рег№> --yes  # Подтверждённая отправка (ТОЛЬКО после проверки пользователем)
bash scripts/sed_tasks.sh complete <номер|рег№> --yes "Текст отчёта"  # + кастомный отчёт
bash scripts/sed_tasks.sh complete <номер|рег№> --yes --date-fact "DD.MM.YYYY HH:MM"  # + кастомная дата факта
bash scripts/sed_tasks.sh new          # Новые по категориям (7 запросов — медленно)
bash scripts/sed_tasks.sh all [N]      # Все задачи (только 1-я страница)
bash scripts/sed_tasks.sh active [N]   # StateId=103 (просмотренные)
bash scripts/sed_tasks.sh completed [N]  # StateId=104 (завершённые)
bash scripts/sed_tasks.sh tt33 [N]     # TaskTypeId=33 (Исполнение поручения)
bash scripts/sed_tasks.sh tt41 [N]     # TaskTypeId=41 (Рассмотрение)
bash scripts/sed_tasks.sh tt24 [N]     # TaskTypeId=24 (Согласование)
bash scripts/sed_tasks.sh overdue [N]  # Просроченные
```

### Команда `detail`

Открывает карточку задачи, скачивает вложения, извлечёт текст **end-to-end**. Выводит:

**⚠️ Pitfall: `detail` НЕ принимает рег.номер (строку), только позиционный номер или GUID.** `detail "90-р"` → ошибка «укажите номер задачи». Для поиска по рег.номеру: `find "90-р"` (grep по кэшу) или `show 90-р` (из кэша). Если нужен полный detail через API — сначала `find`/`show` чтобы узнать позиционный номер, потом `detail N`. **Асимметрия:** `show` принимает и номер и рег.номер, а `detail` — только номер/GUID.

1. Поручение (автор, исполнитель, срок, текст)
2. Документ (от кого, тема, подписал)
3. Вложения — с кликабельными ссылками на просмотр (viewer) и скачивание
4. Содержание — текст из DOCX/PDF (OCR через tesseract для сканов)

**⚠️ После `detail <N>` всегда запускай `tree <N>` и показывай дерево поручений вместе с карточкой.** Дерево показывает кто на каком уровне, кто контролёр, кому поручено на втором уровне. Формат — как в UI СЭД.

**Важно:** Путь `FILE:` — это локальный путь на маке. Для показа пользователю — через viewer server или proxy-ссылку (см. раздел «Ссылки на локальные файлы»). Флаг `--files-only` — только скачать без OCR.

```
sed_tasks.sh detail 2
sed_tasks.sh detail 2 --files-only
sed_tasks.sh detail --id <GUID>
```
- Данные задачи (поручение, автор, исполнитель, срок)
- Данные документа (тема, рег.№, от кого, подписал)
- Список вложений с размерами
- Текст из DOCX (автоматически через zipfile)
- Текст из PDF — если есть текстовый слой. Если **скан** — автоматический OCR через tesseract (русский+английский)

```bash
# Номер из tab (1-based — тот же порядок что в tab)
bash scripts/sed_tasks.sh detail 17

# По GUID
bash scripts/sed_tasks.sh detail --id 0561aa87-a646-4862-bdcc-8ec521e840de
```

> **Зависимость для OCR:** `brew install tesseract tesseract-lang` + `pip3 install pytesseract`. Без tesseract сканы будут пустыми.

### Команда `done` (универсальная) ✅ РЕКОМЕНДУЕТСЯ

**Единственная команда для закрытия задач.** Автоматически определяет тип:
- **TaskTypeId=40** (Ознакомление) → идёт через `ack` (DispFormDocCheckMark)
- **Остальные** (Поручение, Рассмотрение и т.д.) → идёт через `complete` (SubmitForm)

**Текст комментария/отчёта — ОБЯЗАТЕЛЕН.** Без текста → ошибка.

**`--yes` больше НЕ НУЖЕН** — сам вызов `done <рег№> "Текст"` является подтверждением. Дата факта — автоматически (просрочена = срок−1мин, иначе = сейчас). Для кастомной даты используйте `--date-fact`.

```bash
bash scripts/sed_tasks.sh done 4.01-100-од "Принято к сведению"           # Закрыть задачу с комментарием
bash scripts/sed_tasks.sh done ПСО-9334/26 "Исполнено"                    # По рег. номеру
bash scripts/sed_tasks.sh done 3 --date-fact "01.07.2026 10:00" "Текст"  # + кастомная дата факта
```

**Почему `done` а не `ack`/`complete` отдельно:** пользователь не должен думать о TaskTypeId. `done` сама определяет. Старые `ack` и `complete` остались для прямого вызова при необходимости.

### Команда `ack` (ознакомление) ✅

**Статус:** Код переписан 06.07.2026. Исправлена цепочка: POST уходит на DispFormDocCheckMark с правильным __VIEWSTATE. **Нужен тест на реальном ознакомлении (TaskTypeId=40).**

**Цепочка (текущая, исправленная):**
1. GET `personaltransfer.ashx?TaskId={GUID}&Mode=Execute` — установить сессию
2. Извлечь из HTML URL `DispFormDocCheckMark.aspx` (параметры: ItemWeb, ItemList, ItemGuid, MyWorkspaceTaskUniqueId, CheckedByUser)
3. **GET** `DispFormDocCheckMark.aspx` — получить СВЕЖИЙ __VIEWSTATE / __EVENTVALIDATION
4. Извлечь ВСЕ hidden fields из DispFormDocCheckMark HTML
5. **POST** на тот же `DispFormDocCheckMark.aspx` URL: `ButtonSave=Сохранить` + `TextComments=Ознакомлен` + все hidden fields
6. Проверить 302 редирект

**Старый код (до исправления):** POSTил на personaltransfer.ashx с __VIEWSTATE оттуда же → 302 (ложный успех в некоторых случаях, реальные ознакомления в других). Непредсказуемо.

**⚠️ Pitfall при отладке ack:** НЕ тестируй ack на реальных задачах без разрешения пользователя. Даже «ложный» 302 от старого кода иногда реально обрабатывался — две задачи ушли в архив при тестировании.

**Аргумент — номер или рег. номер:** `ack <номер|рег№>` принимает как числовой номер из списка (1, 2, 3...), так и рег. номер (`4.01-100-од`, `ПСО-9334/26`). Поиск по `MyWorkspaceDocLookup_RegNumber` из таба (точное, затем частичное совпадение).

```bash
bash scripts/sed_tasks.sh ack 15 --comment "Ознакомлен"
bash scripts/sed_tasks.sh ack 4.01-100-од --comment "Ознакомлен"
```

### Команда `complete` (завершение поручения) ✅

**Рекомендуется использовать `done` вместо `complete` напрямую** — `done` автовыбирает ack/complete по типу задачи. `complete` — для прямого вызова поручений.

**Текст отчёта — ОБЯЗАТЕЛЕН.** Без текста → ошибка `ERROR: укажите текст отчёта`. Дефолт «Принято к сведению» убран — пользователь должен явно указать формулировку.

**Аргумент — номер или рег. номер:** `complete <номер|рег№>` принимает как числовой номер из списка (1, 2, 3...), так и рег. номер (`4.01-100-од`, `ПСО-9334/26`). Хелпер `_resolve_task()` ищет по `MyWorkspaceDocLookup_RegNumber` из таба (точное, затем частичное совпадение). **Это решает проблему динамической нумерации** — рег. номер уникален и не сдвигается между вызовами tab.

**Три шага:**
1. GET карточку через personaltransfer → извлечь ListId, ItemId (остальное берётся из диалога)
2. POST на `CommonServiceJS.asmx/DoGetMethodClientDialog` с `ClassNameDialog=ESCRSD2`, `ClassNameRequest=ESCRSD2GD` → получить **все** данные: WebUrl, ContentTypeId, pre-filled даты, отчёт, DocReplyLink
3. POST на `{WebUrl}/_layouts/15/eos/SubmitForm.ashx` с `NameFormContext` JSON

**Два сценария (определяется автоматически):**

| Условие | Поведение |
|---------|-----------|
| **Есть DocReplyLink** (привязан документ-ответ) | Всё из диалога как есть, только `DateCompleted = ReportDate` (факт = дата отчёта). Отчёт, DocReplyLink, даты — не трогать |
| **Нет DocReplyLink** | Автоматика даты факта (см. ниже), отчёт по умолчанию «Принято к сведению» |

Ключевое правило: если документ уже привязан — система уже заполнила отчёт и даты, нужно только поправить дату факта на дату отчёта.

**Автоматика даты факта (Сценарий 2 — нет DocReplyLink):**

| Приоритет | Условие | Дата факта |
|-----------|---------|------------|
| 1 | `--date-fact` указан явно | Указанная дата |
| 2 | Задача **просрочена** (DueDate < сейчас) | DueDate − 1 минута (уложиться в срок) |
| 3 | Задача **не просрочена** | Текущее время (сейчас) |

**Ключевые параметры:**
- `ClassNameDialog`: `ESCRSD2`
- `ClassNameRequest`: `ESCRSD2GD`
- `HandlerClass`: `Eos.SharePoint.Common.FormSubmit.RenewStatusHandler2`
- `RenewStatusAction`: `"1"` (в AdditionalControls)
- `PostBackRequired: false` — отправка через JSON, не через form POST

**Нумерация:** такая же как `ack` — сквозная, просроченные первыми.

```bash
bash scripts/sed_tasks.sh complete 1                          # Сводка БЕЗ отправки (dry-run)
bash scripts/sed_tasks.sh complete 4.01-100-од                  # По рег. номеру — сводка БЕЗ отправки
bash scripts/sed_tasks.sh complete 1 --yes "Принято к сведению"   # Кастомный отчёт + отправка (ТЕКСТ ОБЯЗАТЕЛЕН!)
bash scripts/sed_tasks.sh complete 1 --yes --date-fact "22.05.2026 17:59" "Текст"  # Кастомная дата + отправка
```

**⚠️ Текст отчёта ОБЯЗАТЕЛЕН для `complete --yes`.** Без текста → ошибка. Дефолт убран — пользователь должен указать формулировку явно.

**⚠️ ДВУХШАГОВАЯ МОДЕЛЬ (ОБЯЗАТЕЛЬНО):**
1. **Без `--yes`** → показывает сводку (рег.номер, срок, дата факта, текст отчёта) и **НЕ отправляет**. Агент показывает сводку пользователю.
2. **Пользователь подтверждает** («да», «ок», «отправляй») → агент повторяет команду с `--yes`.
3. **ТОЛЬКО С `--yes`** → SubmitForm отправляется в СЭД.

**NEVER** вызывай `complete --yes` без явного подтверждения пользователя. Это ПРОДАКШЕН. (Для `done` — сам вызов с текстом = подтверждение, `--yes` не нужен.)

**⚠️ Дата факта — АВТОМАТИЧЕСКИ без `--date-fact`:**
- **Просрочена (DueDate < сейчас)** → DueDate − 1 минута (уложиться в срок)
- **Не просрочена** → текущее время (сейчас)
- **`--date-fact` указан** → используется указанная дата

Это решает инцидент с завершением задач сегодняшней датой. **Явный `--date-fact`** перекрывает автоматику.

**⚠️ Подвох: задачи из разных подсайтов.** СЭД использует десятки подсайтов (`/Docs42/OG42`, `/Docs101/Internal101-02`, `/docs77/inout`, и т.д.). У каждого свой ListId, WebUrl, ContentTypeId. **Диалог `DoGetMethodClientDialog`** отдаёт WebUrl через `ClientFormContext.Context.WebAttributes.WebUrl` и ContentTypeId через `ClientFormContext.Context.ItemContentTypeId` — это более надёжный источник чем HTML карточки. Если из диалога не достали — fallback: HTML парсинг (TemplateType=107) → REST API.

**⚠️ Pitfall: дата факта = в срок (автоматически).** Без `--date-fact`: просрочена → DueDate − 1 мин, не просрочена → сейчас. **Реальный инцидент:** агент завершил задачу сегодняшним числом (просрочка!) вместо срока — пользователь мог лишиться премии. Теперь автоматика: просроченные → DueDate-1min, **НЕ сегодня**. Явный `--date-fact` перекрывает.

**⚠️ Pitfall: динамическая нумерация.** См. «🛑 КРИТИЧЕСКИЙ PITFALL: Динамическая нумерация tab» выше. НЕ вызывать `complete N` по номеру из предыдущего `tab` — сопоставлять по GUID/рег.номеру.

**⚠️ SubmitForm URL.** Конечная точка: `https://sed.admsakhalin.ru{WebUrl}/_layouts/15/eos/SubmitForm.ashx`. НЕ `SITE_URL` (который = `https://sed.admsakhalin.ru/RM-User`) + WebUrl — это даст неправильный путь. WebUrl берётся из диалога (`WebAttributes.WebUrl`).

**⚠️ DocReplyLink сериализация.** Если диалог вернул DocReplyLink как dict (с полями Url, Text, SiteId, WebId, ListId, ItemId, RefTypeId) — его нужно сериализовать в JSON-строку и передать в `formValues` как `FieldValue`. НЕ передавать пустую строку — это удалит привязку к документу.

### Команда `tree` (дерево поручений) ✅

Показывает полное дерево поручений документа: кто поручил, кому назначено, уровни вложенности. Группирует исполнителей одного поручения в один узел (как в UI СЭД).

**Архитектура (v2.2):** CAML + per-item FVT для Originator/AssignedTo полных имён. ~5-7 сек для дерева из 22 items.

1. `_fetch_tree_data(guid, card_html=None)` → если `card_html` передан — парсит напрямую (`_parse_card_meta`), иначе грузит карточку (~5 сек). В `_download_one_task` карточка уже загружена `cmd_detail` → HTML передаётся через `_last_card_html` (экономия ~5 сек)
2. `_fetch_eos_parent_id()` → **один** FVT корневого узла → возвращает tuple `(EosParentID, Originator, Controller, AssignedTo)`. Root names передаются дальше без повторного запроса
3. `_fetch_tree_by_eosid(skip_fvt=False)` → digest + CAML getitems → все items. Затем **FVT для каждого item** (~0.1 сек/шт, keep-alive) → `Originator` (кто создал поручение) + `AssignedTo` (полное имя исполнителя). `skip_fvt=True` для `_check_tree_changed` (не нужны имена, только state/assigned_id)
4. `_render_tree(td, fvt=None)` → группировка + рендер:
   - **Группировка:** items с одинаковым `(title, originator_short)` → один узел, все исполнители списком
   - **Иерархия:** для каждого узла ищется родитель — группа, где один из исполнителей совпадает по фамилии с Originator текущего узла. Root = Originator совпадает с `root_originator` (из FVT корневой задачи)
   - StateId маппинг: 100/101=🔄, 102=⬜, 103=⚠️, 104=✅. Иконка узла = худший (самый активный) статус среди исполнителей

**Формат вывода (соответствует UI СЭД):**
```
⚠️ **для работы** (2026-05-21)
  *Автор: Брюханов А.А.*
  → Борисов А.В. | 2026-05-22 | На контроле
🔄 **для работы** (2026-05-21)
  *Автор: Борисов А.В.*
  → Кулешов В.А. | 2026-05-22 | Не начато ⭐
  → Ноженко Е.А. | 2026-05-22 | На исполнении
  → Титов С.Э. | 2026-05-22 | На контроле
  ...
  🔄 **Работы на СХД!** (2026-05-21)
    *Автор: Арсенов П.В.*
    → Брагужин Е.А. | 2026-05-22 | На контроле
```
⭐ = основная задача (IsMain=True) или highlight_id.

**Число запросов при refresh:** card + FVT(eos+names) + digest + CAML + N×FVT(tree items) + Files = 5+N запросов (~14-20 сек для 22 items). Sync tree-check: `skip_fvt=True` → digest + CAML только (~3 сек, без N×FVT). Sync full для 9 задач с 8 tree-changes: ~1.5 мин (8× tree reload с FVT + 1 skip).

**Скорость per-item FVT:** ~0.1 сек/item с keep-alive NTLM session. 22 items ≈ 2 сек, 43 items ≈ 4 сек. Последовательные запросы только (NTLM session НЕ thread-safe).

**⚠️ NTLM sessions НЕ thread-safe.** Нельзя параллелить FVT-запросы через ThreadPoolExecutor — JSON decode error. Только последовательные запросы (~0.1 сек/шт с keep-alive). 22 items = ~2 сек.

**⚠️ `$batch` endpoint НЕ поддерживается** на данном SharePoint — возвращает 403 (нужен FormDigest, но даже с ним не работает). Нельзя запросить FVT всех items за один HTTP-запрос.

**⚠️ Originator НЕ доступен через CAML/REST `$select`.** Поля типа `LicenseUser` (Originator, Controller) не возвращаются через `getitems` CAML (не включать в ViewFields — сломает запрос) и не доступны через REST `$select=Originator` (не входит в набор полей list). Единственный источник: `FieldValuesAsText` per-item (~0.1 сек/шт). REST endpoint `items(ID)/FieldValuesAsText` возвращает ВСЕ поля текстом, включая Originator.

**⚠️ PITFALLS:** ListId varies per web (НЕ хардкодить!), WebUrl из meta — относительный (prepend `https://sed.admsakhalin.ru`), EosParentID содержит NBSP. LicenseUser поля (Originator/Controller) недоступны через CAML/REST — только через FVT per item. См. `references/commission-tree.md` и `references/caml-field-types.md`.

### ⚠️ ПРОДАКШЕН — см. начало документа

**Правило:** см. раздел «🛑 КРИТИЧЕСКОЕ ПРАВИЛО: НЕ отправляй БЕЗ согласования» в начале этого файла. Оно **обязательно** к исполнению для `complete` и `ack`.

### Формат даты — с временем

SubmitForm.ashx ожидает дату в формате `DD.MM.YYYY HH:MM`. Формат `DD.MM.YYYY` без времени может быть проигнорирован сервером — фактическая дата будет установлена как текущая. Всегда передавайте дату с временем: `"06.05.2026 00:00"`.

## Как получить вкладку «Активные» (быстро)

Вкладка «Активные» = **StateId IN (100, 101)** (Непросмотренные/Новые). Один запрос с CAML-фильтром `StateId IN (100, 101)` через ViewID «Все задачи»:

```bash
bash scripts/sed_tasks.sh    # 1 запрос ~5 сек, возвращает 8 задач
```

CAML (все условия в один `<Where>`, вложенные `<And>` — НЕ вложенный `<Where>`):
```
<Where>
  <And>
    <Eq><FieldRef ID='8da94021-...' /><Value Type='Text'>0</Value></Eq>
    <Eq><FieldRef ID='200eaffd-...' /><Value Type='User'>${SED_USER_ID}</Value></Eq>
    <Eq><FieldRef Name='StateId' /><Value Type='Number'>100</Value></Eq>
  </And>
</Where>
```

**НЕ используй:** ViewID «Активные» (2586db6d...) — это grouped view, возвращает группы без задач. **НЕ запрашивай "all"** — вернёт все 320 задач (3 страницы по 100), а не только активные.

### ⚠️ Подвох: «Активные» ≠ StateId 103 и ≠ только StateId 100

В терминологии СЭД есть путаница:
- **Вкладка «Активные» в интерфейсе СЭД** = **StateId IN (100, 101)** (Новые + Новые просмотренные)
- **StateId=103** в API называется «Активная» (просмотренная, в работе, исполнитель взял задачу)

Когда пользователь говорит «покажи активные задачи» или «зайди в активные» — он имеет в виду **вкладку «Активные» = StateId IN (100, 101)**. НЕ делай StateId=100 OR 103 — это выгрузит все задачи за всё время (300+ штук, 3+ страницы), пользователь будет недоволен.

Если пользователь явно просит «все задачи в работе» — тогда StateId=103. Но по умолчанию «активные» = вкладка «Активные» = StateId IN (100, 101).

## Ключевые параметры

- WebID: `4b825f18-e28c-4704-aec3-63b190081d51`
- ListID: `eacd2ab0-226d-4ffc-9052-22be599f530b`
- ViewID (Все задачи): `dee74081-4f6f-4f07-bf37-a194b8df3c38`
- SiteUrl: `https://sed.admsakhalin.ru/RM-User`
- userId: `${SED_USER_ID}`

## StateId / TaskTypeId

- StateId: 100=Новая, 101=Новая (просмотрена, но ещё не принята), 102=Не начато, 103=Активная, 104=Завершена

### 🛑 StateId в индексе EOS НЕ обновляется при закрытии задачи — фильтруй по DateCompleted

**Критически важно (найдено 11.09.2026):** Когда задача закрывается через SubmitForm, EOS НЕ обновляет StateId в своём индексе (DataSource=2). Задача навсегда (или очень долго) остаётся StateId=103 в ListViewDataJSON, хотя реально завершена (`DateCompleted` заполнен в карточке personaltransfer).

**Симптомы:** задача закрыта в СЭД (пользователь видит), но:
- `Neq StateId 104` всё ещё её возвращает
- `Eq StateId 104` возвращает **0 задач** (даже давно закрытые!)
- `tab` (StateId IN 100,101) её не показывает — поэтому sync её архивирует как «пропавшую»

**✅ Надёжный фильтр незакрытых задач — поле DateCompleted доступно в CAML:**

```xml
<Where>
  <And>
    <Eq><FieldRef ID='8da94021-...' /><Value Type='Text'>0</Value></Eq>
    <Eq><FieldRef ID='200eaffd-...' /><Value Type='User'>${SED_USER_ID}</Value></Eq>
    <IsNull><FieldRef Name='DateCompleted' /></IsNull>
  </And>
</Where>
```

- **Незакрытые:** `IsNull(DateCompleted)` — проверено: 5 закрытых задач исключены, 4 открытые включены
- **Закрытые:** `IsNotNull(DateCompleted)` (НЕ StateId=104 — он пустой!)
- **За период:** `DateCompleted` комбинируется с диапазоном `DueDate` (`Geq`/`Leq`, `Value Type='DateTime'` формат `2026-08-01T00:00:00`) — «незакрытые за август» одним запросом
- Проверка карточки через personaltransfer: `DateCompleted["\s:]+["'](...)` + `ReportText` — единственный источник истины при сомнениях, но +1 запрос на задачу
- StateId в CAML getitems возвращается как **число**, в FVT — тоже число. `state_icon()` обрабатывает оба формата. Маппинг для рендера: 100/101=🔄 На исполнении, 102=⏳ Не начато, 103=👀 На контроле, 104=✅ Завершено
- TaskTypeId: 24=Согласование, 25=Утверждение, 33=Исполнение поручения, 34=Контроль, 40=Ознакомление, 41=Рассмотрение

## Детальный разбор задачи (карточка + вложения + текст)

Полный пайплайн описан ниже в разделе «Карточка задачи — детальный разбор».

Быстрый сценарий:

1. **Получить список задач:** `bash scripts/sed_tasks.sh` → список с TaskId (GUID)
2. **Открыть карточку:** `GET /RM-User/_layouts/15/Eos/personaltransfer.ashx?TaskId={ID}&Mode=Execute` → HTML ~1 МБ
3. **Извлечь данные:** Из HTML вытащить `WPQ2FormCtx` (задача: автор, исполнитель, текст поручения) и `WPQ7FormCtx` (документ: аннотация, отправитель, подписал)
4. **Получить вложения:** SP REST API `/_api/web/GetFolderByServerRelativeUrl('/Docs23/{site}/DocFile/{FolderId}/{ItemId}')/Files` → Atom XML с именами и URL файлов
5. **Скачать файлы:** `GET {ServerRelativeUrl}` → скачать DOCX/PPTX/PDF
6. **Прочитать текст:** python3 + zipfile для DOCX/PPTX (извлечь XML и убрать теги). PDF не читается моделью — используй DOCX-версию

Ключевые поля задачи: `Originator` (автор), `AssignedToEos` (исполнитель), `Body` (текст поручения), `DueDate` (срок), `DocLink` (ссылка на документ).
Ключевые поля документа: `Annotation` (тема), `DepartmentLink` (от кого), `SignedBy` (подписал), `Executors` (исполнители).

Внимание: между запросами `sleep 1-2` (WAF банит при частых запросах). Значения полей могут содержать префикс `\d+;#` — убирать.

---

## Общая информация

- **URL:** `https://sed.admsakhalin.ru`
- **Система:** EOS for SharePoint (ЭОС) на базе SharePoint 2013
- **Пользователь:** `ASO\v.a.kuleshov` / `${SED_PASS}`
- **userId:** `${SED_USER_ID}`

## Авторизация

**NTLM** (Windows Integrated Authentication). Работает через curl:

```bash
curl --ntlm -u 'ASO\\v.a.kuleshov:${SED_PASS}' -k \
  -H 'User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36' \
  'https://sed.admsakhalin.ru/'
```

**ВАЖНО:** WAF (Sega MegaDrive II) блокирует запросы без User-Agent браузера. Обязательно добавлять `User-Agent: Mozilla/5.0...`. Без него — 403.

**curl --ntlm vs requests-ntlm:** curl работает для POST-запросов к `.ashx` endpoint'ам (ListViewDataJSON). Для GET-запросов к `personaltransfer.ashx` (карточка задачи) curl может отдавать 401 — в этом случае используйте `requests-ntlm` (HttpNtlmAuth) из Python. Пакет: `pip3 install requests-ntlm`.

```python
from requests_ntlm import HttpNtlmAuth
session = requests.Session()
session.auth = HttpNtlmAuth('ASO\\v.a.kuleshov', '${SED_PASS}')
session.verify = False
```

Через SOCKS5 прокси (`127.0.0.1:1080`) тоже работает, но обычно не нужен — прямой доступ работает если ViPNet подключен или IP не заблокирован.

## Структура EOS

### Ключевые GUID

| Параметр | Значение |
|----------|----------|
| WebID | `4b825f18-e28c-4704-aec3-63b190081d51` |
| SiteID | `84ddafa0-031f-409e-9b1d-d96f91351621` |
| ListID (SP) | `eacd2ab0-226d-4ffc-9052-22be599f530b` (пустой — данные в БД EOS) |
| DataSource | `2` (DB, не SP=1) |
| SQLTableName | `29` |
| SiteUrl | `https://sed.admsakhalin.ru/RM-User` |

### Представления задач (ViewID)

| View | GUID | Описание |
|------|------|----------|
| Все задачи | `dee74081-4f6f-4f07-bf37-a194b8df3c38` | Все задачи пользователя (некоторый grouped view, возвращает данные) |
| Активные | `2586db6d-2483-4015-893e-03b19a7b80c1` | Grouped view по TaskTypeId, возвращает группы, НЕ сами задачи |
| Новые | `6130bd30-a322-4094-8da7-4a7d3e7c0ca0` | Новые задачи |
| Просроченные | `9b1bc7f9-52eb-4b85-95fe-18e1b202f5a7` | Просроченные |
| Истекают сегодня | `0e078695-c507-48e8-a2e7-8b54f3d79491` | Due today |
| Истекают через 5 дней | `e02f75d7-2f91-4d35-bb6b-395ee94fafed` | Due in 5 days |
| Завершенные | `8b1726b5-5232-4b66-90ce-7b1ebee51133` | Done |
| На доработку | `e68cb3a8-4308-457e-8925-3bbbd23bfc7b` | Returned |

> **Важно:** Представление "Активные" (`2586DB6D...`) — это grouped view по `TaskTypeId`. Оно возвращает группы (с полем `TaskTypeId.COUNT.group`), а не сами задачи. Для получения задач используйте представление "Все задачи" (`DEE74081...`) с фильтрами по `TaskTypeId` и `StateId` в CAML-запросе.

## API: Получение задач

### Endpoint

```
POST {SiteUrl}/_layouts/15/eos/ListViewDataJSON.ashx
```

Обязательно: **NTLM-авторизация**. Cookies не обязательны для POST-запросов — достаточно `--ntlm`.

### Формат POST-параметров

Формат найден в `Eos.Bundle.Core.js` → `Eos$Common$SendDataForGetJson`:

```
SiteUrl={SiteUrl}&WebId={WebID}&ListId={ListID}&ViewId={ViewID}&Query={CAML}&RootFolder=&AsAdmin=true&CTXID=0&LCID=1049&DataSource=2
```

### CAML-фильтр задач пользователя

```xml
<Where>
  <And>
    <Eq>
      <FieldRef ID='8da94021-6f83-4bae-b955-280aea0fae12' />
      <Value Type='Text'>0</Value>
    </Eq>
    <Eq>
      <FieldRef ID='200eaffd-0522-4603-8284-1ddad1f00950' />
      <Value Type='User'>${SED_USER_ID}</Value>
    </Eq>
  </And>
</Where>
```

Где `${SED_USER_ID}` — userId пользователя.

### Ответ

JSON с полями:
- `Row[]` — массив задач
- `FirstRow`, `LastRow` — пагинация
- `NextHref` — URL следующей страницы

Поля задачи:
- `Title` — содержание задания
- `StateId` — состояние задачи (см. ниже)
- `TaskTypeId` — тип задачи/этап документооборота (см. ниже)
- `DueDate` — плановая дата (DD.MM.YYYY HH:MM)
- `MyWorkspaceDocLookup_RegNumber` — рег. номер документа
- `MyWorkspaceDocLookup_Title` — заголовок документа
- `ControlStateId` — контроль (0=нет)
- `MyWorkspaceDisplayId` — статус просмотра (1=просмотрено)
- `ID` — ID задачи
- `Created` — дата создания задачи (ISO: `2026-07-06T03:38:05Z`). **Это дата назначения на исполнителя.** Доступно напрямую из tab API (`Row.Created`), без необходимости грузить карточку. Формат: ISO 8601 с `Z` (UTC). Для вывода пользователю — конвертировать в локальное время (+11 Сахалин).

### StateId — состояние задачи

| StateId | Значение | Описание |
|---------|----------|----------|
| 100 | Новая | Непросмотренная задача (пользователь ещё не открыл) |
| 101 | Новая (просмотрена) | Просмотрена, но ещё не принята исполнителем. Входит во вкладку «Активные» |
| 103 | Активная | Просмотренная, в работе (исполнитель взял задачу) |
| 104 | Завершена | Исполнена |

**Логика вкладки "Активные" в СЭД:** показывает задачи с `StateId IN (100, 101)` (Новые/непросмотренные + просмотренные но не принятые), сгруппированные по `TaskTypeId`. Например: "Исполнение поручения (16), Рассмотрение (1)" = 16 задач с TaskTypeId=33 + 1 с TaskTypeId=41.

**Как быстро получить задачи вкладки «Активные»:** Один запрос с `StateId IN (100, 101)` через ViewID «Все задачи». Это дефолтная команда скрипта `sed_tasks.sh`:

```bash
bash scripts/sed_tasks.sh          # Вкладка «Активные» — 1 запрос, мгновенно
bash scripts/sed_tasks.sh tab      # то же самое
```

**CAML-фильтр для вкладки «Активные» (StateId IN 100, 101):**

```xml
<Where>
  <And>
    <And>
      <Eq><FieldRef ID='8da94021-6f83-4bae-b955-280aea0fae12' /><Value Type='Text'>0</Value></Eq>
      <Eq><FieldRef ID='200eaffd-0522-4603-8284-1ddad1f00950' /><Value Type='User'>${SED_USER_ID}</Value></Eq>
    </And>
    <Or>
      <Eq><FieldRef Name='StateId' /><Value Type='Number'>100</Value></Eq>
      <Eq><FieldRef Name='StateId' /><Value Type='Number'>101</Value></Eq>
    </Or>
  </And>
</Where>
```

### TaskTypeId — тип задачи / этап

| TaskTypeId | Значение | Описание |
|------------|----------|----------|
| 24 | Согласование | Согласование документа |
| 25 | Утверждение | Утверждение документа |
| 30 | Утверждение поручения | Утверждение проекта поручения |
| 33 | Исполнение поручения | Основной тип — исполнение резолюции/поручения |
| 34 | Контроль исполнения | Контроль исполнения поручения |
| 40 | Ознакомление | Ознакомление с документом |
| 41 | Рассмотрение | Рассмотрение документа |

### CAML-фильтр по TaskTypeId + StateId

```xml
<!-- Пример: Исполнение поручения (33) + Новые (100) -->
<Where>
  <And>
    <Eq><FieldRef ID='8da94021-6f83-4bae-b955-280aea0fae12' /><Value Type='Text'>0</Value></Eq>
    <Eq><FieldRef ID='200eaffd-0522-4603-8284-1ddad1f00950' /><Value Type='User'>${SED_USER_ID}</Value></Eq>
    <Eq><FieldRef Name='TaskTypeId' /><Value Type='Number'>33</Value></Eq>
    <Eq><FieldRef Name='StateId' /><Value Type='Number'>100</Value></Eq>
  </And>
</Where>
```

URL-encoded: заменяй `<`→`%3C`, `>`→`%3E`, `'`→`%27`, `/`→`%2F`.

## Скрипт получения задач

> **Реализация:** `scripts/sed_tasks.sh` — тонкая bash-обёртка, которая вызывает `scripts/sed_tasks.py`. Логика на Python3 (CAML-генерация, парсинг JSON, форматирование). Не переписывай на bash — macOS bash v3 не поддерживает `declare -A` и другие современные фичи.
>
> **Формат вывода:** Markdown-таблица, автоматически разбитая на «ПРОСРОЧЕННЫЕ» и «В СРОК» по DueDate. Скрипт считает текущую дату и сортирует. БЕЗ дополнительного пост-процессинга — результат сразу готов к показу пользователю.
>
> **Ссылки на вложения:** `detail` автоматически выдаёт для каждого файла:
> - `📄 [Имя файла](https://viewer.proxydomain.ru/?file=<URL-encoded-путь>)` — просмотр в браузере (PDF → PDF.js, DOCX → LibreOffice → PDF)
> - `📥 [скачать](https://hermes.proxydomain.ru/api/media?path=<URL-encoded-путь>&download=1)` — скачивание оригинала
>
> Файлы кэшируются в `/tmp/sed_files/` — ссылки живут между запусками, повторно не скачиваются.
>
> **Агент ОБЯЗАН** выводить пользователю:
> 1. Саммари задачи (поручение, автор, срок, тема документа, от кого, подписал)
> 2. **Ссылки на вложения** (📄 просмотр + 📥 скачать) — чтобы пользователь мог сам открыть и посмотреть документы
> 3. Краткую суть содержания письма (1-2 предложения, не весь OCR-текст)

```bash
# Вкладка «Активные» СЭД (StateId=100, 1 запрос — БЫСТРО)
bash scripts/sed_tasks.sh              # дефолт
bash scripts/sed_tasks.sh tab          # то же

# Новые по категориям (7 запросов по TaskTypeId — МЕДЛЕННО)
bash scripts/sed_tasks.sh new

# По состоянию
bash scripts/sed_tasks.sh active [N]   # StateId=103 (просмотренные, в работе)
bash scripts/sed_tasks.sh completed [N]  # StateId=104 (завершённые)

# По типу задачи
bash scripts/sed_tasks.sh tt33 [N]     # Исполнение поручения
bash scripts/sed_tasks.sh tt41 [N]     # Рассмотрение
bash scripts/sed_tasks.sh tt24 [N]     # Согласование

# Все / просроченные (ВНИМАНИЕ: только первая страница 100 шт, нужна пагинация)
bash scripts/sed_tasks.sh all [N]
bash scripts/sed_tasks.sh overdue [N]
```

### Пагинация

API возвращает по 100 записей. Проверяй `NextHref` в ответе для следующих страниц:
```
NextHref: ?Paged=TRUE&View={ViewID}&PageFirstRow=101
```
Добавляй этот параметр к URL endpoint'а для получения следующей страницы.

### Таймауты

Сервер СЭД медленный. Используй `--connect-timeout 30 -m 90` для curl. При множественных последовательных запросов возможна блокировка WAF на 15-30 мин.

## Карточка задачи — детальный разбор

### Шаг 1: Открыть задачу

Из списка задач берём `ID` (GUID задачи) и открываем карточку:

```bash
curl -s --ntlm -u "ASO\\v.a.kuleshov:${SED_PASS}" \
  -H "User-Agent: Mozilla/5.0 ..." \
  --connect-timeout 30 -m 60 -k -L \
  "https://sed.admsakhalin.ru/RM-User/_layouts/15/Eos/personaltransfer.ashx?TaskId={TASK_ID}&Mode=Execute" \
  -o task_detail.html
```

Размер ответа ~1 МБ (HTML страница карточки).

### Шаг 2: Извлечь данные из HTML

Данные задачи и документа хранятся в JS-объектах `window['WPQ2FormCtx']` (задача) и `window['WPQ7FormCtx']` (документ) внутри HTML.

**WPQ2FormCtx.ListData — данные задачи:**

| Поле | Описание |
|------|----------|
| `Title` / `Body` | Текст поручения |
| `Originator` | Автор поручения (ФИО, должность, email) |
| `AssignedToEos` | Исполнитель |
| `DueDate` | Срок исполнения |
| `DocLink` | Ссылка на документ (URL + рег. номер + дата) |
| `CommissionLink` | Ссылка на поручение (URL + текст + дата) |
| `IsMain` | Основная задача (Да/Нет) |
| `ContentType` | Тип карточки |

**WPQ7FormCtx.ListData — данные документа:**

| Поле | Описание |
|------|----------|
| `Annotation` | Аннотация / тема документа |
| `DepartmentLink` | Отправитель (ведомство) |
| `SignedBy` | Кто подписал |
| `Executors` | Исполнители по документу |
| `DeliverToEos` | Куда доставлено |
| `DocCategoryId` | Вид документа (3=Письмо) |

Извлечение JSON (Node.js):

```javascript
function extractWPQ(html, ctxName) {
  const r = new RegExp("window\\['" + ctxName + "'\\]\\s*=\\s*", 'g');
  const m = r.exec(html);
  if (!m) return null;
  const start = m.index + m[0].length;
  let depth = 0, jsonStart = -1, jsonEnd = -1;
  for (let j = start; j < Math.min(html.length, start + 100000); j++) {
    if (html[j] === '{') { if (jsonStart === -1) jsonStart = j; depth++; }
    if (html[j] === '}') { depth--; if (depth === 0 && jsonStart > -1) { jsonEnd = j + 1; break; } }
  }
  if (jsonStart > -1 && jsonEnd > -1) {
    try { return JSON.parse(html.substring(jsonStart, jsonEnd)).ListData; } catch(e) { return null; }
  }
  return null;
}
const task = extractWPQ(html, 'WPQ2FormCtx');
const doc = extractWPQ(html, 'WPQ7FormCtx');
```

**5. Получить вложения документа**

Вложения хранятся в SharePoint-библиотеке `DocFile`. Путь к папке содержится в HTML карточки — ищется по паттерну `DocFile\\/\\d+\\/\\d+` внутри JSON-структуры в HTML. Пример: `DocFile\\/4847\\/13105` → полный путь `/Docs42/Internal42/DocFile/4847/13105`.

**Важно:** REST API запрос к файлам должен идти через правильный site context (например `https://sed.admsakhalin.ru/Docs42/Internal42/_api/web/...`), а не через RM-User. Base URL определяется по пути DocFile — всё до `/DocFile/`.

```bash
curl -s --ntlm -u "ASO\\v.a.kuleshov:${SED_PASS}" \
  -H "User-Agent: Mozilla/5.0 ..." \
  -k "https://sed.admsakhalin.ru/Docs42/Internal42/_api/web/GetFolderByServerRelativeUrl('/Docs42/Internal42/DocFile/4847/13105')/Files"
```
Ответ — Atom XML. Извлечь имена файлов:
```javascript
const names = xml.match(/<d:Name[^>]*>([^<]+)<\/d:Name>/g) || [];
const sizes = xml.match(/<d:Length[^>]*>([^<]+)<\/d:Length>/g) || [];
const urls = xml.match(/<d:ServerRelativeUrl[^>]*>([^<]+)<\/d:ServerRelativeUrl>/g) || [];
```

**Скачать файл:**

```bash
curl -s --ntlm -u "ASO\\v.a.kuleshov:${SED_PASS}" \
  -H "User-Agent: Mozilla/5.0 ..." -k \
  "https://sed.admsakhalin.ru{ServerRelativeUrl}" -o file.docx
```

**Извлечь текст из файлов:**

```python
# DOCX
import zipfile, re
z = zipfile.ZipFile('file.docx')
text = re.sub(r'<[^>]+>', ' ', z.read('word/document.xml').decode('utf-8'))
text = re.sub(r'\s+', ' ', text).strip()

# PPTX
z = zipfile.ZipFile('file.pptx')
for name in sorted(z.namelist()):
    if 'slide' in name.lower() and name.endswith('.xml'):
        text = re.sub(r'<[^>]+>', ' ', z.read(name).decode('utf-8'))
```

- **PDF** — PyMuPDF извлекает текст если есть текстовый слой. Для сканированных PDF (JBIG2Decode, `page.get_text()` пустой) — автоматический OCR через tesseract (`pytesseract.image_to_string(img, lang='rus+eng')`). Больше НЕ нужен `vision_analyze` для чтения сканов — скрипт делает OCR сам.
- **OCR caveat:** tesseract может ошибаться на документах с плохим качеством печати. Если OCR-текст непонятный — всё ещё можно рендерить в PNG через `fitz.get_pixmap(dpi=200)` и использовать `vision_analyze`.

### Шаг 4: Сборка полной информации

Выводить задачу в формате:

```
═══ ЗАДАЧА N: Рег. номер — Аннотация ═══
Поручение:     Текст поручения из Body
Автор:         ФИО, должность
Исполнитель:   ФИО, должность
Срок:          DD.MM.YYYY HH:MM
От кого:       Ведомство
Подписал:      ФИО - Должность
Исполнители:   ФИО - Должность
Основная:      Да/Нет

--- Текст письма ---
(содержание DOCX/PDF)

--- Вложения ---
1. filename.docx (0.09 MB)
2. filename.pdf (0.35 MB)
```

### Важные замечания

- **Ссылки на локальные файлы для пользователя:** Два варианта:
- **Просмотр в браузере (рекомендуется):** `https://viewer.proxydomain.ru/?file=<путь-к-файлу>` — viewer server рендерит PDF (PDF.js) и DOCX/XLSX (LibreOffice → PDF → PDF.js) inline без скачивания. **LibreOffice:** `/Applications/LibreOffice.app/Contents/MacOS/soffice`. Доступен через Tailscale из любой точки. См. `references/file-viewer.md`.
  2. **Скачивание через Hermes proxy:** `https://hermes.proxydomain.ru/api/media?path=<URL-encoded-путь>&download=1` — только скачивание, webview НЕ работает (без `download=1` → 404, с ним → `Content-Disposition: attachment`).
  Выводить как markdown-ссылку: `[📄 Имя файла](URL)`. Для просмотра — вариант 1, для скачивания — вариант 2.
- **Кэш:** Скачанные файлы хранятся в `/tmp/sed_files/` (не tempfile — живут между запусками). URL в ссылках — URL-encoded (кириллица и пробелы). Для показа пользователю — viewer server (просмотр) и proxy-ссылка (скачивание). НЕ использовать `MEDIA:/tmp/...`.
- **Ссылки на файлы СЭД напрямую:** НЕ работают из WebUI — NTLM авторизация.
- **Свежесть данных:** Всегда указывай, откуда данные: «из кэша (скачано HH:MM)» или «актуальные». Если пользователь просит показать задачу без явного запроса «актуальную» — выводи из кэша если есть, но предупреди дату/время скачивания и предложи обновить. Если пользователь говорит «покажи актуальную» — скачивай заново.
- Карточка задачи ~1 МБ, загрузка занимает 5-10 сек. Для 8 задач — ~1 мин
- Между запросами делай `sleep 1-2` чтобы не словить WAF-бан
## Формат вывода списка

Markdown-таблица, автоматически разбитая на «ПРОСРОЧЕННЫЕ» и «В СРОК» по DueDate. Скрипт считает текущую дату и сортирует. БЕЗ дополнительного пост-процессинга — результат сразу готов к показу пользователю.

**Формат `cmd_show`:** выводит сначала ссылку `🔗 [Открыть в СЭД](URL)`, затем полное содержимое карточки из кэша. Ссылка формируется по GUID задачи из `_index.json`.

**Формат запроса «поручения за период» (рекомендуемый):**
```
fetch_tasks(open_only=True) + фильтрация по DueDate
```
Формат таблицы:

| № | Рег.№ | Срок | О чём | Ссылка |
|---|-------|------|-------|--------|
| 1 | Исх-3.44-641/26 | 21.08 | Краткое описание из документа | [→](URL) |

Колонка «О чём» — краткая выжимка из прочитанного документа (1 предложение). Если документ не прочитался — «нужно открыть в СЭД». Ссылка кликабельная → personaltransfer.ashx. Сортировка по DueDate.

### Логика «поручения за период»
1. `fetch_tasks(open_only=True)` — все незакрытые (1 запрос)
2. Фильтрация по DueDate — нужный месяц
3. Для каждого: прочитать документ через `detail` (если нужно описание)
4. Вывести таблицу с выжимкой

### Формат вывода одной задачи (подробный)
```
**N. Рег.№** — Тема документа
  Срок: DD.MM.YYYY | Статус | [открыть в СЭД](URL)
  Поручение: текст поручения
  От кого: ведомство | Подписал: ФИО
  Вложения: список
  Содержание: краткая выжимка
```

### Время скачивания полной информации по задаче

| Шаг | Время | Итого |
|-----|-------|-------|
| Список задач (sed_tasks.sh) | ~5 сек | 5 сек |
| Карточка задачи (HTML ~1 МБ) | ~5-10 сек | 10-15 сек |
| Дерево поручений (_fetch_tree_data + N×FVT + _render_tree) | ~5-7 сек (N items × 0.1 сек FVT) | 14-27 сек |
| Список вложений (SP REST) | ~2 сек | 16-21 сек |
| Скачивание 1 файла (DOCX/PDF) | ~2-5 сек | 18-26 сек |
| Извлечение текста (python3) | мгновенно | ~18-26 сек |

**Итого: ~20-30 секунд на полную информацию по одной задаче** (письмо + дерево + вложения + текст). Дерево ~5-7 сек (1 CAML + N FVT через `_fetch_tree_data`, рендер через `_render_tree` без повторных запросов). N = кол-во items в дереве поручений (обычно 10-30). Refresh задачи (detail + tree + file_versions) ~14-20 сек. Sync tree-check: `skip_fvt=True` → digest + CAML только (~3 сек, без FVT). Sync file-check для 9 задач ~40 сек.

## Подводные камни (Pitfalls)

### CAML: нельзя вкладывать `<Where>` внутрь `<And>`
Ошибка: «Открывающий тег Where не соответствует закрывающему тегу And». Все условия — на одном уровне внутри одного `<Where>`, склеенные вложенными `<And>`. Скрипт `sed_tasks.py` через `build_caml()` строит CAML корректно.

### curl vs requests-ntlm для personaltransfer.ashx
curl `--ntlm` работает для POST к `ListViewDataJSON.ashx`, но для GET к `personaltransfer.ashx` (карточка задачи) отдаёт 401. Используй `requests-ntlm` (HttpNtlmAuth) из Python. См. раздел «Авторизация».

### Экранированные слэши в JSON DocFile путях
Путь к DocFile в HTML карточки содержит экранированные слэши: `"Folder":"\\/Docs42\\/Internal42\\/DocFile\\/4847\\/13105"`. После извлечения нужно `replace("\\/", "/")`. Regex `[^"]+` между кавычками матчит любой вариант.

### split("/") off-by-one на путях с ведущим /
`"/Docs42/Internal42/DocFile/4847/13105".split("/")` даёт `['', 'Docs42', 'Internal42', 'DocFile', '4847', '13105']` — пустой элемент на индексе 0. Нужно `parts[:6]` для полного пути, а не `parts[:5]`.

### PDF-текст в кэше пустой («[ERROR: pip install pymupdf]») — извлекай ЛОКАЛЬНО, не refresh
Если в кэшированном .md раздел «Содержание» пустой или содержит `[ERROR: pip install pymupdf]`, а вложение — PDF, текст можно достать **без единого запроса к СЭД**: файлы уже лежат в `~/workspace/sed/files/<reg_num_slug>/`. Локально:
```bash
python3 -c "import pymupdf; d=pymupdf.open('ПУТЬ.pdf'); print('\n'.join(p.get_text() for p in d))"
# или fallback: pdftotext ПУТЬ.pdf -
```
Ноль запросов → нет риска WAF-бана и не тратится 15-20 сек на `refresh`. После установки pymupdf (`--user --break-system-packages`, см. Зависимости) НОВЫЕ sync/detail извлекают PDF-текст автоматически; старые .md не переписываются задним числом.

### PDF-сканы (JBIG2Decode) — автоматический OCR
PyMuPDF (`fitz`) извлечёт текст из PDF с текстовым слоем. Для сканированных PDF (JBIG2Decode, `page.get_text()` возвращает пустоту) — скрипт автоматически делает OCR через `pytesseract.image_to_string(img, lang='rus+eng')`. Вывод идёт прямо в stdout как часть `detail` — НЕ нужно вызывать `vision_analyze` отдельно. Если OCR-качество плохое (размытый скан, нестандартный шрифт) — можно рендерить в PNG вручную через `fitz.get_pixmap(dpi=200)` и отправлять в `vision_analyze`.

### `_get_attachments`: JSON vs XML, size type mismatch
`_get_attachments` теперь использует JSON (primary, `application/json;odata=verbose` Accept header). JSON возвращает `Length` как int, но XML fallback через regex возвращает str. `cmd_detail` делит `att["size"] / 1024` — поэтому код использует `int(att["size"])` для совместимости. **Pitfall:** если новый endpoint возвращает не-JSON и regex-парсинг ломается — size будет str и `/` упадёт с TypeError. Всегда оборачивать `int()`.

### Файловые версии (UIVersionLabel) и file-check
SharePoint отслеживает версии файлов через `UIVersionLabel` (начиная с «1.0», инкрементируется при редактировании: «2.0», «3.0» и т.д.). `_get_attachments` возвращает `version` и `modified` для каждого файла. При `_download_one_task` сохраняются `file_versions` (снимок `{name, version, size}`) и `file_docfile_rel` (путь к папке DocFile) в `_index.json`. При sync `_check_files_changed` делает один GET к Files endpoint и сравнивает — если версия/размер изменились или файл добавлен/удалён → полная перезагрузка задачи. Это отслеживает правки документов-ответов (кто-то поправил файл в СЭД → sync подхватит).

### PNG-рендеры от OCR — фильтруются при копировании
OCR (tesseract) рендерит страницы сканов в PNG через `fitz.get_pixmap(dpi=300)` → `/tmp/sed_files/{name}_pageN.png`. `_copy_files_to_permanent()` **фильтрует `.png`** и не копирует их в `files/`. Текст OCR уже в .md, PNG — временный артефакт. Без фильтра PNG занимали бы 10+ МБ в files/ (16 PNG на 9 задач = 12 МБ мусора).

### Архив: компактная карточка, БЕЗ текста
Архив хранит только рег.№, тема, тип, срок, автор, от кого, результат, дата архивации. **Без текста поручения, без текста документов, без деревьев, без вложений.** `search "гостех"` найдёт только если слово есть в заголовке/теме архивной карточки — текст внутри писем НЕ ищется. Файлы в `files/` хранятся в подпапках `files/<reg_num_slug>/`. При архивации/удалении задачи — подпапка удаляется целиком через `shutil.rmtree`.

`_download_one_task`: очистка /tmp/sed_files перед загрузкой
`_download_one_task` делает `shutil.rmtree("/tmp/sed_files")` перед вызовом `cmd_detail`. Это предотвращает попадание мусора от предыдущих задач. При `force_redownload=True` (sync сработал tree-check/file-check) дополнительно удаляет подпапку задачи `files/<reg_num_slug>/` через `_delete_task_files(reg_num)` (= `shutil.rmtree`). `cmd_detail` проверяет `if not os.path.exists(local_path)` — поэтому после очистки `/tmp/sed_files` все файлы качаются заново, затем `_copy_files_to_permanent(reg_num)` копирует их в новую подпапку, а `_rewrite_paths(text, reg_num)` подставляет правильные пути в .md.

### Мусор в files/ — предотвращён (shutil.rmtree /tmp/sed_files)
**Корень проблемы:** `/tmp/sed_files/` не чистился между задачами. `cmd_detail` не перезакачивает файлы если они уже есть (`if not os.path.exists(local_path)`). `_copy_files_to_permanent()` копировал ВСЁ из `/tmp/sed_files/` в `files/` — включая файлы от предыдущих задач. При 9 задачах sync накапливал 6+ мусорных файлов (12 МБ). **Фикс:** `_download_one_task` делает `shutil.rmtree("/tmp/sed_files")` перед вызовом `cmd_detail` — каждый раз чистый slate. Мусор больше не появляется. **Pitfall:** если удалить эту очистку «для оптимизации» (не перезакачивать файлы) — мусор вернётся.

**Дополнительная причина — DocFile папки содержат файлы от нескольких ответов:** одна DocFile папка хранит файлы для ВСЕХ ответов в переписке. `$expand=ListItem` на файлах возвращает пустой ListItem — фильтрация по ItemId пока не реализована. Но после фикса с `/tmp/sed_files/` cleanup это не создаёт мусора (файлы от других ответов не скачиваются повторно если не были в `/tmp`).

### Отсутствующий `if __name__ == "__main__": main()` — ИСПРАВЛЕНО
Добавлен `if __name__ == "__main__": main()` в конец `sed_tasks.py`. Без него `python3 scripts/sed_tasks.py sync` молча ничего не делал (exit 0, пустой stdout). Также починены аргументы в main(): `cmd_show(task_ref=...)`, `cmd_search(query=...)`, `cmd_refresh(task_ref=...)`.

### SP REST XML: `<d:Length>` имеет атрибут `m:type`
SharePoint REST API отдаёт `<d:Length m:type="Edm.Int64">403880</d:Length>`. Regex `<d:Length>([^<]+)</d:Length>` НЕ сработает — между тегом и `>` есть `m:type=...`. Используй `<d:Length[^>]*>([^<]+)</d:Length>`. То же касается других полей с типами (встречается на некоторых site collections).

### TaskId: MyWorkspaceExecute URL, fallback — поле ID

`fetch_tab()` возвращает `Row` (list, НЕ `Rows` dict!). В каждой строке несколько GUID-полей:
- `MyWorkspaceExecute` — содержит URL вида `/_layouts/15/Eos/personaltransfer.ashx?TaskId=XXXX&Mode=Execute` — ** основной источник TaskId**
- **`ID`** — **РАБОТАЕТ как fallback** для personaltransfer.ashx когда `MyWorkspaceExecute` пустой (встречается у задач с StateId=103 — «Активная»). personaltransfer вернёт карточку задачи.
- `TaskUniqueId` / `UniqueId` — **НЕ работают** для personaltransfer (вернут «Элемент не найден»)
- `CommissionUniqueId` — **НЕ работает** для personaltransfer (вернёт «Элемент не найден»)

**Приоритет извлечения:** `MyWorkspaceExecute` → `ID` → `TaskUniqueId`.

Извлекать regex: `re.search(r'TaskId=([a-f0-9-]+)', exec_url)` из `MyWorkspaceExecute`. Если пусто — использовать `row['ID']` напрямую.

**Pitfall:** если передать `CommissionUniqueId` или `TaskUniqueId` в personaltransfer — вернёт 200 с HTML «Элемент не найден» (12 КБ), карточка будет пустой (нет WPQ2FormCtx). Проверяй по размеру ответа:正常ная карточка ~1 МБ, ошибка ~12 КБ.

### 🛑 КРИТИЧЕСКИЙ PITFALL: Динамическая нумерация tab → можно закрыть НЕ ТУ задачу

**Реальный инцидент:** Пользователь попросил завершить задачу 3.31-Вн-901/26. `tab` показал её как №2. Но к моменту вызова `complete 2` tab переупорядочился (задача с ближайшим сроком стала №1) — и `complete 2` закрыл **Исх-3.44-329/26** (совершенно другую задачу!). И датой факта поставил сегодня — двойной удар.

**⚠️ PITFALL: Динамическая нумерация → можно закрыть НЕ ТУ задачу (РЕШЁНО)**

**Решение (06.07.2026):** Хелпер `_resolve_task()` ищет задачи по `MyWorkspaceDocLookup_RegNumber` из таба. Все команды (`done`, `ack`, `complete`) принимают **рег. номер** (`4.01-100-од`, `ПСО-9334/26`). Рег. номер уникален и не сдвигается между вызовами. **Используйте рег. номер** — `done 4.01-100-од --yes "Текст"` вместо `done 3 --yes "Текст"`.

**История инцидента:** Пользователь попросил завершить задачу 3.31-Вн-901/26. `tab` показал её как №2. Но к моменту вызова `complete 2` tab переупорядочился — и `complete 2` закрыл **Исх-3.44-329/26** (совершенно другую задачу!). И датой факта поставил сегодня — двойной удар.

**Правила безопасности (остаются):**
1. **Предпочитайте рег. номер** — `done <рег№> --yes "Текст"`. Числовой номер использовать только если рег. номер пустой.
2. **Всегда показывай подтверждение** перед отправкой: «Сейчас завершу задачу [Рег.№ — Тема]. Отчёт: [текст]. Дата факта: [дата]. Подтверждаешь?»

### Нумерация tab vs ack/detail/complete

`format_tasks` выводит **две отдельные таблицы**: ПРОСРОЧЕННЫЕ (1..N) и В СРОК (1..M). Номера в каждой начинаются с 1. Для `ack`/`detail`/`complete` нужен **сквозной номер**: overdue+ontime, где ontime нумеруются с N+1.

`ack` и `complete` также принимают **рег. номер** — это предпочтительный способ, устраняет путаницу с динамической нумерацией. `detail` пока принимает только номер/GUID (асимметрия).

Все три команды (`cmd_ack`, `cmd_detail`, `cmd_complete`) дублируют логику сортировки: overdue по DueDate, затем ontime по DueDate. `cmd_ack` и `cmd_complete` используют общий хелпер `_resolve_task()`. Если изменить сортировку в `format_tasks` — менять и в `_resolve_task`.

### cmd_tree использует СЫРОЙ порядок tab (не overdue-first)

`cmd_tree(task_num)` берёт `task_num` из **сырого** массива `Row` (порядок от API), а не из отсортированного overdue→ontime как `ack`/`detail`/`complete`. Поэтому `tree N` после `detail N` может показать дерево **другой** задачи.

### `dateutil.parser.parse` — всегда `dayfirst=True` для DD.MM
### `dateutil.parser.parse` — всегда `dayfirst=True` для DD.MM

### Watchdog `2>/dev/null` маскирует падение sync — кэш устаревает молча

**Реальный инцидент (05.08.2026):** Кэш не обновлялся 2 дня (Aug 3→5), хотя cron показывал `last_status: ok` для watchdog every-30m. Причина: `sed_sync_watchdog.sh` делает `sed_tasks.sh sync 2>/dev/null` — **все ошибки** (WAF 403, таймауты, traceback) проглатываются. Если sync падает — нет строки `✅ Синхронизация:` → watchdog молчит (exit 0, пустой stdout) → cron записывает "silent (empty output)" и думает что всё ок.

**Диагностика:**
- `cron output/7e4e0d111957/*.md` — все файлы 6 строк ("silent"), ни одного реального обновления за 2 дня
- `_index.json` mtime не менялся (Aug 3 11:42)
- Ручной `sed_tasks.sh sync` находит +2 новых, ~3 обновлённых → sync работает, watchdog — нет

**Корень:** `2>/dev/null` в watchdog скрывает stderr от Python-скрипта. Если WAF заблокировал или сеть упала — sync молча падает.

**Фикс:** убрать `2>/dev/null` из watchdog или добавить логирование stderr. См. `scripts/sed_sync_watchdog.sh`.

**Как проверить вручную:**
```bash
# Cron output — все "silent"?
ls -lt ~/.hermes/cron/output/7e4e0d111957/*.md | head -5
# Содержимое последних — ищем реальные обновления
grep -L "silent" ~/.hermes/cron/output/7e4e0d111957/2026-08-0*.md | tail -3
# mtime кэша
stat -f "%Sm" ~/workspace/sed/_index.json
```

### `cmd_list` NameError — `active`/`all`/`overdue`/`new` сломаны в обёртке

В `main()` обёртка вызывает `cmd_list("active")`, `cmd_list("all")`, `cmd_list("overdue")`, `cmd_list("new")`, но функция `cmd_list` **не существует** в sed_tasks.py — есть `cmd_active()`, `cmd_all()`, `cmd_overdue()`, `cmd_new()`. Результат: `NameError: name 'cmd_list' is not defined`. Вызывать напрямую через Python: `python3 -c "from sed_tasks import cmd_active; cmd_active()"`.

**Замечание:** `done` был исправлен 07.07.2026 — теперь сам вызывает `cmd_done(...)` с аргументами, без `cmd_list()`.
Также `done` больше не список завершённых задач — для этого `completed` (от `cmd_completed()`).

### Sync timeout — минимум 600 сек
Sync качает каждую задачу последовательно (~20-30 сек: карточка + дерево + файлы). При 9+ новых задачах = 4-5 минут. `timeout=120` убивает sync молча (exit 124, пустой stdout). **Всегда `timeout=600`** для sync. `tab`/`cached`/`show` — мгновенно, timeout=15 достаточно.

### macOS bash v3
Не поддерживает `declare -A` (ассоциативные массивы), `[[ -v var ]]` и другие современные фичи. Поэтому вся логика в `sed_tasks.py` (Python), а `sed_tasks.sh` — тонкая обёртка.

### Duplicate `elif cmd` in `main()` — NameError pitfall
**Реальный инцидент (07.07.2026):** При добавлении команды `done` в `main()` создался дублирующийся `elif cmd == "done"` — один вызывал старую `cmd_list("done")` (которой не существует), другой — новую `cmd_done()`. Python попадал на первый блок → `NameError: name 'cmd_list' is not defined`. **Pitfall:** при добавлении нового обработчика команды всегда grep/srch по `elif cmd ==` в `main()` чтобы убедиться что нет дубликатов с тем же именем.

### DispForm для CommissionTask НЕ работает (404) — используй personaltransfer.ashx

`GET /Lists/CommissionTask/DispFormCommissionTask.aspx?ID={EOS_GUID}` возвращает 404. EOS GUID ≠ SharePoint ItemId. Единственный рабочий способ получить SP ItemId: загрузить карточку через `personaltransfer.ashx?TaskId={GUID}&Mode=Execute` → `_parse_card_meta(html)` → `meta['ItemId']`.

**⚠️ WebUrl из meta — относительный!** `meta['WebUrl']` = `/Docs35/Internal35-02` (без схемы и хоста). Для REST API нужен полный URL: `'https://sed.admsakhalin.ru' + meta['WebUrl']`. НЕ `urljoin(SITE_URL, web_url)` — SITE_URL содержит `/RM-User` что даст неправильный путь.

**⚠️ ListId varies per web!** Не хардкодить. Берётся из `meta['ListId']`. У каждого подсайта СЭД свой список CommissionTask. См. `references/commission-tree.md`.

### SharePoint REST: `LicenseUser` поля НЕЛЬЗЯ в CAML ViewFields
Поля **Originator** и **Controller** имеют тип `LicenseUser` (EOS-специфичный). Их включение в CAML `<ViewFields>` не вызывает ошибку, но **молча возвращает 0 элементов** (даже если без этих полей запрос находит узлы). Достаточно одного LicenseUser-поля чтобы сломать запрос. `LookupId="FALSE"` не помогает. Решение: не включать их в CAML, получать через отдельный `FieldValuesAsText` запрос. Поле **AssignedTo** имеет тип `User` (стандартный SP) — работает в CAML, но возвращает `AssignedToId` (число), не display name. Подробности: `references/caml-field-types.md`.

### Originator ≠ Author в CommissionTask
`Originator` = инициатор поручения (кто подписал резолюцию — министр/зам). `Author` = кто создал элемент в SharePoint (обычно секретарь/приёмная). Для дерева поручений и вывода «кто поручил» — использовать **Originator**. Это важно для UI формата как в СЭД (скриншот: «Автор (д.лицо): Снегирев А.С. - Министр...»).

### TreeIndex: НЕ иерархический, одинаковый для всех items одного документа
**⚠️ OLD APPROACH WAS WRONG.** TreeIndex (internal SP field) в CommissionTask list **НЕ** определяет иерархию. У всех items одного документа (одного EosParentID) TreeIndex **одинаковый** — это ID "темы/потока", а не позиция в дереве. Prefix matching по TreeIndex даёт ложную иерархию (все узлы на одном уровне или сломанные связи).

**Правильный подход (v2.2):** иерархия строится по совпадению фамилий: для каждого item Originator (кто создал поручение) сравнивается по фамилии с AssignedTo (кто назначен) в родительских items. Root = Originator совпадает с root_originator из FVT корневого item. Это даёт дерево, идентичное UI СЭД.

Для поиска всех поручений одного документа — фильтровать по `EosParentID`. См. `references/commission-tree.md`.

### `_parse_card_meta`: 10+ ctx блоков на странице, нужен только CommissionTask
На странице personaltransfer 10+ `ctx` блоков для разных списков (Document, CommissionTask, Links, DocMovements и т.д.). Брать `ctx.listName` без фильтра — получишь Guid первого списка (обычно Document, НЕ CommissionTask). Решение: искать `ctx.listName = '{GUID}'` с последующим `ctx.ListTemplateType = 107` в пределах 3000 символов.

### `ctx.itemId` отсутствует для задач из некоторых подсайтов
Вместо него использовать `ItemID=(\d+)` из URL в HTML — надёжно работает для всех типов задач.

### UniqueId отсутствует в HTML для некоторых task types
Особенно для задач из подсайтов типа `/Docs42/OG42`. HTML содержит `ItemAttributes:{"Id":309,...}` но без UniqueId. Fallback: REST API `GET /{WebUrl}/_api/web/lists/getbyid(guid'{list_id}')/items({item_id})?$select=Id,UniqueId,ContentTypeId`. Это +1 запрос (~2 сек) но гарантирует работоспособность.

### SubmitForm URL: используй полный домен + WebUrl
SITE_URL = `https://sed.admsakhalin.ru/RM-User` — это контекст списка задач, а НЕ подсайт с документами. SubmitForm endpoint находится на подсайте документа: `https://sed.admsakhalin.ru{WebUrl}/_layouts/15/eos/SubmitForm.ashx`. Если подставить SITE_URL + WebUrl, получишь `https://sed.admsakhalin.ru/RM-User/Docs42/OG42/...` — неправильно.

### SITE_URL уже содержит /RM-User — НЕ дублируй
`SITE_URL = "https://sed.admsakhalin.ru/RM-User"`. При конструировании URL для `CommonServiceJS.asmx`, `personaltransfer.ashx` и других endpoint'ов — используй `f'{SITE_URL}/_layouts/15/...'`, НЕ `f'{SITE_URL}/RM-User/_layouts/15/...'`. Дублирование даёт `/RM-User/RM-User/...` → ошибка «Нет веб-сайта с именем». Это upstream-relative URL — `/RM-User` уже часть base URL.

### ASP.NET WebPart form POST

Ribbon-кнопки в СЭД используют два **разных** механизма:

**CheckMark (ознакомление, TaskTypeId=40) — form POST ✅ ПЕРЕПИСАН (нужен тест):**
- Исправленная цепочка: personaltransfer → DispFormDocCheckMark.aspx GET → POST DispFormDocCheckMark.aspx
- Ключ: __VIEWSTATE берётся со страницы DispFormDocCheckMark (GET), а не с personaltransfer
- Подробности: см. раздел «Команда `ack` (ознакомление) ✅ — ПЕРЕПИСАНА»
- ⚠️ **Тестируй ack ТОЛЬКО с разрешения пользователя** — даже старый код случайно отправлял ознакомления

**CommissionTask (поручение, TaskTypeId=33) — JSON dialog (see «Завершение поручения» below):**
- ✅ **Работает через скрипт** — JSON POST на `DoGetMethodClientDialog` + `SubmitForm.ashx`
- См. команду `complete` и раздел «Завершение задачи по поручению» ниже

**POST на DispForm*.aspx — работает для CheckMark при правильном __VIEWSTATE:**
- `DispFormDocCheckMark.aspx` — standalone POST РАБОТАЕТ если: (1) GET эту же страницу для свежего __VIEWSTATE, (2) POST со всеми hidden fields включая свежий __VIEWSTATE. POST с чужим __VIEWSTATE (от personaltransfer) → «Ошибка».
- `DispFormCommissionTask.aspx` — standalone POST не работает (см. complete через SubmitForm)

### Завершение задачи по поручению (TaskTypeId=33) — ✅ РАБОТАЕТ

**Механизм:** JSON POST (НЕ SOAP!) на `CommonServiceJS.asmx/DoGetMethodClientDialog` + `SubmitForm.ashx`.

**Endpoint для диалога:** `POST /RM-User/_layouts/15/eos/CommonServiceJS.asmx/DoGetMethodClientDialog`
> ⚠️ В коде: `f'{SITE_URL}/_layouts/15/eos/CommonServiceJS.asmx'` — SITE_URL уже содержит `/RM-User`. НЕ делай `f'{SITE_URL}/RM-User/...'` — это даст `/RM-User/RM-User/...` и ошибку «Нет веб-сайта с именем».
**Content-Type:** `application/json; charset=UTF-8` (НЕ SOAP XML!)
**Body:** `{"data": {"ClassNameDialog": "ESCRSD2", "ClassNameRequest": "ESCRSD2GD", "Data": "{JSON}", "CultureId": 1049}}`
**Data JSON (inner):** `{"ItemWeb": "{ListId}", "ItemList": "{ListId}", "ItemId": "N", "Action": 1, "Role": 0}`

**Endpoint для сохранения:** `POST {WebUrl}/_layouts/15/eos/SubmitForm.ashx`
**Content-Type:** `application/x-www-form-urlencoded`
**Body:** `NameFormContext={JSON}`
**NameFormContext JSON:**
```json
{
  "Type": 1,
  "FormID": "EosClientForm",
  "ListId": "{ListId}",
  "HandlerClass": "Eos.SharePoint.Common.FormSubmit.RenewStatusHandler2",
  "formValues": [
    {"ErrorMessage":"","FieldName":"DateCompleted","FieldValue":"25.05.2026 15:13","HasException":false},
    {"ErrorMessage":"","FieldName":"ReportDate","FieldValue":"25.05.2026 15:13","HasException":false},
    {"ErrorMessage":"","FieldName":"ReportText","FieldValue":"Исполнено.","HasException":false},
    {"ErrorMessage":"","FieldName":"DocReplyLink","FieldValue":"","HasException":false},
    {"ErrorMessage":"","FieldName":"ContentTypeId","FieldValue":"0x010800...","HasException":false}
  ],
  "itemID": N,
  "UniqueId": "{GUID}",
  "IsDialog": false,
  "AdditionalControls": {
    "AttachmentControl": "{\"DeleteFiles\":[],\"EnableFileType\":false,\"Files\":[],\"AdditionalFilesWithFileType\":{},\"FakeFiles\":[]}",
    "DeletedFiles": "[]",
    "RefreshAllTasks": "false",
    "RefreshAllTasksDateEdit": "false",
    "TasksId": "null",
    "NeedAskDate": "false",
    "RenewStatusAction": "1"
  }
}
```

**Ответ SubmitForm:** `{"Valid":true,"RedirectUrl":"","ExecuteScript":null,"CloseDialog":false,"Custom":null}` — успех.

**Что РАБОТАЕТ для завершения поручений:**
1. ✅ **SubmitForm.ashx** — JSON POST с NameFormContext → `Valid: true`
2. ✅ **DoGetMethodClientDialog** — JSON POST (не SOAP!) → возвращает pre-filled даты
3. ✅ **ClassNameDialog=ESCRSD2, ClassNameRequest=ESCRSD2GD**

**Что НЕ работает:**
1. ❌ **REST API** — заблокирован `LinkFieldValue`
2. ❌ **POST на DispFormCommissionTask.aspx** — SharePoint error
3. ❌ **POST на personaltransfer.ashx** — 302, не вызывает workflow завершения
4. ❌ **SOAP** (text/xml) — «Данный ключ отсутствует в словаре»

### СЭД Preview (ZoneType=11) недоступен через API

Вкладка «Просмотр» в карточке документа (ZoneType=11, WebPart `DocFilePreview`) **не доступна через API**:
- **WOPI (Office Web Apps) не настроен** — запрос к `WopiFrame.aspx` возвращает «На сервере произошла ошибка»
- Зона Preview загружается динамически через ASP.NET postback (`__doPostBack`) при переключении таба — пуста в начальном HTML

**Для просмотра файлов:** используй viewer server (`https://viewer.proxydomain.ru/?file=...`) — PDF через PDF.js, DOCX/XLSX через LibreOffice (headless → PDF → PDF.js). См. `references/file-viewer.md`.

### Browser + СЭД = НЕ РАБОТАЕТ (NTLM)

Chromium (browser tool) **зависает** на NTLM challenge при навигации на `sed.admsakhalin.ru`. HTTP auth dialog не обрабатывается в headless/browser tool режиме. Credentials в URL (`https://user:pass@host`) тоже не помогают — Chromium не передаёт их для NTLM.

**СЭД доступен из любой точки мира** (не только из рабочей сети), но только через NTLM-совместимый клиент (`requests-ntlm` в Python, curl `--ntlm`). Browser tool использовать нельзя.

### `_last_card_html` — глобальная переменная для передачи карточки между функциями

`cmd_detail` загружает HTML карточки (~1 МБ) и сохраняет в глобальную `_last_card_html`. `_fetch_tree_data(guid, card_html=None)` — если `card_html` передан, парсит напрямую через `_parse_card_meta()`, не грузит карточку повторно (экономия ~5 сек/задачу). Используется в `_download_one_task` и `cmd_tree` (после `cmd_detail`). **Pitfall:** `_last_card_html` перезаписывается при каждом вызове `cmd_detail` — нельзя вызывать параллельно.

### Workflow: запускай end-to-end, НЕ итеративно

**САМОЕ ВАЖНОЕ ПРАВИЛО.** Пользователь терпеть не может incremental progress (покажу список → скачаю карточку → скачаю файлы → распознаю). Делай ВСЁ в одном подходе:

**⚠️ «Что делать по задаче» = ОБЯЗАТЕЛЬНО читать документ через `detail`.** Если пользователь спрашивает «что делать»/«в чём суть»/«опиши задачи» — НЕ показывай голые метаданные из tab («Поручение: Для работы»). Скачивай карточку через `detail --id <GUID>` или `detail <N>`, читай текст письма/вложения, давай конкретную выжимку что от нас требуется. Пользователь был в ярости когда агент показал 9 задач с «Для работы» без прочтения документов — это бесполезная информация. Документ может содержать конкретное поручение (назначить ответственного, добавить ссылки, обеспечить работу и т.д.), а «Для работы» — это просто placeholder в поле Body.

- «Покажи активные» → `cached` (мгновенно из кэша). Если кэш пуст/устарел → `sync` один раз, потом `cached`.
- «Подробно N» → `show N` (мгновенно из кэша). НЕ `detail N` — это 20-40 сек через API.
- «Что делать по задаче N» / «Опиши задачи» / «В чём суть» → **`detail --id <GUID>` для КАЖДОЙ задачи**, читать текст письма/вложений, давать конкретную выжимку. НЕ показывать только метаданные из tab.
- «Покажи все письма / дайджест по порядку» → `python3 scripts/sed_digest.py` (мгновенно из кэша). Пустые «Содержание» дозаполняй ЛОКАЛЬНО из `~/workspace/sed/files/` (см. pitfall про pymupdf) — API/WAF не нужен.
- «Найди документ про стоимость ИИ» → `search стоимость ИИ` (grep по архиву + активным, мгновенно).
- «Обнови задачу» → `sync` (проверить новые/изменённые) или `refresh N` (одну задачу).
- «Ознакомься / Закрой» → `ack N` / `complete N` → через API, потом `refresh N` чтобы обновить кэш.
- «Покажи дерево N» → `show N` (дерево уже внутри .md кэша). Если нет — `refresh N` подтянет.
- «Дай ссылки на задачи» → строить URL `personaltransfer.ashx?TaskId={GUID}&Mode=Execute` из tab данных.

**НЕ:** описывай что будешь делать → запускай第一步 → ждёшь → запускаешь второй шаг → ждёшь → ... Пользователь уже говорил «А че сразу не подгрузил?» трижды. Кэш создан именно для этого — читай .md и показывай.

**НЕ:** оставляй mid-turn summary/план вместо результата. Если есть инструмент — используй его. Если скрипт может сделать работу — запускай скрипт.

## Мои проекты (я исполнитель) + Файлы и версии проекта

### Страница «Мои проекты (я исполнитель)»

**URL:** `https://sed.admsakhalin.ru/RM-SK/EosMyWorkspacePages/MyFolder/MyProject_Executors.aspx`

Показывает проекты документов, где пользователь является исполнителем. Загружает данные через `ListViewDataJSON.ashx` на подсайте `RM-SK`.

**Параметры запроса проектов (я исполнитель):**
- **WebId:** `c25afa08-153c-46d3-90a0-1920834bab19` (RM-SK)
- **ListId:** `5398e94e-ca78-4b05-ae46-11f79313210d` (ProjectRecord на RM-SK)
- **ViewId:** `50daddc1-c43c-40d6-a5aa-00826c161cbe`
- **SiteUrl:** `https://sed.admsakhalin.ru/RM-SK`
- **DataSource:** `2` (БД EOS)
- **Поле-фильтр для исполнителя:** `7e37b420-8357-4c38-9be0-7ede20ceb6cb` (тип User, значение `${SED_USER_ID}`)
- **Поле-фильтр статус:** `8da94021-6f83-4bae-b955-280aea0fae12` (тип Text, значение `0`)

**CAML-запрос (я исполнитель, активные проекты):**
```xml
<Where>
  <And>
    <Eq><FieldRef ID='8da94021-6f83-4bae-b955-280aea0fae12' /><Value Type='Text'>0</Value></Eq>
    <Eq><FieldRef ID='7e37b420-8357-4c38-9be0-7ede20ceb6cb' /><Value Type='User'>${SED_USER_ID}</Value></Eq>
  </And>
</Where>
```

### Карточка проекта

**URL:** `https://sed.admsakhalin.ru/Docs/5/Lists/ProjectRecord/DispForm.aspx?ID={ProjectID}&IsDlg=1`

Например: `DispForm.aspx?ID=32533` → «О внесении изменений в постановление Правительства Сахалинской области от 19.08.2019 № 365»

### Файлы проекта

**ListId ProjectFile:** `49b170ee-ad51-4fae-bbee-f552737b443c`
**WebId для Docs/5:** `c2a8d4fa-1b7b-47e7-8ac3-f7b5a9ea6291`
**ViewId для файлов:** `d193dc81-9565-40d3-9a1a-e71f559edc06`

**⚠️ ListViewDataJSON.ashx с ERootFolder НЕ НАДЁЖЕН.** POST на `/Docs/5/_layouts/15/eos/ListViewDataJSON.ashx` с `ERootFolder` стабильно таймаутится (90-180 сек), даже после WAF-простоя. Tab через `/RM-User/` работает мгновенно — проблема именно в `/Docs/5/` endpoint. **Используй REST API вместо него.**

**✅ Рекомендуемый способ — REST API (мгновенно, ~5 сек):**
```python
url = f"https://sed.admsakhalin.ru/Docs/5/_api/web/GetFolderByServerRelativeUrl('/Docs/5/ProjectFile/{DocGroupLink}/{ProjectID}')/Files"
resp = session.get(url, timeout=30)
files = resp.json()['d']['results']
# Каждый файл: Name, Length, UIVersionLabel, MajorVersion, MinorVersion, TimeLastModified, Title, ServerRelativeUrl
```
- Возвращает: `Name`, `Length` (int), `UIVersionLabel` (строка "23.0"), `MajorVersion`/`MinorVersion`, `TimeLastModified` (ISO), `Title`, `ServerRelativeUrl`
- `Title` = произвольное название файла (например «Положение о проекте ЕКС»), `None` если не задано
- Путь к файлу на диске СЭД для скачивания: `https://sed.admsakhalin.ru{ServerRelativeUrl}`
- Работает через `requests-ntlm` (HttpNtlmAuth) — curl NTLM отдаёт 401 на REST API

**⚠️ WAF блокирует при частых запросах.** Если requests-ntlm таймаутится — подождать 2+ минуты. Базовый GET на `sed.admsakhalin.ru` должен возвращать 302 за <0.2 сек — если медленнее, WAF ещё активен.

**Фоллбэк — ListViewDataJSON.ashx (только если REST API недоступен):**
```
POST https://sed.admsakhalin.ru/Docs/5/_layouts/15/eos/ListViewDataJSON.ashx?ERootFolder=/Docs/5/ProjectFile/{DocGroupLink}/{ProjectID}
```
- `DocGroupLink` — ID группы документов (например `1138`)
- `ProjectID` — ID проекта в ProjectRecord (например `32533`)
- `ERootFolder` — обязательный параметр, фильтрует файлы по папке проекта

**Поля файла в ответе:**
- `LinkFilename` — имя файла
- `Title` — заголовок (например «Положение о проекте ЕКС»)
- `_UIVersionString` — версия (например «23.0»)
- `File_x0020_Size` — размер в байтах
- `EdsInfo` — ЭП (Да/Нет)
- `Created`, `Modified` — даты
- `ID` — ItemId файла (для версий)
- `FileRef` — путь в SharePoint (например `/Docs/5/ProjectFile/1138/32533/имя.docx`)
- `Comments` — комментарии (где пишут «Положение» и т.п.)

**Пример ответа (11 файлов проекта ЕКС):**
```
[225544] v5.0 Постановление Правительства Сахалинской области.docx (EDS=Да, 41KB)
[225564] v23.0 1_Приложение № 1 к правовому акту (книжн).docx (title=Положение о проекте ЕКС, EDS=Да, 42KB)
[225570] v17.0 2_Приложение № 2 к правовому акту (книжн).docx (title=Порядок выпуска и выдачи карт, EDS=Да, 39KB)
...
```

### История версий файла

**URL страницы версий:**
```
https://sed.admsakhalin.ru/Docs/5/_layouts/15/Versions.aspx?list=49b170ee-ad51-4fae-bbee-f552737b443c&ID={FileItemId}&FileName={URL-encoded путь}&IsDlg=1
```
- `list` = ListId ProjectFile (`49b170ee-ad51-4fae-bbee-f552737b443c`)
- `ID` = ItemId файла (например `225564`)
- `FileName` = URL-encoded полный путь файла (например `%2FDocs%2F5%2FProjectFile%2F1138%2F32533%2F1_%D0%9F%D1%80%D0%B8%D0%BB%D0%BE%D0%B6%D0%B5%D0%BD%D0%B8%D0%B5...docx`)

### Скачивание конкретной версии файла

**URL:**
```
https://sed.admsakhalin.ru/Docs/5/_vti_history/{version_number}/ProjectFile/{DocGroupLink}/{ProjectID}/{filename}
```
- `version_number` — внутренний номер версии SharePoint (например `11264` для 22-й версии)
- Путь после `_vti_history/` = такой же как `FileRef`

**Пример:** 22-я версия «Положения о проекте ЕКС»:
```
https://sed.admsakhalin.ru/Docs/5/_vti_history/11264/ProjectFile/1138/32533/1_Приложение № 1 к правовому акту (книжн).docx
```

verId можно извлечь из HTML `Versions.aspx` по паттерну `verId="{id}"`.

**⚠️ Текущую (последнюю) версию НЕЛЬЗЯ скачать через `_vti_history`** — будет 400/403. Для текущей — прямой ProjectFile URL без `_vti_history/{verId}`.

**Сравнение двух версий DOCX:** см. `references/docx-version-compare.md`.
**Массовая выкачка всех исторических версий:** см. `references/mass-version-download.md` — полный воркфлоу (парсинг Versions.aspx, скачивание через `_vti_history`, именование, структура папок, WAF-защита).

**Парсинг Versions.aspx:**
1. GET `Versions.aspx?list={ListId}&ID={FileItemId}&FileName={encoded_path}&IsDlg=1`
2. `re.sub(r'\s+', ' ', html)` — нормализовать whitespace
3. `re.split(r'verId="(\d+)"', html)` — разделить на блоки по версиям
4. В каждом блоке: версия из `>(N.N)</`, дата regex `\d{2}\.\d{2}\.\d{4}\s+\d{2}:\d{2}`, автор из `userdisp.aspx`, размер regex `\d+[,.]?\d*\s*КБ`
5. ЭП — отдельный блок после verId версии 7.0 (паттерн `>ЭП<.*?>Да<`)
6. **Питфол:** дата 11.0 имеет формат `9:40` (без нуля) — regex `\d{2}:\d{2}` не матчит. Использовать `\d{1,2}:\d{2}`

### Путь к файлам проекта
- Папка: `/Docs/5/ProjectFile/{DocGroupLink}/{ProjectID}/`
- `DocGroupLink` = `1138` (для проекта постановления ЕКС)
- `ProjectID` = `32533`

## Создание и редактирование проекта документа (ProjectCreate) — ✅ РАБОТАЕТ

**Статус:** полностью реализовано через `SubmitForm.ashx` (без Playwright/браузера).
**Методика:** `~/workspace/sed-assistant/skills/sed-reply/method.md` — полный справочник с примерами payload.
**План:** `~/workspace/sed-assistant/skills/sed-reply/plan.md` — 5 этапов (1-2 ✅, 3-5 в процессе).
**Шаблон payload:** `~/workspace/sed-assistant/skills/sed-reply/payload_submit.json`.

### Endpoint
`POST {WebPath}/_layouts/15/eos/SubmitForm.ashx`

### Создание нового проекта
- **Content-Type:** `multipart/form-data`, поле `NameFormContext` = JSON
- **itemID:** `0` (новый проект)
- **CreationData** с GroupId + StateId в `AdditionalControls`

### Редактирование существующего проекта
- **Content-Type:** `application/x-www-form-urlencoded`, тело: `NameFormContext={URL-encoded JSON}`
- **itemID:** ID существующего проекта (например `39046`)
- **formValues:** только изменённые поля (минимальный payload работает)
- **CreationData** с GroupId + StateId=19 в `AdditionalControls` (как при создании)
- **ВАЖНО:** `multipart/form-data` при редактировании вызвал timeout (60+ сек). Используйте `application/x-www-form-urlencoded`.

### Механизм
1. `GET /EosWebPages/ProjectCreate.aspx?IsDlg=1` — дерево разделов (116 элементов в `wp.allElements`)
2. Каждый раздел → `NewForm.aspx?RootFolder=<папка>&IsDlg=1` — форма проекта
3. **SubmitForm.ashx** с `HandlerClass = ProjectRecordFormHandler` — создание/редактирование через API

### Ключевые параметры
- **HandlerClass:** `Eos.SharePoint.Common.FormSubmit.ProjectRecordFormHandler`
- **FormID:** `"WPQ2"` (не `"EosClientForm"`)
- **CreationData.StateId:** `19` = «Оставить на редактировании», `20` = отправить

### GroupId для разделов (ElemLeafRef = `GroupId_.000`)
| GroupId | Раздел | Site | ListId |
|---------|--------|------|--------|
| 4374 | Исходящая СК Минцифр | /Docs35/Draft35 | e28c0a18... |
| 4843 | Исходящая СК ГКУ ЦРЦТ | /Docs42/Draft42 | dc8a8ef4... |
| 4375 | Приказы Минцифр | /Docs35/Draft35 | e28c0a18... |
| 4376 | Распоряжения Минцифр | /Docs35/Draft35 | e28c0a18... |

### Поиск пользователей (Lookup-поля)
**Endpoint:** `POST {WebPath}/_layouts/15/eos/FieldsService.asmx/SearchUsersForField`
```json
{
  "webId": "{web_id}", "listId": "{list_id}", "FieldId": "{field_id}",
  "key": "частичный поиск", "docGroup": {group_id}, "userSearchMode": 0,
  "camlSearch": "", "camlSearchEmpty": ""
}
```
Response: `{"d": [EPickerEntity, ...]}` — массив с Key, DisplayText, SPUserID, Description.

**FieldIds (для Docs35):**
| Поле | FieldId |
|------|---------|
| Executors (Исполнитель) | 7e37b420-8357-4c38-9be0-7ede20ceb6cb |
| SignedBy (Утверждающие) | c333ecb3-6273-4e0a-a86a-08f92567f826 |
| DeliverToEos (Кому переслать) | 57134baa-a7ec-415a-b1af-014ccc1fe277 |

**Lookup-формат (FieldValue):** JSON-массив:
```json
[{"IsGroup":false,"Key":"ФИО - Должность","DisplayText":"ФИО - Должность",
  "IsResolved":true,"Description":"i:0#.w|aso\\\\login",
  "EntityData":{"SPUserID":"12345","DisplayName":"ФИО - Должность"},
  "MultipleMatches":[],"ProviderName":"","ProviderDisplayName":""}]
```

**Приёмные/группы:** `Surname` = полное название, `Key` = название, `Description` = доменный логин.

### DepartmentLink
Формат: `"ID;#string;;#Название"` (например `"12782;#string;;#Министерство..."`)

### Response при успехе
```json
{"Valid":true, "RedirectUrl":".../DispForm.aspx?ID=XXXXX", "Custom":{"SiteId","WebId","ListId","UniqueId"}}
```

### Что НЕ работает для СОЗДАНИЯ проектов
- ❌ **REST API** (`_api/.../items`) — EOS `LinkFieldValue` тип не десериализуется (500)
- ❌ **ProcessQuery** (SaveNewForm) — TypeId несовместимость
- ❌ **ASP.NET PostBack** — поля рендерятся через JS, сервер не получает значения
- ✅ **SubmitForm.ashx** — работает с правильным HandlerClass

### Ключевые дефолты полей
`StateId`=81, `DocCategoryId`=3 (Письмо), `DeliveryTypeId`=103 (СЭД), `ProjectDate`=[today], `GriefAccess`=Общий. Entity: `SP.Data.ProjectRecordListItem`. 103 поля. ContentTypeId для «Проект исходящего документа СО» = `0x0100E614FF4576F6F64A8BE71358C85ABDB7005BB538C5B57F7940B85AEC80947EA330009AF0C4AF388F9F418D48E7CC182CD2F7`.

### WebId
- Минцифр (/Docs35/Draft35): `c5996392-653c-44c5-818e-cf4c8fca5bbe`
- ЦРЦТ (/Docs42/Draft42): нужно определить

### ⚠️ Критично
- **Проекты НЕЛЬЗЯ просто так удалить** — всегда использовать StateId=19 («Оставить на редактировании»)
- Перед отправкой — показать ВСЕ заполненные поля пользователю, дождаться подтверждения
- **Алгоритм работы:** пользователь говорит «создай письмо для министерства X» → SearchUsersForField с частичным запросом → показать варианты → пользователь выбирает → собрать payload → показать сводку → после подтверждения отправить

### ⚠️ HAR capture pitfall
Chrome HAR export может **не словить** SubmitForm.ashx POST при редактировании — AJAX-запрос теряется при redirect страницы. Если в HAR нет SubmitForm — значит страница перезагрузилась (DispForm.aspx) до того как HAR записал POST. Решение: использовать «Preserve log» в DevTools + не закрывать вкладку до экспорта.

## WAF ограничения

- WAF идентифицирует себя как `Via: Sega MegaDrive II`
- **Блокирует** curl-UserAgent без UA браузера → 403
- При множественных запросах возможна временная блокировка IP (15-30 мин)
- POST к `.ashx` с правильным UA работает

## Архитектура

Данные EOS хранятся в **собственной БД** (`DataSource=2`, `SQLTableName=29`), НЕ в SharePoint списках. Список SP `{EACD2AB0-...}` пустой (0 items). Все данные загружаются через AJAX POST к `ListViewDataJSON.ashx`.

JS на странице использует:
- `Eos.Bundle.Core.js` — основная логика
- `Eos.ListView.Core.js` — компонент списка
- `Eos.ListViewWP` — web part для списка задач
- `Eos.ClientFilterWebPart` — фильтры (Новые/Активные/Просроченные и т.д.)
