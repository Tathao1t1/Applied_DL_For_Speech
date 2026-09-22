export interface SpeakerProfile {
  speakerId: string;
  gender: "F" | "M";
  grade: 10 | 11 | 12;
  region: string;
  blockId: number;
}

const STORAGE_KEY = "capt_speaker_session";

export const DEFAULT_SPEAKER_PROFILE: SpeakerProfile = {
  speakerId: "SPK_001",
  gender: "F",
  grade: 10,
  region: "North",
  blockId: 1
};

export function loadSpeakerProfile(): SpeakerProfile {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY) ?? localStorage.getItem(STORAGE_KEY);
    if (!raw) return DEFAULT_SPEAKER_PROFILE;
    const parsed = JSON.parse(raw) as Partial<SpeakerProfile>;
    const parsedGrade = parsed.grade === 11 || parsed.grade === 12 ? parsed.grade : 10;
    return {
      speakerId: typeof parsed.speakerId === "string" && parsed.speakerId.trim() ? parsed.speakerId.trim() : DEFAULT_SPEAKER_PROFILE.speakerId,
      gender: parsed.gender === "M" ? "M" : "F",
      grade: parsedGrade,
      region: typeof parsed.region === "string" && parsed.region.trim() ? parsed.region.trim() : DEFAULT_SPEAKER_PROFILE.region,
      blockId: typeof parsed.blockId === "number" && parsed.blockId >= 1 && parsed.blockId <= 6 ? parsed.blockId : 1
    };
  } catch {
    return DEFAULT_SPEAKER_PROFILE;
  }
}

export function saveSpeakerProfile(profile: SpeakerProfile): void {
  try {
    const serialized = JSON.stringify(profile);
    sessionStorage.setItem(STORAGE_KEY, serialized);
    localStorage.setItem(STORAGE_KEY, serialized);
  } catch {
    // Ignore storage quota or access errors
  }
}
