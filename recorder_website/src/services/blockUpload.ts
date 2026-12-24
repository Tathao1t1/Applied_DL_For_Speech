import type { BlockRecordingMetadata } from "../block/blockMetadata";

export function buildBlockUpload(
  audioBlob: Blob,
  metadata: BlockRecordingMetadata,
  baseUrl: string,
  debugSpeakerId?: string
): { url: string; form: FormData; headers: Headers } {
  const normalizedBaseUrl = baseUrl.replace(/\/$/, "");
  const form = new FormData();
  form.append("audio_file", audioBlob, `${metadata.block_id}.wav`);
  form.append(
    "metadata",
    new Blob([JSON.stringify(metadata)], { type: "application/json" }),
    `${metadata.block_id}.json`
  );
  const headers = new Headers({
    "Idempotency-Key": `${metadata.session_id}-${metadata.block_id}-A${metadata.block_attempt_number}`
  });
  if (debugSpeakerId) headers.set("X-Debug-Speaker-ID", debugSpeakerId);
  return {
    url: `${normalizedBaseUrl}/api/v1/recording/block-upload`,
    form,
    headers
  };
}

export async function uploadBlock(
  audioBlob: Blob,
  metadata: BlockRecordingMetadata,
  speakerId: string = "SPK_001"
): Promise<{ ok: true }> {
  if (import.meta.env.VITE_UPLOAD_MODE !== "backend") {
    if (import.meta.env.DEV) {
      console.info("Mock block upload metadata", metadata);
      console.info("Mock block WAV bytes", audioBlob.size);
      console.info("Speaker ID", speakerId);
    }
    await new Promise((resolve) => window.setTimeout(resolve, 700));
    return { ok: true };
  }
  const request = buildBlockUpload(
    audioBlob,
    metadata,
    import.meta.env.VITE_BACKEND_URL || "http://localhost:8080",
    speakerId
  );
  const response = await fetch(request.url, { method: "POST", headers: request.headers, body: request.form });
  if (response.status !== 200 && response.status !== 201) {
    throw new Error("The block could not be saved. Check your connection and retry the upload.");
  }
  const body: unknown = await response.json();
  if (typeof body !== "object" || body === null || !("status" in body) || body.status !== "accepted") {
    throw new Error("The server returned an unexpected response.");
  }
  return { ok: true };
}
