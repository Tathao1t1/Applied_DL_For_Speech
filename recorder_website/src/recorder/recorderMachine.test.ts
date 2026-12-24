import { describe, expect, it } from "vitest";
import { PROMPTS } from "../data/prompts";
import { initialRecorderContext, recorderReducer } from "./recorderMachine";

describe("recorder state machine", () => {
  it("rejects INIT → RECORDING", () => {
    const initial = initialRecorderContext(PROMPTS[0]!);
    expect(recorderReducer(initial, { type: "START_RECORDING" })).toBe(initial);
  });

  it("rejects review submission before playback is satisfied", () => {
    const review = { ...initialRecorderContext(PROMPTS[0]!), state: "REVIEW_GATE" as const };
    expect(recorderReducer(review, { type: "SUBMIT" })).toBe(review);
  });

  it("allows review submission after playback is satisfied", () => {
    const review = { ...initialRecorderContext(PROMPTS[0]!), state: "REVIEW_GATE" as const, playbackSatisfied: true };
    expect(recorderReducer(review, { type: "SUBMIT" }).state).toBe("UPLOADING");
  });

  it("keeps technical and voluntary retries separate", () => {
    const promptReady = { ...initialRecorderContext(PROMPTS[0]!), state: "PROMPT_READY" as const };
    const recording = recorderReducer(promptReady, { type: "START_RECORDING" });
    const technical = recorderReducer(recording, { type: "TECHNICAL_RETRY", calibrationInvalidated: false, message: "retry" });
    expect(technical.technicalRetryCount).toBe(1);
    expect(technical.userRerecordCount).toBe(0);
  });

  it("advances only after a successful upload and resets per-prompt attempts", () => {
    const uploaded = {
      ...initialRecorderContext(PROMPTS[0]!),
      state: "UPLOADING" as const,
      uploadSucceeded: true,
      attemptNumber: 3,
      userRerecordCount: 2
    };
    const next = recorderReducer(uploaded, { type: "NEXT_PROMPT", prompt: PROMPTS[1]! });
    expect(next.state).toBe("PROMPT_READY");
    expect(next.prompt).toBe(PROMPTS[1]);
    expect(next.attemptNumber).toBe(1);
    expect(next.userRerecordCount).toBe(0);
    expect(next.noiseCalibration).toBe(uploaded.noiseCalibration);
  });

  it("does not advance before upload succeeds", () => {
    const uploading = { ...initialRecorderContext(PROMPTS[0]!), state: "UPLOADING" as const };
    expect(recorderReducer(uploading, { type: "NEXT_PROMPT", prompt: PROMPTS[1]! })).toBe(uploading);
  });
});
