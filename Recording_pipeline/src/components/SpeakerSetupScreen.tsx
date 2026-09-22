import { useState } from "react";
import type { SpeakerProfile } from "../config/speakerSession";

interface SpeakerSetupScreenProps {
  initialProfile: SpeakerProfile;
  onSave: (profile: SpeakerProfile) => void;
}

export function SpeakerSetupScreen({ initialProfile, onSave }: SpeakerSetupScreenProps) {
  const [speakerId, setSpeakerId] = useState(initialProfile.speakerId);
  const [gender, setGender] = useState<"F" | "M">(initialProfile.gender);
  const [grade, setGrade] = useState<10 | 11 | 12>(initialProfile.grade || 10);
  const [region, setRegion] = useState(initialProfile.region);
  const [blockId, setBlockId] = useState(initialProfile.blockId);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const cleanId = speakerId.trim().toUpperCase();
    onSave({
      speakerId: cleanId || "SPK_001",
      gender,
      grade,
      region: region.trim() || "North",
      blockId
    });
  };

  // Pilot testing speakers (5) and main study cohort speakers (45)
  const pilotSpeakers = [
    "SPK_PILOT_001",
    "SPK_PILOT_002",
    "SPK_PILOT_003",
    "SPK_PILOT_004",
    "SPK_PILOT_005"
  ];
  const studySpeakers = Array.from({ length: 45 }, (_, i) => `SPK_${String(i + 1).padStart(3, "0")}`);
  const allKnownSpeakers = [...pilotSpeakers, ...studySpeakers];

  return (
    <section className="screen hero">
      <div className="hero__icon" aria-hidden="true"><span /></div>
      <p className="eyebrow">Participant Setup</p>
      <h1>Session Configuration</h1>
      <p>Configure the student participant profile before beginning audio calibration.</p>

      <form className="speaker-setup" onSubmit={handleSubmit}>
        <div className="form-group">
          <label htmlFor="speaker-select">Participant ID</label>
          <div className="form-row">
            <select
              id="speaker-select"
              value={allKnownSpeakers.includes(speakerId) ? speakerId : "custom"}
              onChange={(e) => {
                if (e.target.value !== "custom") setSpeakerId(e.target.value);
              }}
            >
              <optgroup label="🧪 Pilot / Demo Testers (5 Speakers)">
                {pilotSpeakers.map((id) => (
                  <option key={id} value={id}>{id} (Pilot Demo)</option>
                ))}
              </optgroup>
              <optgroup label="🎓 Main Cohort Participants (45 Students)">
                {studySpeakers.map((id) => (
                  <option key={id} value={id}>{id}</option>
                ))}
              </optgroup>
              <option value="custom">Custom ID...</option>
            </select>
            {!allKnownSpeakers.includes(speakerId) && (
              <input
                type="text"
                value={speakerId}
                placeholder="SPK_001"
                onChange={(e) => setSpeakerId(e.target.value)}
                required
              />
            )}
          </div>
        </div>

        <div className="form-row">
          <div className="form-group">
            <label htmlFor="gender-select">Gender</label>
            <select
              id="gender-select"
              value={gender}
              onChange={(e) => setGender(e.target.value as "F" | "M")}
            >
              <option value="F">Female (F)</option>
              <option value="M">Male (M)</option>
            </select>
          </div>

          <div className="form-group">
            <label htmlFor="grade-select">High School Grade</label>
            <select
              id="grade-select"
              value={grade}
              onChange={(e) => setGrade(Number(e.target.value) as 10 | 11 | 12)}
            >
              <option value={10}>Grade 10 (Age 15–16)</option>
              <option value={11}>Grade 11 (Age 16–17)</option>
              <option value={12}>Grade 12 (Age 17–18)</option>
            </select>
          </div>
        </div>

        <div className="form-row">
          <div className="form-group">
            <label htmlFor="region-input">Hometown / Region</label>
            <input
              id="region-input"
              type="text"
              value={region}
              onChange={(e) => setRegion(e.target.value)}
              placeholder="North (Rural)"
              required
            />
          </div>

          <div className="form-group">
            <label htmlFor="block-select">Starting Block</label>
            <select
              id="block-select"
              value={blockId}
              onChange={(e) => setBlockId(Number(e.target.value))}
            >
              {[1, 2, 3, 4, 5, 6].map((b) => (
                <option key={b} value={b}>Block {b} (Prompts {(b - 1) * 10 + 1}–{b * 10})</option>
              ))}
            </select>
          </div>
        </div>

        <div className="privacy-note">
          <span aria-hidden="true">●</span> Cloud ingestion enabled. Audio will be committed to secure research storage.
        </div>

        <button type="submit" className="button button--primary" style={{ marginTop: "12px" }}>
          Confirm & Proceed to Microphone Setup
        </button>
      </form>
    </section>
  );
}
