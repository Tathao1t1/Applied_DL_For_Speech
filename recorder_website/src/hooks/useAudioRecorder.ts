import { useCallback, useEffect, useMemo, useReducer, useRef, useState } from "react";
import { AudioEngine } from "../audio/AudioEngine";
import type { AudioMetrics } from "../audio/audioTypes";
import { calculateNoiseCalibration, calculateSpeechCalibration } from "../audio/qc";
import { encodeFloat32Wav } from "../audio/WavEncoder";
import { AUDIO_CONFIG } from "../config/audioConfig";
import { PROMPTS } from "../data/prompts";
import { buildMetadata, createSessionId, recordingBaseName, type RecordingMetadata } from "../recorder/metadata";
import { audioModeForState } from "../recorder/audioMode";
import { initialRecorderContext, recorderReducer } from "../recorder/recorderMachine";
import type { RecorderContext } from "../recorder/recorderTypes";
import { uploadRecording } from "../services/mockUpload";

const EMPTY_METER: AudioMetrics = {
  rmsDbfs: -240,
  peakDbfs: -240,
  nearClipSampleCount: 0,
  maxConsecutiveNearClipSamples: 0,
  zeroOrNearZeroFraction: 1,
  receivedAudioBlocks: 0,
  dropoutBlocks: 0,
  bufferUsage: 0
};

function friendlyMicrophoneError(error: unknown): string {
  const name = error instanceof DOMException ? error.name : "";
  switch (name) {
    case "NotAllowedError":
    case "SecurityError":
      return "Microphone access was not allowed. Please enable microphone permission and try again.";
    case "NotFoundError":
      return "No microphone was found on this device.";
    case "NotReadableError":
      return "The microphone is busy or could not be opened. Close other recording apps and try again.";
    case "OverconstrainedError":
      return "This microphone could not use the requested capture options.";
    default:
      return error instanceof Error ? error.message : "The microphone could not be started.";
  }
}

export interface AudioRecorderController {
  context: RecorderContext;
  meter: AudioMetrics;
  contextSampleRate: number;
  contextState: AudioContextState | "closed";
  audioBlob: Blob | null;
  audioUrl: string | null;
  metadata: RecordingMetadata | null;
  baseName: string | null;
  promptNumber: number;
  promptCount: number;
  isLastPrompt: boolean;
  startSetup: () => Promise<void>;
  startSilenceCalibration: () => Promise<void>;
  startSpeechCalibration: () => Promise<void>;
  retryCalibration: () => void;
  startRecording: () => Promise<void>;
  stopRecording: () => void;
  markPlaybackSatisfied: () => void;
  rerecord: () => void;
  submit: () => Promise<void>;
  nextPrompt: () => void;
}

