// TypeScript client helper for Pulse Commerce (Sample Repository)

export interface CartLineItem {
  sku: string;
  unitPrice: number;
  quantity: number;
}

export function formatCurrency(amount: number, currency = "USD"): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency,
  }).format(amount);
}

export function estimateCartSubtotal(items: CartLineItem[]): number {
  return items.reduce((sum, item) => sum + item.unitPrice * item.quantity, 0);
}
