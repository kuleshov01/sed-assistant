# PROJECT: sed-assistant

## Цель
Единый репозиторий всех СЭД-скиллов и скриптов (список писем, выжимки, закрытие поручений,
ответные письма, согласование, ответы гражданам) для совместной разработки и локального использования.

## Стек
- Python 3 (`requests`, `requests-ntlm`, PyMuPDF), curl NTLM, pdftotext/tesseract (brew), Playwright (approve.py)
- EOS for SharePoint: `ListViewDataJSON.ashx`, `SubmitForm.ashx`, `commonservicejs.asmx/GetItems`, REST `_api/.../FieldValuesAsText`
- Конфиг: `.env` + `lib/sed_config.py`; кэш писем — `SED_CACHE_DIR` (по умолчанию `~/workspace/sed`)

## Как запустить и проверить
См. README.md. Проверка: `py_compile` всех скриптов; `sed_tasks.sh cached` и `sed_digest.py` — без сети;
живые команды (`tab`, `sync`) — только с `env -u HTTPS_PROXY -u HTTP_PROXY`.

## Принятые решения и почему
- 2026-12-15: собран из Hermes `sed-api`/`sed-citizen-response`, Claude `sed-reply`, `~/workspace/sed/project-create/` и памяти Claude. Секреты вынесены из кода в `.env` (`sed_config.py`), пароли в доках заменены на `${SED_PASS}`/`${OSTROVA_DB_PASS}`.
- Локально скиллы подключены симлинками на этот проект (`~/.claude/skills/sed-*`, `~/.hermes/skills/eks/sed-*`), кэш `~/workspace/sed` остался данными, не кодом.
- `fill_blank.py`: параметры письма — JSON opts-файл (in_number/in_date/to_org/to_person/address/body_file/executor_full/executor_phone/blank), без opts — прежние тестовые значения; бланк по умолчанию — `templates/blank-mincifr.docx` (распаковывается сам).
- 2026-12-15: универсальность. ID пользователя в СЭД — авто по логину/паролю (`sed_tasks.myself/search_users`, CLI `whoami`, кэш `~/.sed-assistant/user.json`); ручной `SED_USER_ID` — override. Добавлен `requirements.txt`; `sed_tasks.sh` сам выбирает интерпретатор с `requests-ntlm`.
- 2026-12-15: персональные дефолты писем убраны из кода; основной механизм — именованные сценарии `templates/scenarios/*.json` (раздел, подписант, исполнитель, бланк, согласование; `null` = уточнить у пользователя или флагами CLI). Репозиторий обезличен: без конкретных ФИО, логинов и телефонов — скиллы рассчитаны на любого пользователя СЭД; роль «текущий пользователь» определяется по логину (`whoami`).

## Что сделано / что осталось
- [x] Скиллы sed-api, sed-inbox, sed-digest, sed-close, sed-reply, sed-citizen-response, sed-approval
- [x] Скрипты: sed_tasks, sed_digest, sed_links, watchdog, create_project, fill_blank, approve
- [ ] Этап 3 плана sed-reply: автозагрузка DOCX в проект через REST (пока — вручную/скриптом после «ок»)

- 2026-12-15: маршруты согласования в сценариях. У ответов гражданам (citizen-eks, citizen-ostrova65): Евдокимов → Арсеньев (по очереди, 1 день) → приёмная Минцифры (последний этап) → подпись министра. У mincifr-reply фиксированного маршрута нет (approval=null): согласующие каждый раз разные — спрашивать у пользователя. Для Островов отдельной приёмной в справочнике СЭД нет.
