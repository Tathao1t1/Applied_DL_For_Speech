import type { RecorderContext, RecorderEvent, RecorderState } from "./recorderTypes";

export const initialRecorderContext = (prompt: RecorderContext["prompt"]): RecorderContext => ({
  state: "INIT",
  deviceAudit: null,
  noiseCalibration: null,
  speechCalibration: null,
  recording: null,
  prompt,
  attemptNumber: 1,
  userRerecordCount: 0,
  technicalRetryCount: 0,
  playbackSatisfied: false,
  notice: null,
  errorMessage: null,
  uploadSucceeded: false
});

const allowed: Record<RecorderState, ReadonlySet<RecorderEvent["type"]>> = {
  INIT: new Set(["USER_START"]),
  REQUESTING_PERMISSION: new Set(["PERMISSION_GRANTED", "HARDWARE_FAILURE"]),
  DEVICE_AUDIT: new Set(["AUDIT_OK", "AUDIT_BLOCKED", "HARDWARE_FAILURE"]),
  AWAITING_CALIBRATION: new Set(["BEGIN_SILENCE", "CALIBRATION_INVALIDATED", "HARDWARE_FAILURE"]),
  CALIBRATING_SILENCE: new Set(["SILENCE_COMPLETE", "TECHNICAL_RETRY", "CALIBRATION_INVALIDATED", "HARDWARE_FAILURE"]),
  AWAITING_SPEECH_TEST: new Set(["BEGIN_SPEECH", "RETRY_CALIBRATION", "CALIBRATION_INVALIDATED", "HARDWARE_FAILURE"]),
  CALIBRATING_SPEECH: new Set(["SPEECH_COMPLETE", "TECHNICAL_RETRY", "CALIBRATION_INVALIDATED", "HARDWARE_FAILURE"]),
  PROMPT_READY: new Set(["START_RECORDING", "CALIBRATION_INVALIDATED", "HARDWARE_FAILURE"]),
  RECORDING: new Set(["RECORDING_COMPLETE", "TECHNICAL_RETRY", "CALIBRATION_INVALIDATED", "HARDWARE_FAILURE"]),
  REVIEW_GATE: new Set(["PLAYBACK_SATISFIED", "RERECORD", "SUBMIT", "CALIBRATION_INVALIDATED", "HARDWARE_FAILURE"]),
  UPLOADING: new Set(["UPLOAD_SUCCESS", "UPLOAD_FAILURE", "NEXT_PROMPT"]),
  CALIBRATION_FAILED: new Set(["RETRY_CALIBRATION", "CALIBRATION_INVALIDATED", "HARDWARE_FAILURE"]),
  CALIBRATION_INVALIDATED: new Set(["RETRY_CALIBRATION", "CHECK_DEVICE_AGAIN", "HARDWARE_FAILURE"]),
  HARDWARE_ERROR: new Set(["USER_START", "CHECK_DEVICE_AGAIN"])
};

export function canTransition(state: RecorderState, event: RecorderEvent): boolean {
  if (!allowed[state].has(event.type)) return false;
  if (state === "REVIEW_GATE" && event.type === "SUBMIT") return false;
  return true;
}

export function recorderReducer(context: RecorderContext, event: RecorderEvent): RecorderContext {
  if (event.type === "SUBMIT" && context.state === "REVIEW_GATE" && context.playbackSatisfied) {
    return { ...context, state: "UPLOADING", errorMessage: null };
  }
  if (!canTransition(context.state, event)) return context;

  switch (event.type) {
    case "USER_START":
    case "CHECK_DEVICE_AGAIN":
      return { ...context, state: "REQUESTING_PERMISSION", errorMessage: null, notice: null, uploadSucceeded: false };
    case "PERMISSION_GRANTED":
      return { ...context, state: "DEVICE_AUDIT" };
    case "AUDIT_OK":
      return { ...context, state: "AWAITING_CALIBRATION", deviceAudit: event.audit };
    case "AUDIT_BLOCKED":
      return { ...context, state: "CALIBRATION_INVALIDATED", deviceAudit: event.audit };
    case "BEGIN_SILENCE":
      return { ...context, state: "CALIBRATING_SILENCE", noiseCalibration: null, speechCalibration: null };
    case "SILENCE_COMPLETE":
      if (event.result.hardwareSignalFailure) {
        return { ...context, state: "HARDWARE_ERROR", noiseCalibration: event.result, errorMessage: "We can't hear you. Check your microphone permission and make sure your microphone is not muted." };
      }
      return {
        ...context,
        state: event.result.qcClass === "FAIL" ? "CALIBRATION_FAILED" : "AWAITING_SPEECH_TEST",
        noiseCalibration: event.result
      };
    case "BEGIN_SPEECH":
      return { ...context, state: "CALIBRATING_SPEECH" };
    case "SPEECH_COMPLETE":
      return {
        ...context,
        state: event.result.qcClass === "FAIL" ? "CALIBRATION_FAILED" : "PROMPT_READY",
        speechCalibration: event.result
      };
    case "RETRY_CALIBRATION":
      return { ...context, state: "AWAITING_CALIBRATION", noiseCalibration: null, speechCalibration: null, notice: null };
    case "START_RECORDING":
      return { ...context, state: "RECORDING", recording: null, playbackSatisfied: false, notice: null };
    case "RECORDING_COMPLETE":
      return { ...context, state: "REVIEW_GATE", recording: event.recording };
    case "PLAYBACK_SATISFIED":
      return { ...context, playbackSatisfied: true };
    case "RERECORD":
      return {
        ...context,
        state: "PROMPT_READY",
        recording: null,
        playbackSatisfied: false,
        attemptNumber: context.attemptNumber + 1,
        userRerecordCount: context.userRerecordCount + 1
      };
    case "UPLOAD_SUCCESS":
      return { ...context, uploadSucceeded: true };
    case "UPLOAD_FAILURE":
      return { ...context, state: "REVIEW_GATE", errorMessage: event.message };
    case "NEXT_PROMPT":
      if (!context.uploadSucceeded) return context;
      return {
        ...context,
        state: "PROMPT_READY",
        prompt: event.prompt,
        recording: null,
        attemptNumber: 1,
        userRerecordCount: 0,
        technicalRetryCount: 0,
        playbackSatisfied: false,
        notice: null,
        errorMessage: null,
        uploadSucceeded: false
      };
    case "TECHNICAL_RETRY":
      return {
        ...context,
        state: event.calibrationInvalidated ? "CALIBRATION_INVALIDATED" : "PROMPT_READY",
        recording: null,
        playbackSatisfied: false,
        attemptNumber: context.attemptNumber + 1,
        technicalRetryCount: context.technicalRetryCount + 1,
        notice: event.message
      };
    case "CALIBRATION_INVALIDATED":
      return { ...context, state: "CALIBRATION_INVALIDATED", recording: null, notice: event.message };
    case "HARDWARE_FAILURE":
      return { ...context, state: "HARDWARE_ERROR", errorMessage: event.message };
    default:
      return context;
  }
}
