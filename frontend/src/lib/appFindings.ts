import type { Evidence } from "../types/report";

export const APP_FINDING_HEADINGS = ["Identity", "Access requested", "Hiding and persistence", "Data leaving the device", "Gambling or loan signs", "Source of the file"] as const;
type Heading = typeof APP_FINDING_HEADINGS[number];

const APK_WARNING_TAGS: Partial<Record<string, string>> = {
  "apps.sms": "Reads SMS",
  "apps.contacts_sms": "Contacts and SMS",
  "apps.accessibility": "Accessibility access",
  "apps.overlay": "Draws over apps",
  "apps.device_admin": "Device administration",
  "apps.install": "Requests app installs",
  "apps.privileged_install": "Privileged app installs",
  "apps.signer_mismatch": "Certificate mismatch",
  "apps.copycat": "Similar app identity",
  "apps.gambling_keywords": "Gambling wording",
  "apps.gambling_source": "Gambling app from message",
  "apps.loan_profile": "Loan app data access",
  "apps.loan_answer": "Data requested for loan",
  "apps.rbi_unlisted": "Package absent from RBI list",
  "apps.permission_flood": "Very long permission list",
  "apps.permission_profile": "Risky permission profile",
  "apps.hash_malicious": "File hash flagged",
  "apps.dex_webview": "WebView clues",
  "apps.accessibility_sensitive": "Sensitive accessibility access",
  "apps.hidden_sensitive": "Hidden app with sensitive access",
  "apps.dex_telegram": "Telegram network clues",
};

export function appWarningTag(e: Evidence): string {
  const tag = e.tag.trim();
  return tag && tag !== "APK warning" ? tag : APK_WARNING_TAGS[e.id] ?? "APK warning";
}

// Display copy only: the API evidence, facts and detection policy remain intact.
export function appFindingText(text: string) {
  return text.replace(/(?:^|\s+)(?:This is a warning sign, not proof of behaviour\.|These static clues are warning signs, not proof of behaviour\.)/g, "").trim();
}

function heading(e: Evidence): Heading {
  const id = e.id.replace(/^apps\./, "");
  if (/^(gambling_|loan_|advance_fee_|deposit_|rbi_unlisted|takedown_|dex_webview)/.test(id)) return "Gambling or loan signs";
  if (/^(dex_telegram|dex_destination|dex_contacts_network|dex_clipboard_upi|cleartext|contacts_sms)/.test(id)) return "Data leaving the device";
  if (/^(no_launcher|hidden_|boot_|icon_label|package_management|accessibility_packages|admin_hidden|dex_loading|dex_control|dex_shell|packed_|code_visibility)/.test(id)) return "Hiding and persistence";
  if (/^(sms|accessibility|overlay|device_admin|notification|install|privileged_install|old_target|export|dex_sms|dex_accessibility|permission_profile|permission_flood)/.test(id)) return "Access requested";
  if (/^(delivery|ap11_|answers_only|source_unknown|hash_)/.test(id)) return "Source of the file";
  return "Identity";
}

export function appFindingGroups(evidence: Evidence[]) {
  return APP_FINDING_HEADINGS.map((title) => ({ title, findings: evidence.filter((e) => heading(e) === title) }))
    .filter((group) => group.findings.length > 0);
}
