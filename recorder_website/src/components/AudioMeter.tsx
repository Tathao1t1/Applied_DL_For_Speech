import { AUDIO_CONFIG } from "../config/audioConfig";

interface AudioMeterProps {
  /** Short-term RMS level; drives the bar. */
  dbfs: number;
  /** Short-term peak level; drives the clipping warning (RMS never gets near full scale). */
  peakDbfs: number;
  active?: boolean;
  showWarning?: boolean;
}

export function AudioMeter({ dbfs, peakDbfs, active = true, showWarning = true }: AudioMeterProps) {
  const isClipping = active && peakDbfs >= AUDIO_CONFIG.clippingThresholdDbfs;
  const normalized = active ? Math.max(0.04, Math.min(1, (dbfs + 60) / 55)) : 0.04;

  return (
    <div className="meter-container">
      <div
        className={`meter ${isClipping ? "meter--clipping" : ""}`}
        role="meter"
        aria-label="Microphone activity"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(normalized * 100)}
      >
        <span className="meter__fill" style={{ transform: `scaleX(${normalized})` }} />
      </div>
      {showWarning && isClipping && (
        <div className="meter-clipping-warning" role="alert">
          ⚠️ Giọng quá to — em hãy để micro xa miệng hơn một chút (khoảng 1 gang tay).
        </div>
      )}
    </div>
  );
}
