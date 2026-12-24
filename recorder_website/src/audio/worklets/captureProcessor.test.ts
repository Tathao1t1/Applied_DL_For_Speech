import { beforeAll, describe, expect, it } from "vitest";
import { AUDIO_CONFIG } from "../../config/audioConfig";

const SAMPLE_RATE = 48_000;
const QUANTUM = 128;

interface Message { type: string; purpose?: string; capturedFrames?: number; pcm?: Float32Array }
interface Processor {
  port: { onmessage: ((event: { data: unknown }) => void) | null; postMessage: (message: Message) => void };
  process(inputs: Float32Array[][], outputs: Float32Array[][]): boolean;
}
type ProcessorCtor = new (options?: { processorOptions?: Record<string, number> }) => Processor;

let ProcessorClass: ProcessorCtor;

beforeAll(async () => {
  const g = globalThis as Record<string, unknown>;
  g.sampleRate = SAMPLE_RATE;
  g.currentFrame = 0;
  g.AudioWorkletProcessor = class {
    port = { onmessage: null, postMessage: () => undefined };
  };
  g.registerProcessor = (_name: string, ctor: ProcessorCtor) => { ProcessorClass = ctor; };
  await import("./captureProcessor");
});

function makeProcessor(messages: Message[]): Processor {
  const processor = new ProcessorClass({
    processorOptions: {
      blockSeconds: AUDIO_CONFIG.blockRecordingSeconds,
      windowSeconds: AUDIO_CONFIG.promptWindowSeconds,
      readSeconds: AUDIO_CONFIG.readPhaseSeconds,
      maxRecordingSeconds: AUDIO_CONFIG.maxRecordingSeconds
    }
  });
  processor.port.postMessage = (message) => { messages.push(message); };
  return processor;
}

describe("capture worklet block timing", () => {
  it("stops a block at exactly the configured duration with matching READ/REST boundaries", () => {
    const messages: Message[] = [];
    const processor = makeProcessor(messages);
    processor.port.onmessage?.({ data: { type: "start-capture", purpose: "block", warmupFrames: 0 } });

    const input = new Float32Array(QUANTUM).fill(0.01);
    const output = new Float32Array(QUANTUM);
    const g = globalThis as Record<string, unknown>;
    for (let i = 0; i < Math.ceil((SAMPLE_RATE * 140) / QUANTUM); i += 1) {
      g.currentFrame = i * QUANTUM;
      processor.process([[input]], [[output]]);
      if (messages.some((m) => m.type === "capture-complete")) break;
    }

    const complete = messages.find((m) => m.type === "capture-complete");
    expect(complete?.pcm?.length).toBe(SAMPLE_RATE * AUDIO_CONFIG.blockRecordingSeconds);

    const window = AUDIO_CONFIG.promptWindowSeconds * SAMPLE_RATE;
    const read = AUDIO_CONFIG.readPhaseSeconds * SAMPLE_RATE;
    const expected: number[] = [];
    for (let p = 0; p < AUDIO_CONFIG.promptsPerBlock; p += 1) expected.push(p * window + read, (p + 1) * window);
    // Exact boundary reports are posted at precise frame counts; meter-rate reports are not on this grid.
    const boundaries = messages
      .filter((m) => m.type === "capture-progress")
      .map((m) => m.capturedFrames ?? -1)
      .filter((frames) => expected.includes(frames));
    expect([...new Set(boundaries)]).toEqual(expected);
  });

  it("refuses to start without timing options instead of silently using stale defaults", () => {
    expect(() => new ProcessorClass()).toThrow(/processorOptions/);
  });
});
