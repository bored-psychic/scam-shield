import type { Level } from "../types/report";

export const APK_HEADLINES = {
  likely_scam: {
    headline: "Do not install this app.",
    sub: "Its file shows the warning signs of a scam app. Here is what it could do.",
  },
  suspicious: {
    headline: "Be careful with this app.",
    sub: "Its file shows warning signs. Install it only if you trust where it came from.",
  },
  no_warning_signs: {
    headline: "No warning signs in this file.",
    sub: "We read the file without installing it. This check cannot prove the app is genuine. Use the Play Store to get apps.",
  },
  cant_judge: {
    headline: "We could not judge this app.",
    sub: "Part of this file could not be read, so this is not a clean result.",
  },
} satisfies Record<Exclude<Level, "promotional">, { headline: string; sub: string }>;

export const APK_CATEGORIES: ReadonlyMap<string, { title: string; line: string }> = new Map([
  ["loan_predatory", { title: "Trap you in a loan", line: "It shows signs of predatory loan apps: invasive access, or fees asked up front." }],
  ["gambling_real_money", { title: "Pull you into real-money betting", line: "It shows signs of betting or colour-prediction apps that take deposits." }],
  ["phishing_impersonation", { title: "Pretend to be an app you trust", line: "It uses a known name or identity that does not match who made it." }],
  ["sms_otp_theft", { title: "Read your OTP codes", line: "It asks to read your SMS or notifications, where banks send one-time passwords." }],
  ["spyware_data_theft", { title: "Collect your personal data", line: "It shows signs of gathering contacts or messages and sending them out." }],
  ["banking_overlay", { title: "Take over your screen", line: "Overlay or Accessibility access can cover or control other apps, including your bank’s." }],
  ["dropper_loader", { title: "Install other apps later", line: "It can load or install new code after you install it." }],
  ["device_control", { title: "Hide or stay on your phone", line: "It shows signs of hiding its icon, starting by itself or controlling the device." }],
  ["code_not_visible", { title: "Hide what it really does", line: "Its code is protected, so this check could not see inside it." }],
]);

export const APK_PLAIN = {
  method: "App file · read, not installed",
  warningSigns: "Warning signs",
  permissions: "Permissions",
  threatCategories: "Threat categories",
  noPermissions: "None",
  riskHeading: "What this app could do to you",
  riskLimit: "These are what the app asks for in its file, not proof of what it does.",
  noCategory: "Open the full technical report to see each warning sign and its evidence.",
  severity: { danger: "Serious", caution: "Caution", neutral: "Noted" },
  helpHeading: "Already installed it and shared bank details?",
  helpLine: "Call the national cybercrime helpline within the hour.",
  helpPortal: "cybercrime.gov.in",
  labBadge: "LAB",
  labHeading: "Full technical report",
  labLine: "Permissions, signer, threat categories, what was read: for people who want the evidence",
  labOpen: "Open →",
  labClose: "Close ✕",
};
