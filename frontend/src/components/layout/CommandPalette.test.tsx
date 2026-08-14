import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router-dom";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { CommandPalette } from "@/components/layout/CommandPalette";

vi.mock("@/api/hooks", () => ({
  useProducts: () => ({ data: { results: [{ id: "p1", sku: "IP15-128", title: "iPhone 15 128GB" }] } }),
  useIncidents: () => ({ data: { results: [] } }),
  useLaunchBatch: () => ({ mutate: vi.fn() }),
}));

// cmdk measures and scrolls items; jsdom implements neither.
beforeAll(() => {
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
  Element.prototype.scrollIntoView = vi.fn();
});

function Where() {
  return <output data-testid="where">{useLocation().pathname}</output>;
}

function setup() {
  const onOpenChange = vi.fn();
  render(
    <MemoryRouter>
      <CommandPalette open onOpenChange={onOpenChange} />
      <Where />
    </MemoryRouter>,
  );
  return { onOpenChange, user: userEvent.setup() };
}

describe("CommandPalette", () => {
  it("lists navigation entries and actions", () => {
    setup();
    expect(screen.getByText("Run batch scrape for all listings")).toBeInTheDocument();
    expect(screen.getByText("Toggle theme")).toBeInTheDocument();
  });

  it("navigates to a page and closes", async () => {
    const { user, onOpenChange } = setup();
    await user.click(screen.getByText("Products"));
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent("/products"));
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it("finds a SKU once two characters are typed", async () => {
    const { user } = setup();
    await user.type(screen.getByPlaceholderText(/Search SKUs/), "ip");
    expect(await screen.findByText("iPhone 15 128GB")).toBeInTheDocument();
  });
});
