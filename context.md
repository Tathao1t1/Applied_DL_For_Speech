# Project Context: Vietnamese L1-to-L2 Phonetic CAPT Pipeline

## 1. Project Overview & Research Objectives
We are building an end-to-end Computer-Assisted Pronunciation Training (CAPT) speech corpus collection and processing pipeline. 

**Research Goal:** Collect an ecologically valid, balanced speech corpus of 45 Northern Vietnamese high school students reading phonetically targeted English prompts. This corpus will be used to fine-tune a Wav2Vec 2.0 acoustic model with custom classification heads for automatic detection and diagnostic scoring of specific Vietnamese L1-to-L2 phonetic transfer errors.

**Architecture Philosophy:**
Autonomous local capture in the browser with deterministic teleprompter timing, followed by authenticated, secure cloud ingestion:
- **Frontend Client:** HTTPS static web application hosted on **Firebase Hosting**, executing locally on participant/researcher devices.
- **Backend Ingestion:** Authenticated **FastAPI** microservice deployed on **Google Cloud Run**.
- **Storage Layer:** Private, encrypted, immutable **Google Cloud Storage (GCS)** bucket (`RAW_MASTER`) storing 130-second Float32 mono WAVs and structured research metadata.

---

## 2. Demographic & Data Distribution Constraints

To ensure statistical rigor, generalizability, and eliminate acoustic/lexical confounding variables:

1. **Cohort Size:** Exactly 45 main participants strictly from rural high schools in Northern Vietnam, plus **5 pilot demo testers** (`SPK_PILOT_001` to `SPK_PILOT_005`) for pre-collection validation.
2. **Grade & Age Distribution (Main Cohort):**
   - Ages: 15–18 years old.
   - Equal distribution across high school grades:
     - **Grade 10:** 15 students (33.3%)
     - **Grade 11:** 15 students (33.3%)
     - **Grade 12:** 15 students (33.3%)
3. **Gender Balance:** Exactly 50% Female (22–23), 50% Male (22–23).
4. **Target Speaking Pace:** 120–150 words per minute (WPM). At 8–11 words per sentence, speech duration ranges from 3.5 to 5.5 seconds, fitting comfortably within the 7-second `READ` window with a 3-second `REST` buffer (10-second prompt window, 100-second block).
5. **Corpus Volume & Lexical Diversity:**
   - 60 sentences per participant, partitioned into 6 blocks of 10 sentences.
   - **Main Study:** 2,700 unique sentences (45 students $\times$ 60).
   - **Pilot Cohort:** 300 unique sentences (5 testers $\times$ 60).
   - **Total Corpus Size:** Exactly **3,000 unique sentences**.
   - **Zero lexical overlap across participants and pilots (0%):** Every speaker reads a completely unique prompt inventory to prevent Wav2Vec 2.0 shortcutting and ensure pilot tests do not expose main study prompts.

---

## 3. Targeted L1-to-L2 Phonetic Transfer Error Categories

Each participant reads exactly 12 sentences per category (60 sentences total), perfectly interleaved (2 sentences per category in every 10-sentence block) to prevent phonetic priming and vocal fatigue:

### Category 1: Dental Fricatives (Âm xát răng)
- **Target Phonemes:** `/θ/` (voiceless 'th') and `/ð/` (voiced 'th') in onset or medial positions.
- **L1 Error Context:** Vietnamese phonology lacks dental fricatives entirely. Northern Vietnamese speakers typically stop them to alveolar/dental stops `/t/` or `/d/`, or substitute them with sibilants `/s/` or `/z/`.

### Category 2: Final Voicing (Âm cuối)
- **Target Phonemes:** Word-final voiced codas, specifically `/ɡ/`, `/d/`, `/v/`, and `/z/`.
- **L1 Error Context:** Vietnamese syllable-final consonants are restricted to unreleased voiceless stops (`/p̚/`, `/t̚/`, `/k̚/`) and nasals (`/m/`, `/n/`, `/ŋ/`). Speakers frequently devoice, omit, or leave English voiced codas completely unreleased.

### Category 3: Sibilants (Âm xuýt)
- **Target Phonemes:** `/s/`, `/z/`, `/ʃ/` ('sh'), `/ʒ/` ('zh'), `/tʃ/` ('ch'), and `/dʒ/` ('j').
- **L1 Error Context:** Vietnamese lacks a stable voiced/voiceless sibilant contrast in coda positions. Word-final `/s/` and `/z/` are frequently devoiced, dropped, or merged, and alveolar `/s/` is frequently confused with postalveolar `/ʃ/`.

