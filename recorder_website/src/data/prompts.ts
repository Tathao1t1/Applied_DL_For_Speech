import promptRegistry from "../../../alignment_and_dataset/config/prompt_registry.reference.json";

export interface Prompt {
  promptId: string;
  category: string;
  targetWord?: string;
  difficultyLevel?: "A1-B1" | "B2-C1";
  text: string;
}

export interface MasterCorpusPrompt {
  prompt_id: string;
  category: string;
  target_word?: string;
  difficulty_level?: "A1-B1" | "B2-C1";
  text: string;
}

export interface MasterCorpusBlock {
  block_id: number;
  prompts: MasterCorpusPrompt[];
}

export interface MasterCorpusSpeaker {
  blocks: MasterCorpusBlock[];
}

export interface MasterCorpusScript {
  speakers: Record<string, MasterCorpusSpeaker>;
}

export const PROMPT_REGISTRY_VERSION = promptRegistry.registry_version;
export const PROMPT_SOURCE_SHA256 = promptRegistry.source_sha256;

export const PROMPTS: readonly Prompt[] = promptRegistry.prompts.map((prompt) => ({
  promptId: prompt.prompt_id,
  category: prompt.category,
  text: prompt.canonical_text
}));

import masterCorpusData from "./master_corpus_script.json";

export const MASTER_CORPUS: MasterCorpusScript = masterCorpusData as unknown as MasterCorpusScript;

/**
 * Resolves prompts for a given speaker and block (1-indexed).
 * If a master corpus script is provided and contains the speaker/block, it will use that.
 * Otherwise, it falls back to slicing the reference prompt registry.
 */
export function getPromptsForSpeakerAndBlock(
  speakerId: string,
  blockId: number,
  corpusScript: MasterCorpusScript | null = MASTER_CORPUS
): readonly Prompt[] {
  if (corpusScript?.speakers?.[speakerId]) {
    const blockData = corpusScript.speakers[speakerId].blocks.find((b) => b.block_id === blockId);
    if (blockData && blockData.prompts.length === 10) {
      return blockData.prompts.map((p) => ({
        promptId: p.prompt_id,
        category: p.category,
        targetWord: p.target_word,
        difficultyLevel: p.difficulty_level,
        text: p.text
      }));
    }
  }

  // Fallback to default 60-prompt reference registry (10 prompts per block)
  const offset = Math.max(0, (blockId - 1) * 10);
  const slice = PROMPTS.slice(offset, offset + 10);
  if (slice.length === 10) return slice;
  return PROMPTS.slice(0, 10);
}
