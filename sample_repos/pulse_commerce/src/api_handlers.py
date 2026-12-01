"""HTTP API endpoint handlers for checkout (Sample Repository)."""

from decimal import Decimal
from src.checkout_service import CheckoutService
from src.pricing import LineItem


def handle_checkout_request(payload: dict) -> dict[str, object]:
    """Validate incoming checkout payload and delegate to CheckoutService."""
    items = [
        LineItem(
            sku=str(item["sku"]),
            unit_price=Decimal(str(item["unit_price"])),
            quantity=int(item["quantity"]),
        )
        for item in payload.get("items", [])
    ]
    service = CheckoutService()
    return service.process_checkout(
        order_id=str(payload["order_id"]),
        items=items,
        region=str(payload.get("region", "US-CA")),
        promo_code=payload.get("promo_code"),
    )
