# Создание проекта документа в СЭД (исследование)

## Endpoint
`GET https://sed.admsakhalin.ru/EosWebPages/ProjectCreate.aspx?IsDlg=1`
— интерактивная страница с деревом разделов (DocGroupTreeView2015).

## Механизм
1. Страница загружает `wp.allElements` — JSON-массив из 116 элементов (разделы + подразделы)
2. Каждый элемент с `isFolder=false` содержит `RedirectUrl` → `NewForm.aspx?RootFolder=...&IsDlg=1`
3. При клике на раздел открывается NewForm с полями проекта

## Дерево разделов (ключевые)

| # | Название | Site (DocsXX) |
|---|----------|---------------|
| 21 | Исходящая СК Министерство цифрового и технологического развития СО | `/Docs35/Draft35/` |
| 7  | Исходящая служебная корреспонденция ГКУ СО ЦРЦТ | `/Docs42/Draft42/` |
| 22 | Приказы по основной деятельности Минцифра | `/Docs35/Draft35/` |
| 25 | Ответы на обращения граждан Минцифра | `/Docs35/Draft35/` |
| 12 | Служебные письма ГКУ СО ЦРЦТ | `/Docs42/Draft46/` |
| 9  | Приказы по основной деятельности ГКУ СО ЦРЦТ | `/Docs42/Draft42/` |

Полный список из 116 элементов можно получить через `wp.allElements` из HTML ProjectCreate.aspx.

## NewForm.aspx — поля проекта (FieldSchemas)

URL: `https://sed.admsakhalin.ru/Docs35/Draft35/Lists/ProjectRecord/NewForm.aspx?RootFolder=<URL-encoded-папка>&IsDlg=1`

ListId (Исходящая СК Минцифра): `e28c0a18-ff31-44ba-bf2e-718029b7a4e9`
List Title: `Картотека проектов документов`
Entity Type: `SP.Data.ProjectRecordListItem`
Content Type ID: `0x0100E614FF4576F6F64A8BE71358C85ABDB700B706508A48E1284D8B8EDD2781642A98`

## Сохранение формы — кнопки

**Две JS-функции сохранения:**
- `SetRecordStateIdAndSave(19)` → «**Оставить на редактировании**» (SaveClick0a10d2343f5e4cf48b6fd87188e6658c)
- `SetRecordStateIdAndSave(20)` → другая кнопка отправки (SaveClickc8d75b41fed84396b83bd924b9b48bd8)

**Механика:** функция устанавливает `StateId` в JSON `CreationData` (в `AdditionalControls`), затем вызывает `SPClientForms.ClientFormManager.SubmitClientForm('WPQ2')`.

**CreationData JSON (полный):**
```json
{
  "GroupId": 0,
  "TemplateNumber": null,
  "StateId": 19,
  "WfAssociationIds": [],
  "WfData": null,
  "WfDataName": null,
  "FileWarningPassed": false,
  "SetParentLink": false,
  "SetPrimaryLink": false,
  "SetResponseLink": false,
  "LinkPrimaryMode": 0,
  "LinkResponseMode": 0,
  "ParentLinkRefTypeId": 0,
  "CopyFiles": [],
  "CopyAgenda": false,
  "CopyAgendaId": [],
  "CopyEds": false,
  "FromParentDoc": false,
  "ParentSiteId": "00000000-0000-0000-0000-000000000000",
  "ParentWebId": "00000000-0000-0000-0000-000000000000",
  "ParentListId": "00000000-0000-0000-0000-000000000000",
  "ParentItemId": 0,
  "LinkTo": []
}
```

## Дефолтные значения ключевых полей (из REST /fields)

