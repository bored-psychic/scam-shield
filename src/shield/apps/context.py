"""Bounded questionnaire answers and AP11 filename tokens."""
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictStr

DeliverySource = Literal["play_store", "message", "whatsapp", "telegram", "external_link", "website", "unknown"]
AppContext = Literal["invite", "bill", "kyc", "parcel", "reward", "job", "other", "website", "unknown"]
LoanAccess = Literal["yes", "no", "not_sure"]
FileName = Annotated[StrictStr, Field(max_length=255)]
INVALID_APP_FIELDS = "Check the App fields and complete both questionnaire answers."
INVALID_LOOKUP = "Enter an app name, package name or Play Store link (at most 512 characters)."


class AppInputError(ValueError):
    """A fixed error; submitted input must never be attached."""
    def __init__(self):
        super().__init__(INVALID_APP_FIELDS)


class Answers(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    delivery_source: DeliverySource
    context: AppContext
    file_name: FileName | None = None
    loan_access: LoanAccess | None = None
    deposit_to_play: LoanAccess | None = None
    advance_fee: LoanAccess | None = None
    hash_lookup: StrictBool = False


PRETEXTS = frozenset(("invite", "bill", "kyc", "parcel", "reward"))
MESSAGE_SOURCES = frozenset(("message", "whatsapp", "telegram", "external_link"))
FILENAME_CUES = frozenset(("invite", "invitation", "wedding", "shaadi", "card", "bill", "challan", "rto", "kyc",
                           "courier", "parcel", "delivery", "reward", "points", "cashback", "refund", "pmkisan", "aadhaar"))


def filename_cues(file_name: str | None) -> frozenset[str]:
    if not file_name:
        return frozenset()
    stem = file_name.replace("\\", "/").rsplit("/", 1)[-1]
    if "." in stem:
        stem = stem.rsplit(".", 1)[0]
    tokens, token = [], ""
    for i, char in enumerate(stem):
        if not char.isalnum():
            if token:
                tokens.append(token.lower())
                token = ""
            continue
        if token:
            prev = token[-1]
            following = stem[i + 1:i + 2]
            if ((prev.isalpha() and char.isdigit()) or (prev.isdigit() and char.isalpha())
                    or (prev.islower() and char.isupper())
                    or (prev.isupper() and char.isupper() and following.islower())):
                tokens.append(token.lower())
                token = ""
        token += char
    if token:
        tokens.append(token.lower())
    return frozenset(tokens) & FILENAME_CUES
