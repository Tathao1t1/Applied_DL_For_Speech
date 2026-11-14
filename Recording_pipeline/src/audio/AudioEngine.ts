import { AUDIO_CONFIG, REQUESTED_AUDIO_CONSTRAINTS } from "../config/audioConfig";
import type { AudioMetrics, CapturePurpose, RecordingResult, WorkletCommand, WorkletMessage } from "./audioTypes";
import { auditTrack } from "./deviceAudit";
import captureProcessorUrl from "./worklets/captureProcessor.ts?worker&url";

interface PendingCapture {
  purpose: CapturePurpose;
  resolve: (value: RecordingResult) => void;
  reject: (reason: Error) => void;
}

export class AudioEngine {
  private context: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private track: MediaStreamTrack | null = null;
  private source: MediaStreamAudioSourceNode | null = null;
  private analyser: AnalyserNode | null = null;
  private analyserSamples: Float32Array<ArrayBuffer> | null = null;
  private analyserFrame: number | null = null;
  private worklet: AudioWorkletNode | null = null;
  private silentGain: GainNode | null = null;
  private pendingCapture: PendingCapture | null = null;
  private listenersAttached = false;
  onMeter: ((metrics: AudioMetrics) => void) | null = null;
  onSignificantInterruption: ((reason: string) => void) | null = null;
  onDeviceChange: (() => void) | null = null;
  onCaptureProgress: ((capturedFrames: number) => void) | null = null;

  setHandlers(handlers: {
    meter: ((metrics: AudioMetrics) => void) | null;
    interruption: ((reason: string) => void) | null;
    deviceChange: (() => void) | null;
    progress?: ((capturedFrames: number) => void) | null;
  }): void {
    this.onMeter = handlers.meter;
    this.onSignificantInterruption = handlers.interruption;
    this.onDeviceChange = handlers.deviceChange;
    this.onCaptureProgress = handlers.progress ?? null;
  }

  get sampleRate(): number {
    return this.context?.sampleRate ?? 0;
  }

  get contextState(): AudioContextState | "closed" {
    return this.context?.state ?? "closed";
  }

  get activeTrack(): MediaStreamTrack | null {
    return this.track;
  }

  async initializeFromUserGesture() {
    const previousContext = this.releaseCurrentSession();
    const AudioContextConstructor = window.AudioContext;
    if (!AudioContextConstructor) throw new Error("Web Audio is not supported by this browser.");

    this.context = new AudioContextConstructor({ latencyHint: "interactive" });
    const resumePromise = this.context.resume();
    const streamPromise = navigator.mediaDevices.getUserMedia({
      audio: REQUESTED_AUDIO_CONSTRAINTS,
      video: false
    });
    if (previousContext && previousContext.state !== "closed") void previousContext.close();
    const [resumeResult, streamResult] = await Promise.allSettled([resumePromise, streamPromise]);
    if (resumeResult.status === "rejected") {
      if (streamResult.status === "fulfilled") streamResult.value.getTracks().forEach((track) => track.stop());
      throw resumeResult.reason;
    }
    if (streamResult.status === "rejected") throw streamResult.reason;
    this.stream = streamResult.value;
    if (this.context.state !== "running") throw new Error("The audio system could not start.");
    const track = this.stream.getAudioTracks()[0];
    if (!track) throw new Error("No microphone audio track was provided.");
    this.track = track;

    await this.context.audioWorklet.addModule(captureProcessorUrl);
    this.source = this.context.createMediaStreamSource(this.stream);
    this.analyser = this.context.createAnalyser();
    this.analyser.fftSize = 2_048;
    this.analyser.smoothingTimeConstant = 0.65;
    this.analyserSamples = new Float32Array(this.analyser.fftSize);
    this.worklet = new AudioWorkletNode(this.context, "capt-research-capture", {
      numberOfInputs: 1,
      numberOfOutputs: 1,
      outputChannelCount: [1],
      channelCount: 1,
      channelCountMode: "explicit",
      // The worklet's block length and boundaries must match the teleprompter schedule exactly.
      processorOptions: {
        blockSeconds: AUDIO_CONFIG.blockRecordingSeconds,
        windowSeconds: AUDIO_CONFIG.promptWindowSeconds,
        readSeconds: AUDIO_CONFIG.readPhaseSeconds,
        maxRecordingSeconds: AUDIO_CONFIG.maxRecordingSeconds
      }
    });
    this.silentGain = this.context.createGain();
    this.silentGain.gain.value = 0;
    this.source.connect(this.analyser).connect(this.worklet).connect(this.silentGain).connect(this.context.destination);
    this.worklet.port.onmessage = (event: MessageEvent<WorkletMessage>) => this.handleMessage(event.data);
    this.updatePreviewMeter();
    this.attachListeners();
    return auditTrack(track);
  }

  setPreRoll(enabled: boolean): void {
    this.send({ type: "set-mode", mode: enabled ? "preroll" : "idle" });
  }

