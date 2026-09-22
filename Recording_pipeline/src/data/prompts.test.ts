import { describe, expect, it } from "vitest";
import { PROMPTS } from "./prompts";

describe("IRB reference prompt inventory", () => {
  it("contains six categories with ten unique, backend-safe prompts each", () => {
    expect(PROMPTS).toHaveLength(60);
    expect(new Set(PROMPTS.map((prompt) => prompt.promptId)).size).toBe(60);
    expect(new Set(PROMPTS.map((prompt) => prompt.category)).size).toBe(6);
    expect(PROMPTS.every((prompt) => /^[A-Z0-9_]{3,64}$/.test(prompt.promptId))).toBe(true);
  });
});
