import { REQUESTED_AUDIO_CONSTRAINTS } from "../config/audioConfig";
import type { CaptureSettings, DeviceAudit, DspControlStatus, PlatformHint } from "./audioTypes";

const WIRELESS_PATTERN = /bluetooth|airpods|wireless|buds|headset/i;

export function platformHint(userAgent: string, platform = navigator.platform, touchPoints = navigator.maxTouchPoints): PlatformHint {
  if (/iPhone|iPad|iPod/i.test(userAgent) || (platform === "MacIntel" && touchPoints > 1)) return "ios";
  if (/Android/i.test(userAgent)) return "android";
  if (/Win/i.test(platform)) return "windows";
  if (/Mac/i.test(platform)) return "macos";
  if (/Linux/i.test(platform)) return "linux";
  return "unknown";
}

export function classifyDsp(settings: CaptureSettings): DspControlStatus {
  const values = [settings.echoCancellation, settings.noiseSuppression, settings.autoGainControl];
  if (values.every((value) => value === false)) return "good";
  if (values.some((value) => value === true)) return "partial";
  return "unknown";
}

function observableBoolean(value: unknown): boolean | null {
  return typeof value === "boolean" ? value : null;
}

function getCapabilities(track: MediaStreamTrack): MediaTrackCapabilities | null {
  try { return track.getCapabilities?.() ?? null; } catch { return null; }
}

function getConstraints(track: MediaStreamTrack): MediaTrackConstraints | null {
  try { return track.getConstraints?.() ?? null; } catch { return null; }
}

export async function auditTrack(track: MediaStreamTrack): Promise<DeviceAudit> {
  let contentHintApplied = false;
  if ("contentHint" in track) {
    try {
      track.contentHint = "speech-recognition";
      contentHintApplied = track.contentHint === "speech-recognition";
    } catch {
      contentHintApplied = false;
    }
  }

  const raw = track.getSettings();
  const actualSettings: CaptureSettings = {
    channelCount: raw.channelCount ?? null,
    sampleRate: raw.sampleRate ?? null,
    echoCancellation: observableBoolean(raw.echoCancellation),
    noiseSuppression: observableBoolean(raw.noiseSuppression),
    autoGainControl: observableBoolean(raw.autoGainControl),
    deviceId: raw.deviceId ?? null
  };

  const capabilities = getCapabilities(track);
  const constraints = getConstraints(track);

  const devices = await navigator.mediaDevices.enumerateDevices();
  const active = devices.find(
    (device) => device.kind === "audioinput" && actualSettings.deviceId && device.deviceId === actualSettings.deviceId
  );
  const activeDeviceLabel = active?.label || track.label || null;
  const supported = navigator.mediaDevices.getSupportedConstraints();

  return {
    userAgentString: navigator.userAgent,
    platformHint: platformHint(navigator.userAgent),
    supportedConstraints: {
      echoCancellation: Boolean(supported.echoCancellation),
      noiseSuppression: Boolean(supported.noiseSuppression),
      autoGainControl: Boolean(supported.autoGainControl),
      channelCount: Boolean(supported.channelCount)
    },
    requestedConstraints: REQUESTED_AUDIO_CONSTRAINTS as DeviceAudit["requestedConstraints"],
    actualSettings,
    trackConstraints: constraints,
    trackCapabilities: capabilities,
    dspControlStatus: classifyDsp(actualSettings),
    suspectedWirelessInput: WIRELESS_PATTERN.test(activeDeviceLabel ?? ""),
    activeDeviceLabel,
    contentHintApplied
  };
}
