import type { DeviceAudit, NoiseCalibrationResult, QcClass, SpeechCalibrationResult } from "../audio/audioTypes";
import { PROMPT_REGISTRY_VERSION } from "../data/prompts";

export interface RecordingMetadata {
  schema_version: "1.0";
  recorder_version: "phase1-0.1.0";
  prompt_registry_version: string;
  session_id: string;
  prompt_id: string;
  attempt_number: number;
  user_rerecord_count: number;
  technical_retry_count: number;
  audio: {
    context_sample_rate: number;
    track_sample_rate: number | null;
    channel_count: 1;
    wav_encoding: "IEEE_FLOAT_32";
    duration_ms: number;
  };
  client_device: {
    user_agent_string: string;
    platform_hint: DeviceAudit["platformHint"];
    supported_constraints: DeviceAudit["supportedConstraints"];
    requested_constraints: DeviceAudit["requestedConstraints"];
    actual_settings: Omit<DeviceAudit["actualSettings"], "deviceId">;
    track_constraints: MediaTrackConstraints | null;
    track_capabilities: MediaTrackCapabilities | null;
    content_hint_applied: boolean;
    dsp_control_status: DeviceAudit["dspControlStatus"];
    suspected_wireless_input: boolean;
  };
  qc_metrics: {
    noise_rms_dbfs: number;
    noise_peak_dbfs: number;
    speech_rms_dbfs: number;
    speech_peak_dbfs: number;
    snr_db: number;
    near_clip_ratio: number;
    max_near_clip_run: number;
    clipping_detected: boolean;
    speech_too_quiet: boolean;
    dropout_blocks: number;
    silence_qc_class: QcClass;
    speech_qc_class: QcClass;
    overall_qc_class: QcClass;
  };
}

export function createSessionId(now = new Date(), uuid = crypto.randomUUID()): string {
  const timestamp = now.toISOString().replace(/[-:]/g, "").replace(/\.\d{3}Z$/, "Z");
  return `SES_${timestamp}_${uuid}`;
}

export function buildMetadata(input: {
  sessionId: string;
  promptId: string;
  attemptNumber: number;
  userRerecordCount: number;
  technicalRetryCount: number;
  contextSampleRate: number;
  durationMs: number;
  audit: DeviceAudit;
  noise: NoiseCalibrationResult;
  speech: SpeechCalibrationResult;
}): RecordingMetadata {
  const settings = input.audit.actualSettings;
  const observableSettings = {
    channelCount: settings.channelCount,
    sampleRate: settings.sampleRate,
    echoCancellation: settings.echoCancellation,
    noiseSuppression: settings.noiseSuppression,
    autoGainControl: settings.autoGainControl
  };
  const overall: QcClass = input.noise.qcClass === "WARNING" || input.speech.qcClass === "WARNING" ? "WARNING" : "PASS";
  return {
    schema_version: "1.0",
    recorder_version: "phase1-0.1.0",
    prompt_registry_version: PROMPT_REGISTRY_VERSION,
    session_id: input.sessionId,
    prompt_id: input.promptId,
    attempt_number: input.attemptNumber,
    user_rerecord_count: input.userRerecordCount,
    technical_retry_count: input.technicalRetryCount,
    audio: {
      context_sample_rate: input.contextSampleRate,
      track_sample_rate: input.audit.actualSettings.sampleRate,
      channel_count: 1,
      wav_encoding: "IEEE_FLOAT_32",
      duration_ms: Math.round(input.durationMs)
    },
    client_device: {
      user_agent_string: input.audit.userAgentString,
      platform_hint: input.audit.platformHint,
      supported_constraints: input.audit.supportedConstraints,
      requested_constraints: input.audit.requestedConstraints,
      actual_settings: observableSettings,
      track_constraints: input.audit.trackConstraints,
      track_capabilities: input.audit.trackCapabilities,
      content_hint_applied: input.audit.contentHintApplied,
      dsp_control_status: input.audit.dspControlStatus,
      suspected_wireless_input: input.audit.suspectedWirelessInput
    },
    qc_metrics: {
      noise_rms_dbfs: input.noise.rmsDbfs,
      noise_peak_dbfs: input.noise.peakDbfs,
      speech_rms_dbfs: input.speech.speechRmsDbfs,
      speech_peak_dbfs: input.speech.speechPeakDbfs,
      snr_db: input.speech.snrDb,
      near_clip_ratio: input.speech.nearClipRatio,
      max_near_clip_run: input.speech.maxConsecutiveNearClipSamples,
      clipping_detected: input.speech.clippingDetected,
      speech_too_quiet: input.speech.speechTooQuiet,
      dropout_blocks: input.noise.dropoutBlocks + input.speech.dropoutBlocks,
      silence_qc_class: input.noise.qcClass,
      speech_qc_class: input.speech.qcClass,
      overall_qc_class: overall
    }
  };
}

export function recordingBaseName(sessionId: string, promptId: string, attemptNumber: number): string {
  return `${sessionId}_${promptId}_A${String(attemptNumber).padStart(2, "0")}`;
}
