#!/usr/bin/env bash
# Stop the Scam Shield server started by scamshield_start.sh (only that process: its PID file, then anything still on its port).
PORT=8765
PIDFILE="$HOME/Library/Caches/ScamShield.pid"
if [ -f "$PIDFILE" ]; then
  kill "$(cat "$PIDFILE")" 2>/dev/null
  rm -f "$PIDFILE"
fi
pids=$(lsof -ti tcp:$PORT -sTCP:LISTEN 2>/dev/null)
[ -n "$pids" ] && kill $pids 2>/dev/null
echo "Scam Shield stopped"
