import hashlib, importlib.util, json, os
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEXT_MODEL_PATH, URL_MODEL_PATH = ROOT / "models" / "text_baseline.joblib", ROOT / "models" / "url_head.joblib"
# Gambling lookup files (git-ignored, built by src/gambling_lookup.py; decision G1)
GAMBLING_DOMAINS_PATH = ROOT / "data" / "final" / "gambling_domains.tsv"
GAMBLING_PLATFORM_HOSTS_PATH = ROOT / "data" / "final" / "gambling_platform_hosts.tsv"
GAMBLING_INDIA_PATH = ROOT / "data" / "final" / "gambling_india.json"
# Link checks (D23). Downloaded lists (git-ignored; src/update_link_lists.py) and the tracked, curated reference files beside the code.
LINKLISTS_DIR = ROOT / "data" / "final" / "linklists"
_LINKS_DIR = ROOT / "src" / "shield" / "links"
BRAND_TLDS_PATH = _LINKS_DIR / "brand_tlds.json"           # verified by update_link_lists.py against ICANN gtlds.json + IANA root zone
EXACT_BRANDS_PATH = _LINKS_DIR / "exact_brands.json"         # R10: brand label -> its official registered domains (decision C3)
BRANDS_INDIA_PATH = _LINKS_DIR / "brands_india.json"       # brand -> name tokens, registered domains it owns, its brand TLDs
RESTRICTED_ZONES_PATH = _LINKS_DIR / "restricted_zones.json"   # .bank.in (P1), .gov.in / .nic.in (display only)
PIRACY_SITES_PATH = _LINKS_DIR / "piracy_sites.json"       # well-known piracy sites by name + the allowlist (decision D61)
ABUSE_TLDS_PATH = _LINKS_DIR / "abuse_tlds.json"           # cited high-abuse TLD names (display only)
# Live link checks (D23, D2: on by default). SHIELD_LIVE_CHECKS=0 turns off D23 network checks and D39 review lookups.
# The Safe Browsing key is read from the environment at call time (shield.links.live), never stored here.
LIVE_CHECKS = os.environ.get("SHIELD_LIVE_CHECKS", "1") != "0"

# D39 web review policy. All evidence thresholds are provisional, tune in round 3.
REVIEW_MIN_LABEL = 4
REVIEW_MIN_STRONG = 1
REVIEW_MIN_TITLES = 2
REVIEW_LOW_VALUE = 2.5
REVIEW_MIN_VOTES = 20
REVIEW_FEW_VOTES = 5
REVIEW_PUBLISHERS = {
    "reddit.com": "reddit", "quora.com": "quora", "mouthshut.com": "mouthshut",
    "consumercomplaints.in": "consumercomplaints.in", "complaintboard.in": "complaintboard.in",
    "voxya.com": "voxya", "sitejabber.com": "sitejabber", "trustpilot.com": "trustpilot",
}
REVIEW_EXCLUDED = {"scamadviser", "scam-detector", "scamdoc", "webparanoid", "gridinsoft", "isitlegit",
                   "facebook", "instagram", "youtube", "x", "twitter"}
