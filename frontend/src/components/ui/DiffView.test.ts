import { describe, expect, it } from "vitest";
import { parseUnifiedDiff } from "@/components/ui/DiffView";

const DIFF = `--- a.yaml (current)
+++ a.yaml (proposed)
@@ -3,4 +3,4 @@
 engine: HTTPX_BS4
 selectors:
-  price: ".old"
+  price: ".new"
   stock: ".stock"
`;

describe("parseUnifiedDiff", () => {
  it("pairs a replaced line and keeps context on both sides", () => {
    const rows = parseUnifiedDiff(DIFF);
    expect(rows.map((r) => r.kind)).toEqual(["same", "same", "change", "same"]);
    expect(rows[2]).toMatchObject({ left: '  price: ".old"', right: '  price: ".new"' });
  });

  it("marks pure additions and deletions", () => {
    const rows = parseUnifiedDiff("--- a\n+++ b\n@@ -1 +1,2 @@\n x\n+y\n");
    expect(rows[1]).toEqual({ left: null, right: "y", kind: "add" });
  });
});
