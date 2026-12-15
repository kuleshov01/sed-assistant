# CAML Field Types — CommissionTask List (EOS/СЭД)

Исследовано: 26.05.2026. Список CommissionTask, подсайт `/Docs18/In-Out18`.

## Типы полей

| InternalName | TypeAsString | CAML ViewFields | getitems возвращает | FVT возвращает |
|---|---|---|---|---|
| `Originator` | **LicenseUser** | ❌ ломает запрос (0 results) | отсутствует | `Брюханов А.А. - Руководитель учреждения` |
| `Controller` | **LicenseUser** | ❌ ломает запрос (0 results) | отсутствует | `Арсеньев Е.В. - Заместитель...` |
| `AssignedTo` | **User** | ✅ работает | `AssignedToId: 13238` (число ID) | `Иванова Ольга Валентиновна` |
| `StateId` | **StateControl** | ✅ работает | `101` (число) | `101` (число) |
| `TaskTypeId` | **StateControl** | ✅ работает | `33` (число) | `33` (число) |
| `TreeIndex` | **Text** | ✅ работает | `0x01DEBA85...` (hex) | `0x01DEBA85...` (hex) |
| `DueDate` | **DateTime** | ✅ работает | `2026-05-27T12:00:00` (ISO) | `27.05.2026` (формат. дата) |
| `IsMain` | **Boolean** | ✅ работает | `true/false` | `Да/Нет` |
| `Title` | **Text** | ✅ работает | строка | строка |
| `Created` | **DateTime** | ✅ (auto) | `2026-05-26T08:52:50` (ISO) | — |
| `Modified` | **DateTime** | ✅ (auto) | `2026-05-26T09:40:02` (ISO) | — |

## Ключевое поведение

**LicenseUser** (EOS-специфичный тип) — поля Originator и Controller:
- Включение в CAML `<ViewFields>` → запрос выполняется без ошибки, но возвращает **0 элементов** (silent failure)
- Двух LicenseUser полей ломают запрос независимо — достаточно одного в ViewFields
- Через REST `FieldValuesAsText` — работает, возвращает текстовое представление (ФИО - должность)
- Проверено: `LookupId=\"FALSE\"` на этих полях НЕ помогает — всё равно 0 results

**User** (стандартный SharePoint) — поле AssignedTo:
- В CAML ViewFields работает, но возвращает `AssignedToId` (число), не display name
- Для получения имени нужен resolver: `_api/web/siteusers/getbyid({id})` или отдельный FVT-запрос

## Оптимизация дерева (РЕАЛИЗОВАНО v2.1)

**Было:** N+1 FieldValuesAsText (1 getitems + N × FVT) = 30-40 сек для дерева из 10 узлов.

**Стало:** 1 CAML с расширенными ViewFields + 1 FVT для корня = ~3-4 сек.

```xml
<ViewFields>
    <FieldRef Name="ID" />
    <FieldRef Name="Title" />
    <FieldRef Name="TreeIndex" />
    <FieldRef Name="DueDate" />
    <FieldRef Name="AssignedTo" />  <!-- → AssignedToId -->
    <FieldRef Name="StateId" />
    <FieldRef Name="TaskTypeId" />
    <FieldRef Name="IsMain" />
    <FieldRef Name="Created" />
</ViewFields>
```

Originator/Controller недоступны из CAML (LicenseUser) — берутся из одного FVT-запроса корневого узла. AssignedTo для дочерних узлов = AssignedToId (число), для корня = полное имя из FVT.

**Функции в sed_tasks.py:**
- `_fetch_tree_by_eosid(web_url, list_id, eos_parent_id)` — узлы дерева без загрузки карточки (digest + 1 CAML)
- `_check_tree_changed(eos_parent_id, web_url, list_id, old_snapshot)` — сравнение snapshot {id, state, assigned_id} для tree-check при sync
- См. `references/commission-tree.md` для полной архитектуры
