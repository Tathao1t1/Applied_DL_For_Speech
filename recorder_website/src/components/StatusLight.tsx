type Tone = "green" | "yellow" | "red" | "grey";

export function StatusLight({ tone, title, detail }: { tone: Tone; title: string; detail?: string }) {
  return (
    <div className={`status status--${tone}`} role="status">
      <span className="status__dot" aria-hidden="true" />
      <div><strong>{title}</strong>{detail && <p>{detail}</p>}</div>
    </div>
  );
}
