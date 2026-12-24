/**
 * Hybrid encryption for consent records: a fresh AES-256-GCM key encrypts the record and
 * the researchers' RSA-OAEP public key wraps that AES key. The server only ever stores
 * ciphertext; the matching private key stays offline with the research team
 * (see scripts/consent-keys.mjs).
 */

export const CONSENT_ENVELOPE_ALG = "RSA-OAEP-256+A256GCM";

export interface ConsentEnvelope {
  alg: typeof CONSENT_ENVELOPE_ALG;
  key_id: string;
  wrapped_key: string;
  iv: string;
  ciphertext: string;
}

function toBase64(bytes: ArrayBuffer | Uint8Array): string {
  const view = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
  let binary = "";
  for (let i = 0; i < view.length; i += 0x8000) {
    binary += String.fromCharCode(...view.subarray(i, i + 0x8000));
  }
  return btoa(binary);
}

function fromBase64(value: string): Uint8Array<ArrayBuffer> {
  const binary = atob(value.replace(/\s+/g, ""));
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return bytes;
}

/** Accepts base64 SPKI DER, with or without PEM armour. */
function spkiBytes(publicKey: string): Uint8Array<ArrayBuffer> {
  return fromBase64(publicKey.replace(/-----(BEGIN|END) PUBLIC KEY-----/g, ""));
}

export async function consentKeyId(publicKey: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", spkiBytes(publicKey));
  return Array.from(new Uint8Array(digest).subarray(0, 8), (b) => b.toString(16).padStart(2, "0")).join("");
}

export async function encryptConsentRecord(record: unknown, publicKey: string): Promise<ConsentEnvelope> {
  const rsaKey = await crypto.subtle.importKey(
    "spki",
    spkiBytes(publicKey),
    { name: "RSA-OAEP", hash: "SHA-256" },
    false,
    ["wrapKey"]
  );
  const aesKey = await crypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, true, ["encrypt"]);
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const plaintext = new TextEncoder().encode(JSON.stringify(record));
  const ciphertext = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, aesKey, plaintext);
  const wrappedKey = await crypto.subtle.wrapKey("raw", aesKey, rsaKey, { name: "RSA-OAEP" });
  return {
    alg: CONSENT_ENVELOPE_ALG,
    key_id: await consentKeyId(publicKey),
    wrapped_key: toBase64(wrappedKey),
    iv: toBase64(iv),
    ciphertext: toBase64(ciphertext)
  };
}

/** Test and tooling counterpart of encryptConsentRecord. */
export async function decryptConsentRecord(envelope: ConsentEnvelope, privateKey: CryptoKey): Promise<unknown> {
  const aesKey = await crypto.subtle.unwrapKey(
    "raw",
    fromBase64(envelope.wrapped_key),
    privateKey,
    { name: "RSA-OAEP" },
    { name: "AES-GCM" },
    false,
    ["decrypt"]
  );
  const plaintext = await crypto.subtle.decrypt(
    { name: "AES-GCM", iv: fromBase64(envelope.iv) },
    aesKey,
    fromBase64(envelope.ciphertext)
  );
  return JSON.parse(new TextDecoder().decode(plaintext));
}
