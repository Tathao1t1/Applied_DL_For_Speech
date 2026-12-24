import { AUDIO_CONFIG } from "../config/audioConfig";
import type { Prompt } from "../data/prompts";

export interface PromptWindow {
  prompt_id: string;
  start_ms: number;
  read_end_ms: number;
  end_ms: number;
}

export interface PromptBlock {
  blockId: string;
  blockIndex: number;
  prompts: readonly Prompt[];
  windows: readonly PromptWindow[];
}

export type TeleprompterPhase = "READ" | "REST" | "COMPLETE";

export interface TeleprompterPosition {
  phase: TeleprompterPhase;
  promptIndex: number;
  elapsedInPhaseMs: number;
  phaseDurationMs: number;
  progress: number;
}

const WINDOW_MS = AUDIO_CONFIG.promptWindowSeconds * 1_000;
const READ_MS = AUDIO_CONFIG.readPhaseSeconds * 1_000;
const BLOCK_MS = AUDIO_CONFIG.blockRecordingSeconds * 1_000;

export interface RecordedPromptWindow extends PromptWindow {
  actual_start_ms?: number;
  actual_end_ms?: number;
}

export function createSinglePromptBlock(prompts: readonly Prompt[], blockIndex: number): PromptBlock {
  if (prompts.length !== AUDIO_CONFIG.promptsPerBlock) {
    throw new Error(`Block must contain exactly ${AUDIO_CONFIG.promptsPerBlock} prompts.`);
  }
  return {
    blockId: `BLK_${String(blockIndex).padStart(3, "0")}`,
    blockIndex,
    prompts,
    windows: prompts.map((prompt, index) => ({
      prompt_id: prompt.promptId,
      start_ms: index * WINDOW_MS,
      read_end_ms: index * WINDOW_MS + READ_MS,
      end_ms: (index + 1) * WINDOW_MS
    }))
  };
}

export function createPromptBlocks(prompts: readonly Prompt[]): readonly PromptBlock[] {
  if (prompts.length === 0 || prompts.length % AUDIO_CONFIG.promptsPerBlock !== 0) {
    throw new Error(`Prompt inventory must contain complete blocks of ${AUDIO_CONFIG.promptsPerBlock}.`);
  }
  const blocks: PromptBlock[] = [];
  for (let offset = 0; offset < prompts.length; offset += AUDIO_CONFIG.promptsPerBlock) {
    const blockPrompts = prompts.slice(offset, offset + AUDIO_CONFIG.promptsPerBlock);
    const blockIndex = offset / AUDIO_CONFIG.promptsPerBlock + 1;
    blocks.push(createSinglePromptBlock(blockPrompts, blockIndex));
  }
  return blocks;
}

export function positionAt(elapsedMs: number): TeleprompterPosition {
  const bounded = Math.max(0, elapsedMs);
  if (bounded >= BLOCK_MS) {
    return {
      phase: "COMPLETE",
      promptIndex: AUDIO_CONFIG.promptsPerBlock - 1,
      elapsedInPhaseMs: 0,
      phaseDurationMs: 0,
      progress: 1
    };
  }
  const promptIndex = Math.floor(bounded / WINDOW_MS);
  const elapsedInWindow = bounded - promptIndex * WINDOW_MS;
  const phase = elapsedInWindow < READ_MS ? "READ" : "REST";
  const elapsedInPhaseMs = phase === "READ" ? elapsedInWindow : elapsedInWindow - READ_MS;
  const phaseDurationMs = (phase === "READ"
    ? AUDIO_CONFIG.readPhaseSeconds
    : AUDIO_CONFIG.restPhaseSeconds) * 1_000;
  return {
    phase,
    promptIndex,
    elapsedInPhaseMs,
    phaseDurationMs,
    progress: Math.min(1, elapsedInPhaseMs / phaseDurationMs)
  };
}

export const BLOCK_DURATION_MS = BLOCK_MS;
