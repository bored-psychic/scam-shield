"""Formal App-specific copy. Shared message/link advice is untouched."""
from shield.contracts import Level

MISS = "Not in our list yet"
NO_FINDINGS = "The supplied answers triggered no warning signs. This result applies only to those answers."
UNKNOWN_SOURCE = "The delivery source is unknown. Neither the source nor the app has been verified."
LIMITATION = "No file was analysed. This check uses only the supplied answers and optional filename. It does not verify the app, package, manifest or certificate."
LOOKUP_LIMITATION = "Only the supplied lookup string was checked against the local app list and any readable supplied RBI copy. No file was analysed. Names can be copied. The app has not been verified."
RBI_RECOGNISED = "Recognised: listed in RBI's directory of lending apps deployed by regulated entities."
RBI_MISSING = "Not found in the supplied RBI copy. RBI's directory lists digital lending apps only; an unlisted loan app is a major warning sign."
# D38: a lending-word lookup string whose package and name (and brand) are all absent from the export. The decision's reason line is
# these two sentences; Evidence.title is capped at 120 characters, so the first is the reason (and the evidence title) and the second its
# detail, which the result page shows under it.
RBI_UNLISTED_LENDING = "Not found in RBI's directory of digital lending apps."
RBI_UNLISTED_LENDING_DETAIL = "RBI asks borrowers to check this directory before using a loan app; an unlisted loan app is a major warning sign."
RBI_UNLISTED_ADVICE = ("Do not borrow through this app, or share documents, contacts or photos with it, "
                       "unless you find it in RBI's directory of digital lending apps.")
RBI_UNCHECKED = "RBI list not checked"
RBI_PUBLISHER = "Confirm that the publisher name on the Play Store matches the lender before installing."
RBI_PACKAGE_HINT = "Entering the package name gives a stronger check than the app name alone."
INSTALL = "Install apps only from the Play Store, and check the publisher name before installation."
WARNING = "Do not install a file received through a message or an unfamiliar link."
RECOVERY = "If you installed an unexpected app and shared payment details, disconnect from the internet, contact your bank and call 1930."


def advice_for(level: Level) -> list[str]:
    return [INSTALL] + ([WARNING, RECOVERY] if level in (Level.SUSPICIOUS, Level.LIKELY_SCAM) else [])
