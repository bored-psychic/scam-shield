# Scam Shield

An India-specific scam checker. Paste a message, a link, a UPI ID or an app, or drop in a screenshot, and it returns a verdict, the reasons behind it and what to do next. It runs on your own machine.

<p align="center"><img src="docs/screenshots/home-dark.png" alt="Scam Shield home page" width="900"></p>

## What it checks

- **Messages and emails**, including text read from a screenshot (local OCR)
- **Links**, with offline blocklists and domain-only live lookups; no link is ever opened
- **Payments**, starting from a UPI ID
- **Apps**, through a short questionnaire or a static look at an uploaded APK
- **A Chrome extension** that runs the same checks on the page you are viewing

Every check ends in one of five levels: Likely scam, Suspicious, No warning signs found, Promotional or Can't judge. "No warning signs found" does not mean safe. Each result shows the reasons with the exact phrase underlined, the manipulation tactics it recognised (urgency, authority, isolation, payment redirection) and the next steps.

## How it works

| Part | Approach |
|---|---|
| Text | Fine-tuned RoBERTa-base, English only |
| Links | Gradient boosting on the host name, plus list, look-alike and live domain checks |
| Rules | Hand-written rules for OTP and PIN requests, investment scams and similar; they can only raise a verdict |
| Verdict | The higher of the text and link levels; the 0-100 meter is a warning-sign meter, not a probability |

## Results

- **Public held-out test (text model alone):** F1 0.928, recall 91.7%, 1.8% false alarms.
- **An unseen SMS source:** the model passes only 40% of genuine messages, a known limit.

Details are in `reports/` and `docs/project_overview.md`.

## Run it

```bash
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && pip install -e .
brew install tesseract tesseract-lang   # screenshot input
./run.sh                                # API on :8000, web page on :5173
```

The trained models and the datasets are not in this repository. The app needs `models/finetune/roberta_len128_b64_20261117T121457883495Z/`, `models/url_head.joblib` and the link lists; how each is built is in [docs/project_overview.md](docs/project_overview.md#models-and-data-not-in-this-repository). For the Chrome extension, load `extension/` as an unpacked extension while the API is running.

## Privacy

Message text is analysed in memory and never stored or logged. Only registered domains go to public lookup services (domain registry, DNS, optionally Safe Browsing); message text never leaves the machine. Real messages used for testing stay on the author's computer.

## More

[Architecture](docs/ARCHITECTURE.md) · [Decision log](docs/decisions/README.md) · [Full project overview](docs/project_overview.md) · [Reports](reports/)

VTU Community Project 1BCP308 (topic #19).
