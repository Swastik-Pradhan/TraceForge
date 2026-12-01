import { describe, it, expect } from "vitest";
import { renderCartSummary } from "../web/checkout_widget";

describe("checkout_widget", () => {
  it("renders formatted subtotal", () => {
    const out = renderCartSummary([{ sku: "A1", unitPrice: 20, quantity: 2 }]);
    expect(out).toContain("$40.00");
  });
});
