// Checkout widget calling cart_utils (Sample Repository)

import { CartLineItem, estimateCartSubtotal, formatCurrency } from "./cart_utils";

export function renderCartSummary(items: CartLineItem[]): string {
  const subtotal = estimateCartSubtotal(items);
  return `Subtotal: ${formatCurrency(subtotal)}`;
}
