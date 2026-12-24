import { describe, expect, it } from "vitest";
import { CONSENT_ENVELOPE_ALG, consentKeyId, decryptConsentRecord, encryptConsentRecord } from "./consentCrypto";
import { buildConsentSubmission } from "./consentSubmit";
import { CONSENT_DOCUMENTS, CONSENT_FORM_VERSION } from "./consentText";
import type { ConsentPrivateRecord } from "./consentTypes";

async function researcherKeyPair() {
  const pair = await crypto.subtle.generateKey(
    { name: "RSA-OAEP", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" },
    true,
    ["wrapKey", "unwrapKey"]
  );
  const spki = new Uint8Array(await crypto.subtle.exportKey("spki", pair.publicKey));
  return { privateKey: pair.privateKey, publicKey: btoa(String.fromCharCode(...spki)) };
}

const RECORD: ConsentPrivateRecord = {
  speaker_id: "SPK_001",
  pathway: "MINOR",
  language: "vi",
  form_version: CONSENT_FORM_VERSION,
  signatures: [
    {
      form: "parent",
      signer_role: "PARENT_OR_GUARDIAN",
      signer_name: "Nguyễn Văn A",
      participant_name: "Nguyễn Thị B",
      signature_png: "data:image/png;base64,AAAA",
      checklist_confirmed: [],
      signed_at: "2026-10-25T08:00:00.000Z"
    },
    {
      form: "assent",
      signer_role: "PARTICIPANT",
      signer_name: "Nguyễn Thị B",
      participant_name: "Nguyễn Thị B",
      signature_png: "data:image/png;base64,BBBB",
      checklist_confirmed: [],
      signed_at: "2026-10-25T08:03:00.000Z"
    }
  ]
};

describe("consent encryption", () => {
  it("round-trips a record through the researcher key pair", async () => {
    const { privateKey, publicKey } = await researcherKeyPair();
    const envelope = await encryptConsentRecord(RECORD, publicKey);
    expect(envelope.alg).toBe(CONSENT_ENVELOPE_ALG);
    expect(envelope.key_id).toBe(await consentKeyId(publicKey));
    expect(await decryptConsentRecord(envelope, privateKey)).toEqual(RECORD);
  });

  it("keeps names and signatures out of the plaintext submission", async () => {
    const { publicKey } = await researcherKeyPair();
    const submission = await buildConsentSubmission(RECORD, publicKey);
    const serialized = JSON.stringify(submission);
    expect(serialized).not.toContain("Nguyễn");
    expect(serialized).not.toContain("data:image/png");
    expect(submission.consent_id).toMatch(/^CNS_[0-9a-f-]{36}$/);
    expect(submission.signed_at).toBe("2026-10-25T08:03:00.000Z");
  });
});

describe("IRB consent text", () => {
  it("has every Vietnamese form with a signing statement", () => {
    for (const form of ["parent", "assent", "adult"] as const) {
      const doc = CONSENT_DOCUMENTS[form];
      expect(doc.title.length).toBeGreaterThan(3);
      expect(doc.paragraphs.length).toBeGreaterThan(15);
      expect(doc.attestation).toMatch(/^(Hãy ký tên|“Tôi,)/);
      expect(doc.paragraphs.join(" ")).not.toContain("____");
      expect(doc.checklist).toHaveLength(form === "adult" ? 10 : 0);
    }
  });
});