### Category 4: Consonant Clusters (Cụm phụ âm)
- **Target Phonemes:** Onset clusters (e.g., `/st/`, `/pl/`, `/tr/`) and coda clusters (e.g., `/sk/`, `/kt/`).
- **L1 Error Context:** Vietnamese phonotactic structure is strictly monosyllabic and does not permit consonant clusters. Learners simplify English consonant sequences through consonant deletion (dropping one of the elements) or vowel epenthesis (inserting an intrusive schwa `/ə/`).

### Category 5: Tense/Lax Vowels (Nguyên âm căng / lỏng)
- **Target Phonemes:** Tense/lax minimal pairs, specifically `/iː/` vs `/ɪ/` (e.g., *sheep* vs *ship*, *heat* vs *hit*) and `/æ/` vs `/ɛ/` (e.g., *pan* vs *pen*, *man* vs *men*).
- **L1 Error Context:** Vietnamese monophthongs do not carry an English-like tense/lax spectral distinction. Speakers frequently neutralize these minimal pairs, producing an intermediate vowel quality that sounds ambiguous or identical.

---

## 4. Engineering Task 1: Procedural LLM Corpus Generation Script

A Python script (`scripts/generate_corpus.py`) procedurally generating all 3,000 sentences (2,700 main study + 300 pilot), combined with strict automated validation gates and researcher spot-checks.

### Critical Gates:
1. **Lexical Gate:** Strict CEFR A1–B1 vocabulary only. Zero proper nouns, zero abbreviations, zero numeric digits (must spell out "five", not "5").
2. **Structural Gate:** Exactly 8 to 11 words per sentence (corpus avg: ~9.86 words). Zero internal punctuation (no commas, semicolons, dashes). Must end strictly with a period.
3. **Acoustic Gate (Homorganic Boundary Check):** Target words must NOT be followed by a word starting with a homorganic consonant (sharing the same place of articulation), preventing coarticulation blurs and ensuring clean acoustic boundaries for the Montreal Forced Aligner (MFA).
4. **Zero Overlap Gate:** Global hash set ensuring 100% uniqueness across all 3,000 sentences (0% overlap across all 50 speakers).
5. **Output Structure:** Serialized into `corpus_script/v1_generated/master_corpus_script.json` (synced to `Recording_pipeline/src/data/`).

---

## 5. Engineering Task 2: Frontend Capture Client & Cloud Ingestion

A responsive React/TypeScript application in `Recording_pipeline/` run on desktop, iOS, or Android:

### Audio & Pacing Engine:
- `AudioContext` initialized only upon physical user click.
- Browser DSP disabled: `getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } })`.
- `AudioWorklet` captures continuous native-rate Float32 uncompressed audio.
- VU meter with `-1 dBFS` clipping warning.
- **Autonomous Teleprompter Loop:** 10 sentences per block (100 seconds continuous):
  - **READ (7s):** Sentence highlighted with green progress indicator.
  - **REST (3s):** Sentence dimmed; "REST / STAY QUIET" visual.
  - Exact 10,000 ms snapping driven by AudioWorklet frame clock.
  - Performance timestamp logging (`performance.now()`).

### Cloud Ingestion Handoff:
- Upon block completion (second 100), the client packages:
  1. `audio_file`: 100-second Float32 mono WAV.
  2. `metadata`: JSON payload containing session metadata and prompt boundaries.
- Posts via HTTPS to `POST /api/v1/recording/block-upload` on Cloud Run.
- Stores atomically in Google Cloud Storage `RAW_MASTER/`.

---

## 6. JSON Schemas

### Input Schema (`master_corpus_script.json`):
Loaded by frontend to display prompts for each speaker and block:

```json
{
  "speakers": {
    "SPK_001": {
      "gender": "F",
      "grade": 10,
      "region": "North",
      "blocks": [
        {
          "block_id": 1,
          "prompts": [
            {
              "prompt_id": "P_0001",
              "category": "Dental_Fricatives",
              "target_word": "think",
              "text": "I think my brother is there."
            }
          ]
        }
      ]
    }
  }
}
```

### Output Schema (Generated at Block Completion & Stored in Cloud):
Used by downstream Phase 3 derivation and Phase 4 Montreal Forced Aligner:

```json
{
  "speaker_id": "SPK_001",
  "block_id": 1,
  "gender": "F",
  "grade": 10,
  "region": "North",
  "native_sample_rate": 48000,
  "prompts": [
    {
      "prompt_id": "P_0001",
      "text": "I think my brother is there.",
      "start_ms": 0,
      "end_ms": 13000
    },
    {
      "prompt_id": "P_0002",
      "text": "Five dogs play in the yard.",
      "start_ms": 13000,
      "end_ms": 26000
    }
  ]
}
```