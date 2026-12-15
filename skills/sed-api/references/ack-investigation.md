# Investigation: Ознакомление (ack) via API

## Статус: ✅ ПЕРЕПИСАНО (26.06.2026, нужен тест)

`cmd_ack` в sed_tasks.py переписан. Цепочка исправлена: POST теперь идёт на DispFormDocCheckMark.aspx с правильным __VIEWSTATE. **Ожидает тест на реальном ознакомлении (TaskTypeId=40).**

## Исправленная цепочка (реализовано в коде)

1. GET `personaltransfer.ashx?TaskId={GUID}&Mode=Execute` → установить NTLM сессию
2. Извлечь из HTML URL `DispFormDocCheckMark.aspx?ItemWeb=...&ItemList=...&ItemGuid=...&MyWorkspaceTaskUniqueId=...&CheckedByUser=<SPUserID>`
3. **GET** `DispFormDocCheckMark.aspx` (полный URL) → получить СВЕЖИЙ __VIEWSTATE / __EVENTVALIDATION / все hidden fields
4. **POST** на тот же `DispFormDocCheckMark.aspx` URL: ButtonSave=Сохранить + TextComments=Ознакомлен + ВСЕ hidden fields
5. Проверить 302 редирект

## Что было НЕВЕРНО в старом коде

Старый код POSTил на `personaltransfer.ashx` (шаг 1) с __VIEWSTATE оттуда же. Это давало 302, но поведение было непредсказуемым:
- Для 90-р и 4.01-119-од (26.06.2026): ack случайно СРАБОТАЛ — задачи ушли в архив
- Для 4.01-100-од (26.06.2026): ack НЕ сработал — пользователь закрыл вручную

Проблема: personaltransfer.ashx возвращает 302 как редирект на форму DispFormDocCheckMark, а не как подтверждение обработки. Ознакомление иногда проходило, иногда нет.

## Почему POST на DispFormDocCheckMark С чужим __VIEWSTATE НЕ работает

__VIEWSTATE привязан к форме, которая его сгенерировала. personaltransfer.ashx генерирует свой __VIEWSTATE, DispFormDocCheckMark.aspx — свой. POST на DispFormDocCheckMark с __VIEWSTATE от personaltransfer → ASP.NET «Ошибка».

Решение: GET DispFormDocCheckMark (свежий __VIEWSTATE) → POST на DispFormDocCheckMark (с этим же __VIEWSTATE).

## Параметры DispFormDocCheckMark (извлекаются из personaltransfer HTML)

- ItemWeb — Web ID задачи (разный для разных подсайтов)
- ItemList — List ID
- ItemGuid — EOS GUID задачи
- MyWorkspaceTaskUniqueId — GUID ознакомления (= TaskId из MyWorkspaceExecute)
- CheckedByUser=<SPUserID> — ID пользователя

URL: `{SITE_URL}/Lists/EosSystemForm/DispFormDocCheckMark.aspx?ItemWeb={WebId}&ItemList={ListId}&ItemGuid={Guid}&MyWorkspaceTaskUniqueId={TaskId}&CheckedByUser=<SPUserID>`

## TaskId: правильный источник

`fetch_tab()` → `Row[]` → поле `MyWorkspaceExecute` → regex `TaskId=([a-f0-9-]+)`.
`TaskUniqueId`, `ID`, `UniqueId` — другой GUID, не подходящий для personaltransfer.

## Исторические находки

- `__EVENTTARGET` = пустая строка (не имя кнопки)
- `HiddenForActionDocCheckMark` НЕ нужен в POST data
- Нужны ВСЕ hidden fields (27+), не хардкоженный набор

## Версия СЭД

Eos 4.10.518257 (rev 202512191)
