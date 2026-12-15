"""Payments checker (docs/plans/multi_input.md section 3, W3): UPI ID and payment-request rules, offline, schema-6 Reports. See CLAUDE.md in this folder."""
from shield.transactions.check import check, check_text, payment_proof
from shield.transactions.models import PaymentInput, PaymentInputError

__all__ = ["check", "check_text", "payment_proof", "PaymentInput", "PaymentInputError"]
