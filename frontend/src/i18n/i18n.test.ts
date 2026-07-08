import { describe, expect, it } from "vitest";
import en from "./en.json";
import uk from "./uk.json";

const placeholders = (s: string) => (s.match(/{{\w+}}/g) ?? []).sort().join();

describe("translations", () => {
  it("has a Ukrainian string for every English key", () => {
    const missing = Object.keys(en).filter((k) => !(k in uk));
    expect(missing).toEqual([]);
  });

  it("has no orphaned Ukrainian keys", () => {
    expect(Object.keys(uk).filter((k) => !(k in en))).toEqual([]);
  });

  it("keeps interpolation placeholders identical", () => {
    const bad = Object.entries(en).filter(([k, v]) => placeholders(v) !== placeholders((uk as Record<string, string>)[k] ?? ""));
    expect(bad.map(([k]) => k)).toEqual([]);
  });
});
