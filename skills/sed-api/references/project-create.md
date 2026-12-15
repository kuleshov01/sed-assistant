# ProjectCreate — Создание проекта документа в СЭД

## Обнаружено из HAR (29.05.2026)

Пользователь создал проект через браузер, сохранил HAR → из него извлечён точный формат запроса.

## Endpoint

```
POST {WebPath}/_layouts/15/eos/SubmitForm.ashx
Content-Type: multipart/form-data
```

Где `WebPath` = путь раздела (например `/Docs35/Draft35`).

## HandlerClass

`Eos.SharePoint.Common.FormSubmit.ProjectRecordFormHandler`

ВАЖНО: не `RenewStatusHandler2` (это для complete), не другие handler'ы.

## Формат NameFormContext JSON

```json
{
  "Type": 1,
  "FormID": "WPQ2",
  "ListId": "{list-guid}",
  "HandlerClass": "Eos.SharePoint.Common.FormSubmit.ProjectRecordFormHandler",
  "itemID": 0,
  "IsNew": true,
  "ContentTypeId": "0x0100E614...",
  "FolderUrl": "/Docs35/Draft35/Lists/ProjectRecord/Исходящая СК Министерство цифрового и технологического развития Сахалинской области",
  "CreationData": "{\"GroupId\":\"4374\",\"StateId\":\"19\"}",
  "formValues": [
    {"FieldName":"Title","FieldValue":"Тема письма","HasException":false,"ErrorMessage":""},
    {"FieldName":"Annotation","FieldValue":"","HasException":false,"ErrorMessage":""},
    {"FieldName":"DocCategoryId","FieldValue":"3","HasException":false,"ErrorMessage":""},
    {"FieldName":"DeliveryTypeId","FieldValue":"103","HasException":false,"ErrorMessage":""},
    {"FieldName":"ProjectDate","FieldValue":"29.05.2026","HasException":false,"ErrorMessage":""},
    {"FieldName":"SignedBy","FieldValue":"[{\"IsGroup\":false,\"Key\":\"ФИО - Должность\",\"DisplayText\":\"ФИО - Должность\",\"IsResolved\":true,\"Description\":\"i:0#.w|aso\\\\\\\\login\",\"EntityData\":{\"SPUserID\":\"12345\",\"DisplayName\":\"ФИО - Должность\"}}]","HasException":false,"ErrorMessage":""},
    {"FieldName":"Executors","FieldValue":"[{...same format...}]","HasException":false,"ErrorMessage":""},
    {"FieldName":"DeliverToEos","FieldValue":"[{...same format...}]","HasException":false,"ErrorMessage":""},
    {"FieldName":"DepartmentLink","FieldValue":"12782;#string;;#Министерство цифрового...","HasException":false,"ErrorMessage":""},
    {"FieldName":"GriefAccess","FieldValue":"0","HasException":false,"ErrorMessage":""},
    {"FieldName":"PriorityId","FieldValue":"0","HasException":false,"ErrorMessage":""},
    {"FieldName":"TaskDueDate","FieldValue":"","HasException":false,"ErrorMessage":""},
    {"FieldName":"PageList","FieldValue":"","HasException":false,"ErrorMessage":""},
    {"FieldName":"BarCode","FieldValue":"","HasException":false,"ErrorMessage":""},
    {"FieldName":"DocGroupLink","FieldValue":"","HasException":false,"ErrorMessage":""},
    {"FieldName":"PlaceCreationLink","FieldValue":"","HasException":false,"ErrorMessage":""},
    {"FieldName":"AddresseeName","FieldValue":"","HasException":false,"ErrorMessage":""}
  ],
  "IsDialog": false,
  "PostBackRequired": false,
  "AdditionalControls": "{}"
}
```

## Lookup-поля (пользователи)

Формат JSON-строки (внутри FieldValue):

```json
[{
  "IsGroup": false,
  "Key": "ФИО - Должность",
  "DisplayText": "ФИО - Должность",
  "IsResolved": true,
  "Description": "i:0#.w|aso\\\\login",
  "EntityData": {
    "SPUserID": "12345",
    "DisplayName": "ФИО - Должность"
  }
}]
```

**Поиск пользователей:**

