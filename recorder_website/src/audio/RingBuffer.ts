export class FixedPcmRingBuffer {
  readonly data: Float32Array;
  private writeIndex = 0;
  private availableFrames = 0;

  constructor(readonly capacityFrames: number) {
    if (!Number.isInteger(capacityFrames) || capacityFrames <= 0) {
      throw new Error("capacityFrames must be a positive integer");
    }
    this.data = new Float32Array(capacityFrames);
  }

  get size(): number {
    return this.availableFrames;
  }

  write(samples: Float32Array): void {
    for (const sample of samples) {
      this.data[this.writeIndex] = sample;
      this.writeIndex = (this.writeIndex + 1) % this.capacityFrames;
      this.availableFrames = Math.min(this.availableFrames + 1, this.capacityFrames);
    }
  }

  latest(frameCount = this.availableFrames): Float32Array {
    const count = Math.min(Math.max(0, frameCount), this.availableFrames);
    const output = new Float32Array(count);
    const start = (this.writeIndex - count + this.capacityFrames) % this.capacityFrames;
    for (let index = 0; index < count; index += 1) {
      output[index] = this.data[(start + index) % this.capacityFrames] ?? 0;
    }
    return output;
  }

  reset(): void {
    this.writeIndex = 0;
    this.availableFrames = 0;
  }
}
