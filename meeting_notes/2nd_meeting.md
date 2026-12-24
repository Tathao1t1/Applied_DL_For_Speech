# 2nd Bi-Weekly Meeting Briefing: CAPT Research Pipeline & Cloud Ingestion Update

**Date:** September 23, 2026  
**Project:** Vietnamese L1-to-L2 Phonetic CAPT Data Collection & Acoustic Modeling  
**Target Cohort:** 45 Northern Vietnamese Rural High School Students (Ages 15–18) + 5 Pilot Testers  

---

## 1. Executive Summary & Core Milestones Achieved

Since the 1st bi-weekly meeting, we have built, tested, and validated the end-to-end data collection pipeline:
1. **Procedural Corpus Generation Engine:** Generated **3,000 certified unique sentences** (2,700 for main study cohort + 300 for pilot testing) with **0% lexical overlap** across all 50 speakers.
2. **Participant UX & Pacing Overhaul:** Transitioned from a 13-second window (8s READ / 5s REST, 130s block) to an optimized **10-second window (7s READ / 3s REST, 100s block)** to eliminate awkward dead air, increase speaking duty cycle to ~50%, and reduce vocal fatigue.
3. **Phonetic Purity & Sentence Length:** Refined sentences to **8–11 words** (average 9.86 words), enforcing CEFR A1–B1 vocabulary and an acoustic homorganic consonant gate.
4. **Pre-Collection Pilot Cohort:** Added **5 dedicated pilot test speakers** (`SPK_PILOT_001`–`SPK_PILOT_005`) with their own 300 unique sentences to enable dry-run testing without exposing main study prompts.
5. **Cloud Deployment Architecture:** Prepared a zero-cost GCP deployment plan (Cloud Run + GCS + Firebase Hosting) costing less than **$1.00–$2.00 total** for the entire project.

---

## 2. Data Collection Pipeline & Demographic Distribution

### Cohort Distribution (50 Speakers Total)
- **Main Study Participants (45 Students):**
  - **Grade 10 (Ages 15–16):** 15 students (`SPK_001` – `SPK_015`)
  - **Grade 11 (Ages 16–17):** 15 students (`SPK_016` – `SPK_030`)
  - **Grade 12 (Ages 17–18):** 15 students (`SPK_031` – `SPK_045`)
  - **Gender Balance:** Exactly 50% Female / 50% Male (23 F / 22 M).
  - **Region:** Rural Northern Vietnam (`North`).
- **Pilot Demo Testers (5 Speakers):**
  - Identifiers: `SPK_PILOT_001` to `SPK_PILOT_005`.
  - Used for field researcher testing, acoustic calibration, and UI validation.

### Audio Capture Specifications
- **Format:** Uncompressed 32-bit Float mono WAV at native sample rate (48,000 Hz).
- **Signal Quality Controls:**
  - Browser hardware DSP disabled (`echoCancellation: false`, `noiseSuppression: false`, `autoGainControl: false`).
  - Real-time VU meter with visual **`-1.0 dBFS` clipping warning indicator**.
  - 5-second silence calibration (ambient room SNR check) + 5-second speech calibration prior to recording.

---

## 3. Pronunciation Script & Phonetic Error Categories

The 3,000-sentence corpus (`master_corpus_script.json`) strictly isolates 5 core Vietnamese L1-to-L2 transfer categories:

| Category | Target Phonemes | Sample Targets | Main Cohort | Pilot | Total | Linguistic Error Context |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Dental Fricatives** | `/θ/`, `/ð/` | `brother`, `father`, `mother`, `think`, `three`, `weather`, `math` | 540 | 60 | 600 | Absent in Vietnamese. Stopped to `/t/`, `/d/` or substituted with `/s/`, `/z/`. |
| **2. Final Voicing** | Final `/ɡ/`, `/d/`, `/v/`, `/z/` | `dogs`, `bags`, `boys`, `drives`, `files`, `birds`, `gives`, `chairs` | 540 | 60 | 600 | Vietnamese syllable codas lack voiced stops/fricatives; devoiced or omitted. |
| **3. Sibilants** | `/s/`, `/z/`, `/ʃ/`, `/ʒ/`, `/tʃ/`, `/dʒ/` | `she`, `shoes`, `wash`, `chef`, `fish`, `brush`, `songs`, `ship`, `share` | 540 | 60 | 600 | Contrast collapsed; coda `/s/` and `/z/` dropped or merged with `/ʃ/`. |
| **4. Consonant Clusters** | Onset `/st/`, `/pl/`, `/tr/`; Coda `/sk/`, `/kt/` | `train`, `stop`, `plane`, `sports`, `stand`, `cross`, `plastic`, `street` | 540 | 60 | 600 | Vietnamese is strictly monosyllabic; simplified via deletion or schwa insertion. |
| **5. Tense/Lax Vowels** | `/iː/` vs `/ɪ/`, `/æ/` vs `/ɛ/` | `sheep`/`ship`, `seat`/`sit`, `heat`/`hit`, `pan`/`pen`, `man`/`men` | 540 | 60 | 600 | Minimal pairs neutralized into intermediate single monophthong. |

