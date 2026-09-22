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
  silencePassDbfs: -45,
  silenceFailDbfs: -40,
  snrPassDb: 20,
  snrMinimumDb: 15,
  minimumSpeechRmsDbfs: -35,
  vadMarginDb: 10,
  vadFrameMilliseconds: 20,
  nearClipAmplitude: 0.99,
  clippingThresholdDbfs: -1.0,
  clippingMinimumSamples: 24,
  clippingMinimumRun: 3,
  meterUpdatesPerSecond: 10,
  nearZeroAmplitude: 1e-7,
  nearZeroFailureFraction: 0.999,
  reviewShortSeconds: 8,
  reviewLongFraction: 0.8
} as const;

export const SPEECH_CALIBRATION_PHRASE =
  "The quick brown fox jumps over the lazy dog.";

export const REQUESTED_AUDIO_CONSTRAINTS: MediaTrackConstraints = {
  channelCount: 1,
  echoCancellation: false,
  noiseSuppression: false,
  autoGainControl: false
};

export const DEVELOPMENT_DIAGNOSTICS = import.meta.env.DEV;
