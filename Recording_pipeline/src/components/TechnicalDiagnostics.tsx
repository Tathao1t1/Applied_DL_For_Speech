import type { AudioRecorderController } from "../hooks/useAudioRecorder";

export function TechnicalDiagnostics({ recorder }: { recorder: AudioRecorderController }) {
  const diagnostics = {
    recorder_state: recorder.context.state,
    audio_context_state: recorder.contextState,
    context_sample_rate: recorder.contextSampleRate || null,
    actual_track_settings: recorder.context.deviceAudit?.actualSettings ?? null,
    requested_constraints: recorder.context.deviceAudit?.requestedConstraints ?? null,
    dsp_control_status: recorder.context.deviceAudit?.dspControlStatus ?? null,
    meter: recorder.meter,
    silence_qc: recorder.context.noiseCalibration,
    speech_qc: recorder.context.speechCalibration,
    attempt_number: recorder.context.attemptNumber,
    user_rerecord_count: recorder.context.userRerecordCount,
    technical_retry_count: recorder.context.technicalRetryCount
  };
  return (
    <details className="diagnostics">
      <summary>Technical Diagnostics</summary>
      <pre>{JSON.stringify(diagnostics, null, 2)}</pre>
    </details>
  );
}
