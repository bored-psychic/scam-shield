"""J1, the unsolicited job-offer opener (2026-12-10, owner's call, BUGS.md "Job-offer opener not flagged").

Fires when a message offers work-from-home or part-time work, or says it found the reader's profile or CV, and asks for a short reply
("Reply YES", "WhatsApp me"). Raises the level to Suspicious only, like the shop rules. Built from the owner's example; no train or val row
fires it either way (0 scam, 0 genuine), so it rests on that one example and on the known shape of task-scam openers. A bare
"if you are interested" does not count: genuine job posts use it."""
import re

JOB_OFFER_REASON = "An unsolicited job offer that asks you to reply. Task and job scams often start this way."
JOB_RULE_TAGS = {"J1": "Job offer opener"}
_HOOK = re.compile(r"\b(?:saw|seen|found|came across|reviewed|shortlisted|selected) your (?:profile|resume|cv)\b"
                   r"|\b(?:work[- ]from[- ]home|part[- ]time|home[- ]based) (?:job|jobs|opening|openings|opportunity|opportunities|work|role|position)\b", re.I)
_ASK = re.compile(r"\breply (?:with )?[\"'“]?(?:yes|y|interested|ok|1)\b|\b(?:whatsapp|message|ping|text) (?:me|us)\b|\badd (?:me|us) on whatsapp\b", re.I)


def job_rule_hits(text):
    """[{"code": "J1", "id", "floor": 1, "tag", "title", "quote", "span"}] or []; the span is the hook phrase."""
    hook, ask = _HOOK.search(text or ""), _ASK.search(text or "")
    if not hook or not ask:
        return []
    return [{"code": "J1", "id": "rule.job_offer_hook", "floor": 1, "tag": JOB_RULE_TAGS["J1"], "title": JOB_OFFER_REASON,
             "span": hook.span(), "quote": text[hook.start():hook.end()]}]
