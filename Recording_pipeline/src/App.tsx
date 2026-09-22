import { useEffect, useRef } from "react";
import { AudioMeter } from "./components/AudioMeter";
import { CalibrationProgress } from "./components/CalibrationProgress";
import { SpeakerSetupScreen } from "./components/SpeakerSetupScreen";
import { AUDIO_CONFIG } from "./config/audioConfig";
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
            {recorder.state !== "SPEAKER_SETUP"
              ? `${recorder.speakerProfile.speakerId} (${recorder.speakerProfile.gender}, ${recorder.speakerProfile.region})`
              : "Autonomous pronunciation study"}
          </span>
        </div>
        {recorder.state !== "SPEAKER_SETUP" && (
          <div className="block-count">Block {recorder.blockNumber} of {recorder.blockCount}</div>
        )}
      </header>
      <div className="card block-card">{renderScreen(recorder)}</div>
      <footer>Continuous native-rate Float32 capture · 10 sentences per block · Cloud Ingestion</footer>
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
    case "MIC_SETUP":
      return (
        <section className="screen hero">
          <div className="hero__icon" aria-hidden="true"><span /></div>
          <p className="eyebrow">Microphone setup · {recorder.speakerProfile.speakerId}</p>
          <h1>Prepare for your recording session</h1>
          <p>
            Participant <strong>{recorder.speakerProfile.speakerId}</strong> will read 60 sentences in six blocks.
            Each block contains 10 automatically paced sentences and lasts 2 minutes 10 seconds.
          </p>
          <div className="privacy-note">
            <span aria-hidden="true">●</span> Use your built-in or wired microphone in a quiet room.
          </div>
          <div style={{ display: "flex", gap: "10px", marginTop: "16px" }}>
            <button className="button button--primary" onClick={() => void recorder.initializeMicrophone()}>
              Enable Microphone
            </button>
            <button className="button button--secondary" onClick={recorder.editSpeakerProfile}>
              Edit Participant
            </button>
          </div>
        </section>
      );
    case "ROOM_CHECK_READY":
      return (
        <section className="screen screen--center calibration-screen">
          <p className="eyebrow">Microphone check 1 of 2</p>
          <h1>Check the room</h1>
          <p>Stay completely quiet for five seconds. The result will appear automatically.</p>
          {recorder.errorMessage && <div className="calibration-warning">{recorder.errorMessage}</div>}
          <AudioMeter dbfs={recorder.meter.rmsDbfs} />
          <button className="button button--primary" onClick={() => void recorder.startRoomCheck()}>
            Start 5-Second Room Check
          </button>
        </section>
      );
    case "ROOM_CHECKING":
      return (
        <section className="screen screen--center calibration-screen">
          <div className="listening-orb" aria-hidden="true" />
          <p className="eyebrow">Room check in progress</p>
          <h1>Stay quiet</h1>
          <CalibrationProgress durationSeconds={AUDIO_CONFIG.silenceCalibrationSeconds} />
          <AudioMeter dbfs={recorder.meter.rmsDbfs} />
        </section>
      );
    case "ROOM_CHECK_FAILED": {
      const noSignal = recorder.noiseCalibration?.hardwareSignalFailure;
      return (
        <section className="screen screen--center calibration-screen">
          <div className="error-symbol" aria-hidden="true">!</div>
          <p className="eyebrow">Room check · needs attention</p>
          <h1>{noSignal ? "No microphone signal detected" : "The room is too noisy"}</h1>
          <p>
            {noSignal
              ? "Check that the microphone is connected and not muted."
              : "Move to a quieter place, close doors or windows, and try again."}
          </p>
          <CalibrationReading label="Room level" value={recorder.noiseCalibration?.rmsDbfs} suffix="dBFS" />
          <button className="button button--primary" onClick={recorder.retryCalibration}>
            Try Room Check Again
          </button>
        </section>
      );
    }
    case "VOICE_CHECK_READY":
      return (
        <section className="screen screen--center calibration-screen">
          <p className="eyebrow">Microphone check 2 of 2</p>
          <h1>Check your speaking level</h1>
          <p>When the check starts, read this sentence once in your normal voice:</p>
          <blockquote>{"The quick brown fox jumps over the lazy dog."}</blockquote>
          {recorder.noiseCalibration?.qcClass === "WARNING" ? (
            <div className="calibration-warning">Room check: usable, but some background noise was detected.</div>
          ) : (
            <div className="calibration-pass">Room check: passed</div>
          )}
          <button className="button button--primary" onClick={() => void recorder.startVoiceCheck()}>
            Start Voice Check
          </button>
        </section>
      );
    case "VOICE_CHECKING":
      return (
        <section className="screen screen--center calibration-screen">
          <div className="listening-orb listening-orb--voice" aria-hidden="true" />
          <p className="eyebrow">Voice check in progress</p>
          <h1>Read naturally</h1>
          <blockquote>{"The quick brown fox jumps over the lazy dog."}</blockquote>
          <CalibrationProgress durationSeconds={AUDIO_CONFIG.speechCalibrationSeconds} />
          <AudioMeter dbfs={recorder.meter.rmsDbfs} />
        </section>
      );
    case "VOICE_CHECK_FAILED":
      return (
        <section className="screen screen--center calibration-screen">
          <div className="error-symbol" aria-hidden="true">!</div>
          <p className="eyebrow">Voice check · needs attention</p>
          <h1>Adjust your microphone</h1>
          <p>
            {recorder.speechCalibration?.clippingDetected
              ? "Your voice clipped. Move the microphone a little farther away and speak normally."
              : "Your voice was too quiet or unclear. Move slightly closer and speak in your normal voice."}
          </p>
          <CalibrationReading label="Voice level" value={recorder.speechCalibration?.speechRmsDbfs} suffix="dBFS" />
          <CalibrationReading label="Signal-to-noise" value={recorder.speechCalibration?.snrDb} suffix="dB" />
          <button className="button button--primary" onClick={recorder.retryCalibration}>
            Repeat Both Checks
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
            {recorder.speakerProfile.speakerId} · Block {recorder.blockNumber} ready
          </p>
          <h1>Read as naturally as possible</h1>
          <div className="student-instructions">
            <p>Read each highlighted sentence once, using your normal voice and speaking pace.</p>
            <p>If you finish early, wait quietly. During REST / STAY QUIET, do not speak.</p>
            <p>The sentences advance automatically. Keep this page visible and do not refresh it.</p>
          </div>
          <div
            className={`calibration-pass calibration-pass--${
              recorder.noiseCalibration?.qcClass === "WARNING" || recorder.speechCalibration?.qcClass === "WARNING"
                ? "warning"
                : "pass"
            }`}
          >
            Microphone check: {
              recorder.noiseCalibration?.qcClass === "WARNING" || recorder.speechCalibration?.qcClass === "WARNING"
                ? "usable with a technical warning"
                : "passed"
            }
          </div>
          <AudioMeter dbfs={recorder.meter.rmsDbfs} />
          <PromptList recorder={recorder} activeIndex={-1} phase="READ" />
          <div style={{ display: "flex", gap: "10px", marginTop: "16px" }}>
            <button className="button button--primary" onClick={() => void recorder.startBlock()}>
              Start Block {recorder.blockNumber}
            </button>
            <button className="button button--secondary" onClick={recorder.editSpeakerProfile}>
              Change Settings
            </button>
          </div>
          <p className="forced-pacing-note">No Next or Skip button · 8 seconds to read · 5 seconds to rest</p>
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
              <strong>{isRead ? "READ" : "REST / STAY QUIET"}</strong>
              <small>{remaining} seconds remaining</small>
            </div>
          </div>
          <div className={`phase-progress ${isRead ? "phase-progress--read" : "phase-progress--rest"}`} aria-hidden="true">
            <span style={{ width: `${position.progress * 100}%` }} />
          </div>
          <div className="teleprompter-meta">
            <span>Sentence {position.promptIndex + 1} of {AUDIO_CONFIG.promptsPerBlock}</span>
            <span>{recorder.speakerProfile.speakerId} · Block {recorder.blockNumber} of {recorder.blockCount}</span>
          </div>
          <PromptList recorder={recorder} activeIndex={position.promptIndex} phase={position.phase} />
          <AudioMeter dbfs={recorder.meter.rmsDbfs} />
          <p className="forced-pacing-note">Recording continuously — the next sentence starts automatically.</p>
        </section>
      );
    }
    case "UPLOADING":
      return (
        <section className="screen screen--center breath-screen">
          <div className="breath-icon" aria-hidden="true">◌</div>
          <p className="eyebrow">Block {recorder.blockNumber} recorded</p>
          <h1>Take a Breath</h1>
          <p>Uploading recording for <strong>{recorder.speakerProfile.speakerId}</strong> to secure cloud storage...</p>
          <div className="spinner" aria-hidden="true" />
          <strong className="upload-lock">The next block unlocks after the cloud server confirms receipt.</strong>
        </section>
      );
    case "UPLOAD_ERROR":
      return (
        <section className="screen screen--center">
          <div className="error-symbol" aria-hidden="true">!</div>
          <p className="eyebrow">Upload paused</p>
          <h1>Your block is still in memory</h1>
          <p>{recorder.errorMessage}</p>
          <button className="button button--primary" onClick={() => void recorder.retryUpload()}>
            Retry Cloud Upload
          </button>
          <p className="forced-pacing-note">Do not refresh or close this page until the upload succeeds.</p>
        </section>
      );
    case "BLOCK_SAVED":
      return (
        <section className="screen screen--center breath-screen">
          <div className="success-check" aria-hidden="true">✓</div>
          <p className="eyebrow">Upload confirmed</p>
          <h1>Block {recorder.blockNumber} safely stored in cloud</h1>
          <p>
            Block {recorder.blockNumber} for participant <strong>{recorder.speakerProfile.speakerId}</strong> was accepted.
            Take a breath before starting the next block.
          </p>
          <button className="button button--primary" onClick={() => void recorder.startNextBlock()}>
            Start Block {recorder.blockNumber + 1}
          </button>
        </section>
      );
    case "CAPTURE_ERROR":
      return (
        <section className="screen screen--center">
          <div className="error-symbol" aria-hidden="true">!</div>
          <p className="eyebrow">Block interrupted</p>
          <h1>Restart this block</h1>
          <p>{recorder.errorMessage}</p>
          <button className="button button--primary" onClick={() => void recorder.retryCapture()}>
            Restart Block {recorder.blockNumber}
          </button>
        </section>
      );
    case "COMPLETE":
      return (
        <section className="screen screen--center">
          <div className="success-check" aria-hidden="true">✓</div>
          <p className="eyebrow">Session Complete</p>
          <h1>All {recorder.blockCount * AUDIO_CONFIG.promptsPerBlock} sentences are complete</h1>
          <p>
            All {recorder.blockCount} blocks for participant <strong>{recorder.speakerProfile.speakerId}</strong> were
            successfully committed to cloud storage.
          </p>
          <button className="button button--secondary" onClick={recorder.editSpeakerProfile} style={{ marginTop: "16px" }}>
            Start New Participant Session
          </button>
        </section>
      );
  }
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