```
POST {WebPath}/_layouts/15/eos/FieldsService.asmx/SearchUsersForField
Content-Type: application/json; charset=UTF-8

{
  "webId": "{web-guid}",
  "listId": "{list-guid}",
  "FieldId": "{field-guid}",
  "key": "поисковый запрос (ФИО)",
  "docGroup": "4374",
  "maxResult": 10,
  "profileType": 0,
  "typeSearch": 0
}
```

FieldId для поиска:
- Executors: `7e37b420-7e14-4340-87ba-6df90e6b45f7`
- SignedBy: `c333ecb3-6fc8-4ac2-8e2a-2b3a98bb96e4`
- DeliverToEos: `57134baa-fd1b-4524-8fa3-b5b1c2ac9b73`

Ответ: массив `Eos.SharePoint.EPickerEntity` — ровно тот формат что нужен для formValues.

## GroupId для разделов

Groupld берётся из `allElements` на странице `ProjectCreate.aspx`.
Каждый элемент: `{ElemLeafRef: "4374_.000", Title: "...", SiteUrl: "/Docs35/Draft35", ...}`

| GroupId | Раздел | Site | ListId |
|---------|--------|------|--------|
| 4374 | Исходящая СК Минцифр | /Docs35/Draft35 | e28c0a18-ff31-44ba-bf2e-718029b7a4e9 |
| 4843 | Исходящая СК ГКУ ЦРЦТ | /Docs42/Draft42 | dc8a8ef4-fae5-4e5d-bc16-2e0c47f50532 |
| 4375 | Приказы Минцифр | /Docs35/Draft35 | e28c0a18... |
| 4376 | Распоряжения Минцифр | /Docs35/Draft35 | e28c0a18... |

## FolderUrl

`{Site}/Lists/ProjectRecord/{Название раздела из allElements}`

## Response

Успех:
```json
{"Valid":true, "RedirectUrl":".../DispForm.aspx?ID=39046", "Custom":{"SiteId":"...","WebId":"...","ListId":"...","UniqueId":"..."}}
```

Ошибка:
```json
{"Valid":false, "ErrorMessage":"...", ...}
```

## Проверка созданного проекта

FieldValuesAsText — работает:
```
GET {Site}/_api/web/lists/getbyid('{ListId}')/items({ID})/FieldValuesAsText
```

REST items({ID}) — НЕ работает (EOS-поля не десериализуются).

## ContentTypeId

«Проект исходящего документа СО»: `0x0100E614FF4576F6F64A8BE71358C85ABDB7005BB538C5B57F7940B85AEC80947EA330009AF0C4AF388F9F418D48E7CC182CD2F7`

## Рабочий payload

Сохранён в: `~/workspace/sed-assistant/skills/sed-reply/payload_submit.json`

## Тестовые проекты

- ID=39046, номер Исх-3.31-612/26(п), статус «На редактировании» (StateId=19) — создан 29.05.2026
- ID=39044, номер Исх-3.31-611/26(п) — создан пользователем через браузер (из HAR)

## Редактирование существующего проекта — ✅ РАБОТАЕТ (29.05.2026)

Тот же endpoint `SubmitForm.ashx`, но:
- **itemID** = ID существующего проекта (не 0)
- **Content-Type:** `application/x-www-form-urlencoded` (НЕ multipart — multipart даёт timeout при редактировании!)
- **formValues** — только изменённые поля (минимальный payload)
- **AdditionalControls.CreationData** — обязателен, с GroupId и StateId=19

### Пример: обновление DeliverToEos в проекте #39046

