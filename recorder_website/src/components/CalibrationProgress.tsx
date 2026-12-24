import { useEffect, useState } from "react";

export function CalibrationProgress({ durationSeconds }: { durationSeconds: number }) {
  const [elapsedSeconds, setElapsedSeconds] = useState(0);

  useEffect(() => {
    const startedAt = performance.now();
    const timer = window.setInterval(() => {
      setElapsedSeconds(Math.min(durationSeconds, (performance.now() - startedAt) / 1000));
    }, 100);
    return () => window.clearInterval(timer);
  }, [durationSeconds]);

  const remainingSeconds = Math.max(0, Math.ceil(durationSeconds - elapsedSeconds));
  const progress = Math.min(100, elapsedSeconds / durationSeconds * 100);

  return (
    <div className="calibration-progress" role="timer" aria-live="polite">
      <div className="calibration-progress__track" aria-hidden="true">
        <span style={{ width: `${progress}%` }} />
      </div>
      <strong>{remainingSeconds > 0 ? `${remainingSeconds} seconds remaining` : "Checking result…"}</strong>
      <span>Your result will appear automatically.</span>
    </div>
  );
}
