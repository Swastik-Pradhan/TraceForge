"""Checkout service orchestrating pricing, analytics, and confirmation."""

from src.analytics import record_checkout_metrics
from src.pricing import LineItem, PriceBreakdown, PricingEngine


class CheckoutService:
    """Handles order validation, pricing calculation, and event emission."""

    def __init__(self) -> None:
        self.engine = PricingEngine()

    def process_checkout(
        self,
        order_id: str,
        items: list[LineItem],
        region: str,
        promo_code: str | None = None,
    ) -> dict[str, object]:
        breakdown: PriceBreakdown = self.engine.calculate_total(
            items=items,
            region=region,
            promo_code=promo_code,
        )
        metrics = record_checkout_metrics(order_id, breakdown, region)
        return {
            "order_id": order_id,
            "status": "confirmed",
            "total": str(breakdown.total),
            "tax": str(breakdown.tax),
            "discount": str(breakdown.discount),
            "analytics": metrics,
        }
