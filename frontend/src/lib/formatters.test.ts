import { describe, expect, it } from "vitest";
import { formatDuration, formatMoney, formatPctDelta } from "@/lib/formatters";

describe("formatters", () => {
  it("formats money with the hryvnia sign and two decimals", () => {
    expect(formatMoney("1299.5")).toMatch(/1.299,50 ₴|1,299\.50 ₴/);
    expect(formatMoney(null)).toBe("—");
    expect(formatMoney("abc")).toBe("—");
  });

  it("signs percentage deltas", () => {
    expect(formatPctDelta(5.123)).toBe("+5.12%");
    expect(formatPctDelta("-3")).toBe("-3.00%");
    expect(formatPctDelta(undefined)).toBe("—");
  });

  it("switches between ms and seconds", () => {
    expect(formatDuration(850)).toBe("850 ms");
    expect(formatDuration(2400)).toBe("2.4 s");
  });
});
