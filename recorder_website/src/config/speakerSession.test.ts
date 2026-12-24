import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { consentPathwayFor, loadSpeakerProfile, saveSpeakerProfile } from "./speakerSession";

describe("speaker session", () => {
  const memoryStorage = () => {
    const data = new Map<string, string>();
    return {
      getItem: (key: string) => data.get(key) ?? null,
      setItem: (key: string, value: string) => void data.set(key, value)
    };
  };

  beforeEach(() => {
    vi.stubGlobal("sessionStorage", memoryStorage());
    vi.stubGlobal("localStorage", memoryStorage());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("routes high-school students to parent consent + assent and university students to the adult form", () => {
    expect(consentPathwayFor({ educationLevel: "HIGH_SCHOOL" })).toBe("MINOR");
    expect(consentPathwayFor({ educationLevel: "UNIVERSITY" })).toBe("ADULT");
  });

  it("round-trips a university profile without a grade", () => {
    saveSpeakerProfile({ speakerId: "SPK_U001", gender: "M", educationLevel: "UNIVERSITY", grade: null, region: "South", blockId: 2 });
    expect(loadSpeakerProfile()).toEqual({
      speakerId: "SPK_U001",
      gender: "M",
      educationLevel: "UNIVERSITY",
      grade: null,
      region: "South",
      blockId: 2
    });
  });

  it("upgrades a stored legacy profile (no level, free-text region) to a high-school profile", () => {
    localStorage.setItem("capt_speaker_session", JSON.stringify({ speakerId: "SPK_002", gender: "F", grade: 11, region: "Hà Nội", blockId: 1 }));
    const profile = loadSpeakerProfile();
    expect(profile.educationLevel).toBe("HIGH_SCHOOL");
    expect(profile.grade).toBe(11);
    expect(profile.region).toBe("North");
  });
});
