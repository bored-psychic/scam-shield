export const closing = "This explanation is based on Scam Shield's check and cannot confirm that anything is safe.";
export const refusal = "I can only explain the current check.";
export const recovery = "If you paid or shared details, call 1930 now and report the incident at https://cybercrime.gov.in.";
export const NO_REASONS = "This check found no warning signs in the text it read.";
export const NOT_IN_CHECK = "This check does not include the site's registration date or owner.";
export const SUGGEST = "You can ask why it was flagged, what to do now, or what to do if you already paid.";
export const PUSHBACK = "Low prices and a polished look are common in fake shops, so they do not change this result.";
export const CANT_CLEAR = "A check can miss problems, so it cannot clear an item.";
export const LEVEL_SENTENCES = {
  likely_scam: "Likely scam means the check found strong warning signs.",
  suspicious: "Suspicious means the check found some warning signs that need a second look.",
  no_warning_signs: "No warning signs found means the check saw none in the text it read.",
  promotional: "Promotional means the item looks like marketing.",
  cant_judge: "Cannot judge means the check did not have enough to go on."
};
export const paid = question => /\b(paid|sent\s+money|transferred|shared|gave|disclosed|OTP\s+given)\b/i.test(question);

export function template(result, question) {
  const level = LEVEL_SENTENCES[result.level];
  // Missing projected reasons can also mean the report's wording was excluded.
  const reason = result.reasons[0] ?? (result.level === "no_warning_signs" ? NO_REASONS : undefined);
  const action = result.advice[0];
  if (question === undefined) return [level, reason, action].filter(Boolean).join("\n");
  if (paid(question)) return recovery;
  if (/\b(why|reasons?|explain|flagged|what['’]?s\s+wrong)\b/i.test(question))
    return result.reasons.slice(0, 3).join("\n") || reason || level;
  if (/\b(what\s+should\s+I\s+do|do\s+now|next|action|help)\b/i.test(question))
    return result.advice.slice(0, 3).join("\n") || refusal;
  if (/\b(domain|age|registered|registration|owner|whois|how\s+old|since\s+when)\b/i.test(question))
    return [NOT_IN_CHECK, SUGGEST].join("\n");
  if (/\b(prices?|cheap|offer|discount|deal|looks\s+real|looks\s+good|reviews|brand|bought\s+before|are\s+you\s+sure|wrong|mistake)\b/i.test(question))
    return [PUSHBACK, CANT_CLEAR, reason ?? level].join("\n");
  if (/\b(safe|legit|genuine|trust|real|fake|should\s+I\s+buy)\b|\bscam\b(?:\s*\?|\s*$)/i.test(question))
    return [level, CANT_CLEAR, action].filter(Boolean).join("\n");
  if (/\b(meaning|level)\b|\bwhat\s+does\s+(likely\s+scam|suspicious|no\s+warning\s+signs(?:\s+found)?|promotional|cannot\s+judge|can['’]t\s+judge)\s+mean\b/i.test(question))
    return level;
  return [refusal, SUGGEST].join("\n");
}
