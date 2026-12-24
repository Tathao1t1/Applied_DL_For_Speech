import type { DeviceAudit, NoiseCalibrationResult, RecordingResult, SpeechCalibrationResult } from "../audio/audioTypes";
import type { Prompt } from "../data/prompts";

export type RecorderState =
  | "INIT"
  | "REQUESTING_PERMISSION"
  | "DEVICE_AUDIT"
  | "AWAITING_CALIBRATION"
  | "CALIBRATING_SILENCE"
  | "AWAITING_SPEECH_TEST"
  | "CALIBRATING_SPEECH"
  | "PROMPT_READY"
  | "RECORDING"
  | "REVIEW_GATE"
  | "UPLOADING"
  | "CALIBRATION_FAILED"
  | "CALIBRATION_INVALIDATED"
  | "HARDWARE_ERROR";

export interface RecorderContext {
  state: RecorderState;
  deviceAudit: DeviceAudit | null;
  noiseCalibration: NoiseCalibrationResult | null;
  speechCalibration: SpeechCalibrationResult | null;
  recording: RecordingResult | null;
  prompt: Prompt;
  attemptNumber: number;
  userRerecordCount: number;
  technicalRetryCount: number;
  playbackSatisfied: boolean;
  notice: string | null;
  errorMessage: string | null;
  uploadSucceeded: boolean;
}

export type RecorderEvent =
  | { type: "USER_START" }
  | { type: "PERMISSION_GRANTED" }
  | { type: "AUDIT_OK"; audit: DeviceAudit }
  | { type: "AUDIT_BLOCKED"; audit: DeviceAudit }
  | { type: "BEGIN_SILENCE" }
  | { type: "SILENCE_COMPLETE"; result: NoiseCalibrationResult }
  | { type: "BEGIN_SPEECH" }
  | { type: "SPEECH_COMPLETE"; result: SpeechCalibrationResult }
  | { type: "RETRY_CALIBRATION" }
  | { type: "START_RECORDING" }
  | { type: "RECORDING_COMPLETE"; recording: RecordingResult }
  | { type: "PLAYBACK_SATISFIED" }
  | { type: "RERECORD" }
  | { type: "SUBMIT" }
  | { type: "UPLOAD_SUCCESS" }
  | { type: "UPLOAD_FAILURE"; message: string }
  | { type: "NEXT_PROMPT"; prompt: Prompt }
  | { type: "TECHNICAL_RETRY"; calibrationInvalidated: boolean; message: string }
  | { type: "CALIBRATION_INVALIDATED"; message: string }
  | { type: "HARDWARE_FAILURE"; message: string }
  | { type: "CHECK_DEVICE_AGAIN" };
