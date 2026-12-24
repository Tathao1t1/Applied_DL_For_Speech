/// <reference lib="webworker" />

declare const sampleRate: number;
declare const currentFrame: number;
declare abstract class AudioWorkletProcessor {
  readonly port: MessagePort;
  constructor(options?: AudioWorkletNodeOptions);
  abstract process(inputs: Float32Array[][], outputs: Float32Array[][]): boolean;
}
declare function registerProcessor(name: string, processorCtor: typeof AudioWorkletProcessor): void;

type Purpose = "silence" | "speech" | "recording" | "block";
type Mode = "idle" | "preroll" | "capturing";

class CaptResearchCaptureProcessor extends AudioWorkletProcessor {
  // Block timing comes from AUDIO_CONFIG via processorOptions (see AudioEngine).
  private readonly maxRecordingFrames: number;
  private readonly maxBlockFrames: number;
  private readonly blockWindowFrames: number;
  private readonly blockReadFrames: number;
  private readonly preRollFrames = Math.ceil(sampleRate * 0.5);
  private readonly capacityFrames: number;
  private readonly meterIntervalFrames = Math.max(1, Math.round(sampleRate / 10));
  private readonly buffer: Float32Array;
  private writeIndex = 0;
  private preRollFrameCount = 0;
  private captureStartIndex = 0;
  private capturedFrameCount = 0;
  private activeRecordingFrameCount = 0;
  private warmupFramesRemaining = 0;
  private mode: Mode = "idle";
  private purpose: Purpose | null = null;
  private receivedAudioBlocks = 0;
  private dropoutBlocks = 0;
  private expectedNextFrame: number | null = null;
  private sumSquares = 0;
  private measuredSamples = 0;
  private peak = 0;
  private nearClipSampleCount = 0;
  private nearZeroSampleCount = 0;
  private currentClipRun = 0;
  private maxClipRun = 0;
  private meterSquares = 0;
  private meterPeak = 0;
  private meterFrames = 0;
  private nextBlockBoundaryFrame: number;

  constructor(options?: AudioWorkletNodeOptions) {
    super(options);
    const timing = (options?.processorOptions ?? {}) as Record<string, unknown>;
    const seconds = (key: string): number => {
      const value = timing[key];
      if (typeof value !== "number" || !(value > 0)) throw new Error(`captureProcessor: missing processorOptions.${key}`);
      return value;
    };
    this.maxRecordingFrames = Math.ceil(sampleRate * seconds("maxRecordingSeconds"));
    this.maxBlockFrames = Math.round(sampleRate * seconds("blockSeconds"));
    this.blockWindowFrames = Math.round(sampleRate * seconds("windowSeconds"));
    this.blockReadFrames = Math.round(sampleRate * seconds("readSeconds"));
    this.capacityFrames = Math.max(this.maxBlockFrames, this.maxRecordingFrames + this.preRollFrames);
    this.buffer = new Float32Array(this.capacityFrames);
    this.nextBlockBoundaryFrame = this.blockReadFrames;
    this.port.onmessage = (event: MessageEvent) => this.handleCommand(event.data as Record<string, unknown>);
    this.port.postMessage({ type: "ready", capacityFrames: this.capacityFrames });
  }

  private handleCommand(command: Record<string, unknown>): void {
    if (command.type === "set-mode") {
      this.mode = command.mode === "preroll" ? "preroll" : "idle";
      if (this.mode === "preroll") this.preRollFrameCount = 0;
      return;
    }
    if (command.type === "start-capture") {
      const purpose = command.purpose;
      if (purpose !== "silence" && purpose !== "speech" && purpose !== "recording" && purpose !== "block") return;
      this.resetMetrics();
      this.purpose = purpose;
      this.mode = "capturing";
      this.warmupFramesRemaining = typeof command.warmupFrames === "number" ? Math.max(0, command.warmupFrames) : 0;
      if (purpose === "recording") {
        this.capturedFrameCount = this.preRollFrameCount;
        this.captureStartIndex = (this.writeIndex - this.preRollFrameCount + this.capacityFrames) % this.capacityFrames;
      } else {
        this.captureStartIndex = this.writeIndex;
        this.capturedFrameCount = 0;
      }
      this.activeRecordingFrameCount = 0;
      this.nextBlockBoundaryFrame = this.blockReadFrames;
      this.port.postMessage({ type: "capture-started", purpose });
      return;
    }
    if (command.type === "stop-capture" && this.mode === "capturing") {
      this.finalizeCapture();
      return;
    }
    if (command.type === "abort-capture") {
      this.mode = "idle";
      this.purpose = null;
      this.capturedFrameCount = 0;
      this.port.postMessage({ type: "capture-aborted" });
    }
  }

  process(inputs: Float32Array[][], outputs: Float32Array[][]): boolean {
    const input = inputs[0]?.[0];
    const output = outputs[0]?.[0];
    if (output) output.fill(0);
    if (!input || input.length === 0) return true;

    this.trackBlock(input.length);
    this.updateMeter(input);

    if (this.mode === "preroll") {
      this.writeRolling(input);
    } else if (this.mode === "capturing") {
      this.writeCapture(input);
    }
    return true;
  }

  private trackBlock(frameCount: number): void {
    this.receivedAudioBlocks += 1;
    if (this.expectedNextFrame !== null && currentFrame > this.expectedNextFrame) this.dropoutBlocks += 1;
    this.expectedNextFrame = currentFrame + frameCount;
  }

  private writeRolling(input: Float32Array): void {
    for (const sample of input) {
      this.buffer[this.writeIndex] = sample;
      this.writeIndex = (this.writeIndex + 1) % this.capacityFrames;
      this.preRollFrameCount = Math.min(this.preRollFrameCount + 1, this.preRollFrames);
    }
  }