```python
import requests, json
from requests_ntlm import HttpNtlmAuth

s = requests.Session()
s.auth = HttpNtlmAuth('ASO\\v.a.kuleshov', '${SED_PASS}')
s.verify = False

deliver_value = json.dumps([{
    "IsGroup": False, "Photo": None, "JobTitle": None,
    "Surname": "Приемная Агентство по делам молодежи Сахалинской области",
    "Initials": None,
    "Key": "Приемная Агентство по делам молодежи Сахалинской области",
    "DisplayText": "Приемная Агентство по делам молодежи Сахалинской области",
    "IsResolved": True, "Description": "i:0#.w|aso\\\\reception.molodezh",
    "EntityType": "", "EntityGroupName": "", "HierarchyIdentifier": None,
    "EntityData": {"SPUserID": "9501", "DisplayName": "Приемная Агентство по делам молодежи Сахалинской области"},
    "MultipleMatches": [], "ProviderName": "", "ProviderDisplayName": ""
}], ensure_ascii=False)

form_context = {
    "Type": 1, "FormID": "WPQ2",
    "ListId": "e28c0a18-ff31-44ba-bf2e-718029b7a4e9",
    "HandlerClass": "Eos.SharePoint.Common.FormSubmit.ProjectRecordFormHandler",
    "formValues": [
        {"ErrorMessage": "", "FieldName": "DeliverToEos", "FieldValue": deliver_value, "HasException": False},
    ],
    "itemID": 39046,
    "FolderUrl": "/Docs35/Draft35/Lists/ProjectRecord/Исходящая СК Министерство цифрового и технологического развития СО",
    "IsDialog": True,
    "AdditionalControls": {
        "CreationData": json.dumps({
            "GroupId": 4374, "StateId": 19,
            # ... полный CreationData как при создании
        }),
    }
}

# digest
r0 = s.post(f'{site}/Docs35/Draft35/_api/contextinfo', headers={'Accept': 'application/json;odata=verbose'})
digest = json.loads(r0.text)['d']['GetContextWebInformation']['FormDigestValue']

# URL-encoded submit
body = 'NameFormContext=' + json.dumps(form_context, ensure_ascii=False)
r = s.post(submit_url, data=body.encode('utf-8'), headers={
    'Content-Type': 'application/x-www-form-urlencoded',
    'X-RequestDigest': digest,
})
# Response: {"Valid":true, "RedirectUrl":".../DispForm.aspx?ID=39046", ...}
```

### Lookup для приёмных/департаментов (не физлица)

Приёмные и подразделения в SearchUsersForField возвращают:
- `SPUserID` = ID приёмной (например 9501)
- `Key` = полное название (например «Приемная Агентство по делам молодежи Сахалинской области»)
- `Description` = доменный логин (например `i:0#.w|aso\reception.molodezh`)
- `Surname` = полное название (то же что Key)
- `IsGroup` = false (даже для приёмных!)

В `formValues` использовать `Surname` = полное название, `Key` = полное название (не доменный логин).

## Отправка multipart/form-data через requests (для СОЗДАНИЯ)

```python
import requests
from requests_ntlm import HttpNtlmAuth

s = requests.Session()
s.auth = HttpNtlmAuth('ASO\\v.a.kuleshov', '${SED_PASS}')
s.verify = False

# ВАЖНО: НЕ использовать json= или data= с Content-Type
# requests сам поставит multipart/form-data с boundary
files = {'NameFormContext': (None, json.dumps(name_form_ctx, ensure_ascii=False))}
r = s.post(url, files=files, headers={'User-Agent': 'Mozilla/5.0...'})
```

## HAR capture pitfall

Chrome HAR export может **не словить** SubmitForm.ashx POST при редактировании:
- Страница делает AJAX POST → получает redirect → переходит на DispForm.aspx
- HAR записывает GET DispForm.aspx, но AJAX POST теряется
- Решение: включить «Preserve log» в DevTools Network tab, не закрывать вкладку до экспорта
- Но даже с Preserve log POST может не попасть — EOS перенаправляет через iframe/dialog

## Что НЕ работает

1. REST API POST items — `LinkFieldValue` ошибка (EOS-специфичный тип)
2. ProcessQuery SaveNewForm — TypeId несовместимость
3. ASP.NET PostBack — JS-поля не передаются
4. listdata.svc — 404, не настроен
5. multipart/form-data для РЕДАКТИРОВАНИЯ — timeout (60+ сек). Используйте `application/x-www-form-urlencoded`

## Создание файла из шаблона (CFileFromTemplate) — ✅ РАБОТАЕТ (10.08.2026)

Создаёт DOCX-файл в папке проекта на основе шаблона EOS. Механика: **один GET-запрос** — сервер копирует шаблон и подставляет тему из карточки.

### Endpoint

```
GET {WebPath}/_layouts/15/Eos/CFileFromTemplate.aspx
```

NTLM-авторизация (requests-ntlm). Ответ — HTML «Мы работаем над этим...» с JS-редиректом на `?Close=1`. **Файл создаётся на сервере в момент GET** — редирект Close=1 можно не выполнять.

