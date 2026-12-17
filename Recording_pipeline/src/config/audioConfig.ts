export const AUDIO_CONFIG = {
  promptsPerBlock: 10,
  readPhaseSeconds: 7,
  restPhaseSeconds: 3,
  promptWindowSeconds: 10,
  blockRecordingSeconds: 100,
  maxRecordingSeconds: 15,
  preRollSeconds: 0.5,
  silenceCalibrationSeconds: 5,
  silenceWarmupSeconds: 0.5,
  speechCalibrationSeconds: 5,
  // --- EMPIRICAL CALIBRATION GATES (OPTIMIZED FOR HOME & SCHOOL UX) ---
  silencePassDbfs: -40,          // < -40 dBFS: PASS (quiet room)
  silenceFailDbfs: -32,          // -40 to -32 dBFS: WARNING (usable ambient noise, fan/street)
  snrPassDb: 15,                 // >= 15 dB: PASS (clean speech SNR)
  snrMinimumDb: 10,              // 10 to 15 dB: WARNING (MFA/Wav2Vec2 robust floor), < 10 dB: FAIL
  minimumSpeechRmsDbfs: -42,     // Accommodate softer/shy student voices (was -35 dBFS)
  vadMarginDb: 8,                // 8 dB above noise floor to detect speech energy
  vadFrameMilliseconds: 20,
  nearClipAmplitude: 0.99,
  clippingThresholdDbfs: -1.0,
  clippingMinimumSamples: 24,
  clippingMinimumRun: 3,
  // Voice check must leave headroom: phrase peaks above this fail as "too loud",
  // because students read louder in real blocks than in the 5 s check.
  speechHeadroomPeakDbfs: -6,
  // Block-level clipping: MILD uses clippingMinimumSamples/Run; SEVERE when this
  // fraction of all block samples is near full scale (0.1% = ~100 ms per 100 s block).
  blockClippingSevereRatio: 0.001,
  meterUpdatesPerSecond: 10,
  nearZeroAmplitude: 1e-7,
  nearZeroFailureFraction: 0.999,
  reviewShortSeconds: 8,
  reviewLongFraction: 0.8
} as const;

export const SPEECH_CALIBRATION_PHRASE =
  "I'm practicing speaking English by participating in a research project.";

export const REQUESTED_AUDIO_CONSTRAINTS: MediaTrackConstraints = {
  channelCount: 1,
  echoCancellation: false,
  noiseSuppression: false,
  autoGainControl: false
};

export const DEVELOPMENT_DIAGNOSTICS = import.meta.env.DEV;
