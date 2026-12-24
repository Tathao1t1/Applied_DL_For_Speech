import { useEffect, useRef, useState } from "react";
import { AudioMeter } from "./components/AudioMeter";
import { CalibrationProgress } from "./components/CalibrationProgress";
import { ConsentScreen } from "./components/ConsentScreen";
import { InstructionScreen } from "./components/InstructionScreen";
import { SpeakerSetupScreen } from "./components/SpeakerSetupScreen";
import { AUDIO_CONFIG, SPEECH_CALIBRATION_PHRASE } from "./config/audioConfig";
import { REGION_LABELS_VI } from "./config/speakerSession";
import { useBlockRecorder } from "./hooks/useBlockRecorder";

export default function App() {
  const recorder = useBlockRecorder();
  return (
    <main className="app-shell block-app">
      <header className="app-header">
        <div className="brand-mark" aria-hidden="true">R</div>
        <div>
          <strong>Research Recorder</strong>
          <span>
            {recorder.state !== "SPEAKER_SETUP" && recorder.state !== "CONSENT" && recorder.state !== "INSTRUCTIONS"
              ? `${recorder.speakerProfile.speakerId} (${recorder.speakerProfile.gender}, ${REGION_LABELS_VI[recorder.speakerProfile.region]})`
              : "Nghiên cứu phát âm tiếng Anh"}
          </span>
        </div>
        <div style={{ marginLeft: "auto", display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
          {recorder.state !== "SPEAKER_SETUP" && recorder.state !== "CONSENT" && (
            <>
              <button
                type="button"
                className="button button--secondary button--small"
                style={{ minHeight: "32px", padding: "4px 10px", fontSize: "0.76rem", margin: 0, fontWeight: 700 }}
                onClick={recorder.showConsent}
                title="Xem lại hoặc ký Phiếu đồng thuận nghiên cứu"
              >
                📝 Phiếu Đồng Thuận
              </button>
              <button
                type="button"
                className="button button--secondary button--small"
                style={{ minHeight: "32px", padding: "4px 10px", fontSize: "0.76rem", margin: 0, fontWeight: 700 }}
                onClick={recorder.showInstructions}
              >
                📖 Hướng Dẫn
              </button>
            </>
          )}
          {recorder.state !== "SPEAKER_SETUP" && recorder.state !== "CONSENT" && recorder.state !== "INSTRUCTIONS" && (
            <div className="block-count">Block {recorder.blockNumber} of {recorder.blockCount}</div>
          )}
        </div>
      </header>
      <div className="card block-card">{renderScreen(recorder)}</div>
      <footer>Ghi âm liên tục · 10 câu mỗi block · Fulbright University Vietnam</footer>
    </main>
  );
}

function renderScreen(recorder: ReturnType<typeof useBlockRecorder>) {
  switch (recorder.state) {
    case "SPEAKER_SETUP":
      return (
        <SpeakerSetupScreen
          initialProfile={recorder.speakerProfile}
          onSave={recorder.updateSpeakerProfile}
        />
      );
    case "CONSENT":
      return (
        <ConsentScreen
          speakerProfile={recorder.speakerProfile}
          onComplete={recorder.completeConsent}
          onDecline={recorder.editSpeakerProfile}
        />
      );
    case "INSTRUCTIONS":
      return (
        <InstructionScreen
          speakerProfile={recorder.speakerProfile}
          onProceed={recorder.proceedToMicSetup}
          onBack={recorder.editSpeakerProfile}
          onShowConsent={recorder.showConsent}
        />
      );
    case "MIC_SETUP":
      return (
        <section className="screen hero">
          <div className="hero__icon" aria-hidden="true"><span /></div>
          <p className="eyebrow">Cài đặt Micro · {recorder.speakerProfile.speakerId}</p>
          <h1>Sẵn sàng cho phiên ghi âm</h1>
          <p>
            Người tham gia <strong>{recorder.speakerProfile.speakerId}</strong> sẽ đọc 60 câu chia làm 6 block.
            Mỗi block gồm 10 câu đọc tự động và kéo dài 1 phút 40 giây (100 giây).
          </p>
          <div className="privacy-note">
            <span aria-hidden="true">●</span> Hãy đọc thật tự nhiên bằng giọng hằng ngày. Đọc vấp hoàn toàn không bị trừ điểm!
          </div>
          <div style={{ display: "flex", gap: "10px", marginTop: "16px", flexWrap: "wrap", justifyContent: "center" }}>
            <button className="button button--primary" onClick={() => void recorder.initializeMicrophone()}>
              Bật Micro & Bắt Đầu Đo Phòng
            </button>
            <button className="button button--secondary" onClick={recorder.showConsent}>
              📝 Phiếu Đồng Thuận (Consent Form)
            </button>
            <button className="button button--secondary" onClick={recorder.showInstructions}>
              📖 Xem Lại Hướng Dẫn
            </button>
            <button className="button button--secondary" onClick={recorder.editSpeakerProfile}>
              Đổi Mã Số
            </button>
          </div>
        </section>
      );
    case "ROOM_CHECK_READY":
      return (
        <section className="screen screen--center calibration-screen">
          <p className="eyebrow">Kiểm tra Micro 1 / 2</p>
          <h1>Kiểm tra độ yên tĩnh của phòng</h1>
          <p>Em hãy giữ yên lặng hoàn toàn trong 5 giây. Kết quả sẽ tự động hiển thị.</p>
          {recorder.errorMessage && <div className="calibration-warning">{recorder.errorMessage}</div>}
          <AudioMeter dbfs={recorder.meter.rmsDbfs} peakDbfs={recorder.meter.peakDbfs} />
          <button className="button button--primary" onClick={() => void recorder.startRoomCheck()}>
            Bắt Đầu 5 Giây Kiểm Tra Phòng
          </button>
        </section>
      );
    case "ROOM_CHECKING":
      return (
        <section className="screen screen--center calibration-screen">
          <div className="listening-orb" aria-hidden="true" />
          <p className="eyebrow">Đang kiểm tra độ yên tĩnh</p>
          <h1>Giữ yên lặng...</h1>
          <CalibrationProgress durationSeconds={AUDIO_CONFIG.silenceCalibrationSeconds} />
          <AudioMeter dbfs={recorder.meter.rmsDbfs} peakDbfs={recorder.meter.peakDbfs} />
        </section>
      );
    case "ROOM_CHECK_FAILED": {
      const noSignal = recorder.noiseCalibration?.hardwareSignalFailure;
      const noiseDbfs = recorder.noiseCalibration?.rmsDbfs;
      const canProceedWithWarning = !noSignal && noiseDbfs !== undefined && noiseDbfs <= -26;

      return (
        <section className="screen screen--center calibration-screen">
          <div className="error-symbol" aria-hidden="true">!</div>
          <p className="eyebrow">Kiểm tra phòng · Cần chú ý</p>
          <h1>{noSignal ? "Không phát hiện tín hiệu micro" : "Phòng có tiếng ồn nền"}</h1>
          <p>
            {noSignal
              ? "Vui lòng kiểm tra lại giắc cắm micro và đảm bảo micro không bị tắt tiếng."
              : "Phòng đang có tiếng ồn (quạt, gió hoặc tiếng người). Em hãy tắt quạt thổi vào mic, đóng cửa sổ và thử lại."}
          </p>
          <CalibrationReading label="Độ ồn phòng (Room level)" value={recorder.noiseCalibration?.rmsDbfs} suffix="dBFS" />
          
          <div style={{ display: "flex", flexDirection: "column", gap: "10px", width: "100%", maxWidth: "380px", marginTop: "12px" }}>
            <button className="button button--primary" onClick={recorder.retryCalibration}>
              Thử Đo Lại Tiếng Ồn (Try Again)
            </button>
            {canProceedWithWarning && (
              <button
                className="button button--secondary"
                onClick={recorder.proceedWithNoiseWarning}
                title="Bỏ qua cảnh báo tiếng ồn nhẹ và tiếp tục bước kiểm tra giọng"
              >
                Tiếp Tục Với Cảnh Báo Tiếng Ồn ⚠️
              </button>
            )}
          </div>
          {canProceedWithWarning && (
            <p style={{ fontSize: "0.82rem", color: "var(--muted)", marginTop: "12px", maxWidth: "440px" }}>
              💡 Nếu em đã ở nơi yên tĩnh nhất có thể và tắt quạt, em có thể bấm <strong>"Tiếp Tục Với Cảnh Báo"</strong> để sang bước kiểm tra giọng đọc.
            </p>
          )}
        </section>
      );
    }
    case "VOICE_CHECK_READY":
      return (
        <section className="screen screen--center calibration-screen">
          <p className="eyebrow">Kiểm tra Micro 2 / 2</p>
          <h1>Kiểm tra âm lượng giọng đọc</h1>
          <p>Khi bấm bắt đầu, em hãy đọc to rõ câu văn dưới đây bằng giọng đọc tự nhiên hằng ngày:</p>
          <blockquote>{SPEECH_CALIBRATION_PHRASE}</blockquote>
          {recorder.noiseCalibration?.qcClass === "WARNING" ? (
            <div className="calibration-warning">Kiểm tra phòng: Đạt yêu cầu (có tiếng ồn nền nhẹ, vẫn hợp lệ).</div>
          ) : (
            <div className="calibration-pass">Kiểm tra phòng: Rất tốt (phòng yên tĩnh)</div>
          )}
          <button className="button button--primary" onClick={() => void recorder.startVoiceCheck()}>
            Bắt Đầu 5 Giây Kiểm Tra Giọng
          </button>
        </section>
      );
    case "VOICE_CHECKING":
      return (
        <section className="screen screen--center calibration-screen">
          <div className="listening-orb listening-orb--voice" aria-hidden="true" />
          <p className="eyebrow">Đang kiểm tra giọng đọc</p>
          <h1>Đọc tự nhiên câu này:</h1>
          <blockquote>{SPEECH_CALIBRATION_PHRASE}</blockquote>
          <CalibrationProgress durationSeconds={AUDIO_CONFIG.speechCalibrationSeconds} />
          <AudioMeter dbfs={recorder.meter.rmsDbfs} peakDbfs={recorder.meter.peakDbfs} />
        </section>
      );
    case "VOICE_CHECK_FAILED":
      return (
        <section className="screen screen--center calibration-screen">
          <div className="error-symbol" aria-hidden="true">!</div>
          <p className="eyebrow">Kiểm tra giọng · Cần điều chỉnh</p>
          <h1>Điều chỉnh vị trí micro</h1>
          <p>
            {recorder.speechCalibration?.clippingDetected || recorder.speechCalibration?.speechTooLoud
              ? "Giọng đọc hơi quá to hoặc micro quá sát miệng. Em hãy để micro xa miệng một chút (khoảng 1 gang tay) và đọc bình thường."
              : "Giọng đọc hơi nhỏ hoặc chưa rõ chữ. Em hãy ngồi gần micro hơn một chút và đọc to rõ hơn."}
          </p>
          <CalibrationReading label="Âm lượng giọng (Voice level)" value={recorder.speechCalibration?.speechRmsDbfs} suffix="dBFS" />
          <CalibrationReading label="Độ rõ tín hiệu (Signal-to-noise)" value={recorder.speechCalibration?.snrDb} suffix="dB" />
          <button className="button button--primary" onClick={recorder.retryCalibration}>
            Kiểm Tra Lại Cả 2 Bước (Try Again)
          </button>
        </section>
      );
    case "CALIBRATION_ERROR":
      return (
        <section className="screen screen--center calibration-screen">
          <div className="error-symbol" aria-hidden="true">!</div>
          <p className="eyebrow">Microphone check interrupted</p>
          <h1>Restart the microphone check</h1>
          <p>{recorder.errorMessage}</p>
          <button className="button button--primary" onClick={() => void recorder.restartCalibration()}>
            Restart Microphone Check
          </button>
        </section>
      );
    case "READY":
      return (
        <section className="screen block-ready">
          <p className="eyebrow">
            {recorder.speakerProfile.speakerId} · Sẵn sàng đọc Block {recorder.blockNumber} / {recorder.blockCount}
          </p>
          <h1>Đọc tự nhiên và thoải mái nhất có thể</h1>
          <div className="student-instructions">
            <p><strong>Giọng đọc tự nhiên:</strong> Đọc từng câu được làm nổi bật (nền xanh lá) một lần duy nhất bằng giọng đọc bình thường hàng ngày.</p>
            <p><strong>Không áp lực thi cử:</strong> Nếu em đọc vấp, phát âm nhầm từ hoặc ngập ngừng, <em>tuyệt đối đừng dừng lại và đừng lo lắng</em> — cứ tự nhiên đọc tiếp. Đây không phải bài kiểm tra chấm điểm!</p>
            <p><strong>Tự động chuyển câu:</strong> Mỗi câu sẽ hiện trong <strong>{AUDIO_CONFIG.readPhaseSeconds} giây</strong> để đọc, sau đó khóa trong <strong>{AUDIO_CONFIG.restPhaseSeconds} giây</strong> để em nghỉ ngơi và chuẩn bị câu tiếp theo.</p>
          </div>
          <div className="language-guidance-callout">
            <span className="guidance-icon" aria-hidden="true">💡</span>
            <div>
              <strong>Mẹo nhỏ:</strong> Nếu em đọc xong câu trước khi hết 7 giây, em chỉ cần ngồi đợi trong yên lặng, hệ thống sẽ tự động chuyển câu.
            </div>
          </div>
          <div
            className={`calibration-pass calibration-pass--${
              recorder.noiseCalibration?.qcClass === "WARNING" || recorder.speechCalibration?.qcClass === "WARNING"
                ? "warning"
                : "pass"
            }`}
          >
            Độ chuẩn micro: {
              recorder.noiseCalibration?.qcClass === "WARNING" || recorder.speechCalibration?.qcClass === "WARNING"
                ? "Đạt yêu cầu (có tiếng ồn nền nhẹ, vẫn hợp lệ)"
                : "Rất tốt (đạt chuẩn chất lượng cao)"
            }
          </div>
          <AudioMeter dbfs={recorder.meter.rmsDbfs} peakDbfs={recorder.meter.peakDbfs} />
          <PromptList recorder={recorder} activeIndex={-1} phase="READ" />
          <div style={{ display: "flex", gap: "10px", marginTop: "16px" }}>
            <button className="button button--primary" onClick={() => void recorder.startBlock()}>
              Bắt Đầu Đọc Block {recorder.blockNumber} (Start)
            </button>
            <button className="button button--secondary" onClick={recorder.editSpeakerProfile}>
              Đổi Cài Đặt (Settings)
            </button>
          </div>
          <p className="forced-pacing-note">
            Tự động chuyển câu · {AUDIO_CONFIG.readPhaseSeconds}s Đọc · {AUDIO_CONFIG.restPhaseSeconds}s Nghỉ · Tổng cộng {AUDIO_CONFIG.blockRecordingSeconds}s / block
          </p>
        </section>
      );
    case "RECORDING": {
      const { position } = recorder;
      const isRead = position.phase === "READ";
      const remaining = Math.max(0, Math.ceil((position.phaseDurationMs - position.elapsedInPhaseMs) / 1_000));
      return (
        <section className={`screen teleprompter ${isRead ? "teleprompter--read" : "teleprompter--rest"}`}>
          <div className={`phase-banner ${isRead ? "phase-banner--read" : "phase-banner--rest"}`} role="status" aria-live="polite">
            <span className="phase-icon" aria-hidden="true">{isRead ? "●" : "🔒"}</span>
            <div>
              <strong>{isRead ? "READ · ĐỌC TO CÂU NÀY" : "REST · NGHỈ NGƠI & YÊN LẶNG"}</strong>
              <small>Còn {remaining} giây</small>
            </div>
          </div>
          <div className={`phase-progress ${isRead ? "phase-progress--read" : "phase-progress--rest"}`} aria-hidden="true">
            <span style={{ width: `${position.progress * 100}%` }} />
          </div>
          <div className="teleprompter-meta">
            <span>Câu {position.promptIndex + 1} / {AUDIO_CONFIG.promptsPerBlock}</span>
            <span>
              {recorder.speakerProfile.speakerId} · Block {recorder.blockNumber} / {recorder.blockCount}
              {recorder.attemptNumber > 1 ? ` (Lần thử ${recorder.attemptNumber})` : ""}
            </span>
          </div>
          <PromptList recorder={recorder} activeIndex={position.promptIndex} phase={position.phase} />
          <AudioMeter dbfs={recorder.meter.rmsDbfs} peakDbfs={recorder.meter.peakDbfs} showWarning={false} />
          <div className="teleprompter-footer">
            <p className="forced-pacing-note">Đang ghi âm liên tục — hệ thống sẽ tự động chuyển câu tiếp theo.</p>
            <button
              type="button"
              className="button button--emergency"
              onClick={recorder.cancelAndRestartBlock}
              title="Chỉ bấm khi có tiếng ồn lớn bất ngờ (tiếng còi xe, ai đó gọi to) hoặc em bị ho"
            >
              ⚠️ Bị ho hoặc tiếng ồn lớn? Hủy &amp; Đọc lại Block này
            </button>
          </div>
        </section>
      );
    }
    case "UPLOADING":
      return (
        <UploadingScreen
          blockNumber={recorder.blockNumber}
          blockCount={recorder.blockCount}
          speakerId={recorder.speakerProfile.speakerId}
        />
      );
    case "UPLOAD_ERROR":
      return (
        <section className="screen screen--center">
          <div className="error-symbol" aria-hidden="true">!</div>
          <p className="eyebrow">Quá trình tải lên bị gián đoạn</p>
          <h1>Bản ghi vẫn được lưu trong bộ nhớ tạm</h1>
          <p>{recorder.errorMessage}</p>
          <button className="button button--primary" onClick={() => void recorder.retryUpload()}>
            Thử Tải Lại Lên Máy Chủ (Retry Upload)
          </button>
          <p className="forced-pacing-note">Vui lòng không đóng trang web để tránh mất dữ liệu block vừa đọc.</p>
        </section>
      );
    case "BLOCK_SAVED": {
      const isLastBlock = recorder.blockNumber === recorder.blockCount;
      const severe = recorder.blockClipping === "SEVERE";
      return (
        <section className="screen screen--center breath-screen">
          <div className="success-check" aria-hidden="true">✓</div>
          <p className="eyebrow">Đã lưu trữ thành công</p>
          <h1>Block {recorder.blockNumber} Đã Được Lưu An Toàn</h1>
          <p>
            Bản ghi Block {recorder.blockNumber} của mã <strong>{recorder.speakerProfile.speakerId}</strong> đã được máy chủ tiếp nhận thành công.
            {!severe && " Em hãy hít thở sâu, uống một ngụm nước rồi bắt đầu block tiếp theo nhé!"}
          </p>
          {recorder.blockClipping !== "NONE" && (
            <div className="language-guidance-callout" role="status" style={{ maxWidth: "520px", margin: "12px auto" }}>
              <span className="guidance-icon" aria-hidden="true">🎙️</span>
              <div>
                {severe
                  ? "Giọng đọc trong block này bị quá to nên âm thanh bị méo. Em hãy để micro xa miệng khoảng 1 gang tay, hơi lệch sang một bên, rồi đọc lại block này với giọng bình thường nhé."
                  : "Có vài chỗ giọng đọc hơi quá to. Ở block tiếp theo, em hãy để micro xa miệng khoảng 1 gang tay và đọc với giọng bình thường, kể cả câu đầu tiên nhé."}
              </div>
            </div>
          )}
          <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "center", gap: "10px", marginTop: "16px" }}>
            {severe && (
              <button className="button button--primary" onClick={recorder.prepareRetry}>
                Đọc Lại Block {recorder.blockNumber} (Record Again)
              </button>
            )}
            {isLastBlock ? (
              <button className={`button ${severe ? "button--secondary" : "button--primary"}`} onClick={recorder.finishSession}>
                Hoàn Thành (Finish)
              </button>
            ) : (
              <button className={`button ${severe ? "button--secondary" : "button--primary"}`} onClick={() => void recorder.startNextBlock()}>
                {severe ? `Bỏ qua, sang Block ${recorder.blockNumber + 1}` : `Bắt Đầu Block ${recorder.blockNumber + 1} →`}
              </button>
            )}
          </div>
        </section>
      );
    }
    case "CAPTURE_ERROR": {
      const isInterruption =
        recorder.errorMessage?.toLowerCase().includes("cough") ||
        recorder.errorMessage?.toLowerCase().includes("interruption") ||
        recorder.errorMessage?.toLowerCase().includes("stopped");
      return (
        <section className="screen screen--center">
          <div className="error-symbol" aria-hidden="true">{isInterruption ? "☕" : "!"}</div>
          <p className="eyebrow">{isInterruption ? "Nghỉ ngơi / Gián đoạn" : "Block bị gián đoạn"}</p>
          <h1>{isInterruption ? "Nghỉ ngơi một chút" : "Bắt đầu lại block này"}</h1>
          <p>{recorder.errorMessage}</p>
          <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "center", gap: "10px", marginTop: "16px" }}>
            <button className="button button--primary" onClick={recorder.prepareRetry}>
              Chuẩn Bị Lại Block {recorder.blockNumber} (Lần thử {recorder.attemptNumber + 1})
            </button>
            <button className="button button--secondary" onClick={() => void recorder.retryCapture()}>
              Ghi Âm Lại Ngay Bây Giờ
            </button>
          </div>
        </section>
      );
    }
    case "COMPLETE":
      return (
        <section className="screen screen--center">
          <div className="success-check" aria-hidden="true">🎉</div>
          <p className="eyebrow">Hoàn Thành Toàn Bộ Buổi Ghi Âm</p>
          <h1>Chúc mừng em đã hoàn thành tất cả {recorder.blockCount * AUDIO_CONFIG.promptsPerBlock} câu!</h1>
          <p>
            Toàn bộ {recorder.blockCount} block ghi âm của mã <strong>{recorder.speakerProfile.speakerId}</strong> đã
            được lưu trữ an toàn trên đám mây nghiên cứu.
          </p>
          <div className="language-guidance-callout" style={{ maxWidth: "500px", margin: "16px auto" }}>
            <span className="guidance-icon" aria-hidden="true">❤️</span>
            <div>
              Cảm ơn em rất nhiều vì sự kiên nhẫn và đóng góp quý báu cho đề tài nghiên cứu ngữ âm tiếng Anh của học sinh Việt Nam!
            </div>
          </div>
          <button className="button button--secondary" onClick={recorder.editSpeakerProfile} style={{ marginTop: "16px" }}>
            Bắt Đầu Buổi Ghi Âm Cho Học Sinh Mới
          </button>
        </section>
      );
  }
}

