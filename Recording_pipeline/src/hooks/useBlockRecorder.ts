import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AudioEngine } from "../audio/AudioEngine";
import type {
  AudioMetrics,
  DeviceAudit,
  NoiseCalibrationResult,
  SpeechCalibrationResult
} from "../audio/audioTypes";
import {
  calculateNoiseCalibration,
  calculateSpeechCalibration,
  classifyBlockClipping,
  type BlockClippingLevel
} from "../audio/qc";
import { encodeFloat32Wav } from "../audio/WavEncoder";
import { BLOCK_DURATION_MS, createSinglePromptBlock, positionAt } from "../block/blockSchedule";
import { createBlockMetadata, type BlockRecordingMetadata } from "../block/blockMetadata";
import { AUDIO_CONFIG } from "../config/audioConfig";
import {
  loadSpeakerProfile,
  saveSpeakerProfile,
  type SpeakerProfile
} from "../config/speakerSession";
import { hasConsentReceipt } from "../consent/consentSubmit";
import { getPromptsForSpeakerAndBlock } from "../data/prompts";
import { createSessionId } from "../recorder/metadata";
import { uploadBlock } from "../services/blockUpload";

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

export type BlockRecorderState =
  | "SPEAKER_SETUP"
  | "CONSENT"
  | "INSTRUCTIONS"
  | "MIC_SETUP"
  | "ROOM_CHECK_READY"
  | "ROOM_CHECKING"
  | "ROOM_CHECK_FAILED"
  | "VOICE_CHECK_READY"
  | "VOICE_CHECKING"
  | "VOICE_CHECK_FAILED"
  | "CALIBRATION_ERROR"
  | "READY"
  | "RECORDING"
  | "UPLOADING"
  | "UPLOAD_ERROR"
  | "BLOCK_SAVED"
  | "CAPTURE_ERROR"
  | "COMPLETE";

function friendlyError(error: unknown): string {
  const name = error instanceof DOMException ? error.name : "";
  if (name === "NotAllowedError" || name === "SecurityError") return "Microphone access was not allowed. Enable permission and try again.";
  if (name === "NotFoundError") return "No microphone was found on this device.";
  if (name === "NotReadableError") return "The microphone is busy. Close other recording apps and try again.";
  return error instanceof Error ? error.message : "The recording could not be completed.";
}

function microphoneIdentityChanged(previous: DeviceAudit, current: DeviceAudit): boolean {
  const previousId = previous.actualSettings.deviceId;
  const currentId = current.actualSettings.deviceId;
  if (previousId && currentId) return previousId !== currentId;
  if (previous.activeDeviceLabel && current.activeDeviceLabel) {
    return previous.activeDeviceLabel !== current.activeDeviceLabel;
  }
  return false;
}