### Linguistic & Acoustic Gates Enforced:
1. **Lexical Gate & Proficiency Stratification:**
   - **Main Cohort (45 High School Students):** Strictly CEFR A1–B1 carrier vocabulary (ensures high school participants focus entirely on pronunciation without decoding lexical barriers).
   - **Pilot Cohort (5 University Testers):** **50% elevated to CEFR B2–C1 academic vocabulary** (30 sentences A1–B1 + 30 sentences B2–C1 per speaker, perfectly interleaved as 5 A1–B1 and 5 B2–C1 per block). Targets advanced academic vocabulary (`hypothesis`, `thorough`, `distinguish`, `precision`, `abstract`, `construct`, `perceive`, `implicit`) to rigorously test acoustic model heads on university-level phonetic contexts.
2. **Structural Gate:** Strictly 8 to 11 words per sentence, zero internal punctuation (no commas, semicolons, dashes), ends with a period.
3. **Acoustic Homorganic Consonant Gate:** Target codas are never followed by a consonant sharing the same place of articulation (e.g. alveolar stop followed by alveolar stop), preventing coarticulatory assimilation that distorts forced alignment.
4. **Block Interleaving:** Each block contains exactly 2 sentences per category (for pilot testers: exactly 1 A1–B1 and 1 B2–C1 per category), pseudo-randomized with deterministic seeds to prevent phonetic priming and vocal fatigue.
5. **Zero Lexical Overlap:** 100% unique sentences across all 3,000 sentences (0 duplicates).

---

## 4. Participant User Experience (UX) Adjustments

| Parameter | 1st Meeting Plan | 2nd Meeting Refinement | Scientific Rationale |
| :--- | :--- | :--- | :--- |
| **Sentence Length** | 6–8 words | **8–11 words** (avg 9.86) | Captures richer coarticulation and natural prosody while remaining accessible. |
| **Prompt Window** | 13.0 seconds | **10.0 seconds** | Reduces idle waiting between sentences from ~9.5s to 3.0s. |
| **READ Phase** | 8.0 seconds | **7.0 seconds** | At 120–150 WPM, an 8–11 word sentence takes 3.5–5.5s; 7s is comfortable. |
| **REST Buffer** | 5.0 seconds | **3.0 seconds** | Ample time for breath and mental reset without losing focus. |
| **Block Duration** | 130 seconds (2m 10s) | **100 seconds (1m 40s)** | Significantly reduces continuous attention fatigue for high school students. |
| **Speaking Duty Cycle** | ~27% | **~50%** | Keeps participants actively engaged in rhythm throughout the block. |

---

## 5. Cloud Deployment & Docker Architecture

The repository now supports two production-ready deployment topologies:

### Option A: Single-VM Docker Compose with Caddy (Configured in `/deploy`)
Created by advisor for simplified single-host hosting with automated SSL and privacy:
```text
Browser ──HTTPS──▶ web (Caddy: Automatic TLS, HTTP Basic Auth gate, Static React files)
                     └─ /api/* ──▶ backend (FastAPI :8080) ──▶ GCS Bucket / Local Volume
```
- **Automated HTTPS:** Caddy handles Let's Encrypt / ZeroSSL certificate provisioning automatically (required for browser mic permissions).
- **Access Control:** HTTP Basic Auth password gate prevents unauthorized internet access.
- **Privacy:** Caddy access logging is disabled so participant IP addresses are never recorded.
- **Backend Healthcheck:** Built-in healthcheck polls `http://127.0.0.1:8080/health`.
- **Command:** `cd deploy && cp .env.example .env && docker compose up -d --build`.

### Option B: Fully Serverless GCP (Cloud Run + Firebase Hosting)
- **Google Cloud Storage (GCS):** 50 speakers $\times$ 6 blocks $\times$ 25 MB = **~7.5 GB** (~$0.15 / month).
- **Google Cloud Run:** ~300 requests $\times$ 2s = **$0.00** (within 2M free requests tier).
- **Firebase Hosting:** Free static CDN tier.
- **Total Cloud Cost:** **Under $1.00 – $2.00 total**.

---

## 6. Remote / Online Data Collection Strategy & Safeguards

Since data collection is conducted **100% online/remotely** (without in-person field researcher visits), we have developed a two-tier strategy to ensure high data quality and low dropout rates among rural high school students:

### A. Pre-Session Student Communication & Onboarding
1. **Visual 1-Page Infographic / Bilingual Checklist (Vietnamese & English):**
   - Distributed via high school English teachers, Zalo class groups, or Google Classroom.
   - **Environment Rules:** Pick a quiet room; turn off electric fans blowing into the microphone; close doors/windows to road noise.
   - **Microphone Choice:** Use wired earphones with an inline mic (tai nghe có dây) or a laptop mic. **Strictly NO Bluetooth/wireless earbuds (AirPods/buds)** because Bluetooth mSBC compresses audio to 16 kHz and introduces dropouts.
   - **Browser Requirement:** Use Google Chrome, Microsoft Edge, or Safari.
2. **60-Second Video Walkthrough / GIF:**
   - Demonstrates the screen progression: 5s quiet check $\to$ 5s voice calibration $\to$ 7s green progress bar (READ) $\to$ 3s dimmed screen (REST).
