import { describe, expect, it } from "vitest";
import { NEXT_STATUSES } from "./IncidentSheet";

describe("incident transitions", () => {
  it("mirrors the backend state machine", () => {
    expect(NEXT_STATUSES.NEW).toEqual(["INVESTIGATING", "ACTION_TAKEN", "DISMISSED"]);
    expect(NEXT_STATUSES.ACTION_TAKEN).toEqual(["INVESTIGATING"]);
  });

  it("never allows a status to move to itself", () => {
    for (const [from, targets] of Object.entries(NEXT_STATUSES)) expect(targets).not.toContain(from);
  });

  it("lets every closed status be reopened", () => {
    expect(NEXT_STATUSES.DISMISSED).toContain("INVESTIGATING");
  });
});