# The crt.sh certificate-age fallback (R8) is OFF by default: in the 2026-10-22 live evaluation crt.sh gave no usable answer for 93% of requests after two
# retries (66 of 68 failed on the first try: HTTP 429 or timeout) and R8 never fired, so it only added delay (decision C1, docs/decisions/README.md).
# SHIELD_CRTSH=1 turns it back on.
CRTSH_CHECK = os.environ.get("SHIELD_CRTSH", "0") == "1"
# Decision C2 (2026-10-23, variant b): the host-only URL model, with no link check agreeing, may raise a link to Suspicious at most; Likely scam needs
# link-check evidence (a red flag R1-R9). In the 2026-10-22 live evaluation the model alone fired on 27 of the 29 flagged benign domains, and 3 of them
# reached Likely scam. 2 = the old behaviour (the scripts/eval_live_links.py variant (a) sets it for the "before" rows). SHIELD_URL_ALONE_MAX=2 restores it.
URL_ALONE_MAX_LEVEL = int(os.environ.get("SHIELD_URL_ALONE_MAX", "1"))
# Decision C3 (2026-10-23, variant e): the host-only URL model's flag threshold. 0.662 = the lowest value at which the URL head's own validation split has
# <= 5% benign flagged (4.99%; scripts/eval_live_links.py url_val_threshold); the model file's own threshold, 0.537, flagged 9.4% there. In the 2026-10-22 live
# evaluation it cut benign false alarms from 29 to 16 of 200. SHIELD_URL_FLAG=0.537 restores the model file's threshold (any number is accepted; "bundle" = the file's).
_url_flag = os.environ.get("SHIELD_URL_FLAG", "0.662")
URL_FLAG_THRESHOLD = None if _url_flag == "bundle" else float(_url_flag)
# The host-only URL model ignores one leading www. / www1. .. www9. label (url_features.normalise_host "strip_www"; reports/url_www_v1.md): its benign training
# rows were bare domains, so it read "www." as a sign of phishing. Scoring only: the address shown and every other link check keep the full host. Read at call
# time by UrlScorer.score_many. SHIELD_URL_STRIP_WWW=0 restores the old scores.
URL_STRIP_WWW = os.environ.get("SHIELD_URL_STRIP_WWW", "1") != "0"
# R10, the exact-brand-name rule (decision C3, shield.links.lookalike.exact_brand): SHIELD_EXACT_BRAND=0 switches it off.
EXACT_BRAND_CHECK = os.environ.get("SHIELD_EXACT_BRAND", "1") != "0"

# Safety-advice cap (decision S1 once enabled; reports/otp_advisory.md): a message whose only reason for Suspicious is the text head, and which contains
# standard "never share your OTP" advice and none of the signs of a scam wrapped around it (router.safety_advice_cap), is shown as No warning signs.
# The default for the app and the API; analyse(..., safety_cap=True / False) overrides it per call (the tests run both).
SAFETY_ADVICE_CAP = False

# The investment / trading / task-scam rules A1-A12 (shield.messages.invest_rules, docs/plans/investment_scams.md Phase A): raise-only, read the raw text.
# analyse(..., invest_rules=True / False) overrides it per call (the evaluation in src/eval_invest_rules.py runs the app both ways).
INVEST_RULES = True

# D11 folded view (shield.core.fold): the rules, tactic cues and fear cues match on the text with look-alike letters, invisible characters and leet folded away, and the
# Report quotes the user's own text. The models are unaffected (rule 11). analyse(..., fold=True / False) overrides the switch per call; SHIELD_FOLD=0 turns it off.
FOLD_RULES = os.environ.get("SHIELD_FOLD", "1") != "0"

# Optional APK permission-profile model. Exactly "0" disables it.
APK_MODEL_BASE = ROOT / "models/apk/permission_model_v2"
APK_MODEL = os.environ.get("SHIELD_APK_MODEL", "1") != "0"

# Final message scope is English only. Set this to 0 to restore the D5 language-cap behaviour below.
ENGLISH_ONLY = os.environ.get("SHIELD_ENGLISH_ONLY", "1") != "0"

# Language cap (D5 section 6 + D6; shield.core.lang, router.apply_language_cap): in a language with no real dev data the text model alone reaches at most
# Suspicious; link evidence, checked rules and the investment rules are unaffected. A language leaves LANG_CAP_LANGS only when real-dev holds >= 150 independent
# hard-legit messages in it (a decision, not a default). analyse(..., lang_cap=True / False) overrides the switch per call; SHIELD_LANG_CAP=0 turns it off.
LANG_CAP = os.environ.get("SHIELD_LANG_CAP", "1") != "0"
LANG_CAP_LANGS = ("hi", "kn", "hinglish")

# What kind of model sits behind each path, for Report.meta.models.
TEXT_MODEL_KIND, URL_MODEL_KIND = "tfidf-lr", "hgb-host"   # TF-IDF char n-grams + logistic regression; host-only HistGradientBoosting
MURIL_KIND = "muril"
ROBERTA_KIND = "roberta"

