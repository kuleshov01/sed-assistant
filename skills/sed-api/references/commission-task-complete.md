# Commission Task Complete — Investigation & Solution

## Timeline

### Phase 1: SOAP discovery (failed)
- Found SOAP web service `commonservicejs.asmx` with `DoGetMethodClientDialog`
- All attempts with SOAP XML returned "Данный ключ отсутствует в словаре"
- `ClassNameDialog` and `ClassNameRequest` are server-side registry keys, not discoverable via API

### Phase 2: JSON API breakthrough (success)
User provided real browser request via DevTools — revealed the actual mechanism:

**Endpoint 1:** `POST /RM-User/_layouts/15/eos/CommonServiceJS.asmx/DoGetMethodClientDialog`
- Content-Type: `application/json; charset=UTF-8` (NOT SOAP!)
- Body: `{"data":{"ClassNameDialog":"ESCRSD2","ClassNameRequest":"ESCRSD2GD","Data":"{...}","CultureId":1049}}`
- Data JSON: `{"ItemWeb":"{ListId}","ItemList":"{ListId}","ItemId":"N","Action":1,"Role":0}`
- Returns pre-filled form context with dates

**Endpoint 2:** `POST {WebUrl}/_layouts/15/eos/SubmitForm.ashx`
- Content-Type: `application/x-www-form-urlencoded`
- Body: `NameFormContext={JSON}`
- HandlerClass: `Eos.SharePoint.Common.FormSubmit.RenewStatusHandler2`
- Returns: `{"Valid":true}` on success

### Phase 3: Multi-subsite support fix
First successful completion was on task from `/Docs101/Internal101-02` (ListId=`59b6c831-...`).
Second attempt on task from `/Docs42/OG42` (ListId=`5463d753-...`) revealed bugs:

1. **_parse_card_meta picked wrong ctx** — page has 10+ ctx blocks, first one is Document, not CommissionTask. Fix: filter by `ListTemplateType=107`.
2. **ctx.itemId absent** — replaced with `ItemID=(\d+)` from URL pattern.
3. **UniqueId missing from HTML** — no `UniqueId` JSON field in personaltransfer HTML for some subsites. Fix: REST API fallback `GET /{WebUrl}/_api/web/lists/getbyid(guid'{list_id}')/items({item_id})`.
4. **SubmitForm URL wrong** — was using `SITE_URL` (includes `/RM-User`) + WebUrl, should be full domain + WebUrl.

## Key Parameters

| Parameter | Value |
|-----------|-------|
| ClassNameDialog | `ESCRSD2` |
| ClassNameRequest | `ESCRSD2GD` |
| HandlerClass | `Eos.SharePoint.Common.FormSubmit.RenewStatusHandler2` |
| RenewStatusAction | `"1"` |
| Action (in Data) | `1` (complete) |

## Action Map (from TaskActions JSON)

| Action | NewStateId | Description | Form Fields |
|--------|-----------|-------------|-------------|
| 1 | 103 | Принять в работу | DateCompleted, ReportDate, ReportText, DocReplyLink |
| 256 | 104 | Завершить | CalendarDueDate, PriorityId, Comments |
| 1024 | 101 | Просмотрена | ReportDate, ReportText |
| 4 | 102 | На доработку | DocReasonLink, Comments, DateEdit |
| 8 | 105 | Отозвать | ReportText, DocReasonLink |
| 2048 | 100 | Отмена | CalendarDueDate, PriorityId, Comments |

## Subsite Examples

| WebUrl | ListId (CommissionTask) | Example Task |
|--------|------------------------|--------------|
| `/Docs101/Internal101-02` | `59b6c831-da84-4d00-a569-5814c91ffed3` | 3.46-Вн-213/26 |
| `/Docs42/OG42` | `5463D753-2EB0-46A8-9B6D-1D3B0D2ACDEB` | ОГ-4.01-5/26-(0) |
| `/docs77/inout` | `bfaf9a36-08d2-48b8-b7c4-65acdff02157` | Исх-4.07-180/26 |

Each subsite has its own ContentTypeId — must be obtained per-task, not hardcoded.

## Dialog Response (DoGetMethodClientDialog) — Primary Data Source

The dialog response contains ALL needed data for completing a task — more reliable than HTML parsing:

```json
{
  "d": {
    "Data": {
      "ClientFormContext": {
        "Context": {
          "WebAttributes": { "WebUrl": "/docs77/inout", ... },
          "ItemContentTypeId": "0x010800...",
          "ListData": {
            "DateCompleted": "25.05.2026 16:4",
            "ReportDate": "07.05.2026 12:14",
            "ReportText": "Создан проект документа...",
            "DocReplyLink": { "Url": "...", "Text": "№ Исх-3.31-505/26...", "Description": "..." }
          }
        }
      }
    }
  }
}
```

Key paths:
- **WebUrl**: `d.Data.ClientFormContext.Context.WebAttributes.WebUrl`
- **ContentTypeId**: `d.Data.ClientFormContext.Context.ItemContentTypeId`
- **Pre-filled dates**: `d.Data.ClientFormContext.Context.ListData.DateCompleted` / `ReportDate`
- **DocReplyLink**: `d.Data.ClientFormContext.Context.ListData.DocReplyLink` (dict with Url, Text, Description, SiteId, WebId, ListId, ItemId, RefTypeId)
- **ReportText**: `d.Data.ClientFormContext.Context.ListData.ReportText`

## Two-Scenario Complete Logic

When completing a task, the script checks if DocReplyLink is present in the dialog:

1. **Has DocReplyLink** → Everything from dialog as-is, only set `DateCompleted = ReportDate` (fact = report date). The system already filled in the report text and dates.
2. **No DocReplyLink** → User provides `--report` and `--date-fact` via CLI flags.

This was the user's explicit requirement: if a document is already attached, don't touch the pre-filled data, just fix the fact date.

### Phase 4: Dialog as primary data source + SITE_URL bug

**Key insight:** The `DoGetMethodClientDialog` response contains ALL metadata needed — WebUrl, ContentTypeId, pre-filled dates, report text, DocReplyLink. This is more reliable than HTML parsing. The script was refactored to:

1. Get ListId/ItemId from HTML card (required for dialog request)
2. Call dialog → extract WebUrl, ContentTypeId, UniqueId, pre-filled data from response
3. Only fall back to HTML/REST if dialog didn't provide a value

**Bug found:** `svc_url = f'{SITE_URL}/RM-User/_layouts/15/eos/CommonServiceJS.asmx'` — `SITE_URL` already contains `/RM-User`, resulting in `/RM-User/RM-User/...` → error «Нет веб-сайта с именем». Fix: `f'{SITE_URL}/_layouts/15/eos/CommonServiceJS.asmx'`.

**DocReplyLink serialization:** When dialog returns DocReplyLink as a dict (with Url, Text, SiteId, WebId, ListId, ItemId, RefTypeId), it must be JSON-serialized before passing to SubmitForm as `FieldValue`. Sending empty string would remove the attachment.

**Successful test:** Исх-4.07-180/26 — scenario 1 (DocReplyLink present). Dialog returned pre-filled data from `/docs77/inout` subsite. Script auto-set DateCompleted=ReportDate, kept everything else. Result: `Valid: true`.
