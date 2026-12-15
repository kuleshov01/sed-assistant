---
name: sed-close
description: Закрытие поручений и ознакомление в СЭД — быстрая команда complete/done/ack по HTTP, дата факта = срок, проверка через REST. Использовать только по прямой команде пользователя «закрой/закрывай» на названную задачу.
---

# СЭД: закрытие поручений и ознакомление

## Железные правила

- Закрывать **только ту задачу, которую пользователь назвал**, по прямой команде («закрой/закрывай»), одну за раз. Никаких «заодно» и пакетных закрытий без команды на каждую.
- Дата И ВРЕМЯ факта = срок задачи (без времени ставится текущее — получается просрочка). Для просроченных по умолчанию факт = срок−1 мин, поэтому нужный факт задавать `--date-fact` явно.
- Отчёт коротко, как у коллег: «Учтено в работе.», «Принято в работу.»
- После закрытия проверять результат через REST `FieldValuesAsText` (DateCompleted / ReportDate / ReportText / StateId «Исполнено»), а не по скрину документа.
- Ссылки пользователю давать только рабочие: `https://sed.admsakhalin.ru/RM-User/_layouts/15/Eos/personaltransfer.ashx?TaskId=<GUID>&Mode=Execute`. Ссылки `Lists/CommissionTask/DispForm.aspx?ID=` не ведут к исполнению — не использовать.

## Быстрый путь (HTTP, ~2–3 сек; Playwright-скрипты устарели)

```bash
cd ~/workspace/sed-assistant/skills/sed-api/scripts
env -u HTTPS_PROXY -u HTTP_PROXY ./sed_tasks.sh complete <рег№|номер> [--yes] "Текст отчёта" [--date-fact "ДД.ММ.ГГГГ 18:00"]
```

- Без `--yes` — сухой прогон (сводка); с `--yes` — закрытие (ESCRSD2 + SubmitForm.ashx).
- `done <номер|рег№> "текст"` — авто: ознакомление/поручение по типу задачи.
- `ack <номер|рег№> [--comment "текст"]` — ознакомиться (TaskTypeId=40).

## Проверка итога

REST: `{WebUrl}/_api/web/lists('{ListId}')/items({ItemId})/FieldValuesAsText` → DateCompleted, ReportDate, ReportText. WebUrl бывает `/docs83/indocs`, `/Docs101/Internal101-02` — брать из карточки (ищется по «WebUrl» в кэше).

Подробности цепочки и грабли: `sed-api/references/commission-task-complete.md`, `sed-api/references/ack-investigation.md`.
