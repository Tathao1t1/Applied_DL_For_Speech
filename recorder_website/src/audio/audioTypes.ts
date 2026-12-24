export type DspControlStatus = "good" | "partial" | "unknown";
export type PlatformHint = "ios" | "android" | "windows" | "macos" | "linux" | "unknown";
export type QcClass = "PASS" | "WARNING" | "FAIL";

export interface CaptureSettings {
  channelCount: number | null;
  sampleRate: number | null;
  echoCancellation: boolean | null;
  noiseSuppression: boolean | null;
  autoGainControl: boolean | null;
  deviceId: string | null;
}

export interface DeviceAudit {
  userAgentString: string;
  platformHint: PlatformHint;
  supportedConstraints: Record<string, boolean>;
  requestedConstraints: {
    channelCount: number;
    echoCancellation: false;
    noiseSuppression: false;
    autoGainControl: false;
  };
  actualSettings: CaptureSettings;
  trackConstraints: MediaTrackConstraints | null;
  trackCapabilities: MediaTrackCapabilities | null;
  dspControlStatus: DspControlStatus;
  suspectedWirelessInput: boolean;
  activeDeviceLabel: string | null;
  contentHintApplied: boolean;
}

export interface AudioMetrics {
  rmsDbfs: number;
  peakDbfs: number;
  nearClipSampleCount: number;
  maxConsecutiveNearClipSamples: number;
  zeroOrNearZeroFraction: number;
  receivedAudioBlocks: number;
  dropoutBlocks: number;
  bufferUsage: number;
}

export interface NoiseCalibrationResult {
  rmsDbfs: number;
  peakDbfs: number;
  zeroOrNearZeroFraction: number;
  receivedAudioBlocks: number;
  dropoutBlocks: number;
  qcClass: QcClass;
  hardwareSignalFailure: boolean;
}

export interface SpeechCalibrationResult {
  speechRmsDbfs: number;
  speechPeakDbfs: number;
  snrDb: number;
  nearClipRatio: number;
  maxConsecutiveNearClipSamples: number;
  clippingDetected: boolean;
  speechTooQuiet: boolean;
  speechTooLoud: boolean;
  activeFrameCount: number;
  dropoutBlocks: number;
  qcClass: QcClass;
}

export interface RecordingResult {
  pcm: Float32Array;
  sampleRate: number;
  durationMs: number;
  metrics: AudioMetrics;
}

export type CapturePurpose = "silence" | "speech" | "recording" | "block";

export type WorkletCommand =
  | { type: "set-mode"; mode: "idle" | "preroll" }
  | { type: "start-capture"; purpose: CapturePurpose; warmupFrames?: number }
  | { type: "stop-capture" }
  | { type: "abort-capture" };

export type WorkletMessage =
  | { type: "ready"; capacityFrames: number }
  | { type: "meter"; metrics: AudioMetrics }
  | { type: "capture-progress"; purpose: CapturePurpose; capturedFrames: number }
  | { type: "capture-started"; purpose: CapturePurpose }
  | { type: "capture-complete"; purpose: CapturePurpose; pcm: Float32Array; metrics: AudioMetrics }
  | { type: "capture-aborted" }
  | { type: "error"; code: "BUFFER_OVERFLOW" | "PROCESSING_ERROR"; message: string };
