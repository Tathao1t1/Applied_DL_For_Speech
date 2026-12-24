import type { ConsentPathway } from "../consent/consentTypes";

export type EducationLevel = "HIGH_SCHOOL" | "UNIVERSITY";
export type Grade = 10 | 11 | 12;
export type Region = "North" | "Central" | "South";

export const REGIONS: readonly Region[] = ["North", "Central", "South"];

export const REGION_LABELS_VI: Record<Region, string> = {
  North: "Miền Bắc",
  Central: "Miền Trung",
  South: "Miền Nam"
};

export interface SpeakerProfile {
  speakerId: string;
  gender: "F" | "M";
  educationLevel: EducationLevel;
  /** High-school grade; null for university students. */
  grade: Grade | null;
  region: Region;
  blockId: number;
}

const STORAGE_KEY = "capt_speaker_session";

export const DEFAULT_SPEAKER_PROFILE: SpeakerProfile = {
  speakerId: "SPK_001",
  gender: "F",
  educationLevel: "HIGH_SCHOOL",
  grade: 10,
  region: "North",
  blockId: 1
};

export function isGrade(value: unknown): value is Grade {
  return value === 10 || value === 11 || value === 12;
}

export function parseRegion(value: unknown): Region | null {
  return REGIONS.includes(value as Region) ? (value as Region) : null;
}

/** University students are 18+ and sign the adult form; high-school students need parent consent + assent. */
export function consentPathwayFor(profile: Pick<SpeakerProfile, "educationLevel">): ConsentPathway {
  return profile.educationLevel === "UNIVERSITY" ? "ADULT" : "MINOR";
}

export function loadSpeakerProfile(): SpeakerProfile {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY) ?? localStorage.getItem(STORAGE_KEY);
    if (!raw) return DEFAULT_SPEAKER_PROFILE;
    const parsed = JSON.parse(raw) as Partial<SpeakerProfile>;
    const educationLevel: EducationLevel = parsed.educationLevel === "UNIVERSITY" ? "UNIVERSITY" : "HIGH_SCHOOL";
    return {
      speakerId: typeof parsed.speakerId === "string" && parsed.speakerId.trim() ? parsed.speakerId.trim() : DEFAULT_SPEAKER_PROFILE.speakerId,
      gender: parsed.gender === "M" ? "M" : "F",
      educationLevel,
      grade: educationLevel === "UNIVERSITY" ? null : isGrade(parsed.grade) ? parsed.grade : 10,
      region: parseRegion(parsed.region) ?? DEFAULT_SPEAKER_PROFILE.region,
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
