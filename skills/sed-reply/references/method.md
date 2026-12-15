# Методика: Создание и редактирование проектов документов СЭД через API

## Endpoint
`POST {site}/{web_path}/_layouts/15/eos/SubmitForm.ashx`

## Формат запроса
- Content-Type: `application/x-www-form-urlencoded`
- Body: `NameFormContext={JSON}`
- Header: `X-RequestDigest: {digest}`

## HandlerClass
`Eos.SharePoint.Common.FormSubmit.ProjectRecordFormHandler`

---

## Создание (itemID = 0)

Полный payload со всеми полями:

```json
{
  "Type": 1,
  "FormID": "WPQ2",
  "ListId": "{list_id}",
  "HandlerClass": "Eos.SharePoint.Common.FormSubmit.ProjectRecordFormHandler",
  "formValues": [
    {"ErrorMessage":"","FieldName":"Title","FieldValue":"{заголовок}","HasException":false},
    {"ErrorMessage":"","FieldName":"Annotation","FieldValue":"","HasException":false},
    {"ErrorMessage":"","FieldName":"_x041f__x0440__x0438__x043c__x04","FieldValue":"","HasException":false},
    {"ErrorMessage":"","FieldName":"_x0414__x043b__x044f__x0020__x04","FieldValue":"0","HasException":false},
    {"ErrorMessage":"","FieldName":"OgrRasp","FieldValue":"0","HasException":false},
    {"ErrorMessage":"","FieldName":"ProjectDate","FieldValue":"{DD.MM.YYYY}","HasException":false},
    {"ErrorMessage":"","FieldName":"DocCategoryId","FieldValue":"3","HasException":false},
    {"ErrorMessage":"","FieldName":"DeliveryTypeId","FieldValue":"103","HasException":false},
    {"ErrorMessage":"","FieldName":"PriorityId","FieldValue":"0","HasException":false},
    {"ErrorMessage":"","FieldName":"documentKind","FieldValue":"0","HasException":false},
    {"ErrorMessage":"","FieldName":"OrgAddresseeLink","FieldValue":"","HasException":false},
    {"ErrorMessage":"","FieldName":"DeliverToEos","FieldValue":"{json_user}","HasException":false},
    {"ErrorMessage":"","FieldName":"SignedBy","FieldValue":"{json_user}","HasException":false},
    {"ErrorMessage":"","FieldName":"DepartmentLink","FieldValue":"{dept}","HasException":false},
    {"ErrorMessage":"","FieldName":"Executors","FieldValue":"{json_user}","HasException":false},
    {"ErrorMessage":"","FieldName":"DossierLink","FieldValue":"","HasException":false},
    {"ErrorMessage":"","FieldName":"RubricLink","FieldValue":"","HasException":false},
    {"ErrorMessage":"","FieldName":"ContentType","FieldValue":"Проект исходящего документа СО","HasException":false},
    {"ErrorMessage":"","FieldName":"ContentTypeId","FieldValue":"{ct_id}","HasException":false}
  ],
  "itemID": 0,
  "FolderUrl": "{folder_url}",
  "IsDialog": true,
  "AdditionalControls": {
    "CreationData": "{creation_data_json}",
    "UrlParams": "{url_params_json}",
    "AttachmentControl": "{\"DeleteFiles\":[],\"EnableFileType\":true,\"FilesWithFileType\":{},\"Files\":[],\"AdditionalFilesWithFileType\":{},\"AttachmentFolderExcludedIds\":null,\"FakeFiles\":[]}",
    "CreationDataTemplate": "{}"
  }
}
```

## Редактирование (itemID = ID проекта)

Тот же payload, но:
- `itemID` = ID существующего проекта (например 39046)
- `formValues` — можно отправить **только изменённые поля** (минимальный payload)
- `AdditionalControls` — можно без `UrlParams` и `AttachmentControl`

---

## Разделы (GroupId)

| GroupId | Раздел | Site | ListId |
|---------|--------|------|--------|
| 4374 | Исходящая СК Минцифр | /Docs35/Draft35 | e28c0a18-ff31-44ba-bf2e-718029b7a4e9 |
| 4843 | Исходящая СК ГКУ ЦРЦТ | /Docs42/Draft42 | dc8a8ef4-6b2b-4c21-bd7a-8ed8d61fd8e2 |
| 4375 | Приказы Минцифр | /Docs35/Draft35 | e28c0a18-... |
| 4376 | Распоряжения Минцифр | /Docs35/Draft35 | e28c0a18-... |
| 4846 | Протоколы совещаний ЦРЦТ | /Docs42/Draft42 | dc8a8ef4-... |
| 4847 | Приказы по осн. деятельности ЦРЦТ | /Docs42/Draft42 | dc8a8ef4-... |

### Полный список разделов
`GET /EosWebPages/ProjectCreate.aspx?IsDlg=1` → `allElements` JS-массив.
`ElemLeafRef` = `{GroupId}_.000`.

---

## ContentType

- **Исходящий документ СО**: `0x0100E614FF4576F6F64A8BE71358C85ABDB7005BB538C5B57F7940B85AEC80947EA330009AF0C4AF388F9F418D48E7CC182CD2F7`

---

## Lookup-поля (пользователи)