### Параметры

| Параметр | Значение | Описание |
|----------|----------|----------|
| `Site` | `https://sed.admsakhalin.ru{WebPath}` | Полный путь веб-узла |
| `ListID` | `e28c0a18-...` | ProjectRecord ListId |
| `ID` | `39046` | ID проекта |
| `RootFolder` | `/4374/39046` | `/{GroupId}/{ProjectId}` |
| `FileName` | `537_02_бланк_письма_минцифра_word.docx` | Имя файла-шаблона в каталоге |
| `UserFileName` | `Бланк письма Министерство... СО.docx` | Имя выходного файла |
| `FileTypeId` | `1` | Тип файла (1 = документ) |
| `LCID` | `1049` | Русский |
| `IsDlg` | `1` | Диалоговый режим |

### Python (рабочий код)

```python
import requests
from requests_ntlm import HttpNtlmAuth

s = requests.Session()
s.auth = HttpNtlmAuth('ASO\\v.a.kuleshov', '${SED_PASS}')
s.verify = False
s.headers['User-Agent'] = 'Mozilla/5.0 ...'

params = {
    'Site': 'https://sed.admsakhalin.ru/Docs35/Draft35',
    'ListID': 'e28c0a18-ff31-44ba-bf2e-718029b7a4e9',
    'ID': '39046',
    'RootFolder': '/4374/39046',
    'LCID': '1049',
    'FileName': '537_02_бланк_письма_минцифра_word.docx',
    'UserFileName': 'Бланк письма Министерство цифрового и технологического развития СО.docx',
    'FileTypeId': '1',
    'IsDlg': '1',
}
url = 'https://sed.admsakhalin.ru/Docs35/Draft35/_layouts/15/Eos/CFileFromTemplate.aspx'
r = s.get(url, params=params, timeout=60)
# Status 200 → файл создан
```

### Проверка результата

```python
# REST API — список файлов в папке проекта
folder_url = f"https://sed.admsakhalin.ru/Docs35/Draft35/_api/web/GetFolderByServerRelativeUrl('/Docs35/Draft35/ProjectFile/4374/39046')/Files"
r = s.get(folder_url, headers={'Accept': 'application/json;odata=verbose'}, timeout=30)
files = r.json()['d']['results']
# → [{'Name': 'Бланк письма...docx', 'Length': 88170, 'UIVersionLabel': '1.0', ...}]
```

### Скачивание файла

```python
# Прямое скачивание через REST
dl_url = f"https://sed.admsakhalin.ru{file['ServerRelativeUrl']}"
r = s.get(dl_url, timeout=30)
# r.content → бинарные данные DOCX
```

### Структура бланка письма Минцифр (DOCX)

| Параграф | Содержание | Правка |
|----------|-----------|--------|
| [1-5] | Шапка: министерство, адрес, телефон, email, ОКПО/ИНН | ⛔ НЕ ТРОГАТЬ |
| [7-8] | Реквизиты: № ___ от ___ | ⛔ НЕ ТРОГАТЬ |
| **[12]** | **Куда** | ✅ ЗАПОЛНЯТЬ |
| **[13]** | **Кому** | ✅ ЗАПОЛНЯТЬ |
| [15] | Тема (автоподстановка из карточки Title) | авто |
| **[19]** | **Уважаем________________!** | ✅ ЗАПОЛНЯТЬ |
| **[20]** | **<Текст письма>** | ✅ ЗАПОЛНЯТЬ |
| [24] | Должность подписанта (Министр...) | ⛔ НЕ ТРОГАТЬ |
| [26] | ФИО подписанта (А.С. Снегирев) | ⛔ НЕ ТРОГАТЬ |
| [29-30] | Исполнитель + телефон | ⛔ НЕ ТРОГАТЬ |

Структура DOCX: `word/document.xml` (основной текст), `word/header1.xml`, `word/footer1.xml`, `word/footer2.xml`, `word/media/image1.emf` (герб 2.3 МБ), `word/glossary/` (шаблоны текстовых блоков EOS).

### Pitfalls