function UploadingScreen({ blockNumber, blockCount, speakerId }: { blockNumber: number; blockCount: number; speakerId: string }) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = window.setTimeout(() => setSlow(true), 10_000);
    return () => window.clearTimeout(timer);
  }, []);
  const isLastBlock = blockNumber >= blockCount;
  return (
    <section className="screen screen--center breath-screen" role="status" aria-live="polite">
      <div className="breath-icon" aria-hidden="true">◌</div>
      <p className="eyebrow">Đã đọc xong Block {blockNumber} / {blockCount}</p>
      <h1>Hệ thống đang lưu bản ghi...</h1>
      <p className="processing-reminder">
        <strong>Buổi ghi âm sẽ tiếp tục sau vài giây, em đợi một chút nhé</strong>
        <br />
        Việc lưu bản ghi thường mất vài giây. Em không cần bấm gì cả, chỉ cần chờ trên trang này.
        {isLastBlock
          ? " Màn hình hoàn thành sẽ hiện ra khi lưu xong."
          : ` Nút "Bắt Đầu Block ${blockNumber + 1}" sẽ tự hiện ra khi lưu xong.`}
      </p>
      <div className="spinner" aria-hidden="true" />
      {slow && (
        <p className="calibration-warning">
          Mạng đang hơi chậm nên việc lưu lâu hơn bình thường. Hệ thống vẫn đang xử lý — em vui lòng tiếp tục chờ.
        </p>
      )}
      <strong className="upload-lock">
        Vui lòng không tải lại, không đóng trang web và không khóa màn hình. Bản ghi của {speakerId} đang được gửi đến máy chủ an toàn.
      </strong>
    </section>
  );
}

