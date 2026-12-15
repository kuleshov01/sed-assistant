# Сравнение версий DOCX из СЭД

## Когда нужно

- Понять, что изменилось между версиями одного документа в проекте
- Сверить версию из СЭД с копией на диске/сетевой папке
- Получить список правок по автору и дате (кто и когда что менял)

## Пайплайн

```
Versions.aspx → список версий с verId, датой, автором
  → _vti_history/{verId} → скачать две версии
    → python-docx → извлечь чистый текст (paragraphs + tables)
      → difflib → показать изменения
```

## 1. Получить список версий

**Endpoint:** `Versions.aspx`
```
GET {BaseUrl}/Docs/5/_layouts/15/Versions.aspx?list={ListId}&ID={FileItemId}&FileName={url-encoded-path}&IsDlg=1
```

**Парсинг:**
```python
import re
html = re.sub(r'\s+', ' ', html_text)             # нормализовать пробелы
parts = re.split(r'verId="(\d+)"', html)           # разделить по версиям
for i in range(1, len(parts), 2):
    ver_id = parts[i]
    block = parts[i+1]
    ver = (re.search(r'>(\d+\.\d+)<', block) or ['','?'])[1]    # "23.0"
    date = (re.search(r'(\d{2}\.\d{2}\.\d{4}\s+\d{1,2}:\d{2})', block) or ['','?'])[1]
    author = (re.search(r'[Uu]ser[^>]*>([^<]+)<', block) or ['','?'])[1]
    size = (re.search(r'(\d+[,.]?\d*)\s*КБ', block) or ['?'])[1]
```

**verId = версия × 512** (например v23 → `23 × 512 = 11776`). Формула надёжная.

**Питфол:** даты вида `9:40` (без ведущего нуля) — regex должен быть `\d{1,2}:\d{2}`, не `\d{2}:\d{2}`.

## 2. Скачать версию

### Через _vti_history (любая КРОМЕ текущей):
```python
url = f"{SED}/Docs/5/_vti_history/{ver_id}/ProjectFile/1138/32533/{quote(filename, safe='')}"
r = session.get(url, timeout=60)  # requests-ntlm, User-Agent браузера
```

### Текущая (последняя) — через прямой ProjectFile URL:
```python
url = f"{SED}/Docs/5/ProjectFile/1138/32533/{quote(filename, safe='')}"
r = session.get(url, timeout=60)
```

**⚠️ Текущую версию НЕЛЬЗЯ скачать через `_vti_history`** — будет 400/403.  
**⚠️ При 403** — сессия истекла (WAF), создайте новую `HttpNtlmAuth` сессию.

## 3. Извлечь текст из DOCX

```python
from docx import Document

def docx_text(path):
    doc = Document(path)
    lines = []
    for para in doc.paragraphs:
        t = para.text.strip()
        if t:
            lines.append(t)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                t = cell.text.strip()
                if t:
                    lines.append(t)
    return lines  # список строк
```

## 4. Сравнить

```python
import difflib

v1_lines = docx_text('/tmp/version_v1.docx')
v2_lines = docx_text('/tmp/version_v2.docx')

diff = list(difflib.unified_diff(v1_lines, v2_lines, n=2))
changes = [l for l in diff
           if not l.startswith('---')
           and not l.startswith('+++')
           and not l.startswith('@@')
           and l.strip()]

for l in changes:
    print(l[:250])  # обрезать длинные строки
```

## 5. Интерпретация результатов

### Типичные изменения в проектах постановлений

| Тип правки | Как выглядит в diff | Кто делает |
|------------|-------------------|------------|
| Формулировки | Изменение текста абзаца | Юрист / разработчик |
| Категории | Добавление «самозанятые граждане», «муниципальный транспорт» | Разработчик |
| Названия учреждений | «ЦСП СО» → «ЦСПСО» (убрали пробел) | Юрист |
| Падежи/число | «Исполнителей» → «Исполнителя» | Редактор |
| Термины | «Система контроля» → «Сервис контроля» | Разработчик |
| Дата/№ постановления | Ссылки на другие НПА | Юрист |

### Слепые зоны (python-docx может не показать)

- **Форматирование** (жирный, курсив, выравнивание) — извлекается как plain text
- **FORMTEXT поля** в шаблонах — если документ содержит поля формы, текст внутри них может быть плохо извлечён
- **Изменения в таблицах** — python-docx читает ячейки построчно, потеря структуры

Если diff показывает всю строку как изменённую, хотя менялось 1-2 слова — это норма для большого абзаца. Смотри на контекст.

## Сквозной пример

```python
from requests_ntlm import HttpNtlmAuth
import requests, difflib
from docx import Document

session = requests.Session()
session.auth = HttpNtlmAuth('ASO\\v.a.kuleshov', '${SED_PASS}')
session.verify = False
session.headers['User-Agent'] = 'Mozilla/5.0 (...)'

# Список версий (см. §1) → выбрали verId=10752 (v21) и verId=11776 (v23)
# Скачали (см. §2) → /tmp/v21.docx, /tmp/v23.docx

v21 = docx_text('/tmp/v21.docx')
v23 = docx_text('/tmp/v23.docx')
diff = list(difflib.unified_diff(v21, v23, n=2))
print('\n'.join(l for l in diff if l[0] in '+-' and not l.startswith('+++') and not l.startswith('---')))
```

## Размеры версий как быстрый чек

Если файлы совпадают по размеру — скорее всего, содержимое идентично.
Но не гарантировано: разные версии могут иметь одинаковый размер при мелких правках.
