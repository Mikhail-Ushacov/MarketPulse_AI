import { describe, expect, it } from "vitest";
import { cheapest, gapPct, marginFloor, marginPct, simulate } from "@/lib/pricing";

const point = { ourPrice: 1000, cost: 800, minMarginPct: 10, competitorPrices: [950, 1100] };

describe("pricing helpers", () => {
  it("computes the margin floor like the backend", () => {
    expect(marginFloor(800, 10)).toBe(880);
  });

  it("separates margin from markup", () => {
    expect(marginPct(1000, 800)).toBeCloseTo(20);
    expect(simulate(point, 1000, 800, 10, -1.5).markup).toBeCloseTo(25);
  });

  it("finds the cheapest competitor and the gap to it", () => {
    expect(cheapest(["950.00", null, "1100"])).toBe(950);
    expect(gapPct(1000, 950)).toBeCloseTo(5.263, 2);
    expect(gapPct(1000, null)).toBeNull();
  });

  it("ranks our price among competitors and flags a price below the floor", () => {
    const cheap = simulate(point, 870, 800, 10, -1.5);
    expect(cheap.rank).toBe(1);
    expect(cheap.belowFloor).toBe(true);
    expect(simulate(point, 1050, 800, 10, -1.5).rank).toBe(2);
  });

  it("applies the stated elasticity to profit", () => {
    // +10% price, elasticity -1.5 => demand x0.85; unit profit 300 vs 200 => +27.5%.
    const result = simulate(point, 1100, 800, 10, -1.5);
    expect(result.profitDeltaPct).toBeCloseTo(27.5, 1);
  });
});
