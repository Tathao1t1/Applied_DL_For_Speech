import { useState, useEffect } from "react";
import type { SpeakerProfile } from "../config/speakerSession";
import { hasConsentReceipt } from "../consent/consentSubmit";
import { MASTER_CORPUS } from "../data/prompts";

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
      <p className="eyebrow">Bước 1 / 4 · Thông tin học sinh</p>
      <h1>Thông Tin Học Sinh Tham Gia</h1>
      <p>Nhập Mã học sinh do giáo viên cung cấp để bắt đầu quy trình ký Phiếu đồng thuận và thu âm.</p>

      <form className="speaker-setup" onSubmit={handleSubmit}>
        <div className="form-group">
          <label htmlFor="speaker-id-input">
            Mã học sinh <span style={{ color: "#d95252" }}>*</span>
          </label>
          <input
            id="speaker-id-input"
            type="text"
            value={speakerId}
            placeholder="Ví dụ: SPK_001"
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
              ⚠️ Mã phải bắt đầu bằng <strong>SPK_</strong> (ví dụ: <code>SPK_001</code>)
            </div>
          )}

          {isValidFormat && knownProfile && (
            <div style={{ fontSize: "0.8rem", color: "#166534", marginTop: "2px" }}>
              ✓ Mã hợp lệ: <strong>Lớp {knownProfile.grade}, {knownProfile.gender === "F" ? "Nữ" : "Nam"}</strong>
              {knownProfile.is_demo ? " · mã chạy thử, không phải dữ liệu nghiên cứu" : knownProfile.is_pilot ? " · mã thử nghiệm (pilot)" : ""}
            </div>
          )}

          {isValidFormat && !knownProfile && (
            <div style={{ fontSize: "0.8rem", color: "#1e40af", marginTop: "2px" }}>
              ℹ️ Mã này không có trong danh sách. Vui lòng kiểm tra lại với giáo viên.
            </div>
          )}

          {hasConsent && (
            <div style={{ fontSize: "0.8rem", color: "#166534", marginTop: "4px", background: "#f0fdf4", border: "1px solid #bbf7d0", padding: "4px 8px", borderRadius: "4px" }}>
              ✓ Đã lưu biên nhận Phiếu đồng thuận cho <strong>{cleanId}</strong> trên trình duyệt này.
            </div>
          )}

          <div style={{ marginTop: "6px", display: "flex", alignItems: "center", gap: "6px", flexWrap: "wrap" }}>
            <span style={{ fontSize: "0.75rem", color: "var(--ink-muted)" }}>Chọn nhanh:</span>
            {["SPK_DEMO_001", "SPK_DEMO_002"].map((demoId) => (
              <button
                key={demoId}
                type="button"
                className="button button--secondary"
                style={{ padding: "2px 8px", fontSize: "0.75rem", minHeight: "unset" }}
                onClick={() => setSpeakerId(demoId)}
              >
                {demoId} (Chạy thử)
              </button>
            ))}
            <button
              type="button"
              className="button button--secondary"
              style={{ padding: "2px 8px", fontSize: "0.75rem", minHeight: "unset" }}
              onClick={() => setSpeakerId("SPK_PILOT_001")}
            >
              SPK_PILOT_001 (Thử nghiệm)
            </button>
            <button
              type="button"
              className="button button--secondary"
              style={{ padding: "2px 8px", fontSize: "0.75rem", minHeight: "unset" }}
              onClick={() => setSpeakerId("SPK_001")}
            >
              SPK_001 (Lớp 10)
            </button>
            <button
              type="button"
              className="button button--secondary"
              style={{ padding: "2px 8px", fontSize: "0.75rem", minHeight: "unset" }}
              onClick={() => setSpeakerId("SPK_016")}
            >
              SPK_016 (Lớp 11)
            </button>
            <button
              type="button"
              className="button button--secondary"
              style={{ padding: "2px 8px", fontSize: "0.75rem", minHeight: "unset" }}
              onClick={() => setSpeakerId("SPK_031")}
            >
              SPK_031 (Lớp 12)
            </button>
          </div>
        </div>

        <div className="form-row">
          <div className="form-group">
            <label htmlFor="gender-select">Giới tính</label>
            <select
              id="gender-select"
              value={gender}
              onChange={(e) => setGender(e.target.value as "F" | "M")}
            >
              <option value="F">Nữ</option>
              <option value="M">Nam</option>
            </select>
          </div>

          <div className="form-group">
            <label htmlFor="grade-select">Khối lớp</label>
            <select
              id="grade-select"
              value={grade}
              onChange={(e) => setGrade(Number(e.target.value) as 10 | 11 | 12)}
            >
              <option value={10}>Lớp 10 (15–16 tuổi)</option>
              <option value={11}>Lớp 11 (16–17 tuổi)</option>
              <option value={12}>Lớp 12 (17 tuổi)</option>
            </select>
          </div>
        </div>

        <div className="form-row">
          <div className="form-group">
            <label htmlFor="region-input">Quê quán / Vùng miền</label>
            <input
              id="region-input"
              type="text"
              value={region}
              onChange={(e) => setRegion(e.target.value)}
              placeholder="Ví dụ: Miền Bắc"
              required
            />
          </div>

          <div className="form-group">
            <label htmlFor="block-select">Bắt đầu từ Block</label>
            <select
              id="block-select"
              value={blockId}
              onChange={(e) => setBlockId(Number(e.target.value))}
            >
              {[1, 2, 3, 4, 5, 6].map((b) => (
                <option key={b} value={b}>Block {b} (Câu {(b - 1) * 10 + 1}–{b * 10})</option>
              ))}
            </select>
          </div>
        </div>

        <div className="privacy-note" style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
          <div>
            <span aria-hidden="true">●</span> Dữ liệu được lưu trữ theo quy trình đã được Hội đồng Đạo đức (IRB) phê duyệt.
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
            Tiếp Tục Đến Phiếu Đồng Thuận →
          </button>
        </div>
      </form>
    </section>
  );
}
