#!/usr/bin/env bash
# Start Scam Shield inside the Space (deploy/README.md).
#   Secrets (Space settings -> Variables and secrets): HF_TOKEN (read access to the private bundle repo), SHIELD_SITE_PASSWORD,
#   optional URLHAUS_AUTH_KEY, SAFE_BROWSING_KEY, DATAFORSEO_LOGIN, DATAFORSEO_PASSWORD.
#   Variable: SHIELD_BUNDLE_REPO (e.g. yourname/scam-shield-runtime).
# 1. download the private bundle; 2. refresh the link lists (never blocks start for more than 2 minutes);
# 3. run the site; once a day refresh the lists again and restart the server so it reads them (the lists are loaded once per process).
set -u
: "${HF_TOKEN:?set the HF_TOKEN secret}" "${SHIELD_SITE_PASSWORD:?set the SHIELD_SITE_PASSWORD secret}" "${SHIELD_BUNDLE_REPO:?set the SHIELD_BUNDLE_REPO variable}"
APP="$HOME/app"
echo "[start] downloading the bundle"
python - <<'PY' || { echo "[start] bundle download failed"; exit 1; }
import os
from huggingface_hub import snapshot_download
snapshot_download(repo_id=os.environ["SHIELD_BUNDLE_REPO"], repo_type="model", local_dir=os.path.join(os.environ["HOME"], "app"),
                  token=os.environ["HF_TOKEN"])
PY
unset HF_TOKEN   # the app never needs it; keep it out of the server's environment
cd "$APP" || exit 1
export PYTHONPATH="$APP/src"
export SHIELD_REVIEW_ALLOW_REMOTE=1   # the password gate (shield.api.site) is what authorises review lookups here
[ -n "${DATAFORSEO_LOGIN:-}" ] && [ -n "${DATAFORSEO_PASSWORD:-}" ] && export SHIELD_SELLER_REVIEWS="${SHIELD_SELLER_REVIEWS:-1}"

refresh_lists() {
  local steps=(tranco openphish rdap_bootstrap ip2asn)
  [ -n "${URLHAUS_AUTH_KEY:-}" ] && steps+=(urlhaus)
  timeout 120 python src/update_link_lists.py --only "${steps[@]}" >/dev/null 2>&1 \
    && echo "[start] link lists refreshed" || echo "[start] link lists not refreshed; using the bundled copy"
}

refresh_lists
while true; do
  python -m uvicorn shield.api.site:app --host 0.0.0.0 --port 7860 &
  server=$!
  ( sleep 86400; refresh_lists; kill -TERM "$server" 2>/dev/null ) &
  timer=$!
  wait "$server"
  code=$?
  kill "$timer" 2>/dev/null
  [ "$code" -eq 0 ] || [ "$code" -eq 143 ] || { echo "[start] server exited with $code"; sleep 5; }
done