# The text head (D27, D46, D51). Since D51 (2026-12-10) the default is RoBERTa: SHIELD_TEXT_HEAD unset, empty or "roberta" loads the fine-tuned
# RoBERTa-base bundle below (English only; reports/roberta_prep/, reports/roberta_test_v1.md). A missing RoBERTa bundle, or torch / transformers
# not installed, stops the app (text_head_choice()): the default head never falls back to another model without notice.
# SHIELD_TEXT_HEAD=muril is the rollback: the D27 MuRIL bundle; if that bundle or the packages are missing it falls back to the TF-IDF baseline and
# says so once at startup (unchanged from D27). SHIELD_TEXT_HEAD=baseline loads the TF-IDF baseline (TEXT_MODEL_PATH). The bundles' weights are
# git-ignored; each bundle's shield_meta.json carries its val-fitted temperature, cut-offs and meter ends (src/calibrate_text_head.py;
# reports/calibration_muril_v2.md, models/calibration/<run>.json).
DEFAULT_TEXT_HEAD = ROBERTA_KIND
TEXT_HEAD = os.environ.get("SHIELD_TEXT_HEAD") or DEFAULT_TEXT_HEAD   # unset or empty = the default
MURIL_DIR = ROOT / "models" / "finetune" / "muril_len128_20261021T135255Z"   # splits-v2, max_len 128, no aug (reports/eval_muril_v2.md)
# splits-v2 with the corrected labels, max_len 128, batch 64, lr 3e-5; calibration models/calibration/<run>.json (reports/roberta_prep/)
ROBERTA_DIR = ROOT / "models" / "finetune" / "roberta_len128_b64_20261117T121457883495Z"
FINETUNED_DIRS = {MURIL_KIND: MURIL_DIR, ROBERTA_KIND: ROBERTA_DIR}
# Where MuRIL runs: auto = the Mac GPU (MPS) if available, else CPU; or cpu / mps.
TEXT_DEVICE = os.environ.get("SHIELD_TEXT_DEVICE") or "auto"


@lru_cache(maxsize=1)
def text_head_choice() -> tuple[str, Path, str | None]:
    """(kind, weights file, fallback reason): which text head this process loads, decided once. The reason is None when the setting is honoured,
    otherwise the line load_text_model() prints. Only a MISSING bundle or missing packages fall back; a bundle that is there but fails its checks
    stops the app (load_text_model)."""
    if TEXT_HEAD not in ("muril", "roberta", "baseline"):
        raise SystemExit(f"SHIELD_TEXT_HEAD={TEXT_HEAD!r}: use muril, roberta or baseline")
    if TEXT_HEAD == "baseline":
        return TEXT_MODEL_KIND, TEXT_MODEL_PATH, None
    run_dir = FINETUNED_DIRS[TEXT_HEAD]
    weights = run_dir / "model" / "model.safetensors"
    missing = [m for m in ("torch", "transformers") if importlib.util.find_spec(m) is None]
    if missing:
        reason = f"{' and '.join(missing)} not installed"
    elif not weights.exists():
        reason = f"{'MuRIL' if TEXT_HEAD == MURIL_KIND else 'RoBERTa'} bundle not found at {run_dir.relative_to(ROOT)}"
    else:
        return TEXT_HEAD, weights, None
    if TEXT_HEAD == ROBERTA_KIND:   # the default (D51): never scored by the baseline without noticing; a missing bundle is a hard stop
        raise SystemExit(f"SHIELD_TEXT_HEAD={os.environ.get('SHIELD_TEXT_HEAD') or 'roberta (the default)'}: {reason} "
                         "(SHIELD_TEXT_HEAD=muril or =baseline runs another head on purpose)")
    return TEXT_MODEL_KIND, TEXT_MODEL_PATH, f"text head: {reason}; using the TF-IDF baseline ({TEXT_MODEL_PATH.relative_to(ROOT)})"


def _sha8(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()[:8]


@lru_cache(maxsize=1)
def model_versions() -> dict[str, str]:
    """Which models produced a Report: {"text": "<kind> <first 8 hex of the file's SHA-256>", "url": same, "gambling_lookup": "<snapshot date>"}.
    Read from the files the loaders load (text_head_choice()'s weights file, URL_MODEL_PATH, GAMBLING_INDIA_PATH). Computed once per process, never
    per request (the API warms it at startup); callers must copy the dict. A missing file raises FileNotFoundError, as its loader would."""
    with open(GAMBLING_INDIA_PATH, encoding="utf-8") as f:
        snapshot = json.load(f)["snapshot"]
    kind, path, _ = text_head_choice()
    return {"text": f"{kind} {_sha8(path)}", "url": f"{URL_MODEL_KIND} {_sha8(URL_MODEL_PATH)}", "gambling_lookup": snapshot}