3. **Teacher Coordinator Liaison:**
   - Partner with local high school English teachers to introduce the study and distribute assigned IDs (`SPK_001` to `SPK_045`), providing an authority figure to maintain compliance.

### B. Automated In-App Technical Safeguards
1. **Bluetooth / Wireless Input Detection:**
   - The web app audits the connected input device name and flags wireless audio (`WIRELESS_PATTERN`), warning the student to switch to wired or built-in audio.
2. **Strict Pre-Flight Calibration Gates:**
   - **Room SNR Check (5s):** Automatically calculates ambient background noise. If ambient noise is $\ge -40\text{ dBFS}$ (e.g., fan noise or conversation), the app prevents recording and instructs the student to move to a quieter space.
   - **Speech Calibration (5s):** Flags clipping ($\ge -1\text{ dBFS}$) or whispering ($< -38\text{ dBFS}$) before any block begins.
3. **Weak Network & Accidental Exit Protection:**
   - **`beforeunload` Tab Lock:** Prevents students from accidentally closing or navigating away while recording or uploading.
   - **Memory Buffer & Retry Upload:** If rural Wi-Fi or 4G drops during upload, the audio blob is retained in memory with a clear "Retry Upload" button so recorded blocks are never lost.
4. **Pre-Study Validation with 5 Pilot Testers:**
   - The 5 pilot profiles (`SPK_PILOT_001`–`SPK_PILOT_005`) will be tested first on rural home networks and varied consumer devices to identify any edge-case failures.

### C. Handling Voice Slips, Coughs & Interruptions (3-Tier Speech Science Framework)
To prevent the **Hawthorne / Hyper-articulation Bias** (where participants rehearse and re-record individual sentences until unnaturally perfect, destroying the natural L1-to-L2 transfer patterns we study), we enforce a rigorous 3-tier protocol:
1. **Tier 1: Pre-Session Psychological De-Biasing (Protocol Level):**
   - Both in onboarding and on the `READY` screen, students receive prominent bilingual guidance:
     > *"Nếu em bị đọc vấp, trượt giọng hoặc phát âm nhầm, **đừng dừng lại và đừng lo lắng** — hãy cứ tiếp tục đọc câu tiếp theo. Nghiên cứu cần giọng đọc tự nhiên nhất của em, đây **không phải** là bài kiểm tra chấm điểm."*
   - Explicitly normalizing slips eliminates the impulse to self-correct or abort over minor pronunciation errors.
2. **Tier 2: The "High-Friction" Architectural Rule (Block-Level Retry Only):**
   - Sentences are captured in **continuous 100-second blocks (10 sentences $\times$ 10s)** with **no sentence-level re-recording button**.
   - Students cannot cherry-pick individual sentences. If a severe disruption occurs (violent coughing fit, sudden phone ringing), an unobtrusive **`⚠️ Cough or Interruption? Cancel & Restart Block`** button aborts the block safely and returns them to a calm preparation screen (`attemptNumber + 1`).
   - The friction of re-reading all 10 sentences ensures this escape hatch is reserved solely for genuine emergencies.
3. **Tier 3: Downstream Forced-Alignment Pruning (Phase 4):**
   - Because all sentence millisecond bounds are recorded in metadata, downstream processing uses **Montreal Forced Aligner (MFA)** acoustic log-likelihood scores and VAD.
   - If a student clears their throat or coughs during one sentence, MFA confidence drops for that specific 10-second prompt. The pipeline **selectively prunes only that corrupted prompt** while preserving the remaining 59 pristine sentences for that speaker.

---

## 7. Key Questions & Decisions for Advisor

1. **Digital Parental Consent & School Coordination:**
   - For minors (ages 15–17) participating online from home, does the advisor prefer an electronic consent form (e.g., Google Forms e-signature / landing page assent checkbox) distributed through school teachers?
2. **Participant Incentive & Retention Mechanism:**
   - In rural Vietnam, high school students rarely possess bank accounts. Is providing digital mobile phone card scratch codes (Thẻ cào điện thoại Viettel/Vinaphone, e.g., 50,000–100,000 VND upon verified block completion) an approved and recommended incentive?
3. **Cloud Resource Provisioning:**
   - Can the lab provision a dedicated GCP project under the university’s billing account (with a $10–$20 budget alert cap), or should we submit for Google Cloud Education Research Credits?
4. **Pilot Alignment Verification (MFA Sanity Check):**
   - After collecting the 5 remote pilot testers (`SPK_PILOT_001`–`SPK_PILOT_005`), does the advisor recommend running a preliminary forced-alignment pass (Montreal Forced Aligner) to verify phone boundary alignment on uncurated consumer microphones before deploying the full 45-student cohort?
5. **Handling Occasional Acoustic Slips vs Re-recording:**
   - We have implemented a 3-tier strategy (Instruction framing $\to$ Block-level emergency abort $\to$ Downstream MFA confidence filtering). Does the advisor approve our policy of dropping individual corrupted sentence tokens downstream via MFA rather than allowing sentence-level retries during recording?

