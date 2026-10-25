import { describe, expect, it } from "vitest";
import { getPromptsForSpeakerAndBlock, MASTER_CORPUS, PROMPTS } from "./prompts";

describe("IRB reference prompt inventory", () => {
  it("contains six categories with ten unique, backend-safe prompts each", () => {
    expect(PROMPTS).toHaveLength(60);
    expect(new Set(PROMPTS.map((prompt) => prompt.promptId)).size).toBe(60);
    expect(new Set(PROMPTS.map((prompt) => prompt.category)).size).toBe(6);
    expect(PROMPTS.every((prompt) => /^[A-Z0-9_]{3,64}$/.test(prompt.promptId))).toBe(true);
  });
});

describe("Master corpus v2 script and demo speakers", () => {
  it("contains 52 registered speakers including two demo speakers", () => {
    const speakerIds = Object.keys(MASTER_CORPUS.speakers);
    expect(speakerIds).toHaveLength(52);
    expect(speakerIds).toContain("SPK_DEMO_001");
    expect(speakerIds).toContain("SPK_DEMO_002");
    expect(speakerIds).toContain("SPK_001");
    expect(speakerIds).toContain("SPK_PILOT_001");
  });

  it("loads 10 prompts per block for SPK_DEMO_001 with DEMO_ prompt IDs", () => {
    for (let block = 1; block <= 6; block++) {
      const prompts = getPromptsForSpeakerAndBlock("SPK_DEMO_001", block);
      expect(prompts).toHaveLength(10);
      expect(prompts.every((p) => p.promptId.startsWith("DEMO_"))).toBe(true);
      expect(prompts.every((p) => p.text.length > 10)).toBe(true);
    }
  });

  it("loads 10 prompts per block for SPK_DEMO_002 with DEMO_ prompt IDs", () => {
    for (let block = 1; block <= 6; block++) {
      const prompts = getPromptsForSpeakerAndBlock("SPK_DEMO_002", block);
      expect(prompts).toHaveLength(10);
      expect(prompts.every((p) => p.promptId.startsWith("DEMO_"))).toBe(true);
    }
  });

  it("loads v2 pronunciation script for participant SPK_001", () => {
    const b1Prompts = getPromptsForSpeakerAndBlock("SPK_001", 1);
    expect(b1Prompts).toHaveLength(10);
    // V2 first sentence: "He hurt his leg in the football match yesterday afternoon."
    expect(b1Prompts[0]!.text).toContain("leg");
  });
});
