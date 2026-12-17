"""Generate the labeling pages.

--blind --annotator A|B   test sentences for one person: no tool output, one category at a time, own
                          random order. Writes a self-contained folder (page + clips + guideline) to bundles/.
--discuss                 practice sentences A and B disagree on, with both labels shown.
--adjudicate              test sentences A and B disagree on, with both labels shown.
--advisor                 the ones A and B sent to the advisor while settling.
(neither)                 the older page that shows every tool's answer; not for test labels.
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import soundfile as sf
from app.alignment.textgrid_parser import parse_textgrid
from markdown_it import MarkdownIt

from common import CLIPS, LABELS, MFA_OUT, PRELABELS, REPO, VARIANTS_JSON, WORK, gold_speakers
from phones import arpa_to_ipa
from variants import RULES, base

BUNDLES = WORK / "bundles"
GUIDELINE = REPO / "docs" / "annotation_guideline.md"
SEED = 20261212
# Guideline section shown next to each category. The page is built from the guideline, so there is one set of rules.
RULE_SECTIONS = {"Dental_Fricatives": "Dental fricatives", "Final_Voicing": "Final voicing", "Sibilants": "Sibilants",
                 "Consonant_Clusters": "Consonant clusters", "Tense_Lax_Vowels": "Tense and lax vowels"}
LISTEN_DBFS, MAX_PEAK = -20.0, 0.97
# The only prelabels.csv columns the blind page may contain. start/end just locate the word.
BLIND_COLUMNS = ["stem", "speaker", "prompt_id", "category", "target_word", "text", "start", "end"]
TAG_NAMES = {
    "th_to_t": "th → t", "th_to_s": "th → s", "dh_to_d": "th → d", "dh_to_z": "th → z",
    "final_devoicing": "Final sound voiceless (d→t, g→k, v→f, z→s)", "final_deletion": "Final sound missing",
    "s_to_sh": "s → sh", "sh_to_s": "sh → s", "z_devoicing": "z → s", "zh_devoicing": "zh → sh", "zh_to_z": "zh → z",
    "ch_to_sh": "ch → sh", "jh_to_z": "j → z", "jh_devoicing": "j → ch", "final_sibilant_deletion": "Final s/z missing",
    "epenthesis": "Extra vowel added", "cluster_deletion": "Consonant missing", "tense_lax_swap": "Heard as the other vowel",
}

# Errors people hear that the tools don't look for. For information only: any error counts the same.
HEARD_ONLY = {
    "Dental_Fricatives": {"th_viet": "Vietnamese th (thư)", "th_to_f": "th → f or v", "th_missing": "th missing"},
    "Final_Voicing": {"final_other": "Different final sound"},
    "Sibilants": {"d_before": "Extra d before it (dzoo)", "sib_missing": "Sound missing", "sib_other": "Different hissing sound"},
    "Consonant_Clusters": {"cluster_replaced": "Consonant replaced"},
    "Tense_Lax_Vowels": {"vowel_other": "A different vowel"},
}

ORDER = {"0 votes": 0, "1 vote": 1, "1-1": 2, "2-1": 3, "2-0": 4, "3-0": 5}

TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>CAPT Label Review</title>
<style>
:root{--bg:#f7f7f5;--card:#fff;--ink:#1d1d1b;--mute:#6b6b66;--line:#e2e1dc;--acc:#2f5bd3;--ok:#1f7a4a;--err:#b3402b;--warn:#a26a00}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--card:#21211f;--ink:#ecebe6;--mute:#9b9a94;--line:#363632;--acc:#7c9bff;--ok:#5cc28e;--err:#ff8a73;--warn:#e0b04a}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 system-ui,-apple-system,sans-serif}
header{position:sticky;top:0;background:var(--bg);border-bottom:1px solid var(--line);padding:10px 16px;display:flex;gap:12px;align-items:center;flex-wrap:wrap;z-index:2}
h1{font-size:16px;margin:0 8px 0 0}.bar{flex:1;min-width:120px;height:6px;background:var(--line);border-radius:3px;overflow:hidden}.bar i{display:block;height:100%;background:var(--ok)}
button,select{font:inherit;border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:6px;padding:5px 10px;cursor:pointer}
button:hover{border-color:var(--acc)}button.on{background:var(--acc);border-color:var(--acc);color:#fff}
main{max-width:860px;margin:0 auto;padding:16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin-bottom:12px}
.card.cur{outline:2px solid var(--acc)}.card.done{opacity:.72}
.meta{color:var(--mute);font-size:13px;display:flex;gap:10px;flex-wrap:wrap}.tag{padding:1px 7px;border-radius:10px;border:1px solid var(--line)}
.dis{color:var(--warn);border-color:var(--warn)}.text{font-size:18px;margin:6px 0}.text b{background:color-mix(in srgb,var(--acc) 18%,transparent);padding:0 3px;border-radius:3px}
.grid{display:grid;grid-template-columns:auto 1fr;gap:2px 12px;font-size:13px;margin:6px 0 10px}.grid span:nth-child(odd){color:var(--mute)}
code{font:13px ui-monospace,Menlo,monospace}.row{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px}
.lab-correct.on{background:var(--ok);border-color:var(--ok)}.lab-err.on{background:var(--err);border-color:var(--err)}
input.note{flex:1;min-width:160px;font:inherit;border:1px solid var(--line);border-radius:6px;padding:5px 8px;background:var(--card);color:var(--ink)}
.help{color:var(--mute);font-size:12px}
</style></head><body>
<header><h1>CAPT label review</h1><div class="bar"><i id="prog"></i></div><span id="count"></span>
<select id="filter"><option value="all">All</option><option value="todo">Not labeled</option><option value="disagree">Not unanimous</option></select>
<button id="export">Export CSV</button><label><button onclick="document.getElementById('imp').click()">Import CSV</button><input id="imp" type="file" accept=".csv" hidden></label></header>
<main><p class="help">Keys: <b>1</b> word · <b>2</b> word slow · <b>3</b> sentence · <b>v</b> accept vote · <b>m</b> MFA · <b>p</b> espeak · <b>a</b> allosaurus · <b>c</b> correct · <b>e</b> other error · <b>u</b> unusable · <b>j/k</b> next/prev. Labels save in this browser; export when done.</p><div id="list"></div></main>
<audio id="au" preload="none"></audio>
<script>
const ITEMS = __ITEMS__;
const KEY = "capt_pilot_v1_labels";
let labels = {}; try { labels = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) {}
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(labels)); } catch (e) {} };
const au = document.getElementById("au"); let stopAt = null, cur = 0;
function play(it, mode) {
  au.src = "../clips/" + it.speaker + "/" + it.stem + ".wav";
  const s = mode === "sent" ? 0 : Math.max(0, it.start - 0.15), e = mode === "sent" ? null : it.end + 0.15;
  au.playbackRate = mode === "slow" ? 0.6 : 1; au.preservesPitch = true;
  const go = () => { au.currentTime = s; stopAt = e; au.play(); };
  au.readyState >= 1 ? go() : au.addEventListener("loadedmetadata", go, { once: true }); au.load();
}
au.addEventListener("timeupdate", () => { if (stopAt !== null && au.currentTime >= stopAt) { au.pause(); stopAt = null; } });
function voteNote(it) {
  const abst = [it.mfa_label === "unmatched", it.pm_label === "uncertain", it.al_label === "uncertain"].filter(Boolean).length;
  const cast = 3 - abst, s = it.vote_strength;
  if (it.vote_label === "no_majority") return cast < 2 ? `only ${cast} tool${cast === 1 ? "" : "s"} voted, ${abst} abstained (uncertain); a label needs 2 votes` : "the 2 voting tools disagree";
  return `${s} of ${cast} votes` + (abst ? `, ${abst} abstained` : "");
}
function binary(l) { return l === "unusable" ? "unusable" : l === "correct" ? "correct" : "error"; }
function setLabel(it, l) { labels[it.stem] = Object.assign(labels[it.stem] || {}, { label: l }); save(); render(); }
function visible() {
  const f = document.getElementById("filter").value;
  return ITEMS.filter(it => f === "all" || (f === "todo" && !labels[it.stem]?.label) || (f === "disagree" && it.vote_strength !== "3-0"));
}
function esc(s) { return String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
function render() {
  const vis = visible(); cur = Math.min(cur, Math.max(0, vis.length - 1));
  const done = ITEMS.filter(it => labels[it.stem]?.label).length;
  document.getElementById("prog").style.width = (100 * done / ITEMS.length) + "%";
  document.getElementById("count").textContent = done + " / " + ITEMS.length;
  const list = document.getElementById("list"); list.innerHTML = "";
  vis.forEach((it, i) => {
    const l = labels[it.stem]?.label, d = document.createElement("div");
    d.className = "card" + (i === cur ? " cur" : "") + (l ? " done" : ""); d.id = "c" + i;
    const re = new RegExp("\\b(" + it.target_word + ")\\b", "i");
    const opts = ["correct", ...it.error_tags, "other_error", "unusable"];
    d.innerHTML = `<div class="meta"><span>${esc(it.speaker)} · ${esc(it.block)} · ${esc(it.prompt_id)}</span><span class="tag">${esc(it.category)}</span><span class="tag${it.vote_strength === "3-0" ? "" : " dis"}">vote ${esc(it.vote_strength)}</span>${it.span_clipped ? '<span class="tag dis">clipped</span>' : ""}</div>
      <div class="text">${esc(it.text).replace(re, "<b>$1</b>")}</div>
      <div class="grid"><span>Expected</span><code>${esc(it.canonical)}</code><span>MFA chose</span><span><code>${esc(it.mfa_phones)}</code> → <b>${esc(it.mfa_label)}</b></span>
      <span>espeak heard</span><span><code>${esc(it.pm_heard)}</code> → <b>${esc(it.pm_label)}</b></span>
      <span>Allosaurus heard</span><span><code>${esc(it.al_heard)}</code> → <b>${esc(it.al_label)}</b></span>
      <span>Vote</span><span><b>${esc(it.vote_label)}</b> ${it.vote_error_type ? "(" + esc(it.vote_error_type) + ")" : ""} · ${voteNote(it)}</span></div>
      <div class="row"><button data-a="word">▶ word</button><button data-a="slow">▶ slow</button><button data-a="sent">▶ sentence</button></div>
      <div class="row">${opts.map(o => `<button class="${o === "correct" ? "lab-correct" : o === "unusable" ? "" : "lab-err"}${l === o ? " on" : ""}" data-l="${o}">${o}</button>`).join("")}
      <input class="note" placeholder="note" value="${esc(labels[it.stem]?.note)}"></div>`;
    d.querySelectorAll("[data-a]").forEach(b => b.onclick = () => { cur = i; play(it, b.dataset.a); });
    d.querySelectorAll("[data-l]").forEach(b => b.onclick = () => { cur = i; setLabel(it, b.dataset.l); });
    d.querySelector(".note").onchange = e => { labels[it.stem] = Object.assign(labels[it.stem] || {}, { note: e.target.value }); save(); };
    list.appendChild(d);
  });
}
document.getElementById("filter").onchange = () => { cur = 0; render(); };
document.addEventListener("keydown", e => {
  if (e.target.tagName === "INPUT") return;
  const vis = visible(), it = vis[cur]; if (!it) return;
  const k = e.key;
  if (k === "1") play(it, "word"); else if (k === "2") play(it, "slow"); else if (k === "3") play(it, "sent");
  else if (k === "m" && it.mfa_label !== "unmatched") setLabel(it, it.mfa_label);
  else if (k === "p" && it.pm_label !== "uncertain") setLabel(it, it.pm_label);
  else if (k === "a" && it.al_label !== "uncertain") setLabel(it, it.al_label);
  else if (k === "v" && it.vote_label !== "no_majority") setLabel(it, it.vote_label === "error" ? (it.error_tags.includes(it.vote_error_type) ? it.vote_error_type : "other_error") : "correct");
  else if (k === "c") setLabel(it, "correct"); else if (k === "e") setLabel(it, "other_error"); else if (k === "u") setLabel(it, "unusable");
  else if (k === "j" || k === "k") { cur = Math.max(0, Math.min(vis.length - 1, cur + (k === "j" ? 1 : -1))); render(); }
  else return;
  document.getElementById("c" + cur)?.scrollIntoView({ block: "center", behavior: "smooth" });
});
document.getElementById("export").onclick = () => {
  const rows = [["stem", "speaker", "prompt_id", "category", "target_word", "mfa_label", "pm_label", "al_label", "vote_label", "vote_strength", "human_label", "human_binary", "note"]];
  ITEMS.forEach(it => { const l = labels[it.stem]; if (l?.label) rows.push([it.stem, it.speaker, it.prompt_id, it.category, it.target_word, it.mfa_label, it.pm_label, it.al_label, it.vote_label, it.vote_strength, l.label, binary(l.label), l.note || ""]); });
  const csv = rows.map(r => r.map(v => '"' + String(v).replace(/"/g, '""') + '"').join(",")).join("\n");
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" })); a.download = "human_labels.csv"; a.click();
};
document.getElementById("imp").onchange = async e => {
  const f = e.target.files[0]; if (!f) return;
  const lines = (await f.text()).trim().split("\n").slice(1);
  lines.forEach(line => { const c = line.match(/"((?:[^"]|"")*)"/g).map(s => s.slice(1, -1).replace(/""/g, '"')); const n = c.length; labels[c[0]] = { label: c[n - 3], note: c[n - 1] }; });
  save(); render();
};
render();
</script></body></html>
"""


