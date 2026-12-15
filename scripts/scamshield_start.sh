#!/usr/bin/env bash
# Start Scam Shield for this Mac only: one server on http://127.0.0.1:8765 (the API and the built site together, shield.api.local).
# Used by the "Scam Shield" app (scripts/make_mac_app.sh); also runnable by hand. Prints the address when the server answers.
#   1. stops a Scam Shield server left from an earlier start;
#   2. rebuilds the site only if frontend/ changed since the last build;
#   3. refreshes the link lists if they are more than a day old (at most 60 s; the old lists are kept on failure);
#   4. starts the server in the background (log: ~/Library/Logs/ScamShield.log, method / path / status only) and waits until it answers.
# Bound to 127.0.0.1: other devices cannot reach it (./run.sh is still the developer start with the Vite server).
set -u
cd "$(dirname "$0")/.." || exit 1
REPO=$(pwd)
PORT=8765
LOG="$HOME/Library/Logs/ScamShield.log"
PIDFILE="$HOME/Library/Caches/ScamShield.pid"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"   # npm and tesseract when started from Finder
mkdir -p "$(dirname "$LOG")" "$(dirname "$PIDFILE")"
# An app opened from Finder does not see the shell's variables, so the optional keys (URLHAUS_AUTH_KEY, SAFE_BROWSING_KEY, DATAFORSEO_LOGIN,
# DATAFORSEO_PASSWORD, SHIELD_SELLER_REVIEWS=1) can live in ~/.config/scamshield/env (KEY=value lines, chmod 600). Never in the repo.
ENVFILE="$HOME/.config/scamshield/env"
if [ -f "$ENVFILE" ]; then set -a; . "$ENVFILE"; set +a; fi

"$REPO/scripts/scamshield_stop.sh" >/dev/null 2>&1

newer=$(find frontend/src frontend/index.html frontend/404.html frontend/public -newer frontend/dist/index.html -print -quit 2>/dev/null)
if [ ! -f frontend/dist/index.html ] || [ -n "$newer" ]; then
  echo "building the site ..."
  (cd frontend && npm run build >>"$LOG" 2>&1) || { echo "the site build failed; see $LOG"; exit 1; }
fi

lists=data/final/linklists
if [ -z "$(find "$lists/openphish.txt" -mtime -1 2>/dev/null)" ]; then
  echo "refreshing the link lists ..."
  steps=(tranco openphish rdap_bootstrap ip2asn)
  [ -n "${URLHAUS_AUTH_KEY:-}" ] && steps+=(urlhaus)
  .venv/bin/python src/update_link_lists.py --only "${steps[@]}" >>"$LOG" 2>&1 &
  upd=$!
  for i in $(seq 1 60); do kill -0 "$upd" 2>/dev/null || break; sleep 1; done
  kill "$upd" 2>/dev/null && echo "link lists not refreshed in time; using the existing ones"
fi

echo "starting Scam Shield ..."
PYTHONPATH="$REPO/src" nohup .venv/bin/python -m uvicorn shield.api.local:app --host 127.0.0.1 --port $PORT --no-proxy-headers \
  >>"$LOG" 2>&1 &
echo $! >"$PIDFILE"
for i in $(seq 1 120); do
  if curl -sf "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1; then echo "ready: http://127.0.0.1:$PORT"; exit 0; fi
  kill -0 "$(cat "$PIDFILE")" 2>/dev/null || { echo "the server stopped; see $LOG"; exit 1; }
  sleep 0.5
done
echo "the server did not answer within 60 s; see $LOG"
exit 1