| Поле | Default | Описание |
|------|---------|----------|
| `StateId` | 81 | Статус проекта |
| `DocCategoryId` | 3 | Вид документа (Письмо) |
| `DeliveryTypeId` | 103 | Тип доставки (СЭД) |
| `ProjectDate` | [today] | Дата проекта |
| `GriefAccess` | Общий | Гриф доступа |
| `GriefAccessNew` | 1 | Гриф доступа (н) |
| `DocTypeId` | 0 | Тип документов |
| `OriginalId` | 1 | Оригинал |
| `PriorityId` | 0 | Срочность |
| `ObjectTypeId` | 0 | Тип объекта |
| `ProjectRedaction` | 1 | Редакция |
| `PageList` | 1 | Кол-во страниц |
| `AnnexList` | 0 | Кол-во страниц приложений |
| `StartDate` | [today] | Дата начала |
| `EventComplete` | 0 | EventComplete |
| `DocFileDetails` | 0 | Файлы |
| `prilogDa` | 0 | Наличие приложений |
| `CitizenRequestTypeId` | 0 | Вид обращения гражданина |
| `NumberOfQuestions` | 1 | Кол-во вопросов |
| `ContractType` | Купля / продажа | Тип договора |
| `Currency` | RUR | Валюта договора |
| `NDSPercent` | 0,18 | Ставка НДС |

## Полный список полей (103 видимых)

### Обязательные
- **Title** (Text) — Название / заголовок проекта
- **DocGroupNumber** (Text) — № группы

### Текстовые / числовые
- **ProjectNumber** (RegNumber) — Номер проекта
- **Annotation** (Note) — Краткое содержание
- **AddresseeName** (Text) — Кому (внутренний)
- **Comments** (Note) — Заметки
- **ProjectID** (Text) — ProjectID
- **ProjectRedaction** (Text, default=1) — Редакция
- **MedoDocGuid** (Text) — Уникальный ID МЭДО / СЭВ
- **PageList** (Number, default=1) — Кол-во страниц
- **AnnexList** (Number, default=0) — Кол-во страниц приложений
- **PartList** (Text) — Количество листов
- **DaysOverdue** (TimeSpanNumber) — Просрочено на
- **DaysExecuted** (TimeSpanNumber) — Исполнено за
- **ContractSum** (Number) — Сумма без НДС
- **NDSSum** (Number) — Сумма, облагаемая НДС
- **ContractSum** — Сумма без НДС
- **NumberOfQuestions** (Number, default=1) — Кол-во вопросов

### Дата/время
- **TaskDueDate** (DateTime) — Срок
- **ProjectDate** (RegDate, default=[today]) — Дата проекта
- **DateCompleted** (DateTime) — Факт
- **StartDate** (DateTime, default=[today]) — Дата начала
- **DateDuma** (DateTime) — Дата внесения в Думу
- **DateAdoption** (DateTime) — Дата принятия

### EOS Lookup (сложные)
- **DocGroupLink** (DocGroupControl) — Группа документов
- **OrgAddresseeLink** (EosLookupMulti) — Адресат (внешний)
- **AddresseeLink** (EosLookupMulti) — Адресат (Ф.И.О.)
- **DossierLink** (EosLookup) — Дело №
- **RubricLink** (EosLookupMulti) — Рубрика
- **DepartmentLink** (EosLookup) — Подразделение
- **PlaceTransferLink** (EosLookup) — Места прохождения
- **PlaceCreationLink** (EosLookup) — Место создания
- **DestinationInternal** (EosLookupMulti) — Адресат (внутренний)
- **OrgCorrespondentLink** (EosLookupMulti) — Корреспондент (организация)
- **CorrespondentLink** (EosLookupMulti) — Корреспондент (Ф.И.О.)

### LicenseUser (пользователи)
- **Executors** (LicenseUserMulti) — Исполнитель
- **VisaBy** (LicenseUserMulti) — Согласующие
- **SignedBy** (LicenseUserMulti) — Утверждающие
- **DeliverToEos** (LicenseUserMulti) — Кому переслать
- **ResponsiblePerson** (LicenseUserMulti) — Ответственное лицо
- **Add_onsent** (LicenseUserMulti) — Дополнительные согласующие лица

### StateControl (справочники)
- **StateId** (StateControl, default=81) — Статус
- **ActivityStateId** (StateControlText, default=0) — Статус действия
- **DocTypeId** (StateControlText, default=0) — Тип документов
- **OriginalId** (StateControlText, default=1) — Оригинал
- **PriorityId** (StateControlText, default=0) — Срочность
- **DocCategoryId** (StateControlText, default=3) — Вид документа
- **DeliveryTypeId** (StateControlText, default=103) — Тип доставки
- **GriefAccessNew** (StateControlText, default=1) — Гриф доступа (н)
- **FormAddressNew** (StateControlText) — Форма обращений
- **CitizenRequestTypeId** (StateControlText, default=0) — Вид обращения гражданина
- **documentKind** (StateControlText, default=0) — Вид документа (для МЭДО)
- **ObjectTypeId** (StateControl, default=0) — Тип объекта

