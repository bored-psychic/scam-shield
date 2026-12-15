import {validPort} from "./src/request.mjs";
import {appAddress, DEFAULT_APP_ADDRESS} from "./src/handoff.mjs";
const el = id => document.getElementById(id);
const {lookupRegistrationAge, ...settings} = await chrome.storage.local.get({
  port: 8000, helperPort: 8002, provider: "templates", appUrl: DEFAULT_APP_ADDRESS, lookupRegistrationAge: true
});
for (const [key, value] of Object.entries(settings)) el(key).value = value;
el("lookupRegistrationAge").checked = lookupRegistrationAge === true;
const preview = () => { el("preview").textContent = el("helperPort").value; };
el("helperPort").oninput = preview;
preview();
el("save").onclick = async () => {
  let settings;
  try {
    settings = {port: validPort(el("port").value), helperPort: validPort(el("helperPort").value),
      provider: el("provider").value, appUrl: appAddress(el("appUrl").value).origin,
      lookupRegistrationAge: el("lookupRegistrationAge").checked};
  } catch (error) {
    el("status").textContent = error.message;
    return;
  }
  try {
    await chrome.storage.local.set(settings);
    el("status").textContent = "Settings saved.";
  } catch { el("status").textContent = "Settings could not be saved."; }
};