- **Дубликаты:** если файл с таким именем уже есть — создаётся `(1) Бланк...`, `(2) Бланк...`. Нет ошибки. Перед созданием проверять существующие файлы.
- **Каталог шаблонов:** `FileName=537_02_бланк_письма_минцифра_word.docx` — это имя шаблона во внутреннем каталоге EOS Templates. Другие шаблоны нужно искать через UI СЭД → HAR.
- **Подстановка темы:** EOS автоматически подставляет значение `Title` из карточки в параграф [15] документа.
- **ListId ProjectFile ≠ ProjectRecord:** файлы лежат в библиотеке `ProjectFile` (ListId `f60e6335-46e6-4253-ad52-160e6f4516a0`), НЕ в `ProjectRecord`. REST запрос к файлам — через `GetFolderByServerRelativeUrl`.

### Фаза 2: Заполнение документа — ✅ РАБОТАЕТ (python-docx)

**Зависимость:** `pip3 install python-docx`

Заполнение через `python-docx` — заменяет текст в существующих параграфах, **сохраняя форматирование** (отступы, шрифты) и **не трогая** SDT-блоки ЭЦП.

#### Структура бланка — 5 полей для заполнения

Индексы через `doc.paragraphs` (python-docx, НЕ ElementTree — разные индексы из-за таблиц):

| Параграф | Плейсхолдер | Заменить на |
|----------|-------------|-------------|
| `[9]` | «Куда» | Адресат (ведомство, должность) |
| `[10]` | «Кому» | ФИО получателя |
| `[12]` | Тема (автоподстановка из карточки) | Тема письма |
| `[16]` | «Уважаем________________!» | Обращение |
| `[17]` | «<Текст письма>» | Текст письма |

Всё остальное — шапка, герб, поля, отступы, подписант, ЭЦП — **НЕ ТРОГАТЬ**.

#### ЭЦП (электронная подпись) — 4 SDT-блока

Шаблон содержит 4 Structured Document Tag (SDT) — контент-контролы SharePoint/Crypto-Pro для интеграции с СЭД:

| SDT alias | Назначение | Расположение |
|-----------|------------|--------------|
| `{RegDate}` | Дата регистрации | В таблице рег. номера (Table 0) |
| `{RegNumber}` | Номер регистрации | В таблице рег. номера (Table 0) |
| `{TagItemEDS}{Approve}` | Блок подписи: «Министр… А.С. Снегирев» | Текст подписанта |
| `{TagEDS}{Stamp4}` | Штамп ЭЦП (пустой до подписания) | В Table 2 (drawing) |

**КРИТИЧНО:** Если удалить SDT или Table 2 — ЭЦП слетит, документ придётся переподписывать в СЭД.

#### Функция заполнения

```python
from docx import Document

doc = Document('Бланк_Минцифры_СО.docx')

def set_text(para, text):
    """Заменить текст в параграфе, сохраняя форматирование runs[0]."""
    if para.runs:
        para.runs[0].text = text
        for r in para.runs[1:]:
            r.text = ''
    else:
        para.add_run(text)

set_text(doc.paragraphs[9],  'Генеральному директору АО «НСПК»')
set_text(doc.paragraphs[10], 'Д.Г. Дубынину')
set_text(doc.paragraphs[12], 'О предоставлении тестового доступа к сервису Виртуальной карты сахалинца')
set_text(doc.paragraphs[16], 'Уважаемый Дмитрий Геннадьевич!')
set_text(doc.paragraphs[17], 'Текст письма...')

doc.save('Название_письма.docx')
```

#### Проверка ЭЦП после сохранения

```python
import zipfile
with zipfile.ZipFile('Название_письма.docx') as z:
    xml = z.read('word/document.xml').decode()
print('TagEDS:', xml.count('TagEDS'))    # → 2
print('SDT:', xml.count('<w:sdt>'))       # → 4
print('Снегирев:', 'Снегирев' in xml)     # → True
```

#### Конвертация в PDF (macOS)

```bash
soffice --headless --convert-to pdf "Название_письма.docx"
# НЕ libreoffice, а soffice — на macOS команда soffice
```

#### Загрузка обратно в СЭД (план)

```python
# SharePoint REST API — загрузка файла
import requests
from requests_ntlm import HttpNtlmAuth

upload_url = f"https://sed.admsakhalin.ru/Docs35/Draft35/_api/web/GetFolderByServerRelativeUrl('/Docs35/Draft35/ProjectFile/{group_id}/{project_id}')/Files/add(url='Бланк письма...docx',overwrite=true)"
r = s.post(upload_url, data=open('Название_письма.docx', 'rb').read(),
           headers={'X-RequestDigest': digest})
```

