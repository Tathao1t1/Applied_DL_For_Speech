import type { RecordingMetadata } from "../recorder/metadata";

function triggerDownload(url: string, filename: string): void {
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
}

export function DownloadButtons({ blob, metadata, baseName }: { blob: Blob; metadata: RecordingMetadata; baseName: string }) {
  return (
    <div className="debug-downloads">
      <p>Development downloads</p>
      <button className="button button--small" onClick={() => {
        const url = URL.createObjectURL(blob);
        triggerDownload(url, `${baseName}.wav`);
        window.setTimeout(() => URL.revokeObjectURL(url), 0);
      }}>Download WAV</button>
      <button className="button button--small" onClick={() => {
        const json = new Blob([JSON.stringify(metadata, null, 2)], { type: "application/json" });
        const url = URL.createObjectURL(json);
        triggerDownload(url, `${baseName}.json`);
        window.setTimeout(() => URL.revokeObjectURL(url), 0);
      }}>Download JSON</button>
    </div>
  );
}
