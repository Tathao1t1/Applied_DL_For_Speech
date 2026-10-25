import { useState } from "react";
import type { SpeakerProfile } from "../config/speakerSession";
import { submitConsent } from "../consent/consentSubmit";
import { CONSENT_DOCUMENTS, CONSENT_FORM_VERSION } from "../consent/consentText";
import type {
  ConsentDocument,
  ConsentFormId,
  ConsentPathway,
  ConsentSignature
} from "../consent/consentTypes";
import { SignaturePad } from "./SignaturePad";

interface ConsentScreenProps {
  speakerProfile: SpeakerProfile;
  onComplete: () => void;
  onDecline: () => void;
}

type Step = "AGE" | ConsentFormId | "SUBMITTING" | "ERROR" | "DECLINED";

const TEXT = {
  eyebrow: "Phiếu đồng thuận nghiên cứu",
  ageTitle: "Người tham gia đã đủ 18 tuổi chưa?",
  ageHint:
    "Học sinh dưới 18 tuổi cần cha mẹ hoặc người giám hộ đọc và ký phiếu chấp thuận trước, sau đó học sinh đọc và ký phiếu đồng ý của mình.",
  under18: "Dưới 18 tuổi",
  over18: "Từ 18 tuổi trở lên",
  stepParent: "Bước 1 / 2 · Dành cho cha mẹ / người giám hộ",
  stepAssent: "Bước 2 / 2 · Dành cho học sinh",
  stepAdult: "Dành cho người tham gia",
  scrollHint: "Vui lòng đọc hết nội dung (cuộn xuống cuối) để tiếp tục.",
  participantName: "Họ và tên người tham gia",
  parentName: "Họ và tên cha mẹ / người giám hộ",
  parentSignature: "Chữ ký của cha mẹ / người giám hộ",
  participantSignature: "Chữ ký của người tham gia",
  clearSignature: "Xoá chữ ký",
  agree: "Tôi đồng ý",
  checklistHint: "Đánh dấu từng mục để xác nhận bạn đã hiểu:",
  nextToAssent: "Đồng ý và chuyển sang phiếu của học sinh →",
  submit: "Đồng ý, ký tên và tiếp tục",
  decline: "Tôi không đồng ý",
  privacy:
    "Họ tên và chữ ký được mã hoá ngay trên thiết bị này và lưu tách biệt hoàn toàn với các bản ghi âm.",
  submitting: "Đang lưu phiếu đồng thuận…",
  errorTitle: "Chưa lưu được phiếu đồng thuận",
  retry: "Thử gửi lại",
  declinedTitle: "Cảm ơn bạn đã quan tâm đến nghiên cứu",
  declinedBody: "Bạn đã chọn không tham gia. Không có bản ghi âm hay thông tin nào được lưu lại.",
  back: "Quay lại"
} as const;

const SECTION_NUMBER = /^\d+\.\d+ /;
const LABELLED = /^([^:.?]{2,48}):\s+(.+)$/;

function FormParagraph({ text }: { text: string }) {
  if (text.endsWith("?") || text.endsWith(":") || SECTION_NUMBER.test(text)) {
    return <h3>{text}</h3>;
  }
  const labelled = LABELLED.exec(text);
  if (labelled) {
    return <p><strong>{labelled[1]}:</strong> {labelled[2]}</p>;
  }
  return <p>{text}</p>;
}

function adultAttestation(statement: string, name: string): string {
  return statement.replace(/\s*_+\s*,?\s*/, ` ${name.trim() || "……"}, `);
}

