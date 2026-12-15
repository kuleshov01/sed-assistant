---
name: sed-inbox
description: Список входящих и активных задач СЭД (sed.admsakhalin.ru) — живой запрос, локальный кэш СЭД (SED_CACHE_DIR), синхронизация, поиск по архиву. Использовать, когда просят «что в СЭД», «список писем/задач», «новые поручения», «найди письмо», «синхронизируй СЭД».
---

# СЭД: список писем и задач, кэш, синхронизация

Основа — скилл `sed-api` (доступ NTLM, эндпоинты, грабли). Здесь — только сценарии получения списка. Все команды — из `skills/sed-api/scripts/`, запуск с `env -u HTTPS_PROXY -u HTTP_PROXY` (прокси ломает доступ к СЭД), креды — из `.env` проекта sed-assistant (`lib/sed_config.py`).

## Команды

| Команда | Что делает | Сеть |
|---|---|---|
| `sed_tasks.sh tab` | Вкладка «Активные» (StateId 100,101) — живой запрос | API |
| `sed_tasks.sh sync` | Синхронизация кэша: новые → карточка+дерево+вложения в .md, изменившиеся → refresh, ушедшие → компактный архив | API |
| `sed_tasks.sh cached` | Список активных из кэша `<SED_CACHE_DIR>/active/*.md` | мгновенно |
| `sed_tasks.sh show <номер\|рег.№>` | Карточка из кэша по номеру или рег.№ | мгновенно |
| `sed_tasks.sh search "текст"` | Поиск по активным + архиву (grep по кэшу) | мгновенно |
| `sed_tasks.sh refresh <номер>` | Принудительно перезагрузить одну задачу в кэш | API |
| `sed_tasks.sh active` / `done` / `completed` | Открытые / завершённые (по `DateCompleted`, НЕ по StateId — в EOS StateId не обновляется) | API |
| `sed_tasks.sh overdue` | Просроченные | API |
| `sed_tasks.sh new` | Новые по категориям (7 запросов) | API |
| `sed_tasks.sh whoami` | Кто я в СЭД: авто-ID по логину (SPUserID), кэш `~/.sed-assistant/user.json`; `--refresh` — переспросить сервер | API |
| `sed_digest.py` | JSON-дайджест ВСЕХ активных из кэша: срок, тема, от кого, поручение, содержание, ссылка на карточку; сортировка по сроку. `--skip "рег.№,..."`, `--chars N` | мгновенно |

## Кэш

- Каталог кэша — `SED_CACHE_DIR` из `.env` (по умолчанию `SED_CACHE_DIR`): `active/` (полная карточка .md), `archive/` (ушедшие), `files/<рег.№>/` (вложения), `_index.json`, `_tab.md`.
- **Сначала кэш, потом API**: `cached`/`show`/`search`/`sed_digest.py` не ходят в СЭД. Если в карточке пустой текст или `pdf_text_missing=true` — дозаполнять локально из `files/<рег.№>/` (pdftotext/tesseract), НЕ делать `refresh` по API.
- PDF: `pdftotext -layout`; сканы — `pdftoppm -r 150 -png` + `tesseract -l rus` (`export PATH=/opt/homebrew/bin:$PATH`).

## Автосинхронизация

`sed_sync_watchdog.sh` — cron каждые 30 мин: запускает `sync`, пишет в `/tmp/sed_sync_watchdog.log`; при изменениях печатает сводку + список, при ошибке — хвост лога. Путь к скрипту: `$SED_TASKS_SH` или `~/workspace/sed-assistant/skills/sed-api/scripts/sed_tasks.sh`.

## Вкладка «Активные» — что это

**StateId IN (100, 101)** = Новая + Новая просмотренная, но не принятая. НЕ только 100. Представление «Активные» само задачи не отдаёт (группировка) — используется «Все задачи» + CAML-фильры из `sed-api`.
