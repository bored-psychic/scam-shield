"""The input of the payments checker: a validated bundle of the details of one UPI payment or payment request.

Every field is optional on its own; `check()` decides what it can say from what was given. Validation here is only about size and type (so a hostile
or accidental megabyte cannot reach the rules). Whether the UPI ID is well formed is NOT a validation error: a malformed ID is a normal input and gets a
Report ("This does not look like a UPI ID"), because a person who mistypes an ID must still be told so.

Privacy: a validation failure raises PaymentInputError with a fixed sentence. The offending value (a UPI ID, a name, a note) is never put into an exception
message or a log line: pydantic's own error text echoes the input, so build() catches it and drops it (`from None`).
"""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

MAX_ID_FIELD = 2000     # a UPI ID is at most 97 characters; a longer field is read as "malformed", not refused, so it still gets an answer
MAX_NAME = 120
MAX_NOTE = 500
MAX_AMOUNT = 32
MAX_TEXT = 5000         # a pasted payment request is a few lines


class PaymentInputError(ValueError):
    """The payment details were too long or of the wrong type. The message is fixed; it never contains what was sent."""


class PaymentInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    upi_id: str | None = Field(default=None, max_length=MAX_ID_FIELD)      # "name@handle" as typed
    payee_name: str | None = Field(default=None, max_length=MAX_NAME)      # the name shown with the request; whoever wrote it typed it, it is not verified
    note: str | None = Field(default=None, max_length=MAX_NOTE)            # the remark that came with the payment or request
    amount: str | None = Field(default=None, max_length=MAX_AMOUNT)        # as typed ("500", "Rs 5,000"); a number is accepted and written out
    request_kind: Literal["pay", "collect"] | None = None                  # "pay": the user is sending money; "collect": someone is asking the user for money
    text: str | None = Field(default=None, max_length=MAX_TEXT)            # the pasted request text, if the details were not typed field by field
    started: bool | None = None                                            # "Did you start this payment?": True / False / None (not sure or not asked)

    @field_validator("upi_id", "payee_name", "note", "amount", "text", mode="before")
    @classmethod
    def _text_fields(cls, v):
        if v is None:
            return None
        if isinstance(v, bool):
            raise ValueError("not text")
        if isinstance(v, (int, float)):
            v = repr(v) if isinstance(v, float) else str(v)
        if not isinstance(v, str):
            raise ValueError("not text")
        return v if v.strip() else None   # blank means "not given"; anything else is kept character for character (spans count from its first character)

    @classmethod
    def build(cls, **fields) -> "PaymentInput":
        """Validate and build, or raise PaymentInputError with a fixed sentence (no input echoed)."""
        try:
            return cls(**fields)
        except ValidationError:
            raise PaymentInputError("The payment details are too long or are not in the expected form.") from None
