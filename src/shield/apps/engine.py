"""Independent lookup and questionnaire policies. No upload capability checks."""
from pydantic import ValidationError
from shield.apps import advice, catalog, gambling, lending, loan_blocklist, piracy
from shield.apps.context import Answers, AppInputError, MESSAGE_SOURCES, PRETEXTS, filename_cues
from shield.contracts import Details, Effect, Evidence, Fact, Level, Report


def _evidence(id_, title, effect, tag, detail=""):
    return Evidence(id="apps." + id_, module="apps", title=title, effect=effect, tag=tag,
                    detail=detail, source="Supplied answers")


def lookup(text: str) -> Report:
    # Imported here because APK analysis also reuses the questionnaire below.
    from shield.apps import apk

    if not isinstance(text, str) or not text.strip() or len(text) > 512:
        raise AppInputError()
    query = catalog.parse_query(text)
    available = catalog.catalog_available()
    # Query classification is not proof of identity. Every v1 query is a miss.
    facts = [Fact(key="catalog", label="Catalog lookup", value=advice.MISS,
                  effect=Effect.UNKNOWN, status="ok" if available else "failed",
                  source="This app is not in the list held on this device" if available else "Local app list unavailable"),
             Fact(key="query_type", label="Lookup input type", value=query.kind,
                  effect=Effect.NEUTRAL, status="ok")]
    entries = apk._local_entries(apk.RBI_PATH)
    rbi = advice.RBI_UNCHECKED
    package_match = name_match = lending_miss = False
    words = []
    if entries is not None:
        # Every DLA name of the export counts, not only the labels of rows with a Play Store package (D38), and so does the brand
        # before ':' or ' - ', on both sides. Without a names list only the labels are compared, as before, and D38 never raises.
        names = apk._local_names(apk.RBI_PATH)
        keys = set().union(*(apk.name_keys(n) for n in [row["label"] for row in entries] + (names or [])))
        package_match = query.kind in ("package", "play_store") and any(
            query.value == row["package"] for row in entries)
        name_match = query.kind == "name" and bool(apk.name_keys(query.value) & keys)
        rbi = advice.RBI_RECOGNISED if package_match or name_match else advice.RBI_MISSING
        if query.kind in ("name", "package", "play_store"):
            words = lending.words(query.value)
        lending_miss = names is not None and not (package_match or name_match) and bool(words)
    facts.append(Fact(key="rbi", label="Local RBI list", value=rbi,
                      effect=Effect.DANGER if lending_miss else Effect.NEUTRAL, status="skipped" if entries is None else "ok",
                      source=apk._rbi_source() if entries is not None else None))
    if lending_miss:
        facts.append(Fact(key="lending_words", label="Lending wording", value=", ".join(words), effect=Effect.CAUTION,
                          status="ok", source="Supplied lookup string",
                          why="Whole words only: loan, cash, credit, rupee, lend and their plural or -er / -ing forms, udhaar, karz."))
    level = Level.NO_WARNING_SIGNS if package_match else Level.CANT_JUDGE
    title = "No warning signs found" if package_match else advice.MISS
    ev = Evidence(id="apps.rbi_package" if package_match else "apps.catalog_miss",
                  module="apps", title=title,
                  effect=Effect.NEUTRAL if package_match else Effect.UNKNOWN,
                  tag="RBI package lookup" if package_match else "Catalog lookup",
                  source="Supplied RBI copy" if package_match else "Local catalog")
    evidence = [ev]
    if query.kind in ("name", "package", "play_store") and gambling.has_keywords(query.value):
        level = Level.SUSPICIOUS
        title = gambling.TITLE
        if package_match:
            ev.title = 'The package is listed in the supplied RBI copy.'
        evidence.insert(0, Evidence(id="apps.gambling_keywords", module="apps", title=title,
                                   detail=gambling.DETAIL, effect=Effect.CAUTION, tag="Gambling wording",
                                   source="Supplied lookup string"))
    reasons = [title]
    if query.kind in ("name", "package", "play_store") and piracy.has_wording(query.value):
        # A warning sign only: Can't judge or No warning signs become Suspicious, never higher on its own. D38 and D50 below may still raise.
        reasons = ([gambling.TITLE] if level == Level.SUSPICIOUS else []) + [piracy.TITLE]
        level = Level.SUSPICIOUS
        if package_match:
            ev.title = 'The package is listed in the supplied RBI copy.'
        evidence.insert(len(evidence) - 1, Evidence(id="apps.piracy_wording", module="apps", title=piracy.TITLE,
                                                    detail=piracy.DETAIL, effect=Effect.CAUTION, tag=piracy.TAG,
                                                    source="Supplied lookup string"))
    if lending_miss:
        # D38: a hard, raise-only flag like the link rules R1-R3. A listed package or name never reaches here, so the level is Can't judge
        # (or Suspicious, with gambling or modified-app wording) and only ever goes up.
        assert level in (Level.CANT_JUDGE, Level.SUSPICIOUS)
        level = Level.LIKELY_SCAM
        evidence.insert(0, Evidence(id="apps.rbi_unlisted_lending", module="apps", title=advice.RBI_UNLISTED_LENDING,
                                    detail=advice.RBI_UNLISTED_LENDING_DETAIL,
                                    effect=Effect.DANGER, tag="RBI directory", source=apk._rbi_source()))
        # The catalogue miss is not a reason here: the RBI line replaces it (and the wording reasons, if any, follow).
        reasons = [advice.RBI_UNLISTED_LENDING] + [r for r in reasons if r in (gambling.TITLE, piracy.TITLE)]
    # D50: the takedown list. A package entry raises to Likely scam unless RBI lists that package today (then it is a dated note); a name entry is
    # only ever a note. Placed after the RBI evidence, and a reason only when nothing else already explains a Likely scam.
    listed, reviewed = loan_blocklist.load()
    pkg_hit = name_hit = None
    if listed is not None:
        pkg_hit, name_hit = loan_blocklist.find(query.kind, query.value, apk.name_keys, listed)
    facts.append(Fact(key="takedown_list", label="Loan-app takedown list",
                      value="Named in a takedown direction" if pkg_hit or name_hit else "Not on the list",
                      effect=Effect.DANGER if pkg_hit and not package_match else Effect.CAUTION if pkg_hit or name_hit else Effect.NEUTRAL,
                      status="skipped" if listed is None else "failed" if loan_blocklist.stale(reviewed) else "ok",
                      source="Local takedown list unavailable" if listed is None else
                             f"Couldn't verify (list out of date, reviewed {reviewed})" if loan_blocklist.stale(reviewed) else
                             f"Local takedown list, reviewed {reviewed}"))
    hit = pkg_hit or name_hit
    if hit:
        sentence = loan_blocklist.describe(hit)
        if pkg_hit and not package_match:
            evidence.append(Evidence(id="apps.takedown_package", module="apps", title=sentence, detail=hit.note, effect=Effect.DANGER,
                                     tag="Takedown list", source=hit.url))
            if level != Level.LIKELY_SCAM:
                level, reasons = Level.LIKELY_SCAM, [sentence] + [r for r in reasons if r != advice.MISS]
        else:
            qualifier = ("RBI's directory lists this package today, so the older takedown is shown as a note." if pkg_hit else
                         "Only the name matched. Other apps can use the same name, so this is not a match on the app itself.")
            evidence.append(Evidence(id="apps.takedown_note", module="apps", title=sentence, detail=qualifier + " " + hit.note,
                                     effect=Effect.NEUTRAL if pkg_hit else Effect.CAUTION, tag="Takedown list", source=hit.url))
    guidance = advice.advice_for(level)
    if lending_miss:
        guidance = [advice.RBI_UNLISTED_ADVICE] + guidance
    if name_match:
        guidance += [advice.RBI_PUBLISHER, advice.RBI_PACKAGE_HINT]
    return Report(module="apps", input="app", level=level,
                  evidence=evidence, reasons=reasons, advice=guidance,
                  details=Details(kind="app", title="App lookup", facts=facts, note=advice.LOOKUP_LIMITATION))


