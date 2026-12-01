"""Order analytics tracker (intentionally lacks direct tests to demonstrate coverage gap detection)."""

from decimal import Decimal
from src.pricing import PriceBreakdown


def record_checkout_metrics(order_id: str, breakdown: PriceBreakdown, region: str) -> dict[str, str]:
    """Emit structured checkout analytics payload."""
    margin_ratio = (
        (breakdown.total - breakdown.tax) / breakdown.total
        if breakdown.total > Decimal("0")
        else Decimal("0")
    )
    return {
        "order_id": order_id,
        "region": region,
        "total": str(breakdown.total),
        "margin_ratio": f"{margin_ratio:.2f}",
    }