### Link/DocFile (специфичные EOS)
- **RegInfo** (LinkField) — Утв. документ
- **DocPrimaryLink** (LinkFieldEosObject) — Первичный
- **DocResponseLink** (LinkFieldEosObject) — На №
- **DocFileDetails** (DocFileField, default=0) — Файлы
- **DocLinkDetails** (DocFileField) — Ссылки
- **ParentItem** (URL) — Основание

### Workflow (статусы маршрутов)
- Согласование, Автоматическая регистрация, Утверждение, Предоставление доступа, Пересылка, Согласование НПА, Утверждение МЭДО, Утверждение (авторегистрация)

## ❌ Подходы, которые НЕ работают (проверено)

### 1. REST API `_api/web/lists/.../items` — ❌
**Ошибка:** `Не удается обработать тип "Eos.SharePoint.Fields.LinkFieldValue"`
**Причина:** EOS добавляет поля с кастомными типами (`LinkFieldValue`, `EosLookup`, `DocGroupControl`), которые REST serializer не может обработать. Ошибка возникает даже при отправке единственного поля `Title` — сервер инициализирует дефолтные EOS-поля при создании.

### 2. ProcessQuery `_vti_bin/client.svc/ProcessQuery` — ❌
**Ошибка:** `Не удается найти заглушку для типа с идентификатором "{3747adcd-...}"` или malformed XML
**Причина:** SP2010/2013 несовместимость в ObjectPath/TypeId. SaveNewForm не работает через ProcessQuery.

### 3. SubmitForm.ashx — ❌
**Ошибка:** SP Error page (Unexpected error) или `Не удается обработать тип "Eos.SharePoint.Fields.LinkFieldValue"`
**Причина:** SubmitForm.ashx предназначен для `complete`/`ack` (RenewStatusHandler2, PersonalTransferHandler), а не для создания проектов. HandlerClass для проектов не существует.

### 4. ASP.NET PostBack (form POST) — ❌
**Результат:** Форма перерендеривается (377 КБ), проект НЕ создаётся.
**Причина:** EOS рендерит все поля формы через JavaScript (`SPClientForms`). В GET-ответе HTML содержит только hidden fields ASP.NET и пустые div-контейнеры для полей. При POST сервер не находит значения полей в Request.Form — форма возвращается пустой.

### 5. listdata.svc — ❌
**Ошибка:** 404 — endpoint не настроен.

## ✅ Решение: Playwright (headless browser)

**Причина:** EOS рендерит форму полностью через JavaScript. SPClientForms:
1. Парсит FieldSchemas из HTML
2. Создаёт DOM-элементы для каждого поля
3. При submit собирает значения из DOM
4. Формирует AJAX POST через SubmitClientForm

Без выполнения JS нельзя корректно заполнить и отправить форму.

**Playwright** уже установлен и используется в других skill'ах (naumen-sd, asp). Подход:
1. Запустить headless Chromium
2. Авторизоваться через NTLM (credentials из скрипта)
3. Открыть `ProjectCreate.aspx?IsDlg=1`
4. Заполнить поля через DOM-манипуляции
5. Нажать «Оставить на редактировании»
6. Дождаться создания, забрать ID/номер проекта

**NTLM + Playwright:** Playwright не поддерживает NTLM нативно. Возможные подходы:
- Использовать прокси с NTLM-авторизацией (cntlm)
- Заранее получить cookies через requests-ntlm и передать в Playwright
- Использовать `playwright.request` API с заголовками авторизации

**⚠️ Известный pitfall:** Browser tool (Chromium) зависает на NTLM challenge — см. SKILL.md «Browser + СЭД = НЕ РАБОТАЕТ (NTLM)». Нужен обход через прокси или cookies.

## Следующие шаги (план)

См. `~/workspace/sed-assistant/skills/sed-reply/plan.md` — план из 5 этапов:
1. ✅ Исследование (завершено)
2. ⏳ Создание проекта через Playwright
3. ⏳ Файл-шаблон письма (генерация DOCX, загрузка)
4. ⏳ Очередь согласования
5. ⏳ Запуск процесса утверждения