  private writeCapture(input: Float32Array): void {
    const purpose = this.purpose;
    if (!purpose) return;
    for (const sample of input) {
      if (this.warmupFramesRemaining > 0) {
        this.warmupFramesRemaining -= 1;
        continue;
      }
      if (purpose === "recording" && this.activeRecordingFrameCount >= this.maxRecordingFrames) {
        this.finalizeCapture();
        return;
      }
      if (purpose === "block" && this.activeRecordingFrameCount >= this.maxBlockFrames) {
        this.finalizeCapture();
        return;
      }
      if (this.capturedFrameCount >= this.capacityFrames) {
        this.port.postMessage({ type: "error", code: "BUFFER_OVERFLOW", message: "Fixed recording buffer reached capacity." });
        this.mode = "idle";
        return;
      }
      this.buffer[this.writeIndex] = sample;
      this.writeIndex = (this.writeIndex + 1) % this.capacityFrames;
      this.capturedFrameCount += 1;
      if (purpose === "recording" || purpose === "block") this.activeRecordingFrameCount += 1;
      this.measure(sample);
      if (purpose === "block") {
        this.reportExactBlockBoundary();
        if (this.activeRecordingFrameCount >= this.maxBlockFrames) {
          this.finalizeCapture();
          return;
        }
      }
    }
  }

  private reportExactBlockBoundary(): void {
    if (this.activeRecordingFrameCount !== this.nextBlockBoundaryFrame) return;
    this.port.postMessage({
      type: "capture-progress",
      purpose: "block",
      capturedFrames: this.nextBlockBoundaryFrame
    });
    const completedWindow = this.nextBlockBoundaryFrame % this.blockWindowFrames === 0;
    this.nextBlockBoundaryFrame += completedWindow
      ? this.blockReadFrames
      : this.blockWindowFrames - this.blockReadFrames;
  }

  private measure(sample: number): void {
    const absolute = Math.abs(sample);
    this.sumSquares += sample * sample;
    this.measuredSamples += 1;
    this.peak = Math.max(this.peak, absolute);
    if (absolute >= 0.99) {
      this.nearClipSampleCount += 1;
      this.currentClipRun += 1;
      this.maxClipRun = Math.max(this.maxClipRun, this.currentClipRun);
    } else {
      this.currentClipRun = 0;
    }
    if (absolute < 1e-7) this.nearZeroSampleCount += 1;
  }

  private updateMeter(input: Float32Array): void {
    for (const sample of input) {
      this.meterSquares += sample * sample;
      this.meterPeak = Math.max(this.meterPeak, Math.abs(sample));
      this.meterFrames += 1;
    }
    if (this.meterFrames < this.meterIntervalFrames) return;
    const rms = Math.sqrt(this.meterSquares / this.meterFrames);
    this.port.postMessage({
      type: "meter",
      metrics: {
        rmsDbfs: 20 * Math.log10(Math.max(rms, 1e-12)),
        peakDbfs: 20 * Math.log10(Math.max(this.meterPeak, 1e-12)),
        nearClipSampleCount: this.nearClipSampleCount,
        maxConsecutiveNearClipSamples: this.maxClipRun,
        zeroOrNearZeroFraction: this.measuredSamples > 0 ? this.nearZeroSampleCount / this.measuredSamples : 0,
        receivedAudioBlocks: this.receivedAudioBlocks,
        dropoutBlocks: this.dropoutBlocks,
        bufferUsage: this.capturedFrameCount / this.capacityFrames
      }
    });
    if (this.mode === "capturing" && this.purpose === "block") {
      this.port.postMessage({
        type: "capture-progress",
        purpose: "block",
        capturedFrames: this.capturedFrameCount
      });
    }
    this.meterSquares = 0;
    this.meterPeak = 0;
    this.meterFrames = 0;
  }

  private metrics() {
    return {
      rmsDbfs: 20 * Math.log10(Math.max(Math.sqrt(this.sumSquares / Math.max(1, this.measuredSamples)), 1e-12)),
      peakDbfs: 20 * Math.log10(Math.max(this.peak, 1e-12)),
      nearClipSampleCount: this.nearClipSampleCount,
      maxConsecutiveNearClipSamples: this.maxClipRun,
      zeroOrNearZeroFraction: this.measuredSamples > 0 ? this.nearZeroSampleCount / this.measuredSamples : 1,
      receivedAudioBlocks: this.receivedAudioBlocks,
      dropoutBlocks: this.dropoutBlocks,
      bufferUsage: this.capturedFrameCount / this.capacityFrames
    };
  }

  private finalizeCapture(): void {
    const purpose = this.purpose;
    if (!purpose) return;
    const pcm = new Float32Array(this.capturedFrameCount);
    for (let index = 0; index < this.capturedFrameCount; index += 1) {
      pcm[index] = this.buffer[(this.captureStartIndex + index) % this.capacityFrames] ?? 0;
    }
    const metrics = this.metrics();
    this.mode = "idle";
    this.purpose = null;
    this.capturedFrameCount = 0;
    this.preRollFrameCount = 0;
    this.port.postMessage({ type: "capture-complete", purpose, pcm, metrics }, [pcm.buffer]);
  }

  private resetMetrics(): void {
    this.receivedAudioBlocks = 0;
    this.dropoutBlocks = 0;
    this.expectedNextFrame = null;
    this.sumSquares = 0;
    this.measuredSamples = 0;
    this.peak = 0;
    this.nearClipSampleCount = 0;
    this.nearZeroSampleCount = 0;
    this.currentClipRun = 0;
    this.maxClipRun = 0;
  }
}

registerProcessor("capt-research-capture", CaptResearchCaptureProcessor);

export {};
