import { AUDIO_CONFIG } from "../config/audioConfig";
import type { AudioMetrics, NoiseCalibrationResult, QcClass, SpeechCalibrationResult } from "./audioTypes";

export const EPSILON = 1e-12;

export function rms(samples: Float32Array): number {
  if (samples.length === 0) return 0;
  let sumSquares = 0;
  for (const sample of samples) sumSquares += sample * sample;
  return Math.sqrt(sumSquares / samples.length);
}

export function dbfs(amplitude: number): number {
  return 20 * Math.log10(Math.max(Math.abs(amplitude), EPSILON));
}

export function peak(samples: Float32Array): number {
  let maximum = 0;
  for (const sample of samples) maximum = Math.max(maximum, Math.abs(sample));
  return maximum;
}

export function snrDb(noiseRms: number, observedRms: number): number {
  const noisePower = Math.max(noiseRms * noiseRms, EPSILON);
  const observedPower = observedRms * observedRms;
  const speechPower = Math.max(observedPower - noisePower, EPSILON);
  return 10 * Math.log10(speechPower / noisePower);
}

export interface ClippingResult {
  nearClipSampleCount: number;
  nearClipRatio: number;
  maxConsecutiveNearClipSamples: number;
  clippingDetected: boolean;
}

export function detectClipping(samples: Float32Array): ClippingResult {
  let count = 0;
  let run = 0;
  let maxRun = 0;
  for (const sample of samples) {
    if (Math.abs(sample) >= AUDIO_CONFIG.nearClipAmplitude) {
      count += 1;
      run += 1;
      maxRun = Math.max(maxRun, run);
    } else {
      run = 0;
    }
  }
  return {
    nearClipSampleCount: count,
    nearClipRatio: samples.length > 0 ? count / samples.length : 0,
    maxConsecutiveNearClipSamples: maxRun,
    clippingDetected:
      count >= AUDIO_CONFIG.clippingMinimumSamples && maxRun >= AUDIO_CONFIG.clippingMinimumRun
  };
}

export function classifySilence(noiseRmsDbfs: number): QcClass {
  if (noiseRmsDbfs < AUDIO_CONFIG.silencePassDbfs) return "PASS";
  if (noiseRmsDbfs < AUDIO_CONFIG.silenceFailDbfs) return "WARNING";
  return "FAIL";
}

export function calculateNoiseCalibration(
  samples: Float32Array,
  metrics: AudioMetrics
): NoiseCalibrationResult {
  const noiseRms = rms(samples);
  const nearZero = samples.reduce(
    (count, sample) => count + (Math.abs(sample) < AUDIO_CONFIG.nearZeroAmplitude ? 1 : 0),
    0
  );
  const zeroOrNearZeroFraction = samples.length > 0 ? nearZero / samples.length : 1;
  const hardwareSignalFailure =
    samples.length === 0 ||
    metrics.receivedAudioBlocks === 0 ||
    zeroOrNearZeroFraction >= AUDIO_CONFIG.nearZeroFailureFraction;
  const rmsDbfs = dbfs(noiseRms);
  return {
    rmsDbfs,
    peakDbfs: dbfs(peak(samples)),
    zeroOrNearZeroFraction,
    receivedAudioBlocks: metrics.receivedAudioBlocks,
    dropoutBlocks: metrics.dropoutBlocks,
    qcClass: hardwareSignalFailure ? "FAIL" : classifySilence(rmsDbfs),
    hardwareSignalFailure
  };
}

export function calculateSpeechCalibration(
  samples: Float32Array,
  sampleRate: number,
  noiseRmsDbfs: number,
  dropoutBlocks: number
): SpeechCalibrationResult {
  const frameSize = Math.max(1, Math.round(sampleRate * AUDIO_CONFIG.vadFrameMilliseconds / 1000));
  const activePowers: number[] = [];
  const activeThreshold = noiseRmsDbfs + AUDIO_CONFIG.vadMarginDb;

  for (let offset = 0; offset + frameSize <= samples.length; offset += frameSize) {
    const frame = samples.subarray(offset, offset + frameSize);
    const frameRms = rms(frame);
    if (dbfs(frameRms) > activeThreshold) activePowers.push(frameRms * frameRms);
  }

  const observedRms = activePowers.length > 0
    ? Math.sqrt(activePowers.reduce((sum, power) => sum + power, 0) / activePowers.length)
    : 0;
  const speechRmsDbfs = dbfs(observedRms);
  const clipping = detectClipping(samples);
  const speechTooQuiet = speechRmsDbfs < AUDIO_CONFIG.minimumSpeechRmsDbfs;
  const speechPeakDbfs = dbfs(peak(samples));
  const speechTooLoud = speechPeakDbfs > AUDIO_CONFIG.speechHeadroomPeakDbfs;
  const calculatedSnr = snrDb(10 ** (noiseRmsDbfs / 20), observedRms);
  const qcClass = classifySpeech(
    calculatedSnr,
    speechTooQuiet,
    clipping.clippingDetected || speechTooLoud
  );

  return {
    speechRmsDbfs,
    speechPeakDbfs,
    snrDb: calculatedSnr,
    nearClipRatio: clipping.nearClipRatio,
    maxConsecutiveNearClipSamples: clipping.maxConsecutiveNearClipSamples,
    clippingDetected: clipping.clippingDetected,
    speechTooQuiet,
    speechTooLoud,
    activeFrameCount: activePowers.length,
    dropoutBlocks,
    qcClass
  };
}

export function classifySpeech(snr: number, tooQuiet: boolean, clipping: boolean): QcClass {
  if (tooQuiet || clipping || snr < AUDIO_CONFIG.snrMinimumDb) return "FAIL";
  if (snr < AUDIO_CONFIG.snrPassDb) return "WARNING";
  return "PASS";
}

export type BlockClippingLevel = "NONE" | "MILD" | "SEVERE";

/** Classifies near-full-scale samples counted by the capture worklet over one whole block. */
export function classifyBlockClipping(
  metrics: Pick<AudioMetrics, "nearClipSampleCount" | "maxConsecutiveNearClipSamples">,
  totalSamples: number
): BlockClippingLevel {
  const clipped =
    metrics.nearClipSampleCount >= AUDIO_CONFIG.clippingMinimumSamples &&
    metrics.maxConsecutiveNearClipSamples >= AUDIO_CONFIG.clippingMinimumRun;
  if (!clipped) return "NONE";
  const ratio = totalSamples > 0 ? metrics.nearClipSampleCount / totalSamples : 1;
  return ratio >= AUDIO_CONFIG.blockClippingSevereRatio ? "SEVERE" : "MILD";
}
