import { describe, expect, it } from "vitest";
import { getPromptsForSpeakerAndBlock } from "./prompts";

describe("demo speakers", () => {
  it.each(["SPK_DEMO_001", "SPK_DEMO_002"])("%s has six full blocks with two prompts per category", (speakerId) => {
    const seen = new Set<string>();
    for (let block = 1; block <= 6; block++) {
      const prompts = getPromptsForSpeakerAndBlock(speakerId, block);
      expect(prompts).toHaveLength(10);
      expect(prompts.every((p) => p.promptId.startsWith("DEMO_"))).toBe(true);
      const perCategory = new Map<string, number>();
      for (const p of prompts) perCategory.set(p.category, (perCategory.get(p.category) ?? 0) + 1);
      expect([...perCategory.values()]).toEqual([2, 2, 2, 2, 2]);
      prompts.forEach((p) => seen.add(p.promptId));
    }
    expect(seen.size).toBe(60);
  });
});