def practice_name(number: int) -> str:
    """Round 1 is "practice", later ones "practice2", "practice3"..."""
    return "practice" if number == 1 else f"practice{number}"


def practice_sample(df: pd.DataFrame, number: int = 1, per_category: int = 8) -> pd.DataFrame:
    """The same training sentences for both people; never test speakers, and never one from an earlier round."""
    pool = df[~df["speaker"].isin(gold_speakers())]
    for _ in range(number - 1):
        used = pd.concat([s.sample(per_category, random_state=SEED) for _, s in pool.groupby("category")])
        pool = pool[~pool["stem"].isin(used["stem"])]
    return pd.concat([s.sample(per_category, random_state=SEED) for _, s in pool.groupby("category")])


# How each target sound is named on the page. Everything else is named by its letter.
SOUNDS = {"TH": "th as in think", "DH": "th as in this", "SH": "sh as in shop", "ZH": "zh as in measure",
          "CH": "ch as in chair", "JH": "j as in job", "IH": "short i as in ship", "IY": "long ee as in sheep",
          "AE": "a as in pan", "EH": "e as in pen", "UH": "short u as in full", "UW": "long oo as in food"}


def target_sounds(pron: list[str], category: str) -> tuple[list[str], list[int]]:
    """What to listen for ("zh as in measure, at the end") and which phones those are.
    Taken from the same rules that make the error options, so the two always match."""
    hits = set()
    for phones, tag in RULES[category](pron):
        if tag != "epenthesis":  # its place is already covered by the dropped consonants
            hits.add(next((i for i, p in enumerate(phones) if p != pron[i]), len(phones)))
    runs: list[list[int]] = []
    for i in sorted(hits):
        if category == "Consonant_Clusters" and runs and runs[-1][-1] == i - 1:
            runs[-1].append(i)
        else:
            runs.append([i])
    out = []
    for run in runs:
        where = "at the start" if run[0] == 0 else "at the end" if run[-1] == len(pron) - 1 else "in the middle"
        names = [SOUNDS.get(base(pron[i]), base(pron[i]).lower()) for i in run]
        if len(run) > 1:
            names = [base(pron[i]).lower() for i in run]
        out.append(f"{' + '.join(names)}, {where}")
    return out, sorted(hits)