export function useAudioRecorder(): AudioRecorderController {
  const prompt = PROMPTS[0]!;
  const [context, dispatch] = useReducer(recorderReducer, prompt, initialRecorderContext);
  const [meter, setMeter] = useState<AudioMetrics>(EMPTY_METER);
  const [audioBlob, setAudioBlob] = useState<Blob | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [metadata, setMetadata] = useState<RecordingMetadata | null>(null);
  const [engine] = useState(() => new AudioEngine());
  const [sessionId] = useState(() => createSessionId());
  const [promptIndex, setPromptIndex] = useState(0);
  const contextRef = useRef(context);
  const mountedRef = useRef(true);

  useEffect(() => {
    contextRef.current = context;
  }, [context]);

  useEffect(() => {
    mountedRef.current = true;
    const interruption = (message: string) => {
      const current = contextRef.current;
      engine.abortCapture(message);
      if (current.state === "RECORDING") {
        dispatch({ type: "TECHNICAL_RETRY", calibrationInvalidated: true, message: "The recording was interrupted. Please record the sentence again after recalibrating." });
      } else if (current.state.startsWith("CALIBRATING")) {
        dispatch({ type: "TECHNICAL_RETRY", calibrationInvalidated: true, message });
      } else if (["AWAITING_SPEECH_TEST", "PROMPT_READY", "REVIEW_GATE"].includes(current.state)) {
        setAudioBlob(null);
        setAudioUrl(null);
        setMetadata(null);
        dispatch({ type: "CALIBRATION_INVALIDATED", message });
      }
    };
    const deviceChange = () => {
      const current = contextRef.current;
      if (!["INIT", "REQUESTING_PERMISSION", "DEVICE_AUDIT", "HARDWARE_ERROR"].includes(current.state)) {
        engine.abortCapture("The microphone configuration changed.");
        setAudioBlob(null);
        setAudioUrl(null);
        setMetadata(null);
        dispatch({ type: "CALIBRATION_INVALIDATED", message: "The microphone changed. Please check it and calibrate again." });
      }
    };
    engine.setHandlers({ meter: setMeter, interruption, deviceChange });
    return () => {
      mountedRef.current = false;
      engine.setHandlers({ meter: null, interruption: null, deviceChange: null });
      void engine.cleanup();
    };
  }, [engine]);

  useEffect(() => {
    const mode = audioModeForState(context.state);
    if (mode === "preroll") engine.setPreRoll(true);
    else if (mode === "idle") engine.setPreRoll(false);
  }, [context.state, engine]);

  useEffect(() => () => {
    if (audioUrl) URL.revokeObjectURL(audioUrl);
  }, [audioUrl]);

  const startSetup = useCallback(async () => {
    dispatch(contextRef.current.state === "CALIBRATION_INVALIDATED"
      ? { type: "CHECK_DEVICE_AGAIN" }
      : { type: "USER_START" });
    try {
      const audit = await engine.initializeFromUserGesture();
      if (!mountedRef.current) return;
      dispatch({ type: "PERMISSION_GRANTED" });
      dispatch({ type: audit.suspectedWirelessInput ? "AUDIT_BLOCKED" : "AUDIT_OK", audit });
    } catch (error) {
      if (import.meta.env.DEV) console.error("Microphone setup failed", error);
      dispatch({ type: "HARDWARE_FAILURE", message: friendlyMicrophoneError(error) });
      await engine.cleanup();
    }
  }, [engine]);

  const startSilenceCalibration = useCallback(async () => {
    dispatch({ type: "BEGIN_SILENCE" });
    let stopTimer: number | undefined;
    let watchdogTimer: number | undefined;
    try {
      const capture = engine.capture("silence", AUDIO_CONFIG.silenceWarmupSeconds);
      stopTimer = window.setTimeout(() => engine.stopCapture(), AUDIO_CONFIG.silenceCalibrationSeconds * 1000);
      watchdogTimer = window.setTimeout(
        () => engine.abortCapture("The room check did not finish. Please check the microphone and try again."),
        (AUDIO_CONFIG.silenceCalibrationSeconds + 2) * 1000
      );
      const recording = await capture;
      dispatch({ type: "SILENCE_COMPLETE", result: calculateNoiseCalibration(recording.pcm, recording.metrics) });
    } catch (error) {
      if (contextRef.current.state === "CALIBRATING_SILENCE") {
        dispatch({ type: "HARDWARE_FAILURE", message: friendlyMicrophoneError(error) });
      }
    } finally {
      if (stopTimer !== undefined) window.clearTimeout(stopTimer);
      if (watchdogTimer !== undefined) window.clearTimeout(watchdogTimer);
    }
  }, [engine]);

  const startSpeechCalibration = useCallback(async () => {
    const noise = contextRef.current.noiseCalibration;
    if (!noise) return;
    dispatch({ type: "BEGIN_SPEECH" });
    let stopTimer: number | undefined;
    let watchdogTimer: number | undefined;
    try {
      const capture = engine.capture("speech");
      stopTimer = window.setTimeout(() => engine.stopCapture(), AUDIO_CONFIG.speechCalibrationSeconds * 1000);
      watchdogTimer = window.setTimeout(
        () => engine.abortCapture("The voice check did not finish. Please check the microphone and try again."),
        (AUDIO_CONFIG.speechCalibrationSeconds + 2) * 1000
      );
      const recording = await capture;
      const result = calculateSpeechCalibration(recording.pcm, recording.sampleRate, noise.rmsDbfs, recording.metrics.dropoutBlocks);
      dispatch({ type: "SPEECH_COMPLETE", result });
    } catch (error) {
      if (contextRef.current.state === "CALIBRATING_SPEECH") {
        dispatch({ type: "HARDWARE_FAILURE", message: friendlyMicrophoneError(error) });
      }
    } finally {
      if (stopTimer !== undefined) window.clearTimeout(stopTimer);
      if (watchdogTimer !== undefined) window.clearTimeout(watchdogTimer);
    }
  }, [engine]);

  const retryCalibration = useCallback(() => dispatch({ type: "RETRY_CALIBRATION" }), []);

  const startRecording = useCallback(async () => {
    dispatch({ type: "START_RECORDING" });
    try {
      const recording = await engine.capture("recording");
      const blob = encodeFloat32Wav(recording.pcm, recording.sampleRate);
      setAudioBlob(blob);
      setAudioUrl(URL.createObjectURL(blob));
      setMetadata(null);
      dispatch({ type: "RECORDING_COMPLETE", recording });
    } catch (error) {
      if (contextRef.current.state === "RECORDING") {
        dispatch({ type: "TECHNICAL_RETRY", calibrationInvalidated: false, message: friendlyMicrophoneError(error) });
      }
    }
  }, [engine]);

  const stopRecording = useCallback(() => engine.stopCapture(), [engine]);
  const markPlaybackSatisfied = useCallback(() => dispatch({ type: "PLAYBACK_SATISFIED" }), []);
  const rerecord = useCallback(() => {
    setAudioBlob(null);
    setAudioUrl(null);
    setMetadata(null);
    dispatch({ type: "RERECORD" });
  }, []);

  const currentMetadata = useMemo(() => {
    if (!context.recording || !context.deviceAudit || !context.noiseCalibration || !context.speechCalibration) return null;
    return buildMetadata({
      sessionId,
      promptId: context.prompt.promptId,
      attemptNumber: context.attemptNumber,
      userRerecordCount: context.userRerecordCount,
      technicalRetryCount: context.technicalRetryCount,
      contextSampleRate: context.recording.sampleRate,
      durationMs: context.recording.durationMs,
      audit: context.deviceAudit,
      noise: context.noiseCalibration,
      speech: context.speechCalibration
    });
  }, [context, sessionId]);

  const submit = useCallback(async () => {
    if (!audioBlob || !currentMetadata || !contextRef.current.playbackSatisfied) return;
    dispatch({ type: "SUBMIT" });
    setMetadata(currentMetadata);
    try {
      await uploadRecording(audioBlob, currentMetadata);
      dispatch({ type: "UPLOAD_SUCCESS" });
      if (promptIndex === PROMPTS.length - 1) await engine.cleanup();
    } catch (error) {
      dispatch({ type: "UPLOAD_FAILURE", message: error instanceof Error ? error.message : "The recording could not be saved." });
    }
  }, [audioBlob, currentMetadata, engine, promptIndex]);

  const nextPrompt = useCallback(() => {
    const nextIndex = promptIndex + 1;
    const next = PROMPTS[nextIndex];
    if (!contextRef.current.uploadSucceeded || !next) return;
    setAudioBlob(null);
    setAudioUrl(null);
    setMetadata(null);
    setPromptIndex(nextIndex);
    dispatch({ type: "NEXT_PROMPT", prompt: next });
  }, [promptIndex]);

  return {
    context,
    meter,
    contextSampleRate: engine.sampleRate,
    contextState: engine.contextState,
    audioBlob,
    audioUrl,
    metadata,
    baseName: currentMetadata ? recordingBaseName(sessionId, context.prompt.promptId, context.attemptNumber) : null,
    promptNumber: promptIndex + 1,
    promptCount: PROMPTS.length,
    isLastPrompt: promptIndex === PROMPTS.length - 1,
    startSetup,
    startSilenceCalibration,
    startSpeechCalibration,
    retryCalibration,
    startRecording,
    stopRecording,
    markPlaybackSatisfied,
    rerecord,
    submit,
    nextPrompt
  };
}
