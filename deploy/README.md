# Deploying Scam Shield to a Hugging Face Space

Two Hugging Face repos, made by `deploy/pack_bundle.py`:

| repo | visibility | holds |
|---|---|---|
| `<user>/scam-shield-runtime` | **private** model repo | the code (`src/`, git-tracked files only), the built site (`frontend/dist`), the models (MuRIL, TF-IDF, URL, APK), the link lists, the gambling lookup and the RBI lending list |
| `<user>/scam-shield` | Space (Docker) | `Dockerfile`, `start.sh`, `README.md`, `requirements.txt` only |

The Space image holds only the operating system, Tesseract and the Python packages. At start, `start.sh` downloads the private bundle with the
`HF_TOKEN` secret, refreshes the link lists, and runs `shield.api.site` (the API and the built site behind one password). Nothing under
`data/real/` or `data/collected/`, no training table and no key is ever staged: `pack_bundle.py` uses an allow-list and stops otherwise.

## Steps (on the Mac, from the repo root)

1. `.venv/bin/hf auth login` with a **write** token (huggingface.co -> Settings -> Access Tokens).
2. `.venv/bin/python deploy/pack_bundle.py --user <user>` builds the frontend and stages `deploy/out/`; read the list it prints.
3. `.venv/bin/python deploy/pack_bundle.py --user <user> --no-build --upload` uploads both repos (the runtime repo must come back private).
4. Make a **read-only fine-grained** token that can read only `<user>/scam-shield-runtime`.
5. In the Space: Settings -> Variables and secrets:
   - secret `HF_TOKEN` = the read-only token from step 4
   - secret `SHIELD_SITE_PASSWORD` = the password you give the guide and evaluators (8+ characters)
   - variable `SHIELD_BUNDLE_REPO` = `<user>/scam-shield-runtime`
   - optional secrets: `URLHAUS_AUTH_KEY`, `SAFE_BROWSING_KEY`, `DATAFORSEO_LOGIN`, `DATAFORSEO_PASSWORD` (web reviews switch on when both DataForSEO values are set; 50 lookups a day per server start)
6. The Space rebuilds and starts (first build about 10 minutes). Open it, enter any user name and the password.

## Updating

Change code on the Mac, commit, then rerun steps 2-3 and restart the Space (Settings -> Restart). The bundle carries the RoBERTa text head (the default since D51; `TEXT_MODEL` in `pack_bundle.py`), so the server needs no `SHIELD_TEXT_HEAD`
setting. MuRIL is not packed; to roll back, change `TEXT_MODEL`, set `SHIELD_TEXT_HEAD=muril` on the server, upload and restart.

## Notes

- A free Space sleeps after a few days without visits; the first visit then takes a minute or two. Open it yourself before an evaluation.
- The server restarts itself once a day to load fresh link lists (about 15 seconds offline).
- The password gate is HTTP Basic: the browser asks once and remembers it until it is closed.

## Alternative: a free Azure for Students server (prepared, not in use)

Hugging Face now requires PRO for Docker Spaces on free CPU. The Azure for Students signup was refused on 2026-12-09, so no server exists;
the project is shown from the one-click Mac app (`scripts/make_mac_app.sh`). These steps are ready if a host is found later. The private bundle repo
on Hugging Face is the same; a server would pull it at start with a read-only token.

1. Activate Azure for Students (GitHub Student Developer Pack; $100 credit, no card).
2. Create an Ubuntu 24.04 LTS VM, size B2s (2 vCPU, 4 GB), SSH key login, inbound ports 22, 80 and 443. Give its public IP a DNS name label
   (e.g. `scamshield-<something>`), which becomes `SITE_HOST`.
3. On the Mac: `.venv/bin/python deploy/pack_bundle.py --user <user>` stages `deploy/out/server/`; then
   `scp -r deploy/out/server azureuser@<SITE_HOST>:~/scamshield`.
4. On the server: install Docker, `cd ~/scamshield && cp env.example .env && chmod 600 .env`, fill `.env`, then `docker compose up -d --build`.
   Caddy fetches an HTTPS certificate for `SITE_HOST` on the first visit.
5. Stop (deallocate) the VM in the Azure portal when it is not needed; a running B2s uses the credit, a deallocated one costs only its disk.
