import { encryptConsentRecord, type ConsentEnvelope } from "./consentCrypto";
import { CONSENT_FORM_VERSION } from "./consentText";
import type { ConsentLanguage, ConsentPathway, ConsentPrivateRecord } from "./consentTypes";

/** What the server stores. Names and signatures exist only inside the encrypted envelope. */
export interface ConsentSubmission {
  schema_version: "1.0";
  consent_id: string;
  speaker_id: string;
  pathway: ConsentPathway;
  language: ConsentLanguage;
  form_version: string;
  signed_at: string;
  envelope: ConsentEnvelope;
}

interface ConsentReceipt {
  consent_id: string;
  form_version: string;
  signed_at: string;
}

const RECEIPT_STORAGE_KEY = "capt_consent_receipts";

function readReceipts(): Record<string, ConsentReceipt> {
  try {
    const raw = localStorage.getItem(RECEIPT_STORAGE_KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : {};
    return typeof parsed === "object" && parsed !== null ? (parsed as Record<string, ConsentReceipt>) : {};
  } catch {
    return {};
  }
}

/** True when this device already submitted consent for the speaker on the current form version. */
export function hasConsentReceipt(speakerId: string): boolean {
  return readReceipts()[speakerId]?.form_version === CONSENT_FORM_VERSION;
}

function saveReceipt(speakerId: string, receipt: ConsentReceipt): void {
  try {
    localStorage.setItem(RECEIPT_STORAGE_KEY, JSON.stringify({ ...readReceipts(), [speakerId]: receipt }));
  } catch {
    // Without storage the participant is simply asked to sign again on reload.
  }
}

export async function buildConsentSubmission(
  record: ConsentPrivateRecord,
  publicKey: string
): Promise<ConsentSubmission> {
  const signedAt = record.signatures.at(-1)?.signed_at ?? new Date().toISOString();
  return {
    schema_version: "1.0",
    consent_id: `CNS_${crypto.randomUUID()}`,
    speaker_id: record.speaker_id,
    pathway: record.pathway,
    language: record.language,
    form_version: record.form_version,
    signed_at: signedAt,
    envelope: await encryptConsentRecord(record, publicKey)
  };
}

export async function submitConsent(record: ConsentPrivateRecord): Promise<void> {
  if (import.meta.env.VITE_UPLOAD_MODE !== "backend") {
    if (import.meta.env.DEV) {
      console.info("Mock consent submission", {
        speaker_id: record.speaker_id,
        pathway: record.pathway,
        signatures: record.signatures.length
      });
    }
    await new Promise((resolve) => window.setTimeout(resolve, 500));
    saveReceipt(record.speaker_id, {
      consent_id: "CNS_MOCK",
      form_version: record.form_version,
      signed_at: new Date().toISOString()
    });
    return;
  }

  const publicKey = import.meta.env.VITE_CONSENT_PUBLIC_KEY;
  if (!publicKey) {
    throw new Error("Consent encryption is not configured. Please contact the research team.");
  }
  const submission = await buildConsentSubmission(record, publicKey);
  const baseUrl = (import.meta.env.VITE_BACKEND_URL || "http://localhost:8080").replace(/\/$/, "");
  // Same speaker identification as block uploads (services/blockUpload.ts).
  const headers = new Headers({ "Content-Type": "application/json", "X-Debug-Speaker-ID": record.speaker_id });
  const response = await fetch(`${baseUrl}/api/v1/consent`, {
    method: "POST",
    headers,
    body: JSON.stringify(submission)
  });
  if (response.status !== 201) {
    throw new Error("The consent form could not be saved. Check your connection and try again.");
  }
  saveReceipt(record.speaker_id, {
    consent_id: submission.consent_id,
    form_version: submission.form_version,
    signed_at: submission.signed_at
  });
}
