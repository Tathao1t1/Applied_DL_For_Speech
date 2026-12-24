import type { RecordingMetadata } from "../recorder/metadata";

export async function mockUpload(audioBlob: Blob, metadata: RecordingMetadata): Promise<{ ok: true }> {
  if (import.meta.env.DEV) {
    console.info("Mock upload metadata", metadata);
    console.info("Mock upload WAV bytes", audioBlob.size);
  }
  await new Promise((resolve) => window.setTimeout(resolve, 700));
  return { ok: true };
}

export function buildBackendUpload(
  audioBlob: Blob,
  metadata: RecordingMetadata,
  baseUrl: string,
  debugSpeakerId?: string
): { url: string; form: FormData; headers: Headers } {
  const normalizedBaseUrl = baseUrl.replace(/\/$/, "");
  const form = new FormData();
  form.append("audio_file", audioBlob, "accepted-recording.wav");
  form.append("metadata", JSON.stringify(metadata));
  const headers = new Headers({
    "Idempotency-Key": `${metadata.session_id}-${metadata.prompt_id}-A${metadata.attempt_number}`
  });
  if (debugSpeakerId) headers.set("X-Debug-Speaker-ID", debugSpeakerId);
  return {
    url: `${normalizedBaseUrl}/api/v1/recording/upload`,
    form,
    headers
  };
}

export async function uploadRecording(
  audioBlob: Blob,
  metadata: RecordingMetadata
): Promise<{ ok: true }> {
  if (import.meta.env.VITE_UPLOAD_MODE !== "backend") {
    return mockUpload(audioBlob, metadata);
  }

  const request = buildBackendUpload(
    audioBlob,
    metadata,
    import.meta.env.VITE_BACKEND_URL || "http://localhost:8080",
    import.meta.env.DEV ? import.meta.env.VITE_DEBUG_SPEAKER_ID || "SPK_TEST_123" : undefined
  );

  const response = await fetch(request.url, {
    method: "POST",
    headers: request.headers,
    body: request.form
  });
  if (!response.ok) throw new Error("The recording could not be saved. Please try again.");
  const result: unknown = await response.json();
  if (
    typeof result !== "object" ||
    result === null ||
    !("status" in result) ||
    result.status !== "accepted"
  ) {
    throw new Error("The server returned an unexpected response.");
  }
  return { ok: true };
}