  capture(purpose: CapturePurpose, warmupSeconds = 0): Promise<RecordingResult> {
    if (!this.worklet || !this.context || this.context.state !== "running") {
      return Promise.reject(new Error("Audio engine is not ready."));
    }
    if (this.pendingCapture) return Promise.reject(new Error("Another capture is already active."));
    return new Promise((resolve, reject) => {
      this.pendingCapture = { purpose, resolve, reject };
      this.send({
        type: "start-capture",
        purpose,
        warmupFrames: Math.round(this.context!.sampleRate * warmupSeconds)
      });
    });
  }

  stopCapture(): void {
    this.send({ type: "stop-capture" });
  }

  abortCapture(reason = "Capture aborted."): void {
    this.send({ type: "abort-capture" });
    this.pendingCapture?.reject(new Error(reason));
    this.pendingCapture = null;
  }

  async ensureRunning(): Promise<boolean> {
    if (!this.context) return false;
    if (this.context.state === "suspended") await this.context.resume();
    return this.context.state === "running";
  }

  async cleanup(): Promise<void> {
    const context = this.releaseCurrentSession();
    if (context && context.state !== "closed") await context.close();
  }

  private releaseCurrentSession(): AudioContext | null {
    this.abortCapture("Audio session ended.");
    if (this.listenersAttached) {
      navigator.mediaDevices?.removeEventListener?.("devicechange", this.handleDeviceChange);
      document.removeEventListener("visibilitychange", this.handleVisibilityChange);
      this.listenersAttached = false;
    }
    if (this.track) this.track.onended = null;
    if (this.context) this.context.onstatechange = null;
    this.source?.disconnect();
    this.analyser?.disconnect();
    this.worklet?.disconnect();
    this.silentGain?.disconnect();
    this.stream?.getTracks().forEach((track) => track.stop());
    const context = this.context;
    this.context = null;
    this.stream = null;
    this.track = null;
    this.source = null;
    this.analyser = null;
    this.analyserSamples = null;
    if (this.analyserFrame !== null) cancelAnimationFrame(this.analyserFrame);
    this.analyserFrame = null;
    this.worklet = null;
    this.silentGain = null;
    return context;
  }

  private send(command: WorkletCommand): void {
    this.worklet?.port.postMessage(command);
  }

  private readonly updatePreviewMeter = (): void => {
    if (!this.analyser || !this.analyserSamples) return;
    if (!this.pendingCapture) {
      this.analyser.getFloatTimeDomainData(this.analyserSamples);
      let sumSquares = 0;
      let peak = 0;
      for (const sample of this.analyserSamples) {
        sumSquares += sample * sample;
        peak = Math.max(peak, Math.abs(sample));
      }
      const rms = Math.sqrt(sumSquares / this.analyserSamples.length);
      this.onMeter?.({
        rmsDbfs: rms > 0 ? 20 * Math.log10(rms) : -240,
        peakDbfs: peak > 0 ? 20 * Math.log10(peak) : -240,
        nearClipSampleCount: 0,
        maxConsecutiveNearClipSamples: 0,
        zeroOrNearZeroFraction: 0,
        receivedAudioBlocks: 0,
        dropoutBlocks: 0,
        bufferUsage: 0
      });
    }
    this.analyserFrame = requestAnimationFrame(this.updatePreviewMeter);
  };

  private handleMessage(message: WorkletMessage): void {
    if (message.type === "meter") {
      this.onMeter?.(message.metrics);
      return;
    }
    if (message.type === "capture-progress") {
      if (message.purpose === "block") this.onCaptureProgress?.(message.capturedFrames);
      return;
    }
    if (message.type === "capture-complete") {
      const pending = this.pendingCapture;
      this.pendingCapture = null;
      if (!pending || pending.purpose !== message.purpose) return;
      pending.resolve({
        pcm: message.pcm,
        sampleRate: this.sampleRate,
        durationMs: message.pcm.length / this.sampleRate * 1000,
        metrics: message.metrics
      });
      return;
    }
    if (message.type === "error") {
      const error = new Error(message.message);
      this.pendingCapture?.reject(error);
      this.pendingCapture = null;
      this.onSignificantInterruption?.(message.code);
    }
  }

  private attachListeners(): void {
    if (!this.track || !this.context) return;
    this.track.onended = () => this.onSignificantInterruption?.("The microphone stopped working.");
    this.context.onstatechange = () => {
      if (this.context?.state === "closed" || this.context?.state === "interrupted") {
        this.onSignificantInterruption?.("The audio system was interrupted.");
      }
    };
    navigator.mediaDevices?.addEventListener?.("devicechange", this.handleDeviceChange);
    document.addEventListener("visibilitychange", this.handleVisibilityChange);
    this.listenersAttached = true;
  }

  private readonly handleDeviceChange = (): void => this.onDeviceChange?.();

  private readonly handleVisibilityChange = (): void => {
    if (document.visibilityState === "hidden" && this.track?.readyState === "live") {
      this.onSignificantInterruption?.("The recording was interrupted when the app left the foreground.");
    }
  };
}

export const captureDurations = {
  silence: AUDIO_CONFIG.silenceCalibrationSeconds,
  speech: AUDIO_CONFIG.speechCalibrationSeconds,
  recording: AUDIO_CONFIG.maxRecordingSeconds,
  block: AUDIO_CONFIG.blockRecordingSeconds
} as const;
