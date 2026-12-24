import { useRef, useState } from "react";
import { AUDIO_CONFIG } from "../config/audioConfig";

interface ReviewGateProps {
  url: string;
  durationSeconds: number;
  playbackSatisfied: boolean;
  onSatisfied: () => void;
  onRerecord: () => void;
  onSubmit: () => void;
}

export function ReviewGate({ url, durationSeconds, playbackSatisfied, onSatisfied, onRerecord, onSubmit }: ReviewGateProps) {
  const [listenedSeconds, setListenedSeconds] = useState(0);
  const lastTimeRef = useRef(0);
  const required = durationSeconds <= AUDIO_CONFIG.reviewShortSeconds
    ? durationSeconds
    : durationSeconds * AUDIO_CONFIG.reviewLongFraction;

  const accountPlayback = (audio: HTMLAudioElement) => {
    const delta = audio.currentTime - lastTimeRef.current;
    lastTimeRef.current = audio.currentTime;
    if (!audio.seeking && delta > 0 && delta < 1.25) {
      setListenedSeconds((previous) => {
        const next = Math.min(durationSeconds, previous + delta);
        if (durationSeconds > AUDIO_CONFIG.reviewShortSeconds && next + 0.15 >= required) onSatisfied();
        return next;
      });
    }
  };

  return (
    <section className="screen">
      <p className="eyebrow">Review your recording</p>
      <h1>Listen before you submit</h1>
      <p>Check that your whole sentence is clear, including the final sound.</p>
      <audio
        className="audio-player"
        controls
        preload="metadata"
        src={url}
        onPlay={(event) => { lastTimeRef.current = event.currentTarget.currentTime; }}
        onSeeking={() => { lastTimeRef.current = Number.NaN; }}
        onSeeked={(event) => { lastTimeRef.current = event.currentTarget.currentTime; }}
        onTimeUpdate={(event) => accountPlayback(event.currentTarget)}
        onEnded={() => { if (durationSeconds <= AUDIO_CONFIG.reviewShortSeconds) onSatisfied(); }}
      />
      <div className="listen-progress" aria-label="Required listening progress">
        <span style={{ width: `${Math.min(100, listenedSeconds / Math.max(required, 0.001) * 100)}%` }} />
      </div>
      <p className="helper">{playbackSatisfied ? "Review complete. You can submit now." : "Please listen to enough of the recording to continue."}</p>
      <button className="button button--primary" disabled={!playbackSatisfied} onClick={onSubmit}>Submit Recording</button>
      <button className="button button--secondary" onClick={onRerecord}>Re-record</button>
    </section>
  );
}
