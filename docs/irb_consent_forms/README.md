# IRB consent forms on the recording website

The `.txt` files here are plain-text exports of the **amended** forms in
`IRB_Document_Update/Amendment_2026-10-25/clean/` (iCloud Pages folder), exported with
`textutil -convert txt`. `Amendment_2026-10-25/tracked_changes/` holds the same edits as Word
tracked changes (author "Claude") on top of the 29 Sep forms, for the IRB amendment request.
The 29 Sep originals and the older Pages forms in `~/Documents/Consent_Forms/` are superseded.
`scripts/build_consent_text.py` turns them into `Recording_pipeline/src/consent/consentText.ts`.
The wording stays verbatim: only tab runs and hard line wraps are cleaned up, and the paper
signature lines are replaced by web form fields.

Participants and their families are Vietnamese, so the website shows **only the Vietnamese
forms**. The English versions stay in the iCloud folder for the IRB and are not used here.

| File | Source form | Shown to |
|---|---|---|
| `parent_consent_vi.txt` | `IRB_IS_Consent_Form_for Parents_VN.docx` | Parent / guardian of a participant under 18 |
| `minor_assent_vi.txt` | `IRB_IS_Assent_Form_VN.docx` | Participant under 18, after the parent has signed |
| `adult_consent_vi.txt` | `IRB_IS_Informerd_Consent_Form_VN.docx` | Participant aged 18 or over |

If a form changes (for example after an IRB amendment), re-export it to the same file name and
regenerate:

```bash
D="$HOME/Library/Mobile Documents/com~apple~Pages/Documents/IRB_Document_Update/Amendment_2026-10-25/clean"
textutil -convert txt -output docs/irb_consent_forms/parent_consent_vi.txt "$D/IRB_IS_Consent_Form_for Parents_VN.docx"
textutil -convert txt -output docs/irb_consent_forms/minor_assent_vi.txt "$D/IRB_IS_Assent_Form_VN.docx"
textutil -convert txt -output docs/irb_consent_forms/adult_consent_vi.txt "$D/IRB_IS_Informerd_Consent_Form_VN.docx"
python scripts/build_consent_text.py
```

The generated `CONSENT_FORM_VERSION` is a hash of the three sources. Any wording change gives a new
version, and anyone who signed an older version is asked to sign again.

## Participant flow

```
Participant ID → Consent → Instructions → Mic check → 6 recording blocks
```

* **Grade 10–11:** always treated as under 18. **Grade 12:** asked "18 or older?" first.
* **Under 18:** the parent reads the parental consent form, enters both names and signs. Then the
  student reads the assent form and signs. If either one declines, nothing is recorded.
* **18 or older:** the participant reads the informed consent form and ticks each of the 10
  "I have read and understood…" items from its signature page. They then enter their name
  (inserted into the "I ____ have read…" statement) and sign.
* **Reading the form:** the fields unlock only after the form has been scrolled to the end, and
  the agreement box must be ticked.
* **Language:** Vietnamese only, for both the forms and the on-screen labels.
* **Gate:** the instructions, mic check and recording screens are unreachable until consent is
  saved. A non-identifying receipt in `localStorage` lets a returning participant on the same
  device skip re-signing, but only while the form version is unchanged.

## Privacy design

The forms promise that names are encrypted and kept apart from the audio, so:

1. **Encrypted in the browser.** Names and the signature images are encrypted before they leave
   the device: AES-256-GCM, with the key wrapped by the research team's RSA-OAEP public key.
2. **Ciphertext only on the server.** The backend (`POST /api/v1/consent`) stores just the
   ciphertext plus the speaker code, pathway, language, form version and timestamp. It rejects
   any extra plaintext field.
3. **Stored apart from the audio.** Records go to `CONSENT/<speaker>/<consent_id>.json`, separate
   from `RAW_MASTER/`. That is either a separate bucket (`CONSENT_GCS_BUCKET`) or a separate folder
   of the local volume. The Drive/OneDrive sync scripts copy only `RAW_MASTER/`.
4. **Write-once.** Records cannot be overwritten.
5. **Private key stays offline.** Only the private key can decrypt the records, and it never goes
   on the server.

### Keys

```bash
# once, on a researcher laptop (not the VM)
node Recording_pipeline/scripts/consent-keys.mjs generate ~/capt-consent-keys
# put the contents of consent_public_key.txt into CONSENT_PUBLIC_KEY in deploy/.env

# when you need the name ↔ speaker-code key (writes identifying data; keep it encrypted)
node Recording_pipeline/scripts/consent-keys.mjs decrypt \
    ~/capt-consent-keys/consent_private_key.pem <downloaded CONSENT folder> ~/capt-consent-decrypted
```

* **Back up the private key.** Without it the consent records cannot be read.
* **Deletion deadline.** Per the forms, delete the private key, the decrypted output and the
  stored ciphertext by **31 December 2026**.

## Amendment of 25 Oct 2026

The wording was changed to match how the website works:

| Form | Was | Now |
|---|---|---|
| Parent, Assent (EN/VI) | 8 s to read, 5 s rest | 7 s to read, 3 s rest |
| Adult (EN/VI) §2.1 | Click a button and click stop for each sentence | 7 s per sentence and a 3 s rest; the next sentence appears automatically; each 10-sentence block is recorded continuously after the participant clicks to start it |
| Adult (EN/VI) §2.2 | "at your own pace" | "at the pace set by the on-screen timer" |
| Adult (EN/VI) §2.3 | Full control; Record button; listen or delete before submitting | Recording starts only when the participant starts a block; each block uploads automatically when it ends; a block can be cancelled during recording (e.g. a cough), is discarded, and is read again |
| Parent (EN/VI), Adult (EN/VI) confidentiality | Stored on an encrypted, offline physical drive | Encrypted on the device before it is sent, held on the research server only in encrypted form, and moved to the encrypted offline drive after each recording session |
| Adult (EN) | `irb@fulbright.eu.vn` | `irb@fulbright.edu.vn` (link target fixed too) |
| Assent (EN) | `stduent` | `student` (link target fixed too) |

**This creates a commitment.** After every recording session:

1. Download `CONSENT/`.
2. Run `consent-keys.mjs decrypt` onto the encrypted offline drive.
3. Delete the server copies.

Keep the private key only on that drive.

The Vietnamese parent and assent `.docx` files still contain your own unaccepted tracked deletions
from Aug–Sep. The amendment leaves them untouched. Accept them in Word before submitting.

### Still open

* **IRB approval:** the amended wording needs approval before recruiting; the website already
  shows the amended text.
* **PI countersignature:** the adult signature page has a signature and date line for the
  Principal Investigator. The website captures only the participant's signature, so the PI signs
  offline after decryption.
* **Unfilled placeholders:** the adult signature page still has `Researchers: [include the PI
  name(s)…]` and `Date: 00/00/0000`. The website does not show them, but the Word forms should be
  filled in.
* **Phone and email:** the forms say these are collected. The website collects names and
  signatures only, so phone and email must be gathered elsewhere.
