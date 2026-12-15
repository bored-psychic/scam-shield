#!/usr/bin/env bash
# Start Scam Shield for this Mac only: one server on http://127.0.0.1:8765 (the API and the built site together, shield.api.local).
# Used by the "Scam Shield" app (scripts/make_mac_app.sh); also runnable by hand. Prints the address when the server answers.
#   0. first start only: creates .venv and installs the Python packages, installs the frontend packages (they are redone when
#      requirements.txt, pyproject.toml or package-lock.json change); stops with a clear message if Python 3.13 / Node are missing
#      or the model and data files (git-ignored, copied in by hand) are not there;
#   1. stops a Scam Shield server left from an earlier start;
#   2. rebuilds the site only if frontend/ changed since the last build;
#   3. refreshes the link lists if they are more than a day old (at most 60 s, 300 s when they are missing; the old lists are kept on failure);
#   4. starts the server in the background (log: ~/Library/Logs/ScamShield.log, method / path / status only) and waits until it answers;
#   5. starts the extension's chat helper (port 8002, log: ~/Library/Logs/ScamShieldHelper.log) when GEMINI_API_KEY is set or
#      CHAT_PROVIDER=ollama; otherwise it is skipped and the extension chat keeps using its built-in templates.
# Bound to 127.0.0.1: other devices cannot reach it (./run.sh is still the developer start with the Vite server).
set -u
cd "$(dirname "$0")/.." || exit 1
REPO=$(pwd)
PORT=8765
LOG="$HOME/Library/Logs/ScamShield.log"
PIDFILE="$HOME/Library/Caches/ScamShield.pid"
HELPER_LOG="$HOME/Library/Logs/ScamShieldHelper.log"
HELPER_PIDFILE="$HOME/Library/Caches/ScamShieldHelper.pid"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"   # python, npm and tesseract when started from Finder
mkdir -p "$(dirname "$LOG")" "$(dirname "$PIDFILE")"
# An app opened from Finder does not see the shell's variables, so the optional keys (URLHAUS_AUTH_KEY, SAFE_BROWSING_KEY, DATAFORSEO_LOGIN,
# DATAFORSEO_PASSWORD, SHIELD_SELLER_REVIEWS=1, and for the chat helper GEMINI_API_KEY, SCAM_SHIELD_EXTENSION_ID, CHAT_PROVIDER,
# CHAT_HELPER_PORT) can live in ~/.config/scamshield/env (KEY=value lines, chmod 600). Never in the repo.
ENVFILE="$HOME/.config/scamshield/env"
if [ -f "$ENVFILE" ]; then set -a; . "$ENVFILE"; set +a; fi
HELPER_PORT="${CHAT_HELPER_PORT:-8002}"

note() { osascript -e "display notification \"$1\" with title \"Scam Shield\"" >/dev/null 2>&1 || true; }
fail() { echo "$1"; exit 1; }
hash_of() { cat "$@" | shasum -a 256 | cut -d' ' -f1; }

# ---- 0. first-time setup
if [ ! -x .venv/bin/python ]; then
  PY313=""
  for c in python3.13 /opt/homebrew/bin/python3.13 /usr/local/bin/python3.13; do
    if command -v "$c" >/dev/null 2>&1; then PY313=$(command -v "$c"); break; fi
  done
  [ -n "$PY313" ] || fail "Python 3.13 is not installed. Install it with: brew install python@3.13"
  note "First start: setting up Python. This can take several minutes."
  echo "creating the Python environment ..."
  "$PY313" -m venv .venv >>"$LOG" 2>&1 || fail "could not create .venv; see $LOG"
fi
deps=$(hash_of requirements.txt pyproject.toml)
if [ ! -f .venv/.scamshield_deps ]; then
  # an environment made by hand earlier counts as up to date; only a new one (no marker and no packages) is installed
  if .venv/bin/python -c "import fastapi, uvicorn, torch, transformers" >/dev/null 2>&1; then echo "$deps" >.venv/.scamshield_deps; fi
fi
if [ "$(cat .venv/.scamshield_deps 2>/dev/null)" != "$deps" ]; then
  note "Installing Python packages. This can take several minutes."
  echo "installing the Python packages ..."
  { .venv/bin/python -m pip install -r requirements.txt && .venv/bin/python -m pip install -e .; } >>"$LOG" 2>&1 \
    || fail "installing the Python packages failed; see $LOG"
  echo "$deps" >.venv/.scamshield_deps
fi

command -v npm >/dev/null 2>&1 || fail "Node.js is not installed. Install it with: brew install node"
lock=$(hash_of frontend/package-lock.json)
if [ ! -d frontend/node_modules ]; then
  note "Installing the web page packages."
  echo "installing the frontend packages ..."
  (cd frontend && npm ci >>"$LOG" 2>&1) || fail "npm ci failed; see $LOG"
  echo "$lock" >frontend/node_modules/.scamshield_lock