def payment_answers(level, deposit_to_play=None, advance_fee=None):
    """Each affirmative optional answer raises the combined level once, capped."""
    evidence = []
    for value, key, title, detail in (
        (deposit_to_play, "deposit_answer", "Your answer says money was requested to play, earn or withdraw.",
         "A deposit request before playing, earning or withdrawing is an additional warning sign, not proof of fraud."),
        (advance_fee, "advance_fee_answer", "Your answer says an advance or processing fee was requested before a loan.",
         "A fee request before receiving a loan is an additional warning sign, not proof of fraud."),
    ):
        if value == "yes":
            level = Level.LIKELY_SCAM if level in (Level.SUSPICIOUS, Level.LIKELY_SCAM) else Level.SUSPICIOUS
            evidence.append(_evidence(key, title, Effect.DANGER if level == Level.LIKELY_SCAM else Effect.CAUTION,
                                      "Payment request", detail))
    return level, evidence


def context_evidence(answers: Answers):
    """Fixed observations from the purpose, delivery and filename fields."""
    ev = []
    if answers.context in PRETEXTS:
        ev.append(_evidence("ap11_context", "Your answer describes an invitation, bill, KYC update, parcel or reward offered as an app file.",
                            Effect.DANGER, "App-file pretext", "This supplied purpose matches a known app-file scam pretext; no file contents were examined."))
    if answers.delivery_source in MESSAGE_SOURCES:
        title = ("Your answer says the app file came through Telegram outside the Play Store."
                 if answers.delivery_source == "telegram" else
                 "Your answer says the app file came through a message, WhatsApp or a link outside the Play Store.")
        ev.append(_evidence("delivery", title, Effect.CAUTION, "File delivery"))
    if filename_cues(answers.file_name):
        ev.append(_evidence("ap11_filename", "The supplied filename contains a whole-word cue used in app-file scam pretexts.",
                            Effect.CAUTION, "Filename cue", "A filename is only a warning sign; it does not establish what a file contains."))
    return ev


