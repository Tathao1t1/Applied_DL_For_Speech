import { SPEECH_CALIBRATION_PHRASE } from "../config/audioConfig";
import type { SpeakerProfile } from "../config/speakerSession";

interface InstructionScreenProps {
  speakerProfile: SpeakerProfile;
  onProceed: () => void;
  onBack: () => void;
  onShowConsent?: () => void;
}

export function InstructionScreen({ speakerProfile, onProceed, onBack, onShowConsent }: InstructionScreenProps) {
  return (
    <section className="screen instruction-screen" style={{ textAlign: "left" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "8px" }}>
        <p className="eyebrow" style={{ margin: 0 }}>Hướng dẫn quy trình nghiên cứu</p>
        <span style={{ fontSize: "0.8rem", color: "var(--green)", fontWeight: 700 }}>
          {speakerProfile.speakerId}
        </span>
      </div>

      <h1 style={{ fontSize: "clamp(1.5rem, 5vw, 2.1rem)", margin: "4px 0 16px" }}>
        Hướng Dẫn Ghi Âm Dành Cho Học Sinh
      </h1>

      <div className="language-guidance-callout" style={{ marginBottom: "18px" }}>
        <span className="guidance-icon" aria-hidden="true">💡</span>
        <div>
          <strong>Lưu ý quan trọng nhất:</strong> Đây là nghiên cứu khoa học nhằm ghi nhận ngữ điệu phát âm tự nhiên, 
          <strong> hoàn toàn KHÔNG PHẢI là bài thi chấm điểm</strong>. Hãy đọc thật thoải mái, rõ ràng bằng đúng giọng đọc hằng ngày của em!
        </div>
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: "14px", marginBottom: "22px" }}>
        
        {/* Step 1 */}
        <div style={{ padding: "14px 16px", borderRadius: "14px", background: "#f8faf9", border: "1px solid var(--line)" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "8px", marginBottom: "6px" }}>
            <span style={{ background: "var(--green)", color: "#fff", width: "24px", height: "24px", borderRadius: "50%", display: "inline-grid", placeItems: "center", fontSize: "0.8rem", fontWeight: 800 }}>1</span>
            <strong style={{ fontSize: "0.98rem", color: "var(--ink)" }}>Chuẩn bị thiết bị & không gian</strong>
          </div>
          <ul style={{ margin: "4px 0 0 12px", paddingLeft: "14px", fontSize: "0.88rem", color: "var(--muted)", lineHeight: 1.55 }}>
            <li>Chọn góc phòng kín, yên tĩnh (đóng cửa sổ, tránh tiếng xe cộ hoặc người nói chuyện bên cạnh).</li>
            <li><strong>Tuyệt đối không để quạt thổi trực tiếp vào micro:</strong> Hướng quạt sang vị trí khác để tránh tiếng phù phù gió.</li>
            <li><strong>Nên dùng:</strong> Tai nghe có dây (jack 3.5mm hoặc Type-C có mic) hoặc micro tích hợp sẵn của laptop.</li>
            <li><strong>Không dùng:</strong> Tai nghe không dây/Bluetooth (như AirPods/buds) vì kết nối Bluetooth nén làm giảm chất lượng âm thanh.</li>
          </ul>
        </div>

        {/* Step 2 */}
        <div style={{ padding: "14px 16px", borderRadius: "14px", background: "#f8faf9", border: "1px solid var(--line)" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "8px", marginBottom: "6px" }}>
            <span style={{ background: "var(--green)", color: "#fff", width: "24px", height: "24px", borderRadius: "50%", display: "inline-grid", placeItems: "center", fontSize: "0.8rem", fontWeight: 800 }}>2</span>
            <strong style={{ fontSize: "0.98rem", color: "var(--ink)" }}>Hai bước kiểm tra âm thanh (5 giây mỗi bước)</strong>
          </div>
          <ul style={{ margin: "4px 0 0 12px", paddingLeft: "14px", fontSize: "0.88rem", color: "var(--muted)", lineHeight: 1.55 }}>
            <li><strong>Kiểm tra phòng (Room Check - 5 giây):</strong> Em ngồi yên lặng tuyệt đối trong 5 giây để đo tiếng ồn xung quanh. <em>(Nếu phòng đã yên tĩnh nhưng máy báo ồn nhẹ, em có thể bấm "Tiếp tục với cảnh báo" để qua bước sau).</em></li>
            <li><strong>Kiểm tra giọng (Voice Check - 5 giây):</strong> Đọc câu mẫu <em>"{SPEECH_CALIBRATION_PHRASE}"</em> bằng giọng bình thường của em để cân chỉnh âm lượng micro.</li>
          </ul>
        </div>

        {/* Step 3 */}
        <div style={{ padding: "14px 16px", borderRadius: "14px", background: "#f8faf9", border: "1px solid var(--line)" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "8px", marginBottom: "6px" }}>
            <span style={{ background: "var(--green)", color: "#fff", width: "24px", height: "24px", borderRadius: "50%", display: "inline-grid", placeItems: "center", fontSize: "0.8rem", fontWeight: 800 }}>3</span>
            <strong style={{ fontSize: "0.98rem", color: "var(--ink)" }}>Quy trình đọc 6 Block ghi âm</strong>
          </div>
          <ul style={{ margin: "4px 0 0 12px", paddingLeft: "14px", fontSize: "0.88rem", color: "var(--muted)", lineHeight: 1.55 }}>
            <li>Tổng cộng có <strong>6 Block</strong> (mỗi block gồm 10 câu, kéo dài liên tục 1 phút 40 giây).</li>
            <li><strong>Màn hình XANH LÁ (7 giây - READ):</strong> Câu hiển thị sáng rõ, em đọc thong thả một lần. Nếu đọc xong sớm, chỉ cần ngồi đợi.</li>
            <li><strong>Màn hình KHÓA / XÁM (3 giây - REST):</strong> Màn hình mờ xuống, em nghỉ ngơi, hít thở và chuẩn bị câu tiếp theo.</li>
            <li><strong>KHI ĐỌC VẤP HOẶC NHẦM TỪ:</strong> <em>Đừng dừng lại, đừng thở dài và đừng bấm hủy!</em> Hãy cứ bình tĩnh đọc tiếp câu sau. Giọng đọc tự nhiên của em là điều quý giá nhất cho nghiên cứu.</li>
          </ul>
        </div>

      </div>

      {/* Do's & Don'ts Quick Matrix */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "10px", marginBottom: "22px" }}>
        <div style={{ padding: "10px 12px", borderRadius: "12px", background: "#ddf5e9", border: "1px solid #b7e8d0" }}>
          <strong style={{ color: "var(--green-dark)", fontSize: "0.85rem", display: "block", marginBottom: "4px" }}>
            ✓ NÊN LÀM (DO)
          </strong>
          <ul style={{ margin: 0, paddingLeft: "14px", fontSize: "0.78rem", color: "#174433", lineHeight: 1.45 }}>
            <li>Đeo tai nghe có dây hoặc ngồi gần laptop (30–40 cm).</li>
            <li>Đọc với âm lượng vừa phải, rõ chữ.</li>
            <li>Cứ đọc tiếp nếu lỡ phát âm chưa chuẩn.</li>
          </ul>
        </div>

        <div style={{ padding: "10px 12px", borderRadius: "12px", background: "#fde8e5", border: "1px solid #f9c2bb" }}>
          <strong style={{ color: "#852c2c", fontSize: "0.85rem", display: "block", marginBottom: "4px" }}>
            ✗ KHÔNG NÊN (DON'T)
          </strong>
          <ul style={{ margin: 0, paddingLeft: "14px", fontSize: "0.78rem", color: "#611b1b", lineHeight: 1.45 }}>
            <li>Không dùng tai nghe Bluetooth (AirPods/buds).</li>
            <li>Không bật quạt thổi thẳng vào đầu micro.</li>
            <li>Không tự bấm hủy block chỉ vì một từ đọc vấp.</li>
          </ul>
        </div>
      </div>

      <div style={{ display: "flex", gap: "10px", flexWrap: "wrap" }}>
        <button className="button button--primary" onClick={onProceed}>
          Tôi Đã Hiểu Rõ, Bắt Đầu Kiểm Tra Micro →
        </button>
        {onShowConsent && (
          <button type="button" className="button button--secondary" onClick={onShowConsent}>
            📝 Xem Phiếu Đồng Thuận
          </button>
        )}
        <button className="button button--secondary" onClick={onBack} style={{ flex: "0 0 160px" }}>
          Đổi Mã Học Sinh
        </button>
      </div>
    </section>
  );
}
