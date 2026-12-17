import { describe, expect, it } from "vitest";
import {
  calculateSpeechCalibration,
  classifyBlockClipping,
  classifySpeech,
  dbfs,
  detectClipping,
  rms,
  snrDb
} from "./qc";

describe("QC math", () => {
  it("calculates RMS", () => {
    expect(rms(new Float32Array([1, -1, 1, -1]))).toBe(1);
    expect(rms(new Float32Array())).toBe(0);
  });

  it("converts zero input to a finite dBFS floor", () => {
    expect(dbfs(0)).toBe(-240);
    expect(Number.isFinite(dbfs(0))).toBe(true);
  });

  it("calculates power-subtracted SNR", () => {
    const noise = 0.01;
    const observed = Math.sqrt(0.01 ** 2 + 0.1 ** 2);
    expect(snrDb(noise, observed)).toBeCloseTo(20, 5);
  });

  it("requires sustained near-full-scale evidence for clipping", () => {
    expect(detectClipping(new Float32Array([0, 1, 0])).clippingDetected).toBe(false);
    const clipped = new Float32Array(30).fill(0.995);
    expect(detectClipping(clipped).clippingDetected).toBe(true);
    expect(detectClipping(clipped).maxConsecutiveNearClipSamples).toBe(30);
  });

  it("classifies speech PASS, WARNING and FAIL", () => {
    expect(classifySpeech(22, false, false)).toBe("PASS");
    expect(classifySpeech(12, false, false)).toBe("WARNING");
    expect(classifySpeech(8, false, false)).toBe("FAIL");
    expect(classifySpeech(30, true, false)).toBe("FAIL");
    expect(classifySpeech(30, false, true)).toBe("FAIL");
  });

  it("flags speech below the pilot level independently of SNR", () => {
    const samples = new Float32Array(48_000).fill(0.005);
    const result = calculateSpeechCalibration(samples, 48_000, -80, 0);
    expect(result.speechTooQuiet).toBe(true);
    expect(result.qcClass).toBe("FAIL");
  });

  it("fails a voice check that peaks above the headroom limit without clipping", () => {
    // Loud but unclipped speech, like SPK_007's -1.8 dBFS phrase that used to pass.
    const samples = new Float32Array(48_000).fill(0.1);
    samples[24_000] = 0.81; // about -1.8 dBFS, a single sample: no clipping run
    const result = calculateSpeechCalibration(samples, 48_000, -80, 0);
    expect(result.clippingDetected).toBe(false);
    expect(result.speechTooLoud).toBe(true);
    expect(result.qcClass).toBe("FAIL");
  });

  it("passes a voice check with healthy headroom", () => {
    const samples = new Float32Array(48_000).fill(0.1);
    samples[24_000] = 0.3; // about -10.5 dBFS
    const result = calculateSpeechCalibration(samples, 48_000, -80, 0);
    expect(result.speechTooLoud).toBe(false);
    expect(result.qcClass).toBe("PASS");
  });
});

describe("block clipping", () => {
  const blockSamples = 4_800_000; // 100 s at 48 kHz

  it("ignores isolated near-full-scale samples", () => {
    expect(classifyBlockClipping({ nearClipSampleCount: 19, maxConsecutiveNearClipSamples: 3 }, blockSamples)).toBe("NONE");
    expect(classifyBlockClipping({ nearClipSampleCount: 500, maxConsecutiveNearClipSamples: 2 }, blockSamples)).toBe("NONE");
  });

  it("rates brief clipping like SPK_007 block 6 as mild", () => {
    expect(classifyBlockClipping({ nearClipSampleCount: 1_056, maxConsecutiveNearClipSamples: 26 }, blockSamples)).toBe("MILD");
  });

  it("rates clipping over 0.1% of the block as severe", () => {
    expect(classifyBlockClipping({ nearClipSampleCount: 4_800, maxConsecutiveNearClipSamples: 40 }, blockSamples)).toBe("SEVERE");
  });

  it("treats an empty recording with clipping evidence as severe", () => {
    expect(classifyBlockClipping({ nearClipSampleCount: 30, maxConsecutiveNearClipSamples: 30 }, 0)).toBe("SEVERE");
  });
});