def blind_items(df: pd.DataFrame, variants: dict, order_seed: str) -> list[dict]:
    """One category after another, so people apply one set of rules at a time. Both the category
    order and the sentence order inside it are random and differ between people."""
    df = df[BLIND_COLUMNS].copy()
    for col in ("start", "end"):
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    items = df.sort_values("stem").to_dict(orient="records")
    for it in items:
        entry = variants[it["target_word"]]
        # Only the main pronunciation: the list also holds tool-only variants, such as "bad" without its d.
        pron = entry["canonical"][0].split()
        it["listen"], hits = target_sounds(pron, it["category"])
        it["ipa"] = [[p, i in hits] for i, p in enumerate(arpa_to_ipa(pron))]
        tags = dict.fromkeys(t for _, t in entry["errors"])
        sounds_like: dict[str, list[str]] = {}
        for phones, tag in RULES[it["category"]](pron):
            sounds_like.setdefault(tag, []).append("".join(arpa_to_ipa(phones)))
        # Same button order for every word of a category.
        it["errors"] = [[t, TAG_NAMES[t], sounds_like.get(t, [])] for t in TAG_NAMES if t in tags]
        it["errors"] += [[t, name, []] for t, name in HEARD_ONLY.get(it["category"], {}).items()]
    rng = random.Random(order_seed)
    rng.shuffle(items)
    categories = sorted({it["category"] for it in items})
    rng.shuffle(categories)
    return sorted(items, key=lambda it: categories.index(it["category"]))


