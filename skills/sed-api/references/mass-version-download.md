# Массовая выкачка всех исторических версий файла СЭД

## Когда нужно

- Собрать полную историю изменений документа в локальную папку
- Иметь все версии «от v1.0 до текущей» для анализа эволюции
- Создать локальный архив проекта со всей историей (ППСО, НПА, положения)

## Пайплайн

```
Versions.aspx → список всех verId → formula verId/512 = version number
  → для каждой (кроме текущей): _vti_history/{verId}/...
  → текущая (последняя): прямой ProjectFile URL
  → переименование в единый формат → сортировка в подпапку версии-сэд/
```

## 1. Получить FileItemId

FileItemId = ID из ответа REST API (`files.json()['d']['results'][i]['ID']`) или из `ListViewDataJSON.ashx` (поле `ID`).

Для проекта ППСО №365:
- Положение (Приложение №1): `225564`
- Файлы проекта: `GET /Docs/5/_api/web/GetFolderByServerRelativeUrl('/Docs/5/ProjectFile/1138/32533')/Files`

## 2. Получить HTML страницы версий

```python
from urllib.parse import quote
import re

list_id = '49b170ee-ad51-4fae-bbee-f552737b443c'  # ProjectFile list
file_item_id = 225564
filename = '/Docs/5/ProjectFile/1138/32533/1_Приложение № 1 к правовому акту (книжн).docx'
encoded_filename = quote(filename, safe='')

url = f'https://sed.admsakhalin.ru/Docs/5/_layouts/15/Versions.aspx'
params = {
    'list': list_id,
    'ID': file_item_id,
    'FileName': f'%2FDocs%2F5%2FProjectFile%2F1138%2F32533%2F{encoded_filename.split("/")[-1]}',
    'IsDlg': '1'
}
r = session.get(url, params=params, timeout=60)
html = r.text
```

## 3. Парсинг версий

```python
html_flat = re.sub(r'\s+', ' ', html)
# Разделить по verId — между блоками будет только verId="XXXX"
blocks = re.split(r'verId="(\d+)"', html_flat)
# Заголовок до первого verId
versions = []
for i in range(1, len(blocks), 2):
    ver_id = int(blocks[i])
    block = blocks[i+1]
    version_num = int(ver_id / 512)  # v23 → 23
    date_match = re.search(r'(\d{2}\.\d{2}\.\d{4}\s+\d{1,2}:\d{2})', block)
    date = date_match.group(1) if date_match else 'unknown'
    size_match = re.search(r'(\d+[,.]?\d*)\s*КБ', block)
    size = size_match.group(1) if size_match else '?'
    author_match = re.search(r'[Uu]ser[^>]*>([^<]+)<', block)
    author = author_match.group(1) if author_match else '?'
    versions.append({
        'ver_id': ver_id,
        'version': version_num,
        'date': date,
        'size': size,
        'author': author
    })
```

**verId = version × 512** — формула подтверждена на 23 версиях Положения.

**Питфол:** время без ведущего нуля (`9:40`) — regex `\d{1,2}:\d{2}`.

## 4. Скачивание всех версий

```python
from time import sleep

base = 'https://sed.admsakhalin.ru'
path = '/Docs/5/ProjectFile/1138/32533/1_Приложение № 1 к правовому акту (книжн).docx'
downloaded = []

for v in versions:
    if v['version'] == max(x['version'] for x in versions):
        # Текущая (последняя) — прямой URL
        url = base + path
    else:
        # Историческая — _vti_history
        url = f'{base}/Docs/5/_vti_history/{v["ver_id"]}/ProjectFile/1138/32533/{filename.split("/")[-1]}'
    
    r = session.get(url, timeout=60)
    target = f'/tmp/Положение_v{v["version"]}.0_{v["date"].replace(":", "-").replace(" ", "_")}.docx'
    with open(target, 'wb') as f:
        f.write(r.content)
    downloaded.append(v)
    sleep(0.5)  # WAF protection
```

**21 историческая версия скачивается за ~16 секунд** с `sleep(0.5)` между запросами.

## 5. Именование файлов

Единый формат для проекта ППСО:

```
Положение_о_проекте_ЕКС_v{version}.0_{date_iso}.docx
```

| Исходное имя СЭД | Имя в локальной папке |
|---|---|
| `1_Приложение № 1 к правовому акту (книжн).docx` | `Положение_о_проекте_ЕКС_v23.0_2026-05-20.docx` |
| `_vti_history/11264/...` (v22) | `Положение_о_проекте_ЕКС_v22.0_2026-05-06.docx` |
| `_vti_history/512/...` (v1) | `Положение_о_проекте_ЕКС_v1.0_2025-06-06.docx` |

**Дата в имени:** ISO-формат (`2026-05-20`) для правильной сортировки по алфавиту.

## 6. Структура локальной папки