Формат `FieldValue` — JSON-массив:
```json
[{
  "IsGroup": false,
  "Photo": null, "JobTitle": null, "Surname": null, "Initials": null,
  "Key": "ФИО - Должность",
  "DisplayText": "ФИО - Должность",
  "IsResolved": true,
  "Description": "i:0#.w|aso\\\\login",
  "EntityType": "", "EntityGroupName": "",
  "HierarchyIdentifier": null,
  "EntityData": {"SPUserID": "12345", "DisplayName": "ФИО - Должность"},
  "MultipleMatches": [], "ProviderName": "", "ProviderDisplayName": ""
}]
```

### Поиск пользователей
`POST {site}/{web_path}/_layouts/15/eos/FieldsService.asmx/SearchUsersForField`

```json
{
  "webId": "{web_id}",
  "listId": "{list_id}",
  "FieldId": "{field_id}",
  "key": "частичный поиск",
  "InfoSearch": null,
  "docGroup": {group_id},
  "userSearchMode": 0,
  "camlSearch": "",
  "camlSearchEmpty": ""
}
```

Response: `{"d": [{Eos.SharePoint.EPickerEntity}, ...]}`

### FieldId для полей

| Поле | FieldId |
|------|---------|
| DeliverToEos (Кому переслать) | 57134baa-a7ec-415a-b1af-014ccc1fe277 |
| Executors (Исполнитель) | 7e37b420-8357-4c38-9be0-7ede20ceb6cb |
| SignedBy (Утверждающие) | c333ecb3-6273-4e0a-a86a-08f92567f826 |

### WebId
- Минцифр (/Docs35/Draft35): `c5996392-653c-44c5-818e-cf4c8fca5bbe`
- ЦРЦТ (/Docs42/Draft42): нужно определить

### Важные пользователи

| Кто | SPUserID | Login |
|-----|----------|-------|
| Кулешов В.А. | 17268 | v.a.kuleshov |
| Снегирев А.С. (министр) | 10737 | a.s.snegirev |
| Приемная Минцифр | — | — |
| Приемная АРМ | 9501 | reception.molodezh |
| Приемная Минрыболовства | 16167 | reception.minfish |
| Радченко И.Б. (мин. рыболовства) | 620 | i.radchenko |

---

## DepartmentLink

Формат: `"{ID};#string;;#{Название}"`

Пример: `"12782;#string;;#Министерство цифрового и технологического развития Сахалинской области"`

---

## CreationData

```json
{
  "GroupId": {group_id},
  "TemplateNumber": null,
  "StateId": 19,
  "WfAssociationIds": [],
  "WfData": null, "WfDataName": null,
  "FileWarningPassed": false,
  "SetParentLink": false, "SetPrimaryLink": false, "SetResponseLink": false,
  "LinkPrimaryMode": 0, "LinkResponseMode": 0,
  "ParentLinkRefTypeId": 0, "CopyFiles": [],
  "CopyAgenda": false, "CopyAgendaId": [],
  "CopyEds": false, "FromParentDoc": false,
  "ParentSiteId": "00000000-0000-0000-0000-000000000000",
  "ParentWebId": "00000000-0000-0000-0000-000000000000",
  "ParentId": 0, "ParentCommissionId": 0, "ParentTaskId": 0,
  "ParentRegNumber": null, "LinkTo": [], "LinkToRefTypeId": 0,
  "AttachmentFolder": null, "ExernaItemlId": null, "SelectedItems": []
}
```

**StateId**: `19` = «Оставить на редактировании», `20` = другая кнопка

---

## UrlParams (для создания)

```json
{
  "RootFolder": "{folder_url}",
  "ContentTypeId": "0x0100E614FF4576F6F64A8BE71358C85ABDB7005BB538C5B57F7940B85AEC80947EA330",
  "Source": "https://sed.admsakhalin.ru/RM-User/EosMyWorkspacePages/DashboardUser.aspx",
  "IsDlg": "1"
}
```

---

## FolderUrl (путь к папке раздела)

| GroupId | FolderUrl |
|---------|-----------|
| 4374 | /Docs35/Draft35/Lists/ProjectRecord/Исходящая СК Министерство цифрового и технологического развития СО |
| 4843 | /Docs42/Draft42/Lists/ProjectRecord/Исходящая служебная корреспонденция ГКУ СО ЦРЦТ |

---

## Коды справочников

| Поле | Значение | Код |
|------|----------|-----|
| DocCategoryId | Письмо | 3 |
| DeliveryTypeId | СЭД | 103 |
| StateId | На редактировании | 19 (в CreationData) |

---

## Response при успехе

```json
{
  "Valid": true,
  "RedirectUrl": "/Docs35/Draft35/Lists/ProjectRecord/DispForm.aspx?ID=39046",
  "CloseDialog": true,
  "Custom": {
    "SiteId": "...",
    "WebId": "...",
    "ListId": "...",
    "UniqueId": "..."
  }
}
```

---

## Получение digest

`POST {site}/{web_path}/_api/contextinfo`
Header: `Accept: application/json;odata=verbose`
Response: `d.GetContextWebInformation.FormDigestValue`

---

## Чтение проекта (FVT)

`GET {site}/{web_path}/_api/web/lists/getbyid('{list_id}')/items({id})/FieldValuesAsText`

REST API items({id}) НЕ работает — EOS-поля вызывают ошибку `LinkFieldValue`. Только FieldValuesAsText.

---

## Тестовые проекты

| ID | Номер | Создан | Статус |
|----|-------|--------|--------|
| 39044 | Исх-3.31-611/26(п) | 29.05.2026 (вручную) | На редактировании |
| 39046 | Исх-3.31-612/26(п) | 29.05.2026 (API) | На редактировании |