def guideline_rules(text: str) -> dict[str, str]:
    """Guideline sections as HTML: one per category, plus the general ones."""
    sections = {}
    for chunk in text.split("\n## ")[1:]:
        heading, _, body = chunk.partition("\n")
        sections[heading.strip()] = body.strip()

    def html(prefix: str) -> str:
        hits = [body for heading, body in sections.items() if heading.startswith(prefix)]
        if len(hits) != 1:
            raise SystemExit(f"Expected one guideline section starting with '{prefix}', found {len(hits)}")
        return MarkdownIt("commonmark", {"html": False}).enable("table").render(hits[0])

    rules = {cat: html(prefix) for cat, prefix in RULE_SECTIONS.items()}
    rules["general"] = html("General rules") + html("Other error and Unusable")
    return rules


def listening_gain(audio: np.ndarray, rate: int) -> float:
    """One gain for the whole clip, so speakers sound equally loud. It can't change how clear the
    speech is against the background, and it never clips."""
    n = rate // 50
    frames = audio[: len(audio) // n * n].reshape(-1, n)
    level = float(np.percentile(np.sqrt((frames**2).mean(axis=1)), 90)) if len(frames) else 0.0
    peak = float(np.abs(audio).max()) if len(audio) else 0.0
    if level < 1e-5 or peak == 0:
        return 1.0
    return min(10 ** (LISTEN_DBFS / 20) / level, MAX_PEAK / peak)


def speech_span(speaker: str, stem: str) -> list[float]:
    """Where the sentence starts and ends, to skip the silence. [0, 0] means play the whole clip."""
    path = MFA_OUT / speaker / f"{stem}.TextGrid"
    if not path.exists():
        return [0, 0]
    words = parse_textgrid(path, word_tier_aliases=("words",), phone_tier_aliases=("phones",)).words
    words = [w for w in words if w.word.strip()]
    if not words:
        return [0, 0]
    return [round(max(0.0, words[0].start_seconds - 0.4), 3), round(words[-1].end_seconds + 0.5, 3)]


def write_bundle(name: str, mode: str, title: str, annotator: str, export: str, items: list[dict]) -> Path:
    out = BUNDLES / name
    if out.exists():
        shutil.rmtree(out)
    (out / "clips").mkdir(parents=True)
    for it in items:
        audio, rate = sf.read(CLIPS / it["speaker"] / f"{it['stem']}.wav", dtype="float32")
        sf.write(out / "clips" / f"{it['stem']}.wav", audio * listening_gain(audio, rate), rate, subtype="PCM_16")
        it["sent"] = speech_span(it["speaker"], it["stem"])
    shutil.copyfile(GUIDELINE, out / GUIDELINE.name)
    config = {"key": f"capt_{WORK.name}_{name}", "mode": mode, "title": title, "annotator": annotator, "file": export}
    page = (Path(__file__).parent / "label_page.html").read_text(encoding="utf-8").replace("__TITLE__", title)
    # "</" would end the script block early.
    for slot, value in (("__CONFIG__", config), ("__RULES__", guideline_rules(GUIDELINE.read_text(encoding="utf-8"))),
                        ("__ITEMS__", items)):
        page = page.replace(slot, json.dumps(value, ensure_ascii=False).replace("</", "<\\/"))
    (out / "index.html").write_text(page, encoding="utf-8")
    print(f"Wrote {out} with {len(items)} sentences")
    return out


ASK_ADVISOR = "[ask advisor]"


def adjudication_items(df: pd.DataFrame, variants: dict, split: pd.DataFrame, settled: pd.DataFrame | None = None) -> list[dict]:
    """Both answers for each sentence (plus the settled one, for the advisor). Inside each category,
    the same kind of difference and the same word come one after another, so a rule agreed on once
    carries over to the next sentences."""
    items = blind_items(df[df["stem"].isin(split["stem"])], variants, f"{SEED}-adjudicate")
    names = TAG_NAMES | {t: n for extra in HEARD_ONLY.values() for t, n in extra.items()}
    names |= {"correct": "Correct", "other_error": "Wrong", "unusable": "Unusable", "wrong_types_differ": "Wrong"}
    by_stem = split.set_index("stem")
    together = settled.set_index("stem") if settled is not None else None
    for it in items:
        r = by_stem.loc[it["stem"]]
        it["views"] = [{"who": who, "label": names[r[f"human_label_{k}"]], "note": r[f"note_{k}"]}
                       for who, k in (("A", "a"), ("B", "b"))]
        if together is not None:
            t = together.loc[it["stem"]]
            it["views"].append({"who": "A and B together", "label": names[t["human_label"]],
                                "note": t["note"].replace(ASK_ADVISOR, "").strip()})
        it["pattern"] = [r["human_binary_a"], r["human_binary_b"]]
    categories = list(dict.fromkeys(it["category"] for it in items))
    items.sort(key=lambda it: (categories.index(it["category"]), it["pattern"], it["target_word"], it["stem"]))
    for it in items:
        del it["pattern"]
    return items


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--speakers", nargs="*", help="Only these speakers (tool-output page only)")
    ap.add_argument("--blind", action="store_true")
    ap.add_argument("--adjudicate", action="store_true")
    ap.add_argument("--advisor", action="store_true", help="Sentences A and B sent to the advisor when settling")
    ap.add_argument("--discuss", type=int, nargs="?", const=1, default=0, metavar="N", help="Practice round N")
    ap.add_argument("--annotator", choices=["A", "B"])
    ap.add_argument("--practice", type=int, nargs="?", const=1, default=0, metavar="N",
                    help="With --blind: practice round N (40 training sentences) instead of the test set")
    args = ap.parse_args()
    df = pd.read_csv(PRELABELS / "prelabels.csv", keep_default_na=False)
    if args.blind:
        if not args.annotator:
            ap.error("--blind needs --annotator A or B")
        variants = json.loads(VARIANTS_JSON.read_text(encoding="utf-8"))
        kind = practice_name(args.practice) if args.practice else "human"
        subset = practice_sample(df, args.practice) if args.practice else df[df["speaker"].isin(gold_speakers())]
        items = blind_items(subset, variants, f"{SEED}-{kind}-{args.annotator}")
        title = f"{f'Practice round {args.practice}' if args.practice else 'Main round'}: person {args.annotator}"
        write_bundle(f"{kind}_{args.annotator}", "practice" if args.practice else "label", title, args.annotator, f"{kind}_{args.annotator}.csv", items)
        return
    if args.advisor:
        variants = json.loads(VARIANTS_JSON.read_text(encoding="utf-8"))
        settled = pd.read_csv(LABELS / "adjudicated.csv", keep_default_na=False)
        settled = settled[settled["note"].str.contains(ASK_ADVISOR, regex=False)]
        split = pd.read_csv(LABELS / "human_disagreements.csv", keep_default_na=False)
        split = split[split["stem"].isin(settled["stem"])]
        write_bundle("advisor", "advisor", "Advisor: sentences A and B could not agree on", "advisor", "advisor.csv",
                     adjudication_items(df, variants, split, settled))
        return
    if args.adjudicate or args.discuss:
        variants = json.loads(VARIANTS_JSON.read_text(encoding="utf-8"))
        kind, name, mode, title = (("human", "adjudicate", "settle", "Settle the differences") if args.adjudicate
                                   else (practice_name(args.discuss), practice_name(args.discuss).replace("practice", "discuss"),
                                         "discuss", f"Compare the answers: practice round {args.discuss}"))
        split = pd.read_csv(LABELS / f"{kind}_disagreements.csv", keep_default_na=False)
        write_bundle(name, mode, title, "adjudicated", "adjudicated.csv", adjudication_items(df, variants, split))
        return
    if args.speakers:
        df = df[df["speaker"].isin(args.speakers)]
    variants = json.loads(VARIANTS_JSON.read_text(encoding="utf-8"))
    df["error_tags"] = df["target_word"].map(lambda w: sorted({t for _, t in variants[w]["errors"]}))
    df["_order"] = df["vote_strength"].map(ORDER)
    df = df.sort_values(["_order", "category", "speaker", "stem"]).drop(columns="_order")
    cols = ["stem", "speaker", "block", "prompt_id", "category", "target_word", "text", "canonical", "start",
            "end", "mfa_phones", "mfa_label", "pm_heard", "pm_label", "al_heard", "al_label", "vote_label",
            "vote_strength", "vote_error_type", "span_clipped", "error_tags"]
    df["start"] = pd.to_numeric(df["start"], errors="coerce").fillna(0)
    df["end"] = pd.to_numeric(df["end"], errors="coerce").fillna(0)
    df["span_clipped"] = df["span_clipped"].astype(str).eq("True")
    items = json.dumps(df[cols].to_dict(orient="records"), ensure_ascii=False)
    out = PRELABELS / "review.html"
    out.write_text(TEMPLATE.replace("__ITEMS__", items), encoding="utf-8")
    print(f"Wrote {out} with {len(df)} items: " + ", ".join(f"{k} {v}" for k, v in df["vote_strength"].value_counts().items()))


if __name__ == "__main__":
    main()
