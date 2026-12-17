# Scam Shield for Chrome

Start Scam Shield with `./run.sh --skip-update`. In Chrome 116 or later, open
`chrome://extensions`, enable **Developer mode**, choose **Load unpacked**, and
select this extension directory. If your API uses another port, enter it in
**Extension options**. The default is 8000.

Right-click selected prose or a link to check it. Click the toolbar icon to open
the side panel for the current tab. Use **Check this email** on Gmail, **Check
this page** on a shop, or paste text directly. To check a new tab with the panel
open, right-click the page and choose **Check this page with Scam Shield**, or
press **Alt+Shift+K** (Option+Shift+K on Mac). Chrome grants `activeTab` only
after a browser gesture on that tab, and a click inside the side panel is not
one. If **Check this page** is refused for that reason, the button can ask
Chrome for the optional access described under **Permissions**. Chrome restricts
injection on internal pages.

If the suggested shortcut is unassigned because of a conflict, or you want to
change it, open `chrome://extensions/shortcuts`. Under **Scam Shield**, click the
pencil next to **Check this page with Scam Shield** and press your preferred keys.

For a UPI ID or payment request, paste it and select **Check as payment**.
Choose **Open full result** within 15 seconds of the verdict to run the same
input through the web app. For page checks, the web app re-checks the site
address. Shop-rule findings appear only in the panel. **Extension options** sets the web app address.
It defaults to `http://127.0.0.1:5173` and accepts HTTP loopback addresses.

## Permissions

The extension holds `activeTab`, `scripting`, `contextMenus`, `sidePanel` and
`storage`, plus host access to `127.0.0.1` and `localhost` for the local API.
Access to web pages (`http://*/*` and `https://*/*`) is declared as optional
(`optional_host_permissions`). Chrome does not grant it at install.

Why it exists: Chrome grants `activeTab` only after a gesture on the page itself
(toolbar icon, right-click menu or shortcut). A click inside the side panel is
not such a gesture, so **Check this page** and **Check this email** would
otherwise be refused on a tab that has had none. When that happens, the button
asks Chrome for the optional access, once per press and only because you
clicked it. If you allow it, the check runs at once. If you decline, nothing
changes and the panel shows the instructions for the other routes. The
extension never asks at install, when the panel opens, or for a check started
from the menu or the shortcut.

Nothing is read or sent before a press. The optional access changes neither
what a page check reads, as described below, nor where it goes: only the local
API on 127.0.0.1. No page content or result is stored. You can withdraw the
access at any time under **Site access** on this extension's page at
`chrome://extensions`.

## What is read

The text and link menus use the selection or link string supplied by Chrome.
Editable selections are ignored. The Gmail action reads the visible conversation
subject, sender address and body of one identifiable expanded message. Other
layouts require manual selection. A page check reads visible main-document text,
collapses whitespace and retains up to 20,000 characters. On longer pages,
footer and policy paragraphs have priority. Password and card autocomplete
fields in the document block the page check. Extraction skips controls,
editable regions, hidden elements, frames and embedded documents. Shop detection
alone also looks for a rendered purchase button or link inside aria-hidden, inert
or editable containers; only the yes/no answer is kept.

All checks run on demand. Only settings are saved. There is no check history,
background page scanning, form-value collection, tracking or external content.
The worker posts JSON to 127.0.0.1 on the configured port. It rejects redirects.
It processes wrapper URLs as strings and displays plain text. It never requests
a checked URL or enables reviews or shortener expansion. With live page checks,
the local API sends the registered domain to the public registry and DNS
resolver under D23.

## API contract