export function ConsentScreen({ speakerProfile, onComplete, onDecline }: ConsentScreenProps) {
  const certainMinor = speakerProfile.grade !== 12;
  const [step, setStep] = useState<Step>(certainMinor ? "parent" : "AGE");
  const [pathway, setPathway] = useState<ConsentPathway>("MINOR");
  const [participantName, setParticipantName] = useState("");
  const [parentName, setParentName] = useState("");
  const [signatures, setSignatures] = useState<Partial<Record<ConsentFormId, ConsentSignature>>>({});
  const [readToEnd, setReadToEnd] = useState<Partial<Record<ConsentFormId, boolean>>>({});
  const [agreed, setAgreed] = useState<Partial<Record<ConsentFormId, boolean>>>({});
  const [checked, setChecked] = useState<Partial<Record<ConsentFormId, Set<number>>>>({});
  const [pendingSignature, setPendingSignature] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const choosePathway = (next: ConsentPathway) => {
    setPathway(next);
    setStep(next === "MINOR" ? "parent" : "adult");
  };

  const submit = async (all: Partial<Record<ConsentFormId, ConsentSignature>>) => {
    setStep("SUBMITTING");
    setErrorMessage(null);
    const order: ConsentFormId[] = pathway === "MINOR" ? ["parent", "assent"] : ["adult"];
    try {
      await submitConsent({
        speaker_id: speakerProfile.speakerId,
        pathway,
        language: "vi",
        form_version: CONSENT_FORM_VERSION,
        signatures: order.map((form) => all[form]!)
      });
      onComplete();
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : String(error));
      setStep("ERROR");
    }
  };

  const signForm = (form: ConsentFormId) => {
    if (!pendingSignature) return;
    const signature: ConsentSignature = {
      form,
      signer_role: form === "parent" ? "PARENT_OR_GUARDIAN" : "PARTICIPANT",
      signer_name: (form === "parent" ? parentName : participantName).trim(),
      participant_name: participantName.trim(),
      signature_png: pendingSignature,
      checklist_confirmed: CONSENT_DOCUMENTS[form].checklist,
      signed_at: new Date().toISOString()
    };
    const next = { ...signatures, [form]: signature };
    setSignatures(next);
    setPendingSignature(null);
    if (form === "parent") {
      setStep("assent");
      window.scrollTo({ top: 0 });
    } else {
      void submit(next);
    }
  };

  const header = (
    <div className="consent-header">
      <p className="eyebrow">{TEXT.eyebrow} · {speakerProfile.speakerId}</p>
    </div>
  );

  if (step === "AGE") {
    return (
      <section className="screen consent-screen">
        {header}
        <h1>{TEXT.ageTitle}</h1>
        <p>{TEXT.ageHint}</p>
        <div className="consent-actions">
          <button type="button" className="button button--primary" onClick={() => choosePathway("MINOR")}>{TEXT.under18}</button>
          <button type="button" className="button button--secondary" onClick={() => choosePathway("ADULT")}>{TEXT.over18}</button>
        </div>
      </section>
    );
  }

  if (step === "SUBMITTING") {
    return (
      <section className="screen screen--center">
        <div className="listening-orb" aria-hidden="true" />
        <h1>{TEXT.submitting}</h1>
      </section>
    );
  }

  if (step === "ERROR") {
    return (
      <section className="screen screen--center">
        <div className="error-symbol" aria-hidden="true">!</div>
        <h1>{TEXT.errorTitle}</h1>
        <p>{errorMessage}</p>
        <button type="button" className="button button--primary" onClick={() => void submit(signatures)}>{TEXT.retry}</button>
      </section>
    );
  }

  if (step === "DECLINED") {
    return (
      <section className="screen screen--center">
        <h1>{TEXT.declinedTitle}</h1>
        <p>{TEXT.declinedBody}</p>
        <button type="button" className="button button--secondary" onClick={onDecline}>{TEXT.back}</button>
      </section>
    );
  }

  const form = step;
  const doc: ConsentDocument = CONSENT_DOCUMENTS[form];
  const isParent = form === "parent";
  const attestation = form === "adult" ? adultAttestation(doc.attestation, participantName) : doc.attestation;
  const namesComplete = participantName.trim().length >= 2 && (!isParent || parentName.trim().length >= 2);
  const checklistDone = (checked[form]?.size ?? 0) === doc.checklist.length;
  const canSign = Boolean(readToEnd[form] && agreed[form] && checklistDone && namesComplete && pendingSignature);
  const toggleItem = (index: number, on: boolean) =>
    setChecked((prev) => {
      const next = new Set(prev[form]);
      if (on) next.add(index);
      else next.delete(index);
      return { ...prev, [form]: next };
    });
  const stepLabel = form === "parent" ? TEXT.stepParent : form === "assent" ? TEXT.stepAssent : TEXT.stepAdult;

  return (
    <section className="screen consent-screen" key={form}>
      {header}
      <p className="consent-step">{stepLabel}</p>
      <h1>{doc.title}</h1>

      <div
        className="consent-document"
        tabIndex={0}
        ref={(node) => {
          if (node && !readToEnd[form] && node.scrollHeight <= node.clientHeight + 24) {
            setReadToEnd((prev) => ({ ...prev, [form]: true }));
          }
        }}
        onScroll={(event) => {
          const node = event.currentTarget;
          if (!readToEnd[form] && node.scrollTop + node.clientHeight >= node.scrollHeight - 24) {
            setReadToEnd((prev) => ({ ...prev, [form]: true }));
          }
        }}
      >
        {doc.paragraphs.map((text, index) => <FormParagraph key={index} text={text} />)}
      </div>
      {!readToEnd[form] && <div className="consent-scroll-hint">{TEXT.scrollHint}</div>}

      <fieldset className="consent-fields" disabled={!readToEnd[form]}>
        <div className="form-group">
          <label htmlFor="consent-participant-name">{TEXT.participantName} <span className="required">*</span></label>
          <input
            id="consent-participant-name"
            type="text"
            autoComplete="off"
            value={participantName}
            onChange={(event) => setParticipantName(event.target.value)}
          />
        </div>
        {isParent && (
          <div className="form-group">
            <label htmlFor="consent-parent-name">{TEXT.parentName} <span className="required">*</span></label>
            <input
              id="consent-parent-name"
              type="text"
              autoComplete="off"
              value={parentName}
              onChange={(event) => setParentName(event.target.value)}
            />
          </div>
        )}

        {doc.checklist.length > 0 && (
          <div className="consent-checklist">
            <p>{TEXT.checklistHint}</p>
            {doc.checklist.map((item, index) => (
              <label key={index}>
                <input
                  type="checkbox"
                  checked={checked[form]?.has(index) ?? false}
                  onChange={(event) => toggleItem(index, event.target.checked)}
                />
                <span>{index + 1}. {item}</span>
              </label>
            ))}
          </div>
        )}

        <label className="consent-attestation">
          <input
            type="checkbox"
            checked={Boolean(agreed[form])}
            onChange={(event) => setAgreed((prev) => ({ ...prev, [form]: event.target.checked }))}
          />
          <span><strong>{TEXT.agree}.</strong> {attestation}</span>
        </label>

        <SignaturePad
          label={isParent ? TEXT.parentSignature : TEXT.participantSignature}
          clearLabel={TEXT.clearSignature}
          onChange={setPendingSignature}
        />
      </fieldset>

      <div className="privacy-note">
        <span aria-hidden="true">●</span> {TEXT.privacy}
      </div>

      <div className="consent-actions">
        <button type="button" className="button button--primary" disabled={!canSign} onClick={() => signForm(form)}>
          {isParent ? TEXT.nextToAssent : TEXT.submit}
        </button>
        <button type="button" className="button button--secondary" onClick={() => setStep("DECLINED")}>
          {TEXT.decline}
        </button>
      </div>
    </section>
  );
}
