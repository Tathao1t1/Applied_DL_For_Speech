import { describe, expect, it } from "vitest";
import { createSection5Metadata } from "./blockMetadata";
import { createSinglePromptBlock } from "./blockSchedule";
import { getPromptsForSpeakerAndBlock, type MasterCorpusScript } from "../data/prompts";

describe("Section 5 metadata generator", () => {
  it("formats metadata strictly matching docs/research_context.md Section 5 schema", () => {
    const prompts = getPromptsForSpeakerAndBlock("SPK_001", 1);
    expect(prompts).toHaveLength(10);

    const block = createSinglePromptBlock(prompts, 1);
    const metadata = createSection5Metadata(
      { speakerId: "SPK_001", gender: "F", educationLevel: "HIGH_SCHOOL", grade: 10, region: "North", blockId: 1 },
      block,
      48000
    );

    expect(metadata.speaker_id).toBe("SPK_001");
    expect(metadata.block_id).toBe(1);
    expect(metadata.gender).toBe("F");
    expect(metadata.education_level).toBe("HIGH_SCHOOL");
    expect(metadata.grade).toBe(10);
    expect(metadata.region).toBe("North");
    expect(metadata.native_sample_rate).toBe(48000);
    expect(metadata.prompts).toHaveLength(10);

    expect(metadata.prompts[0]).toEqual({
      prompt_id: prompts[0]!.promptId,
      text: prompts[0]!.text,
      start_ms: 0,
      end_ms: 10000
    });

    expect(metadata.prompts[9]).toEqual({
      prompt_id: prompts[9]!.promptId,
      text: prompts[9]!.text,
      start_ms: 90000,
      end_ms: 100000
    });
  });

  it("loads speaker-specific prompts from MasterCorpusScript when provided", () => {
    const mockCorpus: MasterCorpusScript = {
      speakers: {
        SPK_042: {
          blocks: [
            {
              block_id: 1,
              prompts: Array.from({ length: 10 }, (_, i) => ({
                prompt_id: `P_${i + 100}`,
                category: "Dental_Fricatives",
                target_word: "think",
                text: `Sentence ${i + 1} with think.`
              }))
            }
          ]
        }
      }
    };

    const prompts = getPromptsForSpeakerAndBlock("SPK_042", 1, mockCorpus);
    expect(prompts).toHaveLength(10);
    expect(prompts[0]!.promptId).toBe("P_100");
    expect(prompts[0]!.text).toBe("Sentence 1 with think.");
  });
});