| Input | JSON fields |
| --- | --- |
| Page | `{kind:"link", text:"https://<hostname>/", live:true}` by default. The offline request omits `live` and is used when the setting is off or the live API request fails. A separate `{kind:"message", text:policy}` is sent when visible policy or footer text is available (6,000 characters maximum). Only S1/S2 contribute from the policy check. |
| Selection, paste | `{kind:"message", text}` |
| Link context menu | `{kind:"link", text:destination}`. The web Link tab uses `kind:"auto"` to also accept prose. |
| Gmail | `{kind:"email", subject, body, from_address}` |
| Check as payment, single token | `{kind:"upi_id", text}` |
| Check as payment, request prose | `{kind:"payment_request", text}` |

Selections and the ordinary paste action use message analysis. The server
routes bare links from messages. **Check as payment** selects the dedicated
payment engine.

Report v6 supplies `level`, `reasons: string[]`, `advice: string[]` and
`evidence[].id`. The panel displays up to three reasons and all advice.
The API's CORS list covers the Vite origins. The JSON handler accepts an
extension Origin on loopback. Chrome grants cross-origin access to the worker
through the manifest host permission.

## Extension options

- **Local API port** defaults to 8000.
- **Look up the site's registration age** defaults to on and applies to page checks. R7 can raise domains registered less than 30 days ago to Suspicious.
- **Chat provider** defaults to Templates only. If using the helper, **Local helper port** defaults to 8002.
- **Web app address** defaults to `http://127.0.0.1:5173` for **Open full result**.

## Verification

From the repository root, run `node --test extension/test` with Node 24 and the
existing project Python environment. The fixture adapter parses invented HTML
with the repository's Beautiful Soup installation and supplies inline style and
selector information to the production extractor. It does not launch a browser.

With the local API running, run `node extension/test/check-fixtures.mjs`.
An optional numeric argument selects a different port. This submits four
invented fixtures using the production request builders and transport, prints
their levels and evidence IDs, and checks the S1 and S2 evidence and level.

Gmail's page structure can change. False alarms on marketing copy are
unmeasured. QR images, screenshots and APKs are outside v1.

## Follow-up questions

Templates work immediately. In **Extension options**, choose **Chrome built-in
model** to use a ready English Prompt API session, or **Helper (Gemini or
Ollama)** to send masked questions to the helper on the specified loopback port.
The verdict appears before any follow-up. Closing the panel or starting a check
discards the conversation. Each question uses the current check independently.

### Running the helper on this Mac

From the repository root, copy the extension ID shown at chrome://extensions.
Use an unbilled Gemini project with free quota and invented fixtures only.
Set the environment variables using the zsh commands in
[decision D42](../docs/decisions/README.md#d42--guarded-side-panel-chat-2026-12-08).
Start the helper with this command.

```zsh
PYTHONPATH=src .venv/bin/python -m chat_helper
```

For local Ollama, run the helper with CHAT_PROVIDER=ollama and a running local
Ollama server with qwen2.5:7b installed. The helper sets an 8192-token context.
The extension's helper port must match CHAT_HELPER_PORT.

In a second zsh terminal at the repository root, run the invented fixture.
The command reports ten guarded answers, availability and median elapsed time.

```zsh
read 'SCAM_SHIELD_EXTENSION_ID?Installed extension ID: '
export SCAM_SHIELD_EXTENSION_ID CHAT_HELPER_PORT=8002
node extension/scripts/try_chat.mjs
```

## Panel typography and design preview

The panel bundles the frontend's Latin WOFF2 files from Fontsource. Each family uses the SIL Open Font License 1.1. The corresponding licence files are in `fonts/`.

| File | Licence file |
| --- | --- |
| lexend-latin-wght-normal.woff2 | lexend-LICENSE.txt |
| libre-baskerville-latin-400-normal.woff2 | libre-baskerville-LICENSE.txt |
| geist-mono-latin-400-normal.woff2 | geist-mono-LICENSE.txt |

Open `design/states.html` locally for the five invented examples in each theme. For a runtime-only archive, run `zip -r ../scam-shield.zip manifest.json panel.html panel.js options.html options.js worker.js ui.css src fonts` from this directory with a fresh output filename.
