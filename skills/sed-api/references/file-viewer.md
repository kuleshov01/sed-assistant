# File Viewer Server

Локальный HTTP-сервер для просмотра PDF, DOCX и других документов в браузере без скачивания.

## Запуск

```bash
# Автозапуск через launchd (уже настроен)
launchctl list | grep ru.sakhalin.viewer

# Ручной запуск
python3 ~/workspace/viewer-server.py 8765
```

- **URL (Tailscale):** `http://100.89.118.107:8765`
- **URL (публичный через Caddy):** `https://viewer.proxydomain.ru`
- **Порт:** 8765
- **LaunchAgent:** `~/Library/LaunchAgents/ru.sakhalin.viewer.plist`
- **Caddy:** `viewer.proxydomain.ru` → `reverse_proxy localhost:8765` (с `flush_interval -1`)
- **Caddy конфиг:** `/opt/homebrew/etc/Caddyfile`, работает от root через launchd
- **Caddy admin API:** `localhost:2019` (можно PATCH маршруты, но TLS новых доменов требует sudo restart)
- **DNS:** wildcard `*.proxydomain.ru` → `188.113.135.36` (Cloudflare), новые домены только в Caddyfile + `sudo brew services restart caddy`

## Использование

### Просмотр файла (рекомендуется — inline в браузере)

PDF рендерится через PDF.js. DOCX/XLSX/PPTX автоматически конвертируются в PDF через LibreOffice (~5 сек) и рендерятся через тот же PDF.js.

```
https://viewer.proxydomain.ru/?file=/tmp/sed_Бланк_письма.pdf
https://viewer.proxydomain.ru/?file=/tmp/sed_Бланк_письма.docx
```

### Скачивание через Hermes proxy (fallback — только скачивание)

```
https://hermes.proxydomain.ru/api/media?path=<URL-encoded-path>&download=1
```

⚠️ Без `download=1` → 404. С ним → `Content-Disposition: attachment` (webview НЕ работает).

### Drag & drop

Открой корневой URL и перетащи файл — откроется автоматически.

## Как показывать файлы пользователю

1. **Просмотр (рекомендуется):** Ссылка на viewer server:
   `[📄 Имя файла](https://viewer.proxydomain.ru/?file=<URL-encoded-path>)`
2. **Скачивание (fallback):** Ссылка на Hermes proxy:
   `[📄 Имя файла](https://hermes.proxydomain.ru/api/media?path=<URL-encoded-path>&download=1)`
3. **НЕ использовать:** `MEDIA:/tmp/sed_...` — не работает корректно в WebUI для больших файлов.

## Технические детали

### Endpoints

| Endpoint | Описание |
|----------|----------|
| `/` | viewer.html (клиент с PDF.js) |
| `/files?path=<абсолютный-путь>` | Отдаёт файл inline как есть (PDF, DOCX, любой MIME) |
| `/pdf?path=<путь-к-docx/xlsx/etc>` | Конвертирует в PDF через LibreOffice → отдаёт PDF inline (~5 сек, первый раз) |
| `/html?path=<путь-к-docx>` | Конвертирует DOCX → HTML через textutil (fallback, без EMF) |

### PDF рендеринг

Через PDF.js 3.11.174 (cdnjs). Навигация по страницам, зум.

### DOCX/XLSX/PPTX рендеринг (LibreOffice — основной метод)

viewer.html автоматически определяет формат по расширению файла: PDF → `/files`, DOCX/DOC/XLSX/XLS/PPTX/PPT/ODT/ODS → `/pdf`. LibreOffice конвертирует на сервере, результат рендерится через PDF.js.

**LibreOffice:** `/Applications/LibreOffice.app/Contents/MacOS/soffice` (установлен как cask через `brew install --cask libreoffice`). Конвертация: `soffice --headless --convert-to pdf --outdir /tmp/ file.docx` (~5 сек).

**Кэш СЭД-файлов:** `sed_tasks.py` кэширует вложения в `/tmp/sed_files/` (не tempfile.mkdtemp!). Файлы живут между запусками скрипта — ссылки на viewer остаются рабочими.

**Преимущества LibreOffice:**
- ✅ Герб и другие изображения (EMF/PNG) показываются
- ✅ Таблицы, позиционированные элементы, колонтитулы
- ✅ Поддержка DOCX, DOC, XLSX, XLS, PPTX, PPT, ODT, ODS
- ✅ Время конвертации ~1 сек (кэшируется)
- ✅ Высокое качество — идентично LibreOffice на десктопе

### DOCX рендеринг (textutil — HTML fallback)

Endpoint `/html?path=...` — `textutil -convert html` (встроенная утилита macOS):
- Быстро, без внешних зависимостей
- ❌ НЕ конвертирует EMF (герб отсутствует)
- ❌ Потеря позиционированных элементов

### Безопасность

Разрешены пути: `/tmp/`, `/private/tmp/`, `~/workspace/`, `~/Downloads/`. Проверка через `os.path.realpath()`.

### Кеширование

- **LibreOffice PDF:** сохраняется рядом с исходником (`/tmp/doc.docx` → `/tmp/doc.pdf`). Если PDF существует и новее исходника — конвертация НЕ выполняется (кеш по mtime).

## Pitfalls

### macOS /tmp → /private/tmp symlink

`os.path.realpath('/tmp/...')` на macOS возвращает `/private/tmp/...`. В `ALLOWED_PREFIXES` **обязательно** включать оба варианта, иначе 403 на всех файлах в `/tmp/`.

### Caddy restart требует sudo

Caddy работает от **root** (не от пользователя!). Перезапуск:
```bash
sudo brew services restart caddy
```

**Runtime API** (`localhost:2019`) можно использовать для PATCH маршрутов, но TLS-сертификаты нового домена требует полный restart (sudo).

### Hermes proxy НЕ отдаёт inline

`hermes.proxydomain.ru/api/media?path=...` **всегда** отдаёт файл как скачивание (`Content-Disposition: attachment`). Без `download=1` → 404.

### СЭД Preview (ZoneType=11) недоступен через API

WOPI/Office Web Apps не настроены в СЭД. Зона Preview загружается через ASP.NET postback — не доступна в начальном HTML. Для просмотра — использовать viewer server.

### LibreOffice: первый запуск ~1 сек

Первая конвертация файла занимает ~1 сек (LibreOffice headless). Повторные запросы с тем же файлом — мгновенные (PDF кешируется рядом с исходником, инвалидируется по mtime).

## Файлы

- `~/workspace/viewer-server.py` — сервер (Python 3 stdlib, без зависимостей кроме LibreOffice)
- `~/workspace/viewer.html` — клиент (PDF.js с CDN, автоконвертация DOCX→PDF через `/pdf/`)