export function useBlockRecorder() {
  const [engine] = useState(() => new AudioEngine());
  const [sessionId] = useState(() => createSessionId());
  const [speakerProfile, setSpeakerProfile] = useState<SpeakerProfile>(() => loadSpeakerProfile());
  const [state, setState] = useState<BlockRecorderState>("SPEAKER_SETUP");
  const [blockIndex, setBlockIndex] = useState(() => (loadSpeakerProfile().blockId - 1));
  const [attemptNumber, setAttemptNumber] = useState(1);
  const [audit, setAudit] = useState<DeviceAudit | null>(null);
  const [noiseCalibration, setNoiseCalibration] = useState<NoiseCalibrationResult | null>(null);
  const [speechCalibration, setSpeechCalibration] = useState<SpeechCalibrationResult | null>(null);
  const [meter, setMeter] = useState<AudioMetrics>(EMPTY_METER);
  const [elapsedMs, setElapsedMs] = useState(0);
  const [audioBlob, setAudioBlob] = useState<Blob | null>(null);
  const [metadata, setMetadata] = useState<BlockRecordingMetadata | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [blockClipping, setBlockClipping] = useState<BlockClippingLevel>("NONE");
  const stateRef = useRef(state);
  const mountedRef = useRef(true);

  const blockCount = 6;

  // Prompts for current speaker and block
  const currentPrompts = useMemo(() => {
    return getPromptsForSpeakerAndBlock(speakerProfile.speakerId, blockIndex + 1);
  }, [speakerProfile.speakerId, blockIndex]);

  const currentBlock = useMemo(() => {
    return createSinglePromptBlock(currentPrompts, blockIndex + 1);
  }, [currentPrompts, blockIndex]);

  useEffect(() => { stateRef.current = state; }, [state]);

  useEffect(() => {
    mountedRef.current = true;
    const interrupt = (message: string) => {
      if ([
        "ROOM_CHECK_READY",
        "ROOM_CHECKING",
        "ROOM_CHECK_FAILED",
        "VOICE_CHECK_READY",
        "VOICE_CHECKING",
        "VOICE_CHECK_FAILED"
      ].includes(stateRef.current)) {
        engine.abortCapture(message);
        setErrorMessage(message);
        setState("CALIBRATION_ERROR");
      } else if (stateRef.current === "RECORDING" || stateRef.current === "READY") {
        engine.abortCapture(message);
        setErrorMessage(message);
        setState("CAPTURE_ERROR");
      }
    };
    engine.setHandlers({
      meter: setMeter,
      interruption: interrupt,
      deviceChange: () => interrupt("The microphone configuration changed. Restart this block."),
      progress: (frames) => {
        const rate = engine.sampleRate;
        if (rate > 0) setElapsedMs(Math.min(BLOCK_DURATION_MS, frames / rate * 1_000));
      }
    });
    return () => {
      mountedRef.current = false;
      engine.setHandlers({ meter: null, interruption: null, deviceChange: null, progress: null });
      void engine.cleanup();
    };
  }, [engine]);

  // Prevent accidental page close or navigation during active recording or upload
  useEffect(() => {
    if (state === "RECORDING" || state === "UPLOADING") {
      const handleBeforeUnload = (e: BeforeUnloadEvent) => {
        e.preventDefault();
        e.returnValue = "A recording or upload is currently in progress. Are you sure you want to leave?";
        return e.returnValue;
      };
      window.addEventListener("beforeunload", handleBeforeUnload);
      return () => window.removeEventListener("beforeunload", handleBeforeUnload);
    }
  }, [state]);

  const updateSpeakerProfile = useCallback((profile: SpeakerProfile) => {
    setSpeakerProfile(profile);
    saveSpeakerProfile(profile);
    setBlockIndex(profile.blockId - 1);
    setState("CONSENT");
  }, []);

  const completeConsent = useCallback(() => {
    setState("INSTRUCTIONS");
  }, []);

  const showConsent = useCallback(() => {
    setState("CONSENT");
  }, []);

  // Nothing past the consent step is reachable until consent is recorded for this speaker.
  const proceedToMicSetup = useCallback(() => {
    setState(hasConsentReceipt(speakerProfile.speakerId) ? "MIC_SETUP" : "CONSENT");
  }, [speakerProfile.speakerId]);

  const showInstructions = useCallback(() => {
    setState(hasConsentReceipt(speakerProfile.speakerId) ? "INSTRUCTIONS" : "CONSENT");
  }, [speakerProfile.speakerId]);

  const editSpeakerProfile = useCallback(() => {
    setState("SPEAKER_SETUP");
  }, []);

  const proceedWithNoiseWarning = useCallback(() => {
    if (!noiseCalibration) return;
    setNoiseCalibration({
      ...noiseCalibration,
      qcClass: "WARNING",
    });
    setState("VOICE_CHECK_READY");
  }, [noiseCalibration]);

  const initializeMicrophone = useCallback(async () => {
    setErrorMessage(null);
    try {
      const deviceAudit = await engine.initializeFromUserGesture();
      if (!mountedRef.current) return;
      setAudit(deviceAudit);
      setNoiseCalibration(null);
      setSpeechCalibration(null);
      setState("ROOM_CHECK_READY");
    } catch (error) {
      setErrorMessage(friendlyError(error));
      setState("CALIBRATION_ERROR");
      await engine.cleanup();
    }
  }, [engine]);

  const startRoomCheck = useCallback(async () => {
    setErrorMessage(null);
    setState("ROOM_CHECKING");
    let stopTimer: number | undefined;
    let watchdogTimer: number | undefined;
    try {
      const capture = engine.capture("silence", AUDIO_CONFIG.silenceWarmupSeconds);
      stopTimer = window.setTimeout(
        () => engine.stopCapture(),
        AUDIO_CONFIG.silenceCalibrationSeconds * 1_000
      );
      watchdogTimer = window.setTimeout(
        () => engine.abortCapture("The room check did not finish. Please try again."),
        (AUDIO_CONFIG.silenceCalibrationSeconds + 2) * 1_000
      );
      const recording = await capture;
      if (!mountedRef.current) return;
      const result = calculateNoiseCalibration(recording.pcm, recording.metrics);
      setNoiseCalibration(result);
      setState(result.qcClass === "FAIL" ? "ROOM_CHECK_FAILED" : "VOICE_CHECK_READY");
    } catch (error) {
      if (!mountedRef.current) return;
      setErrorMessage(friendlyError(error));
      setState("CALIBRATION_ERROR");
    } finally {
      if (stopTimer !== undefined) window.clearTimeout(stopTimer);
      if (watchdogTimer !== undefined) window.clearTimeout(watchdogTimer);
    }
  }, [engine]);

  const startVoiceCheck = useCallback(async () => {
    if (!noiseCalibration) return;
    setErrorMessage(null);
    setState("VOICE_CHECKING");
    let stopTimer: number | undefined;
    let watchdogTimer: number | undefined;
    try {
      const capture = engine.capture("speech");
      stopTimer = window.setTimeout(
        () => engine.stopCapture(),
        AUDIO_CONFIG.speechCalibrationSeconds * 1_000
      );
      watchdogTimer = window.setTimeout(
        () => engine.abortCapture("The voice check did not finish. Please try again."),
        (AUDIO_CONFIG.speechCalibrationSeconds + 2) * 1_000
      );
      const recording = await capture;
      if (!mountedRef.current) return;
      const result = calculateSpeechCalibration(
        recording.pcm,
        recording.sampleRate,
        noiseCalibration.rmsDbfs,
        recording.metrics.dropoutBlocks
      );
      setSpeechCalibration(result);
      setState(result.qcClass === "FAIL" ? "VOICE_CHECK_FAILED" : "READY");
    } catch (error) {
      if (!mountedRef.current) return;
      setErrorMessage(friendlyError(error));
      setState("CALIBRATION_ERROR");
    } finally {
      if (stopTimer !== undefined) window.clearTimeout(stopTimer);
      if (watchdogTimer !== undefined) window.clearTimeout(watchdogTimer);
    }
  }, [engine, noiseCalibration]);

  const retryCalibration = useCallback(() => {
    setNoiseCalibration(null);
    setSpeechCalibration(null);
    setErrorMessage(null);
    setState("ROOM_CHECK_READY");
  }, []);

  const restartCalibration = useCallback(async () => {
    await engine.cleanup();
    await initializeMicrophone();
  }, [engine, initializeMicrophone]);

  const saveBlock = useCallback(async (
    blob: Blob,
    blockMetadata: BlockRecordingMetadata,
    savedBlockIndex: number,
    clipping: BlockClippingLevel
  ) => {
    setState("UPLOADING");
    try {
      await uploadBlock(blob, blockMetadata, speakerProfile.speakerId);
      if (!mountedRef.current) return;
      // A severely clipped last block still stops on BLOCK_SAVED so the student can redo it.
      const isLastBlock = savedBlockIndex === blockCount - 1;
      setState(isLastBlock && clipping !== "SEVERE" ? "COMPLETE" : "BLOCK_SAVED");
    } catch (error) {
      setErrorMessage(friendlyError(error));
      setState("UPLOAD_ERROR");
    }
  }, [blockCount, speakerProfile.speakerId]);

  const captureBlockAt = useCallback(async (targetBlockIndex: number, targetAttempt: number) => {
    setErrorMessage(null);
    setAudioBlob(null);
    setMetadata(null);
    setBlockClipping("NONE");
    setElapsedMs(0);
    setBlockIndex(targetBlockIndex);
    setAttemptNumber(targetAttempt);
    try {
      let deviceAudit = audit;
      if (!(await engine.ensureRunning())) {
        deviceAudit = await engine.initializeFromUserGesture();
        if (!mountedRef.current) return;
        setAudit(deviceAudit);
        if (audit && microphoneIdentityChanged(audit, deviceAudit)) {
          setNoiseCalibration(null);
          setSpeechCalibration(null);
          setErrorMessage("The microphone changed. Complete both checks again before this block.");
          setState("ROOM_CHECK_READY");
          return;
        }
      }
      if (!deviceAudit) throw new Error("Microphone audit is unavailable.");
      if (!noiseCalibration || !speechCalibration) {
        throw new Error("Complete the microphone checks before starting a block.");
      }
      setState("RECORDING");
      const recording = await engine.capture("block");
      if (!mountedRef.current) return;
      setElapsedMs(BLOCK_DURATION_MS);
      // Show the "still processing" screen immediately; WAV packaging below can take seconds on phones.
      setState("UPLOADING");
      await engine.cleanup();
      const blob = encodeFloat32Wav(recording.pcm, recording.sampleRate);
      
      const blockToRecord = createSinglePromptBlock(
        getPromptsForSpeakerAndBlock(speakerProfile.speakerId, targetBlockIndex + 1),
        targetBlockIndex + 1
      );

      const blockMetadata = createBlockMetadata({
        sessionId,
        block: blockToRecord,
        attemptNumber: targetAttempt,
        sampleRate: recording.sampleRate,
        durationMs: recording.durationMs,
        audit: deviceAudit,
        metrics: recording.metrics,
        noiseCalibration,
        speechCalibration
      });
      const clipping = classifyBlockClipping(recording.metrics, recording.pcm.length);
      setBlockClipping(clipping);
      setAudioBlob(blob);
      setMetadata(blockMetadata);
      await saveBlock(blob, blockMetadata, targetBlockIndex, clipping);
    } catch (error) {
      await engine.cleanup();
      if (!mountedRef.current) return;
      setErrorMessage(friendlyError(error));
      setState("CAPTURE_ERROR");
    }
  }, [audit, engine, noiseCalibration, saveBlock, sessionId, speakerProfile.speakerId, speechCalibration]);

  const startBlock = useCallback(() => captureBlockAt(blockIndex, attemptNumber), [attemptNumber, blockIndex, captureBlockAt]);
  const startNextBlock = useCallback(() => captureBlockAt(blockIndex + 1, 1), [blockIndex, captureBlockAt]);
  const retryCapture = useCallback(() => captureBlockAt(blockIndex, attemptNumber + 1), [attemptNumber, blockIndex, captureBlockAt]);
  const retryUpload = useCallback(async () => {
    if (audioBlob && metadata) await saveBlock(audioBlob, metadata, metadata.block_index - 1, blockClipping);
  }, [audioBlob, blockClipping, metadata, saveBlock]);

  const finishSession = useCallback(() => setState("COMPLETE"), []);

  const cancelAndRestartBlock = useCallback(() => {
    if (stateRef.current === "RECORDING") {
      engine.abortCapture("Recording was stopped due to a cough or interruption. Take a moment to drink water or clear your throat, then prepare to restart.");
    }
  }, [engine]);

  const prepareRetry = useCallback(() => {
    setAttemptNumber((prev) => prev + 1);
    setElapsedMs(0);
    setAudioBlob(null);
    setMetadata(null);
    setErrorMessage(null);
    setState("READY");
  }, []);

  const position = useMemo(() => positionAt(elapsedMs), [elapsedMs]);
  return {
    state,
    speakerProfile,
    currentBlock,
    blockNumber: blockIndex + 1,
    blockCount,
    attemptNumber,
    meter,
    blockClipping,
    audit,
    noiseCalibration,
    speechCalibration,
    elapsedMs,
    position,
    errorMessage,
    updateSpeakerProfile,
    completeConsent,
    showConsent,
    editSpeakerProfile,
    proceedToMicSetup,
    showInstructions,
    proceedWithNoiseWarning,
    initializeMicrophone,
    startRoomCheck,
    startVoiceCheck,
    retryCalibration,
    restartCalibration,
    startBlock,
    startNextBlock,
    retryCapture,
    retryUpload,
    cancelAndRestartBlock,
    prepareRetry,
    finishSession
  };
}