#### Pitfills фазы 2

1. **НЕ пересобирать документ с нуля** — только `set_text()` в существующих параграфах. Иначе теряются отступы адресата (L=8см), темы (R=8.7см) и SDT-блоки ЭЦП.
2. **НЕ удалять Table 2** — там штамп ЭЦП (Table 2 имеет 0 строк, но содержит drawing).
3. **НЕ очищать customXml** — там метаданные SharePoint.
4. **Индексы python-docx ≠ ElementTree** — `doc.paragraphs` [9,10,12,16,17]; ElementTree по всем `<w:p>` — [12,13,15,19,20] (включая параграфы внутри таблиц). Использовать ТОЛЬКО python-docx индексы.
5. **Параграф [6] содержит drawings (герб/линия)** — не трогать.
6. **Проверять SDT после сохранения** — python-docx НЕ должен их трогать, но лучше убедиться.
7. **`soffice` а не `libreoffice`** — на macOS команда `soffice`.

## Создание этапов согласования (ApproveFormInitiation) — ✅ ИССЛЕДОВАНО (10.08.2026)

Создание маршрута согласования проекта с этапами и участниками. Классический ASP.NET WebParts postback с `__VIEWSTATE`.

### Endpoint

```
GET  {WebPath}/_LAYOUTS/15/eos/ApproveFormInitiation.aspx?List={ListId}&TemplateID={TemplateID}&ID={ProjectId}&IsDlg=1
POST {WebPath}/_LAYOUTS/15/eos/ApproveFormInitiation.aspx?List={ListId}&TemplateID={TemplateID}&ID={ProjectId}&IsDlg=1
```

Вход через `WorkflowTransfer.ashx` (302-редирект на ApproveFormInitiation):
```
GET {WebPath}/_layouts/15/Eos/WorkflowTransfer.ashx?StartUrl=_LAYOUTS/15/eos/ApproveFormInitiation.aspx&List={ListId}&TemplateID={TemplateID}&ID={ProjectId}&IsDlg=1
```

### Параметры URL

| Параметр | Значение | Описание |
|----------|----------|----------|
| `List` | `e28c0a18-...` | ProjectRecord ListId |
| `TemplateID` | `44ea5959-940b-4c1b-86c7-2a5d0a487b32` | Шаблон маршрута «Согласование проекта» |
| `ID` | `39044` | ID проекта |
| `IsDlg` | `1` | Диалоговый режим |

### Механика — 3 шага

#### Шаг 1: GET страницы → извлечь hidden fields

```python
url = f'{SITE}/Docs35/Draft35/_LAYOUTS/15/eos/ApproveFormInitiation.aspx'
params = {'List': '{e28c0a18-ff31-44ba-bf2e-718029b7a4e9}',
          'TemplateID': '{44ea5959-940b-4c1b-86c7-2a5d0a487b32}',
          'ID': str(project_id), 'IsDlg': '1'}
r = s.get(url, params=params, timeout=60)
html = r.text

# Extract hidden fields
import re
def extract_hidden(html, name):
    m = re.search(rf'id="__{name}".*?value="([^"]*)"', html, re.DOTALL)
    # Fallback: name-based
    if not m:
        m = re.search(rrf'name="__{name}".*?value="([^"]*)"', html, re.DOTALL)
    return m.group(1) if m else ''

viewstate = extract_hidden(html, 'VIEWSTATE')
eventvalidation = extract_hidden(html, 'EVENTVALIDATION')
requestdigest = extract_hidden(html, 'REQUESTDIGEST')
```

Страница содержит **1 пустой этап** (ctl01) готовый к заполнению.

#### Шаг 2: Добавление этапов (для multi-stage)

Каждый клик «Добавить этап» = POST с `ButtonAddItem`. Сервер ре-рендерит страницу с новым этапом и новым `__VIEWSTATE`.

