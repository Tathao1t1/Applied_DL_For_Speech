import { describe, expect, it } from "vitest";
import type { RecordingMetadata } from "../recorder/metadata";
import { buildBackendUpload } from "./mockUpload";

describe("Phase 2 multipart compatibility", () => {
  it("builds the exact endpoint, fields, debug identity, and stable idempotency key", () => {
    const metadata = {
      session_id: "SES_20260820T000000Z_550e8400-e29b-41d4-a716-446655440000",
      prompt_id: "P_DENTAL_001",
      attempt_number: 2
    } as RecordingMetadata;
    const audio = new Blob([new Uint8Array([1, 2, 3])], { type: "audio/wav" });
    const request = buildBackendUpload(audio, metadata, "http://localhost:8080/", "SPK_TEST_123");

    expect(request.url).toBe("http://localhost:8080/api/v1/recording/upload");
    expect(request.form.get("audio_file")).toBeInstanceOf(Blob);
    expect(request.form.get("metadata")).toBe(JSON.stringify(metadata));
    expect(request.headers.get("X-Debug-Speaker-ID")).toBe("SPK_TEST_123");
    expect(request.headers.get("Idempotency-Key")).toBe(
      "SES_20260820T000000Z_550e8400-e29b-41d4-a716-446655440000-P_DENTAL_001-A2"
    );
  });
});
