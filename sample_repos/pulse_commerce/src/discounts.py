"""Discount rules engine for Pulse Commerce (Sample Repository)."""

from dataclasses import dataclass
from decimal import Decimal


@dataclass
class PromoCode:
    code: str
    percent_off: Decimal
    min_subtotal: Decimal = Decimal("0")


ACTIVE_PROMOS: dict[str, PromoCode] = {
    "WELCOME10": PromoCode(code="WELCOME10", percent_off=Decimal("0.10")),
    "VIP20": PromoCode(code="VIP20", percent_off=Decimal("0.20"), min_subtotal=Decimal("100.00")),
}


def apply_discount(subtotal: Decimal, promo_code: str | None) -> Decimal:
    """Apply an active promotional discount if eligible."""
    if not promo_code:
        return Decimal("0.00")
    promo = ACTIVE_PROMOS.get(promo_code.upper())
    if not promo or subtotal < promo.min_subtotal:
        return Decimal("0.00")
    return (subtotal * promo.percent_off).quantize(Decimal("0.01"))