def loan_access_evidence(effect):
    return _evidence("loan_answer", "Your answer says personal-data access was requested before loan approval.",
                     effect, "Loan access request",
                     "Requiring contacts, SMS or photos before loan approval is an additional warning sign.")


def unknown_source_evidence():
    return _evidence("source_unknown", advice.UNKNOWN_SOURCE, Effect.UNKNOWN, "Unknown source")


def questionnaire(delivery_source, context, file_name=None, loan_access=None, deposit_to_play=None, advance_fee=None) -> Report:
    try:
        answers = Answers(delivery_source=delivery_source, context=context, file_name=file_name,
                          loan_access=loan_access, deposit_to_play=deposit_to_play, advance_fee=advance_fee)
    except ValidationError:
        raise AppInputError() from None
    ev = context_evidence(answers)
    level = Level.NO_WARNING_SIGNS
    if any(e.effect == Effect.DANGER for e in ev):
        level = Level.LIKELY_SCAM
    elif ev:
        level = Level.SUSPICIOUS
    if answers.loan_access == "yes":
        if level != Level.LIKELY_SCAM:
            level = Level.LIKELY_SCAM if level == Level.SUSPICIOUS else Level.SUSPICIOUS
        ev.append(loan_access_evidence(Effect.CAUTION))
    level, extra = payment_answers(level, answers.deposit_to_play, answers.advance_fee)
    ev.extend(extra)
    if level == Level.NO_WARNING_SIGNS:
        ev.append(_evidence("answers_only", advice.NO_FINDINGS, Effect.NEUTRAL, "Supplied answers"))
    if answers.delivery_source == "unknown":
        ev.append(unknown_source_evidence())
    return Report(module="apps", input="apk", level=level, evidence=ev,
                  reasons=[e.title for e in ev[:3]], advice=advice.advice_for(level),
                  details=Details(kind="app", title="App questionnaire", note=advice.LIMITATION))
