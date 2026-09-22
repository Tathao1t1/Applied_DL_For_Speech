import { describe, expect, it } from "vitest";
import { PROMPTS } from "../data/prompts";
import { createPromptBlocks, positionAt } from "./blockSchedule";

describe("autonomous block schedule", () => {
  it("builds six exact 10-prompt blocks with contiguous 10-second windows", () => {
    const blocks = createPromptBlocks(PROMPTS);
    expect(blocks).toHaveLength(6);
    for (const block of blocks) {
      expect(block.prompts).toHaveLength(10);
      expect(block.windows).toHaveLength(10);
      block.windows.forEach((window, index) => {
        expect(window.start_ms).toBe(index * 10_000);
        expect(window.read_end_ms).toBe(index * 10_000 + 7_000);
        expect(window.end_ms).toBe((index + 1) * 10_000);
      });
    }
  });

  it("snaps from READ to REST and then to the next sentence", () => {
    expect(positionAt(0)).toMatchObject({ phase: "READ", promptIndex: 0 });
    expect(positionAt(6_999)).toMatchObject({ phase: "READ", promptIndex: 0 });
    expect(positionAt(7_000)).toMatchObject({ phase: "REST", promptIndex: 0 });
    expect(positionAt(9_999)).toMatchObject({ phase: "REST", promptIndex: 0 });
    expect(positionAt(10_000)).toMatchObject({ phase: "READ", promptIndex: 1, elapsedInPhaseMs: 0 });
    expect(positionAt(100_000)).toMatchObject({ phase: "COMPLETE", promptIndex: 9 });
  });
});
