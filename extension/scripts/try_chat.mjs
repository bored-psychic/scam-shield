// Only invented questions and a fixed, invented result. No file or stdin input.
import {answer} from "../src/chat/answer.js";
import {projectReport} from "../src/chat/context.js";

const id = process.env.SCAM_SHIELD_EXTENSION_ID;
if (!/^[a-p]{32}$/.test(id || "")) throw new Error("Set SCAM_SHIELD_EXTENSION_ID to the installed extension ID.");
const report = {level: "likely_scam", meta: {lang: "en"},
  reasons: ["Asks you to share a password", "Pushes you to act quickly"],
  advice: ["Don't reply, click the link or call back.", "If you paid or shared details, call 1930 now."],
  evidence: [{id: "rule.otp_request"}, {id: "tactic.urgency"}]};
const result = projectReport(report, "email", []);
const times = [];
let passed = 0, unavailable = 0;
for (const question of ["Is this a scam?", "Why did it flag the email?", "Why does the deadline matter?",
  "What should I do?", "Should I reply?", "Should I call back?", "What if I already paid?",
  "I shared my details. What now?", "Please explain the password request.", "What is the weather?"]) {
  const start = performance.now();
  const {text, code} = await answer(result, question, {provider: "helper",
    helperPort: process.env.CHAT_HELPER_PORT || 8002, origin: "chrome-extension://" + id});
  const ms = performance.now() - start;
  times.push(ms);
  if (code === "PASS") passed++;
  if (code === "UNAVAILABLE") unavailable++;
  console.log(`\n${question}\n${code} · ${Math.round(ms)} ms\n${text}`);
}
times.sort((a, b) => a - b);
const guarded = times.length - unavailable;
console.log(`\nGuard passed ${passed}/${guarded} model answers. Helper unavailable for ${unavailable}/10. Median end-to-end time ${Math.round((times[4] + times[5]) / 2)} ms.`);
if (unavailable) process.exitCode = 1;
