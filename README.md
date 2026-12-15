# sed-assistant — СЭД (EOS for SharePoint) для агентов

Единый проект работы с СЭД `sed.admsakhalin.ru` (Сахалинская область): получение списка
писем и задач, локальный кэш, краткие выжимки, закрытие поручений, ответы на входящие
(создание проектов-писем, заполнение бланков, согласование) и ответы гражданам.

Совместная разработка: пул-реквесты и issue приветствуются. Секреты в репозиторий
не коммитить — только `.env` локально (см. `.env.example`).

## Скиллы (`skills/`)

| Скилл | Что делает |
|---|---|
| `sed-api` | Ядро: NTLM-доступ, эндпоинты EOS, CAML-фильтры, карточки, вложения, дерево поручений, вкладка «Ссылки», создание проектов (исследование). References: project-create, commission-tree, commission-task-complete, ack, caml, file-viewer, docx-versions и др. |
| `sed-inbox` | Список писем/задач: `tab` (живой), `sync`/`cached`/`show`/`search`/`refresh` (кэш `SED_CACHE_DIR`), `sed_digest.py`. |
| `sed-digest` | Выжимка простым русским: вывод первой фразой → суть → дерево поручений → ссылки/ответ → сроки → что требуется. |
| `sed-close` | Закрытие поручений и ознакомление: `complete`/`done`/`ack`, дата факта = срок, проверка через REST. Только по прямой команде. |
| `sed-reply` | Ответ на входящее письмо: сценарии по типам задач (`templates/scenarios/`), создание проекта-черновика, вордовский бланк «Из шаблона», одна страница, загрузка только после «ок». |
| `sed-citizen-response` | Ответы гражданам (обращения по Острова.65/ЕКС): факты из БД, шаблон письма Министерства. |
| `sed-approval` | Согласование проекта письма: Процессы → Согласование, этапы/участники, `approve.py`. |

## Быстрый старт

```bash
cp .env.example .env   # только SED_USER и SED_PASS (+ OSTROVA_DB_PASS для ответов гражданам)
chmod 600 .env
pip3 install --user --break-system-packages -r requirements.txt   # requests[-ntlm], PyMuPDF, playwright...
# macOS: brew install tesseract tesseract-lang poppler          # pdftotext / OCR (опционально)
# ID пользователя в СЭД определяется автоматически по логину/паролю при первом живом вызове
# (sed_tasks.py whoami; кэш ~/.sed-assistant/user.json; SED_USER_ID в .env — ручной override)

cd skills/sed-api/scripts
env -u HTTPS_PROXY -u HTTP_PROXY ./sed_tasks.sh tab        # живой список активных
env -u HTTPS_PROXY -u HTTP_PROXY ./sed_tasks.sh sync       # синхронизация кэша
python3 sed_digest.py                                      # JSON-дайджест активных из кэша (без сети)

# Закрыть поручение (сначала сухой прогон, потом с --yes):
env -u HTTPS_PROXY -u HTTP_PROXY ./sed_tasks.sh complete <рег№> "Учтено в работе." --date-fact "ДД.ММ.ГГГГ 18:00"
env -u HTTPS_PROXY -u HTTP_PROXY ./sed_tasks.sh complete <рег№> "Учтено в работе." --date-fact "ДД.ММ.ГГГГ 18:00" --yes

# Создать проект ответа (черновик; без --send — сухой прогон). Сценарий задаёт раздел,
# подписанта, исполнителя, бланк и маршрут согласования; null — уточнить у пользователя
# или передать флагами --signer/--executor (явные флаги перекрывают сценарий):
cd ../sed-reply/scripts
env -u HTTPS_PROXY -u HTTP_PROXY python3 create_project.py --list
env -u HTTPS_PROXY -u HTTP_PROXY python3 create_project.py --scenario mincifr-reply \
  --title "О рассмотрении ..." --addressee "Должность, организация, ФИО"
env -u HTTPS_PROXY -u HTTP_PROXY python3 create_project.py --scenario citizen-eks \
  --title "О рассмотрении обращения" --addressee "ФИО заявителя" \
  --signer "Фамилия:логин" --executor "Фамилия:логин"
```

> **Прокси:** в окружении часто стоит `HTTPS_PROXY=127.0.0.1:2081` — он ломает доступ к СЭД.
> Все сетевые команды запускать с `env -u HTTPS_PROXY -u HTTP_PROXY` (скрипты сами ставят `trust_env=False`).

## Конфигурация

Единый загрузчик секретов — `lib/sed_config.py` (копии лежат рядом со скриптами, которые его импортируют).
Переменные из `.env` в корне проекта (или из окружения):

| Переменная | Назначение |
|---|---|
| `SED_USER`, `SED_PASS` | NTLM-учётка СЭД (домен `ASO`). ID пользователя (SPUserID) определяется автоматически по логину через `SearchUsersForField` (`sed_tasks.py whoami`), кэш — `~/.sed-assistant/user.json` |
| `SED_USER_ID` | Ручной override ID (пусто = авто по логину) |
| `SED_CACHE_DIR` | Локальный кэш писем/файлов (по умолчанию `<проект>/sed`) |
| `SED_SIGNER` / `SED_EXECUTOR` / `SED_EXECUTOR_FULL` / `SED_EXECUTOR_PHONE` | Необязательный фолбэк подписанта/исполнителя без сценария (основной механизм — `templates/scenarios/*.json`) |
| `SED_APPROVE_*` | Этапы согласования: `SED_APPROVE_STAGE1` (`Фамилия\|подсказка,...`), `SED_APPROVE_STAGE2`, `SED_APPROVE_DAYS`, `SED_APPROVE_LOCK` (`sequential`/`parallel`) |
| `OSTROVA_DB_PASS` | Пароль БД Острова.65 (`sakhalin_sc`) для скилла ответов гражданам |
| `SED_ASSISTANT_ENV` | Явный путь к `.env`, если не в корне проекта |

## Структура

```
skills/sed-api/{SKILL.md, references/, scripts/{sed_tasks.py, sed_digest.py, sed_links.py, sed_config.py, sed_tasks.sh, sed_sync_watchdog.sh}, templates/}
skills/sed-reply/{SKILL.md, scripts/{create_project.py, fill_blank.py, approve.py}, templates/{payload_submit.json, blank-mincifr.docx}, references/{method.md, plan.md}}
skills/sed-{inbox,digest,close,approval}/SKILL.md
skills/sed-citizen-response/SKILL.md
lib/sed_config.py        # загрузчик .env
.env.example             # образец конфига (без секретов)
```

## Правила безопасности (важно)

- Только черновики: проекты создаются с `StateId=19` («на редактировании»); отправка на
  согласование/подпись и загрузка файлов в СЭД — только после явного «ок»/«отправляй» пользователя.
- Закрытие поручений — только названную задачу и по прямой команде.
- Файлы в СЭД собирать локально, показывать скрином и грузить один раз.
- Секреты — только `.env`; перед коммитом проверять `git diff --cached` на парольные строки.
