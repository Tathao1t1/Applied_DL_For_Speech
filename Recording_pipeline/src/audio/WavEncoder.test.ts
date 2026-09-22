import { describe, expect, it } from "vitest";
import { encodeFloat32Wav } from "./WavEncoder";

function ascii(view: DataView, offset: number, length: number): string {
  return Array.from({ length }, (_, index) => String.fromCharCode(view.getUint8(offset + index))).join("");
}

describe("Float32 WAV encoder", () => {
  it("writes a mono IEEE Float32 native-rate WAV", async () => {
    const samples = new Float32Array([0, 0.25, -0.5, 1]);
    const blob = encodeFloat32Wav(samples, 44_100);
    const view = new DataView(await blob.arrayBuffer());
    expect(blob.type).toBe("audio/wav");
    expect(blob.size).toBe(44 + samples.length * 4);
    expect(ascii(view, 0, 4)).toBe("RIFF");
    expect(ascii(view, 8, 4)).toBe("WAVE");
    expect(ascii(view, 12, 4)).toBe("fmt ");
    expect(view.getUint16(20, true)).toBe(3);
    expect(view.getUint16(22, true)).toBe(1);
    expect(view.getUint32(24, true)).toBe(44_100);
    expect(view.getUint16(34, true)).toBe(32);
    expect(ascii(view, 36, 4)).toBe("data");
    expect(view.getFloat32(48, true)).toBeCloseTo(0.25);
  });
});
