import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Product } from "@/api/hooks";
import { Simulator } from "./Simulator";

const product = {
  id: "p1", sku: "IP15-128", title: "iPhone 15", our_price: "40000.00", cost_price: "34000.00",
  min_margin_pct: "10.00", currency: "UAH",
  listings: [
    { id: "l1", is_active: true, last_in_stock: true, last_price: "39500.00" },
    { id: "l2", is_active: true, last_in_stock: true, last_price: "41000.00" },
  ],
} as unknown as Product;

const wrap = () => render(<QueryClientProvider client={new QueryClient()}><Simulator product={product} /></QueryClientProvider>);

describe("Simulator", () => {
  it("starts from the current price and margin", () => {
    wrap();
    // (40000 - 34000) / 40000 = 15 %
    expect(screen.getByText("15.0%")).toBeInTheDocument();
  });

  it("recalculates margin when the price slider moves", () => {
    wrap();
    const [price] = screen.getAllByRole("slider");
    fireEvent.change(price!, { target: { value: "36000" } });
    // (36000 - 34000) / 36000 = 5.6 %
    expect(screen.getByText("5.6%")).toBeInTheDocument();
  });
});
