import { describe, expect, it } from "vitest";
import { audioModeForState } from "./audioMode";

describe("recorder audio mode", () => {
  it.each(["CALIBRATING_SILENCE", "CALIBRATING_SPEECH", "RECORDING"] as const)(
    "does not send idle while %s is capturing",
    (state) => expect(audioModeForState(state)).toBe("capture-active")
  );

  it("keeps rolling pre-roll only while the prompt is ready", () => {
    expect(audioModeForState("PROMPT_READY")).toBe("preroll");
    expect(audioModeForState("REVIEW_GATE")).toBe("idle");
  });
});
