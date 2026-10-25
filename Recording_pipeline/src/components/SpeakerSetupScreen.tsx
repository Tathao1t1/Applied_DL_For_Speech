import { useState, useEffect } from "react";
import type { SpeakerProfile } from "../config/speakerSession";
import { hasConsentReceipt } from "../consent/consentSubmit";
import { MASTER_CORPUS } from "../data/prompts";

interface SpeakerSetupScreenProps {
  initialProfile: SpeakerProfile;
  onSave: (profile: SpeakerProfile, forceConsent?: boolean) => void;
}

export function SpeakerSetupScreen({ initialProfile, onSave }: SpeakerSetupScreenProps) {
  const [speakerId, setSpeakerId] = useState(initialProfile.speakerId);
  const [gender, setGender] = useState<"F" | "M">(initialProfile.gender);
  const [grade, setGrade] = useState<10 | 11 | 12>(initialProfile.grade || 10);
  const [region, setRegion] = useState(initialProfile.region);
  const [blockId, setBlockId] = useState(initialProfile.blockId);

  const cleanId = speakerId.trim().toUpperCase();
  const isValidFormat = /^SPK_[A-Z0-9_-]{3,64}$/.test(cleanId);
  const isDemo = cleanId.startsWith("SPK_DEMO_");
  const hasConsent = !isDemo && isValidFormat && hasConsentReceipt(cleanId);
  const knownProfile = (MASTER_CORPUS?.speakers as Record<string, any> | undefined)?.[cleanId] as {
    gender?: "F" | "M";
    grade?: 10 | 11 | 12;
    region?: string;
    is_pilot?: boolean;
    is_demo?: boolean;
  } | undefined;

  // Auto-sync demographic defaults when a known registered ID is entered
  useEffect(() => {
    if (knownProfile) {
      if (knownProfile.gender === "F" || knownProfile.gender === "M") {
        setGender(knownProfile.gender);
      }
      if (knownProfile.grade === 10 || knownProfile.grade === 11 || knownProfile.grade === 12) {
        setGrade(knownProfile.grade);
      }
      if (knownProfile.region) {
        setRegion(knownProfile.region);
      }
    }
  }, [cleanId]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!isValidFormat) return;
    onSave({
      speakerId: cleanId,
      gender,
      grade,
      region: region.trim() || "North",
      blockId
    });
  };

  return (
    <section className="screen hero">
      <div className="hero__icon" aria-hidden="true"><span /></div>
      <p className="eyebrow">Bước 1 / 4 · Cấu hình học sinh (Participant Setup)</p>
      <h1>Thông Tin Học Sinh Tham Gia</h1>
      <p>Nhập Mã Học Sinh (Participant ID) do giáo viên cung cấp để bắt đầu quy trình ký Phiếu đồng thuận và thu âm.</p>

      <form className="speaker-setup" onSubmit={handleSubmit}>
        <div className="form-group">
          <label htmlFor="speaker-id-input">
            Participant ID <span style={{ color: "#d95252" }}>*</span>
          </label>
          <input
            id="speaker-id-input"
            type="text"
            value={speakerId}
            placeholder="e.g. SPK_001 or SPK_PILOT_001"
            onChange={(e) => setSpeakerId(e.target.value.toUpperCase())}
            required
            autoFocus
            style={{
              borderColor: cleanId && !isValidFormat ? "#d95252" : undefined,
              letterSpacing: "0.5px",
              fontWeight: 600
            }}
          />

          {cleanId && !isValidFormat && (
            <div style={{ fontSize: "0.8rem", color: "#d95252", marginTop: "2px" }}>
              ⚠️ ID must start with <strong>SPK_</strong> (e.g. <code>SPK_001</code> or <code>SPK_PILOT_001</code>)
            </div>
          )}

          {isValidFormat && knownProfile && (
            <div style={{ fontSize: "0.8rem", color: "#166534", marginTop: "2px", display: "flex", alignItems: "center", gap: "4px" }}>
              <span>✓ Verified {knownProfile.is_demo ? "Demo (dry run, not study data)" : knownProfile.is_pilot ? "Pilot Tester" : "Participant"}:</span>
              <strong>Grade {knownProfile.grade}, {knownProfile.gender === "F" ? "Female" : "Male"}</strong>
            </div>
          )}

          {isValidFormat && !knownProfile && (
            <div style={{ fontSize: "0.8rem", color: "#1e40af", marginTop: "2px" }}>
              ℹ️ Custom Participant ID recognized (using default prompt script)
            </div>
          )}

          {hasConsent && (
            <div style={{ fontSize: "0.8rem", color: "#166534", marginTop: "4px", background: "#f0fdf4", border: "1px solid #bbf7d0", padding: "4px 8px", borderRadius: "4px" }}>
              ✓ Đã lưu biên nhận Phiếu đồng thuận cho <strong>{cleanId}</strong> trên trình duyệt này.
            </div>
          )}

          <div style={{ marginTop: "6px", display: "flex", alignItems: "center", gap: "6px", flexWrap: "wrap" }}>
            <span style={{ fontSize: "0.75rem", color: "var(--ink-muted)" }}>Quick fill:</span>
            {["SPK_DEMO_001", "SPK_DEMO_002"].map((demoId) => (
              <button
                key={demoId}
                type="button"
                className="button button--secondary"
                style={{ padding: "2px 8px", fontSize: "0.75rem", minHeight: "unset" }}
                onClick={() => setSpeakerId(demoId)}
              >
                {demoId} (Demo)
              </button>
            ))}
            <button
              type="button"
              className="button button--secondary"
              style={{ padding: "2px 8px", fontSize: "0.75rem", minHeight: "unset" }}
              onClick={() => setSpeakerId("SPK_PILOT_001")}
            >
              SPK_PILOT_001 (Pilot)
            </button>
            <button
              type="button"
              className="button button--secondary"
              style={{ padding: "2px 8px", fontSize: "0.75rem", minHeight: "unset" }}
              onClick={() => setSpeakerId("SPK_001")}
            >
              SPK_001 (Gr 10)
            </button>
            <button
              type="button"
              className="button button--secondary"
              style={{ padding: "2px 8px", fontSize: "0.75rem", minHeight: "unset" }}
              onClick={() => setSpeakerId("SPK_016")}
            >
              SPK_016 (Gr 11)
            </button>
            <button
              type="button"
              className="button button--secondary"
              style={{ padding: "2px 8px", fontSize: "0.75rem", minHeight: "unset" }}
              onClick={() => setSpeakerId("SPK_031")}
            >
              SPK_031 (Gr 12)
            </button>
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
              <option value={12}>Grade 12 (Age 17)</option>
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

        <div className="privacy-note" style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
          <div>
            <span aria-hidden="true">●</span> Lưu trữ dữ liệu nghiên cứu tuân thủ phê duyệt đạo đức (IRB Approved).
          </div>
          <div style={{ fontSize: "0.8rem", color: "var(--ink-muted)" }}>
            Quy trình: <strong>Bước 1</strong> (Nhập mã) ➔ <strong>Bước 2</strong> (Ký Phiếu đồng thuận Phụ huynh & Học sinh) ➔ <strong>Bước 3</strong> (Hướng dẫn & Kiểm tra mic) ➔ <strong>Bước 4</strong> (Thu âm).
          </div>
        </div>

        <div style={{ display: "flex", gap: "10px", marginTop: "14px", flexWrap: "wrap" }}>
          <button
            type="submit"
            className="button button--primary"
            style={{ flex: "1 1 260px" }}
            disabled={!isValidFormat}
          >
            {hasConsent ? "Tiếp Tục Quy Trình Thu Âm →" : "Tiếp Tục Đến Phiếu Đồng Thuận (Consent Form) →"}
          </button>

          {hasConsent && (
            <button
              type="button"
              className="button button--secondary"
              onClick={() => {
                if (!isValidFormat) return;
                onSave({
                  speakerId: cleanId,
                  gender,
                  grade,
                  region: region.trim() || "North",
                  blockId
                }, true);
              }}
              title="Ký lại hoặc xem nội dung Phiếu đồng thuận phụ huynh và học sinh"
            >
              📝 Xem lại / Ký lại Phiếu Đồng Thuận
            </button>
          )}
        </div>
      </form>
    </section>
  );
}