elif [ ! -f frontend/node_modules/.scamshield_lock ]; then
  echo "$lock" >frontend/node_modules/.scamshield_lock
elif [ "$(cat frontend/node_modules/.scamshield_lock)" != "$lock" ]; then
  echo "updating the frontend packages ..."
  (cd frontend && npm ci >>"$LOG" 2>&1) || fail "npm ci failed; see $LOG"
  echo "$lock" >frontend/node_modules/.scamshield_lock
fi

# the model and data files are not in git: say so plainly instead of letting the server stop with a traceback
missing=$(PYTHONPATH="$REPO/src" .venv/bin/python -c '
from shield import config
bad = []
try:
    config.text_head_choice()
except SystemExit as e:
    bad.append(str(e))
for p in (config.URL_MODEL_PATH, config.GAMBLING_DOMAINS_PATH, config.GAMBLING_PLATFORM_HOSTS_PATH, config.GAMBLING_INDIA_PATH):
    if not p.exists():
        bad.append("missing " + str(p.relative_to(config.ROOT)))
print("\n".join(bad))
' 2>&1)
if [ -n "$missing" ]; then
  echo "Model or data files are missing (they are not in git):"
  echo "$missing"
  echo "Copy models/ and data/ from your archive folder into $REPO, then open Scam Shield again."
  exit 1
fi

"$REPO/scripts/scamshield_stop.sh" >/dev/null 2>&1

# ---- 2. site
newer=$(find frontend/src frontend/index.html frontend/404.html frontend/public -newer frontend/dist/index.html -print -quit 2>/dev/null)
if [ ! -f frontend/dist/index.html ] || [ -n "$newer" ]; then
  echo "building the site ..."
  (cd frontend && npm run build >>"$LOG" 2>&1) || fail "the site build failed; see $LOG"
fi

# ---- 3. link lists
lists=data/final/linklists
limit=60
[ -f "$lists/openphish.txt" ] || limit=300   # first start: nothing to fall back on, allow the full download
if [ -z "$(find "$lists/openphish.txt" -mtime -1 2>/dev/null)" ]; then
  echo "refreshing the link lists ..."
  steps=(tranco openphish rdap_bootstrap ip2asn)
  [ -n "${URLHAUS_AUTH_KEY:-}" ] && steps+=(urlhaus)
  .venv/bin/python src/update_link_lists.py --only "${steps[@]}" >>"$LOG" 2>&1 &
  upd=$!
  for i in $(seq 1 "$limit"); do kill -0 "$upd" 2>/dev/null || break; sleep 1; done
  kill "$upd" 2>/dev/null && echo "link lists not refreshed in time; using the existing ones"
fi

# ---- 4. server
echo "starting Scam Shield ..."
PYTHONPATH="$REPO/src" nohup .venv/bin/python -m uvicorn shield.api.local:app --host 127.0.0.1 --port $PORT --no-proxy-headers \
  >>"$LOG" 2>&1 &
echo $! >"$PIDFILE"
ready=0
for i in $(seq 1 120); do
  if curl -sf "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1; then ready=1; break; fi
  kill -0 "$(cat "$PIDFILE")" 2>/dev/null || fail "the server stopped; see $LOG"
  sleep 0.5
done
[ "$ready" = 1 ] || fail "the server did not answer within 60 s; see $LOG"
echo "ready: http://127.0.0.1:$PORT"

# ---- 5. extension chat helper (never stops the app from starting)
if [ -n "${GEMINI_API_KEY:-}" ] || [ "${CHAT_PROVIDER:-}" = ollama ]; then
  PYTHONPATH="$REPO/src" CHAT_HELPER_PORT="$HELPER_PORT" nohup .venv/bin/python -m chat_helper >>"$HELPER_LOG" 2>&1 &
  echo $! >"$HELPER_PIDFILE"
  sleep 1.5
  if kill -0 "$(cat "$HELPER_PIDFILE")" 2>/dev/null; then
    echo "chat helper: http://127.0.0.1:$HELPER_PORT"
    [ -n "${SCAM_SHIELD_EXTENSION_ID:-}" ] || echo "chat helper note: add SCAM_SHIELD_EXTENSION_ID (from chrome://extensions) to ~/.config/scamshield/env, or it refuses every request"
  else
    rm -f "$HELPER_PIDFILE"
    echo "chat helper did not start; see $HELPER_LOG"
  fi
else
  echo "chat helper: not started (no GEMINI_API_KEY in ~/.config/scamshield/env); the extension chat uses its built-in templates"
fi
exit 0
