/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_UPLOAD_MODE?: string;
  readonly VITE_BACKEND_URL?: string;
  readonly VITE_DEBUG_SPEAKER_ID?: string;
  /** Base64 SPKI (or PEM) RSA public key the consent records are encrypted to. */
  readonly VITE_CONSENT_PUBLIC_KEY?: string;
}
