import type {
  AudioMetrics,
  DeviceAudit,
  NoiseCalibrationResult,
  QcClass,
  SpeechCalibrationResult
} from "../audio/audioTypes";
import { PROMPT_REGISTRY_VERSION } from "../data/prompts";
import type { EducationLevel, Grade, Region, SpeakerProfile } from "../config/speakerSession";
import type { PromptBlock, PromptWindow } from "./blockSchedule";

export interface Section5PromptItem {
  prompt_id: string;
  text: string;
  start_ms: number;
  end_ms: number;
}

export interface Section5BlockMetadata {
  speaker_id: string;
  block_id: number;
  gender: "F" | "M";
  education_level: EducationLevel;
  grade: Grade | null;
  region: Region;
  native_sample_rate: number;
  prompts: Section5PromptItem[];
}

export function createSection5Metadata(
  profile: SpeakerProfile,
  block: PromptBlock,
  sampleRate: number,
  measuredWindows?: readonly { prompt_id: string; start_ms: number; end_ms: number }[]
): Section5BlockMetadata {
  return {
    speaker_id: profile.speakerId,
    block_id: block.blockIndex,
    gender: profile.gender,
    education_level: profile.educationLevel,
    grade: profile.grade,
    region: profile.region,
    native_sample_rate: sampleRate,
    prompts: block.prompts.map((p, idx) => {
      const window = measuredWindows?.[idx] ?? block.windows[idx]!;
      return {
        prompt_id: p.promptId,
        text: p.text,
        start_ms: window.start_ms,
        end_ms: window.end_ms
      };
    })
  };
}

export interface BlockRecordingMetadata {
  schema_version: "2.1";
  recorder_version: "phase1-block-0.3.0";
  recording_type: "PROMPT_BLOCK";
  prompt_registry_version: string;
  session_id: string;
  block_id: string;
  block_index: number;
  block_attempt_number: number;
  prompt_windows: readonly PromptWindow[];
  timing: {
    source: "AUDIO_SAMPLE_FRAMES";
    window_ms: 10_000;
    read_ms: 7_000;
    rest_ms: 3_000;
  };
  calibration_qc: {
    algorithm_version: "basic-calibration-v1";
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
    overall_qc_class: Exclude<QcClass, "FAIL">;
  };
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
  capture_metrics: {
    rms_dbfs: number;
    peak_dbfs: number;
    near_clip_sample_count: number;
    max_near_clip_run: number;
    zero_or_near_zero_fraction: number;
    received_audio_blocks: number;
    dropout_blocks: number;
  };
}

export function createBlockMetadata(input: {
  sessionId: string;
  block: PromptBlock;
  attemptNumber: number;
  sampleRate: number;
  durationMs: number;
  audit: DeviceAudit;
  metrics: AudioMetrics;
  noiseCalibration: NoiseCalibrationResult;
  speechCalibration: SpeechCalibrationResult;
}): BlockRecordingMetadata {
  const settings = input.audit.actualSettings;
  return {
    schema_version: "2.1",
    recorder_version: "phase1-block-0.3.0",
    recording_type: "PROMPT_BLOCK",
    prompt_registry_version: PROMPT_REGISTRY_VERSION,
    session_id: input.sessionId,
    block_id: input.block.blockId,
    block_index: input.block.blockIndex,
    block_attempt_number: input.attemptNumber,
    prompt_windows: input.block.windows,
    timing: {
      source: "AUDIO_SAMPLE_FRAMES",
      window_ms: 10_000,
      read_ms: 7_000,
      rest_ms: 3_000
    },
    calibration_qc: {
      algorithm_version: "basic-calibration-v1",
      noise_rms_dbfs: input.noiseCalibration.rmsDbfs,
      noise_peak_dbfs: input.noiseCalibration.peakDbfs,
      speech_rms_dbfs: input.speechCalibration.speechRmsDbfs,
      speech_peak_dbfs: input.speechCalibration.speechPeakDbfs,
      snr_db: input.speechCalibration.snrDb,
      near_clip_ratio: input.speechCalibration.nearClipRatio,
      max_near_clip_run: input.speechCalibration.maxConsecutiveNearClipSamples,
      clipping_detected: input.speechCalibration.clippingDetected,
      speech_too_quiet: input.speechCalibration.speechTooQuiet,
      dropout_blocks: input.noiseCalibration.dropoutBlocks + input.speechCalibration.dropoutBlocks,
      silence_qc_class: input.noiseCalibration.qcClass,
      speech_qc_class: input.speechCalibration.qcClass,
      overall_qc_class:
        input.noiseCalibration.qcClass === "WARNING" || input.speechCalibration.qcClass === "WARNING"
          ? "WARNING"
          : "PASS"
    },
    audio: {
      context_sample_rate: input.sampleRate,
      track_sample_rate: settings.sampleRate,
      channel_count: 1,
      wav_encoding: "IEEE_FLOAT_32",
      duration_ms: Math.round(input.durationMs)
    },
    client_device: {
      user_agent_string: input.audit.userAgentString,
      platform_hint: input.audit.platformHint,
      supported_constraints: input.audit.supportedConstraints,
      requested_constraints: input.audit.requestedConstraints,
      actual_settings: {
        channelCount: settings.channelCount,
        sampleRate: settings.sampleRate,
        echoCancellation: settings.echoCancellation,
        noiseSuppression: settings.noiseSuppression,
        autoGainControl: settings.autoGainControl
      },
      track_constraints: input.audit.trackConstraints,
      track_capabilities: input.audit.trackCapabilities,
      content_hint_applied: input.audit.contentHintApplied,
      dsp_control_status: input.audit.dspControlStatus,
      suspected_wireless_input: input.audit.suspectedWirelessInput
    },
    capture_metrics: {
      rms_dbfs: input.metrics.rmsDbfs,
      peak_dbfs: input.metrics.peakDbfs,
      near_clip_sample_count: input.metrics.nearClipSampleCount,
      max_near_clip_run: input.metrics.maxConsecutiveNearClipSamples,
      zero_or_near_zero_fraction: input.metrics.zeroOrNearZeroFraction,
      received_audio_blocks: input.metrics.receivedAudioBlocks,
      dropout_blocks: input.metrics.dropoutBlocks
    }
  };
}
