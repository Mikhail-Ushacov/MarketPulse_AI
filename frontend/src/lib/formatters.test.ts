import { describe, expect, it } from "vitest";
import { formatMoney, formatPctDelta } from "@/lib/formatters";

describe("formatters", () => {
  it("formats prices and handles nulls safely", () => {
    expect(formatMoney(null)).toBe("—");
    expect(formatMoney("4290.50", "UAH")).toContain("UAH");
  });

  it("formats signed percentage deltas", () => {
    expect(formatPctDelta(-12.345)).toBe("-12.35%");
    expect(formatPctDelta(5.1)).toBe("+5.10%");
    expect(formatPctDelta(undefined)).toBe("—");
  });
});