```проект/
├── README.md
├── документы/
│   ├── 01-Постановление/
│   │   └── Постановление_Правительства_СО_v5.0_2026-03-04.docx
│   ├── 02-Положение-ЕКС/
│   │   ├── Положение_о_проекте_ЕКС_v23.0_2026-05-20.docx      # текущая
│   │   └── версии-сэд/                                          # все исторические
│   │       ├── Положение_о_проекте_ЕКС_v1.0_2025-06-06.docx
│   │       ├── Положение_о_проекте_ЕКС_v2.0_2025-06-24.docx
│   │       ├── Положение_о_проекте_ЕКС_v3.0_2025-07-16.docx
│   │       ├── ...
│   │       └── Положение_о_проекте_ЕКС_v22.0_2026-05-06.docx
│   ├── 03-Порядок-выпуска-карт/
│   └── ...
├── черновики/     # локальные итерации до отправки в СЭД
└── сравнения/     # diff между версиями
```

## 7. Размеры файлов как быстрый чек

Для Положения (23 версии, 41 запрос к СЭД):
- v1.0 (2025-06-06): 26.7 КБ
- v23.0 (2026-05-20): 41.5 КБ
- Скачано успешно: 23/23 (100%)
- Общее время: ~30 сек (Versions.aspx + 22 скачивания)

## Подводные камни

### WAF блокирует при частых запросах
Между вызовами `session.get()` нужен `sleep(0.5-1)`. При 21+ последовательных запросах без паузы WAF (Sega MegaDrive II) блокирует на 15-30 мин. С `sleep(0.5)` — стабильно.

### Текущая версия — НЕ через _vti_history
Последняя (актуальная) версия СЭД даёт 400/403 при попытке скачать через `_vti_history/{verId}`. Всегда использовать прямой `ProjectFile/` URL для текущей.

### requests-ntlm работает только из основного Python
В `execute_code` (sandbox) `requests-ntlm` может отсутствовать — используйте `terminal()` с системным Python и `pip3 install requests-ntlm -q`.

### REST API на Docs/5 — нестабилен
- `GetFolderByServerRelativeUrl('/Docs/5/...')/Files` → 400 «Выражение недопустимо» на некоторых подсайтах
- `ListViewDataJSON.ashx` с `ERootFolder` стабильно таймаутится (>60 сек)
- Для получения FileItemId используйте REST на рабочих подсайтах (`/Docs/5/` может не работать)
- Альтернатива: парсить ProjectFile HTML страницу для ItemId, или использовать сохранённый `_index.json`

### Имена файлов в СЭД содержат кириллицу и спецсимволы
- `urllib.parse.quote(filename, safe='')` — обязателен
- При скачивании через `_vti_history` путь должен совпадать с `FileRef` (включая подпапки)

### DOCX разных версий — разный размер даже при идентичном тексте
SharePoint хранит новые версии целиком (не delta). Даже мелкая правка увеличивает файл. Размер не гарантирует содержательных изменений.

### Дата в версиях — без ведущего нуля у часов
`9:40` вместо `09:40` — для парсинга используйте `\d{1,2}:\d{2}`.

## Сквозной пример: Положение о проекте ЕКС (23 версии)

```python
# Полный скрипт скачивания всех версий
from requests_ntlm import HttpNtlmAuth
import requests, re, time
from urllib.parse import quote

sed = 'https://sed.admsakhalin.ru'
session = requests.Session()
session.auth = HttpNtlmAuth('ASO\\\\v.a.kuleshov', '${SED_PASS}')
session.verify = False
session.headers.update({
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) ...'
})

list_id = '49b170ee-ad51-4fae-bbee-f552737b443c'
file_item_id = 225564
filename = '1_Приложение № 1 к правовому акту (книжн).docx'
path = f'/Docs/5/ProjectFile/1138/32533/{filename}'

# Получить страницу версий
r = session.get(
    f'{sed}/Docs/5/_layouts/15/Versions.aspx',
    params={'list': list_id, 'ID': file_item_id,
            'FileName': quote(filename, safe=''), 'IsDlg': '1'},
    timeout=60
)
html = re.sub(r'\s+', ' ', r.text)
parts = re.split(r'verId="(\d+)"', html)

# Собрать версии
versions = []
for i in range(1, len(parts), 2):
    ver_id = int(parts[i])
    block = parts[i+1]
    ver = int(ver_id / 512)
    date = (re.search(r'(\d{2}\.\d{2}\.\d{4}\s+\d{1,2}:\d{2})', block) or ['','?'])[1]
    date_iso = date.split()[0].replace('.', '-') + '_' + date.split()[1].replace(':', '-')
    versions.append({'ver_id': ver_id, 'version': ver, 'date': date_iso, 'raw_date': date})

# Скачать каждую
for v in versions:
    if v['version'] == max(x['version'] for x in versions):
        url = f'{sed}{path}'  # current = direct
    else:
        url = f'{sed}/Docs/5/_vti_history/{v["ver_id"]}/ProjectFile/1138/32533/{quote(filename, safe="")}'
    
    r = session.get(url, timeout=60)
    name = f'Положение_о_проекте_ЕКС_v{v["version"]}.0_{v["date"]}.docx'
    target = f'/path/to/версии-сэд/{name}'
    with open(target, 'wb') as f:
        f.write(r.content)
    print(f'✓ v{v["version"]}.0 ({v["raw_date"]}) — {len(r.content)} bytes')
    time.sleep(0.5)
```