```python
# Базовые поля этапа (ctl01 — первый этап)
base = f'ctl00$PlaceHolderMain$RepeaterStep$RepeaterStep$ctl0{n}$'

form_data = {
    '__EVENTTARGET': '',
    '__EVENTARGUMENT': '',
    '__VIEWSTATE': viewstate,
    '__EVENTVALIDATION': eventvalidation,
    '__REQUESTDIGEST': requestdigest,
    # Кнопка добавления:
    f'{base}ButtonAddItem': 'Добавить этап',
    # Поля этапа:
    f'{base}DropApproveType': '24',           # TaskTypeId=24 (Согласование)
    f'{base}DropParticipantType': '1',        # 1=конкретные пользователи
    f'{base}TextDue': '1',                    # Срок в днях
    f'{base}TextTitle': 'Согласовать проект документа',
    f'{base}RadioWorkflowType': 'всем участникам одновременно (параллельный порядок)',
    f'{base}RadioStopWorkflow': '3',
    f'{base}DropEditFiles': '1',
    f'{base}DropGotoTrue': '-1',              # При согласовании → следующий этап
    f'{base}DropGotoFalse': '-2',             # При отклонении → ?
    f'{base}DropDue': '0',
    f'{base}DropLoginType': '0',
    f'{base}TextBody': '',                    # Текст задания (пусто)
    f'{base}EditorUsers$hiddenInput': json.dumps([user_entity], ensure_ascii=False),
    f'{base}EditorManager$HiddenManager': '#',
    # ... остальные Drop* = нулевые GUID
}

r = s.post(url, data=form_data, params=params, timeout=60)
# Извлечь НОВЫЙ __VIEWSTATE из ответа для следующего POST
new_html = r.text
viewstate = extract_hidden(new_html, 'VIEWSTATE')
eventvalidation = extract_hidden(new_html, 'EVENTVALIDATION')
```

#### Шаг 3: Запуск маршрута

```python
# Финальный POST — запускает workflow со всеми этапами
form_data['__EVENTTARGET'] = 'ctl00$PlaceHolderMain$StartWorkflow'
# Убрать ButtonAddItem
form_data.pop(f'{base}ButtonAddItem', None)
# Обновить __VIEWSTATE на свежий
form_data['__VIEWSTATE'] = viewstate
form_data['__EVENTVALIDATION'] = eventvalidation

r = s.post(url, data=form_data, params=params, timeout=60)
# Ответ — HTML "Мы работаем над этим..." (gear page) = успешно запущен
```

### Поля этапа — справочник

| Поле | Значение | Описание |
|------|----------|----------|
| `DropApproveType` | `24` | TaskTypeId: 24=Согласование, 25=Утверждение, 33=Поручение, 40=Ознакомление, 41=Рассмотрение |
| `DropParticipantType` | `1` | 1=конкретные пользователи, другие значения=по полю/подразделению/руководителю |
| `TextDue` | `1` | Срок исполнения в **днях** |
| `TextTitle` | «Согласовать проект документа» | Заголовок задачи |
| `TextBody` | «» | Текст поручения (опционально) |
| `RadioWorkflowType` | см. ниже | Порядок прохождения |
| `RadioStopWorkflow` | `3` | Поведение при отклонении |
| `DropEditFiles` | `1` | 1=разрешить редактирование файлов, 0=только чтение |
| `DropGotoTrue` | `-1` | Переход при согласовании: -1=следующий этап |
| `DropGotoFalse` | `-2` | Переход при отклонении: -2=стоп |
| `DropDue` | `0` | Тип срока: 0=в днях |
| `DropLoginType` | `0` | 0=обычный |
| `EditorUsers$hiddenInput` | JSON | Список согласующих (EPickerEntity массив) |

### RadioWorkflowType — порядок прохождения

| Значение | Описание |
|----------|----------|
| `всем участникам одновременно (параллельный порядок)` | Все получают задачу одновременно |
| `каждому участнику по очереди (последовательный порядок)` | По очереди: сначала первый, потом второй и т.д. |

### EditorUsers — формат согласующих

Тот же EPickerEntity формат что и для SubmitForm:
```json
[{
  "IsGroup": false,
  "Photo": null, "JobTitle": "Ведущий руководитель проектов",
  "Surname": "Кулешов", "Initials": "В.А.",
  "Key": "Кулешов В.А. - Ведущий руководитель проектов",
  "DisplayText": "Кулешов В.А. - Ведущий руководитель проектов",
  "IsResolved": true,
  "Description": "i:0#.w|aso\\v.a.kuleshov",
  "EntityType": "", "EntityGroupName": "",
  "HierarchyIdentifier": null,
  "EntityData": {"SPUserID": "17268", "DisplayName": "Кулешов В.А. - Ведущий руководитель проектов"},
  "MultipleMatches": [], "ProviderName": "", "ProviderDisplayName": "",
  "index": 0
}]
```

