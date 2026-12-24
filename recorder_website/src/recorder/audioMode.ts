import type { RecorderState } from "./recorderTypes";

export type RecorderAudioMode = "idle" | "preroll" | "capture-active";

export function audioModeForState(state: RecorderState): RecorderAudioMode {
  if (state === "PROMPT_READY") return "preroll";
  if (["CALIBRATING_SILENCE", "CALIBRATING_SPEECH", "RECORDING"].includes(state)) {
    return "capture-active";
  }
  return "idle";
}
