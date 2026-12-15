#!/usr/bin/env bash
# Stop the Scam Shield server and the extension chat helper started by scamshield_start.sh (only those processes: their PID files,
# then anything still on the server's port, then a helper process still running).
PORT=8765
PIDFILE="$HOME/Library/Caches/ScamShield.pid"
HELPER_PIDFILE="$HOME/Library/Caches/ScamShieldHelper.pid"
for f in "$PIDFILE" "$HELPER_PIDFILE"; do
  if [ -f "$f" ]; then
    kill "$(cat "$f")" 2>/dev/null
    rm -f "$f"
  fi
done
pids=$(lsof -ti tcp:$PORT -sTCP:LISTEN 2>/dev/null)
[ -n "$pids" ] && kill $pids 2>/dev/null
pkill -f "m chat_helper" 2>/dev/null
echo "Scam Shield stopped"
exit 0
