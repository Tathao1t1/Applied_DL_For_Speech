import { useState } from "react";
import { consentPathwayFor, type SpeakerProfile } from "../config/speakerSession";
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

type Step = ConsentFormId | "SUBMITTING" | "ERROR" | "DECLINED";

/** Forms to sign, in order, for each pathway. Adults (18+) sign only their own form. */
const FORMS_BY_PATHWAY: Record<ConsentPathway, ConsentFormId[]> = {
  MINOR: ["parent", "assent"],
  ADULT: ["adult"]
};

const TEXT = {
  eyebrow: "Phiếu đồng thuận nghiên cứu",
  stepParent: "Bước 1 / 2 · Dành cho cha mẹ / người giám hộ",
  stepAssent: "Bước 2 / 2 · Dành cho học sinh",
  stepAdult: "Dành cho người tham gia (từ 18 tuổi)",
  scrollHint: "Vui lòng đọc hết nội dung (cuộn xuống cuối) để tiếp tục.",
  participantName: "Họ và tên học sinh",
  adultName: "Họ và tên người tham gia",
  parentName: "Họ và tên cha mẹ / người giám hộ",
  parentSignature: "Chữ ký của cha mẹ / người giám hộ",
  participantSignature: "Chữ ký của học sinh",
  adultSignature: "Chữ ký của người tham gia",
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

const NAME_BLANK = /_{3,}\s*/;

/** Shows the typed name in the form's "Tôi, ____" blank. Display only; the form text itself is unchanged. */
function AttestationText({ text, name }: { text: string; name: string }) {
  const [before, ...rest] = text.split(NAME_BLANK);
  if (rest.length === 0 || !name) return <>{text}</>;
  const after = rest.join("").replace(/^,\s*/, ", ");
  return <>{before}<strong style={{ textDecoration: "underline", textUnderlineOffset: "3px" }}>{name}</strong>{after.startsWith(",") ? "" : " "}{after}</>;
}

export function ConsentScreen({ speakerProfile, onComplete, onDecline }: ConsentScreenProps) {
  const pathway = consentPathwayFor(speakerProfile);
  const forms = FORMS_BY_PATHWAY[pathway];
  const [step, setStep] = useState<Step>(forms[0]!);
  const [participantName, setParticipantName] = useState("");
  const [parentName, setParentName] = useState("");
  const [signatures, setSignatures] = useState<Partial<Record<ConsentFormId, ConsentSignature>>>({});
  const [readToEnd, setReadToEnd] = useState<Partial<Record<ConsentFormId, boolean>>>({});
  const [agreed, setAgreed] = useState<Partial<Record<ConsentFormId, boolean>>>({});
  const [checked, setChecked] = useState<Partial<Record<ConsentFormId, Set<number>>>>({});
  const [pendingSignature, setPendingSignature] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const submit = async (all: Partial<Record<ConsentFormId, ConsentSignature>>) => {
    setStep("SUBMITTING");
    setErrorMessage(null);
    try {
      await submitConsent({
        speaker_id: speakerProfile.speakerId,
        pathway,
        language: "vi",
        form_version: CONSENT_FORM_VERSION,
        signatures: forms.map((form) => all[form]!)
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
    const nextForm = forms[forms.indexOf(form) + 1];
    if (nextForm) {
      setStep(nextForm);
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
  const isAdult = form === "adult";
  const hasNextForm = forms.indexOf(form) < forms.length - 1;
  const attestation = doc.attestation;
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
  const stepLabel = isParent ? TEXT.stepParent : isAdult ? TEXT.stepAdult : TEXT.stepAssent;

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
          <label htmlFor="consent-participant-name">{isAdult ? TEXT.adultName : TEXT.participantName} <span className="required">*</span></label>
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
          <span><strong>{TEXT.agree}.</strong> <AttestationText text={attestation} name={participantName.trim()} /></span>
        </label>

        <SignaturePad
          label={isParent ? TEXT.parentSignature : isAdult ? TEXT.adultSignature : TEXT.participantSignature}
          clearLabel={TEXT.clearSignature}
          onChange={setPendingSignature}
        />
      </fieldset>

      <div className="privacy-note">
        <span aria-hidden="true">●</span> {TEXT.privacy}
      </div>

      <div className="consent-actions">
        <button type="button" className="button button--primary" disabled={!canSign} onClick={() => signForm(form)}>
          {hasNextForm ? TEXT.nextToAssent : TEXT.submit}
        </button>
        <button type="button" className="button button--secondary" onClick={() => setStep("DECLINED")}>
          {TEXT.decline}
        </button>
      </div>
    </section>
  );
}
