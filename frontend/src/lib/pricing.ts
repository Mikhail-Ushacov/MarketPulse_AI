import { num } from "@/lib/utils";

export interface PricePoint {
  ourPrice: number;
  cost: number;
  minMarginPct: number;
  competitorPrices: number[];
}

/** Lowest price at which the product still earns `minMarginPct` over cost. */
export function marginFloor(cost: number, minMarginPct: number): number {
  return round2(cost * (1 + minMarginPct / 100));
}

export function round2(value: number): number {
  return Math.round(value * 100) / 100;
}

export function marginPct(price: number, cost: number): number {
  return price > 0 ? ((price - cost) / price) * 100 : 0;
}

export function markupPct(price: number, cost: number): number {
  return cost > 0 ? ((price - cost) / cost) * 100 : 0;
}

export function cheapest(prices: (string | null | undefined)[]): number | null {
  const values = prices.map(num).filter((v): v is number => v !== null);
  return values.length ? Math.min(...values) : null;
}

/** Positive: we are more expensive than the cheapest competitor. */
export function gapPct(price: number, competitor: number | null): number | null {
  return competitor && competitor > 0 ? ((price - competitor) / competitor) * 100 : null;
}

export interface Simulation {
  margin: number;
  markup: number;
  floor: number;
  belowFloor: boolean;
  gap: number | null;
  rank: number;
  of: number;
  breakEven: number;
  unitProfit: number;
  /** Profit change versus today's price at the assumed price elasticity. */
  profitDeltaPct: number | null;
}

/**
 * What-if simulation. `elasticity` is an assumption supplied by the user (default -1.5 in the
 * UI): a 1% price rise reduces demand by `|elasticity|`%. Nothing here is learned from data.
 */
export function simulate(point: PricePoint, price: number, cost: number, minMargin: number, elasticity: number): Simulation {
  const prices = [...point.competitorPrices, price].sort((a, b) => a - b);
  const baseProfit = point.ourPrice - point.cost;
  const priceChange = point.ourPrice > 0 ? (price - point.ourPrice) / point.ourPrice : 0;
  const demand = Math.max(0, 1 + elasticity * priceChange);
  const profit = (price - cost) * demand;
  return {
    margin: marginPct(price, cost),
    markup: markupPct(price, cost),
    floor: marginFloor(cost, minMargin),
    belowFloor: price < marginFloor(cost, minMargin),
    gap: gapPct(price, point.competitorPrices.length ? Math.min(...point.competitorPrices) : null),
    rank: prices.indexOf(price) + 1,
    of: prices.length,
    breakEven: cost,
    unitProfit: price - cost,
    profitDeltaPct: baseProfit > 0 ? ((profit - baseProfit) / baseProfit) * 100 : null,
  };
}
