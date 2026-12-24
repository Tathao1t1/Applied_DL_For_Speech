export type ConsentLanguage = "vi";

/** parent + assent for participants under 18; adult for participants aged 18 or over. */
export type ConsentFormId = "parent" | "assent" | "adult";

export type ConsentPathway = "MINOR" | "ADULT";

export interface ConsentDocument {
  title: string;
  paragraphs: string[];
  /** "I have read and understood ..." items that must each be ticked (adult form only). */
  checklist: string[];
  attestation: string;
}

export type ConsentDocuments = Record<ConsentFormId, ConsentDocument>;

export interface ConsentSignature {
  form: ConsentFormId;
  signer_role: "PARENT_OR_GUARDIAN" | "PARTICIPANT";
  signer_name: string;
  participant_name: string;
  signature_png: string;
  /** Checklist items the signer ticked (adult form only). */
  checklist_confirmed: string[];
  signed_at: string;
}

/** Identifying content. Only ever leaves the browser encrypted. */
export interface ConsentPrivateRecord {
  speaker_id: string;
  pathway: ConsentPathway;
  language: ConsentLanguage;
  form_version: string;
  signatures: ConsentSignature[];
}
