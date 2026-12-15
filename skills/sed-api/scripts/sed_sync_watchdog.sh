#!/bin/bash
# СЭД sync watchdog — запускает sync, сообщает если есть изменения ИЛИ ошибки
# Используется в cron (every 30m), доставка: local
cd "${SED_CACHE_DIR:-$HOME/workspace/sed-assistant}" || exit 1

LOGFILE="/tmp/sed_sync_watchdog.log"
SCRIPT="${SED_TASKS_SH:-$HOME/workspace/sed-assistant/skills/sed-api/scripts/sed_tasks.sh}"

# Запускаем sync, логируем stderr
OUTPUT=$(bash "$SCRIPT" sync 2> >(tee -a "$LOGFILE" >&2))
SYNC_EXIT=${PIPESTATUS[0]}

# Ищем итоговую строку
SUMMARY=$(echo "$OUTPUT" | grep -E '^✅ Синхронизация:' || true)

if [ -n "$SUMMARY" ]; then
    # Sync отработал — проверяем есть ли изменения
    NEW=$(echo "$SUMMARY" | grep -oE '\+[0-9]+ новых' | grep -oE '[0-9]+' || echo "0")
    UPDATED=$(echo "$SUMMARY" | grep -oE '~?[0-9]+ обновлённ' | grep -oE '[0-9]+' || echo "0")
    ARCHIVED=$(echo "$SUMMARY" | grep -oE '📦 [0-9]+ в архив' | grep -oE '[0-9]+' || echo "0")
    TOTAL=$((NEW + UPDATED + ARCHIVED))

    if [ "$TOTAL" -gt 0 ]; then
        echo "📋 СЭД: $SUMMARY"
        bash "$SCRIPT" cached 2>/dev/null | grep -v '<!--' || true
    fi
    exit 0
fi

# Нет строки синхронизации — sync упал или не дал вывода
# Пишем ошибку в stdout чтобы cron доставил её пользователю
echo "⚠️ СЭД sync: нет ответа (exit=$SYNC_EXIT, output lines=$(echo "$OUTPUT" | wc -l | tr -d ' '))"
if [ -n "$OUTPUT" ]; then
    echo "$OUTPUT" | tail -5
fi
if [ -s "$LOGFILE" ]; then
    echo "--- stderr из лога ---"
    tail -10 "$LOGFILE"
fi
