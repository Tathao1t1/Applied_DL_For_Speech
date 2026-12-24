# Manual device test checklist

Record browser/OS/device model, active microphone, observed sample rate, exposed DSP fields, result, and notes for every run. Do not generalize one device’s behavior to the whole platform.

Use a quiet room plus controlled noisy, weak-speech, and overly loud conditions. Keep every debug WAV and matching JSON from a test together. Confirm with an external WAV inspector that the accepted file is mono, format code 3, 32-bit float, and the metadata sample rate matches the header.

## Android Chrome

- [ ] Setup tap opens permission and starts a running AudioContext.
- [ ] Permission denial and later retry give understandable guidance.
- [ ] Active input, device label, settings, constraints, and capabilities are audited after permission.
- [ ] Actual sample rate and all exposed DSP settings match the metadata; missing fields are null/unknown.
- [ ] Bluetooth headset warning appears when the active label supports that inference, then clears after disconnect/recheck.
- [ ] Silence PASS/WARNING/FAIL and near-zero/muted behavior match perceived conditions.
- [ ] Voice PASS/WARNING/FAIL reacts to noise, weak speech, and sustained near-full-scale input.
- [ ] First consonant is present in the exported audio (500 ms pre-roll).
- [ ] Manual Stop and 15-second automatic Stop both reach review without overflow.
- [ ] Short recordings require playback through the end; long recordings unlock near 80%; seeking does not unlock review.
- [ ] Re-record revokes/replaces the preview and changes only voluntary retry metadata.
- [ ] App switching, call interruption, screen locking, route changes, and permission removal discard the attempt and increase only technical retries.
- [ ] Repeated calibration/re-record cycles do not create duplicate microphone indicators or steadily increase memory.

## iPhone/iPad Safari

- [ ] AudioContext is created/resumed from the initial tap and reports `running`.
- [ ] iPhone/iPad quiet-room banner persists; modern iPadOS desktop-style UA/device is recognized.
- [ ] Permission, capture, and playback work from a fresh Safari session.
- [ ] Context and track sample rates are recorded independently; WAV header uses the context rate.
- [ ] DSP audit never claims disabled fields that Safari does not expose.
- [ ] Silence and voice calibration complete while the page stays foregrounded.
- [ ] Float32 WAV plays correctly in the target Safari version and preserves beginning/end sounds.
- [ ] App switch, screen lock, incoming call, and Safari background/suspension never submit partial audio.
- [ ] Returning to the page gives a clear retry/recalibration route.
- [ ] Wired/Bluetooth route changes invalidate calibration.

## Desktop Chrome (development reference)

- [ ] Run `npm test`, `npm run build`, and `npm run lint` before the manual pass.
- [ ] Exercise every traffic-light outcome and inspect diagnostics against audible conditions.
- [ ] Inspect WAV RIFF/fmt/data fields and compare duration with PCM length.
- [ ] Confirm accepted JSON filename base exactly matches WAV filename base.
- [ ] Confirm requested constraints are distinct from actual settings in JSON.
- [ ] Use DevTools performance/memory tools across at least 25 record/re-record cycles.
- [ ] Confirm no raw PCM messages are sent continuously; only meter summaries and final capture PCM appear.

## Desktop Safari

- [ ] Repeat the desktop Chrome flow, noting every missing/different MediaTrack field.
- [ ] Verify worklet module loading and a running context after the setup click.
- [ ] Verify Float32 WAV playback and development downloads.
- [ ] Test tab backgrounding, device unplug/replug, default-input change, and context suspension.
- [ ] Confirm calibration invalidation occurs instead of silently continuing after a route/reset event.

## Pilot acceptance observations (first 3–5 speakers)

- [ ] Capture remains stable and UI responsive on the lowest-spec target phone.
- [ ] No prompt onset or final consonant is truncated.
- [ ] Perceived quality broadly follows silence/SNR/level/clip classes; log disagreements.
- [ ] Native sample-rate differences are captured correctly.
- [ ] Memory stays bounded near the fixed capture buffer plus one finalized recording/WAV.
- [ ] Threshold adjustment recommendations are documented before larger collection begins.
