import { describe, expect, it } from "vitest";
import { FixedPcmRingBuffer } from "./RingBuffer";

describe("FixedPcmRingBuffer", () => {
  it("extracts samples in chronological order after wraparound", () => {
    const ring = new FixedPcmRingBuffer(5);
    ring.write(new Float32Array([1, 2, 3, 4]));
    ring.write(new Float32Array([5, 6, 7]));
    expect([...ring.latest()]).toEqual([3, 4, 5, 6, 7]);
    expect([...ring.latest(3)]).toEqual([5, 6, 7]);
  });

  it("resets logical indices without requiring a buffer clear", () => {
    const ring = new FixedPcmRingBuffer(4);
    ring.write(new Float32Array([1, 2, 3]));
    ring.reset();
    expect(ring.size).toBe(0);
    expect([...ring.latest()]).toEqual([]);
    ring.write(new Float32Array([9]));
    expect([...ring.latest()]).toEqual([9]);
  });

  it.each([44_100, 48_000])("holds exactly 15.5 seconds at %i Hz", (sampleRate) => {
    const capacity = Math.ceil(sampleRate * 15.5);
    const ring = new FixedPcmRingBuffer(capacity);
    ring.write(new Float32Array(capacity + 100).fill(0.25));
    expect(ring.size).toBe(capacity);
    expect(ring.latest().length).toBe(capacity);
  });

  it.each([44_100, 48_000])("extracts a 500 ms pre-roll at %i Hz", (sampleRate) => {
    const ring = new FixedPcmRingBuffer(Math.ceil(sampleRate * 15.5));
    ring.write(new Float32Array(sampleRate).map((_, index) => index));
    expect(ring.latest(Math.ceil(sampleRate * 0.5)).length).toBe(Math.ceil(sampleRate * 0.5));
  });
});