function CalibrationReading({ label, value, suffix }: { label: string; value: number | undefined; suffix: string }) {
  if (value === undefined) return null;
  return <div className="calibration-reading"><span>{label}</span><strong>{value.toFixed(1)} {suffix}</strong></div>;
}

function PromptList({
  recorder,
  activeIndex,
  phase
}: {
  recorder: ReturnType<typeof useBlockRecorder>;
  activeIndex: number;
  phase: "READ" | "REST" | "COMPLETE";
}) {
  const activeItemRef = useRef<HTMLLIElement | null>(null);
  useEffect(() => {
    if (activeIndex >= 0) activeItemRef.current?.scrollIntoView({ block: "center" });
  }, [activeIndex]);

  return (
    <ol className="prompt-list" aria-label={`Block ${recorder.blockNumber} sentences`}>
      {recorder.currentBlock.prompts.map((prompt, index) => {
        const active = index === activeIndex;
        const completed = activeIndex >= 0 && index < activeIndex;
        return (
          <li
            key={prompt.promptId}
            ref={active ? activeItemRef : undefined}
            className={`${active ? "prompt-list__item--active" : ""} ${active && phase === "REST" ? "prompt-list__item--rest" : ""} ${completed ? "prompt-list__item--complete" : ""}`}
            aria-current={active ? "step" : undefined}
          >
            <span>{index + 1}</span><strong>{prompt.text}</strong>
          </li>
        );
      })}
    </ol>
  );
}