Поиск через `SearchUsersForField` (см. выше в разделе Lookup).

### EditorFilterGeneralDivHiddenValue — условия фильтрации этапа

Дополнительные условия запуска этапа (по StateId проекта). Формат: `{fieldId}###{operator}###{bool}###{0}###{value}`.

Примеры:
- `9ebba5bf-...###64###true###0###47` — StateId = 47
- `9ebba5bf-...###64###true###0###40` — StateId = 40
- `9ebba5bf-...###64###true###0###48` — StateId = 48

При пустом фильтре: `00000000-...###4###true###0###`

### Поиск пользователей для согласования

`SearchUsersForField` вызывается с расширенным `InfoSearch`:

```json
{
  "webId": "c5996392-...",
  "listId": "00000000-...",
  "FieldId": "00000000-...",
  "key": "Кулешов",
  "InfoSearch": {
    "LicenseGroup": 2,
    "FieldsPicker": ["39a12b16-...", "c4e0f350-..."],
    "FieldTarget": "cb87bf15-f27c-4041-a14d-c744594a43a1",
    "WebUrl": "/Docs35/Draft35",
    "Mode": 0,
    "Multi": true,
    "PrincipalTypes": 9
  }
}
```

### Вспомогательные запросы

| Endpoint | ClassNameDialog | Назначение |
|----------|----------------|------------|
| `DoGetMethodClientDialog` | `ESCFLFLD` / `ESCFLFLDFI` | Схема поля StateId (варианты статусов) |
| `DoGetMethodClientDialog` | `ESCFLFLD` / `ESCFLFLDGFVI` | Значения фильтра (массив value/key) |
| `SearchUsersForField` | — | Поиск согласующих |
| `GetInformationApproveWorkflows` | — | Информация о запущенных workflow |

### Pitfalls

1. **`__VIEWSTATE` обязателен и обновляется после каждого postback.** GET → extract → POST → extract new → POST. Нельзя переиспользовать старый.
2. **Content-Type: `application/x-www-form-urlencoded`** (стандартный ASP.NET form). НЕ JSON.
3. **Нумерация этапов: ctl01, ctl02, ctl03...** Поcле добавления каждого нового этапа инкрементируется. Первый этап (ctl01) уже есть на странице.
4. **`ButtonAddItem` vs `StartWorkflow`:** `ButtonAddItem` = добавить ещё этап (postback). `StartWorkflow` = финальный запуск. Нельзя одновременно.
5. **Все Drop* поля с нулевым GUID** (`00000000-0000-0000-0000-000000000000`) — обязательны к передаче даже если пустые.
6. **Ответ StartWorkflow — gear page** («Мы работаем над этим...» 2821 символ). Не JSON. Успех = HTTP 200 + gear page.
7. **`__REQUESTDIGEST` из GET страницы** — НЕ из contextinfo. Это другой digest (ASP.NET form digest, не SP REST digest).
8. **TemplateID** — фиксированный для типа маршрута. `{44ea5959-...}` = «Согласование проекта». Другие шаблоны нужно искать через UI → HAR.
9. **EditorUsers формат слегка варьируется** между этапами: в первом POST может прийти из SearchUsersForField (с `Key=ФИО - Должность`), во втором — из re-render страницы (с `Key=ФИО - Должность` или `Key=Полное ФИО`). Оба формата принимаются.

## HAR-файлы

- Создание: `~/.hermes/webui/attachments/20260528_130209_8f207e/sed.admsakhalin.ru.har` (51 МБ)
- Редактирование (без SubmitForm): `~/.hermes/webui/attachments/20260528_130209_8f207e/har2/2.har`
- Template + вложения (10.08.2026): `~/.hermes/webui/attachments/c0bb5d9c1b66/sed.har` (11 МБ)
- ApproveFormInitiation / этапы согласования (10.08.2026): `~/.hermes/webui/attachments/c0bb5d9c1b66/sed/sed.har` (39 МБ)
