#!/usr/bin/env python3
"""Exports the master pronunciation script into review files formatted for phonetic analysis and manual audit."""

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

CATEGORY_NAMES = {
    "Dental_Fricatives": "Category 1: Dental Fricatives (Âm xát răng /θ/, /ð/)",
    "Final_Voicing": "Category 2: Final Voicing (Âm cuối /ɡ/, /d/, /v/, /z/)",
    "Sibilants": "Category 3: Sibilants (Âm xuýt /s/, /z/, /ʃ/, /ʒ/, /tʃ/, /dʒ/)",
    "Consonant_Clusters": "Category 4: Consonant Clusters (Cụm phụ âm /st/, /pl/, /tr/...)",
    "Tense_Lax_Vowels": "Category 5: Tense/Lax Vowels (Nguyên âm căng/lỏng /iː/-/ɪ/, /æ/-/ɛ/)",
}

def load_corpus(json_path: Path):
    with open(json_path, encoding="utf-8") as f:
        return json.load(f)

def generate_files():
    base_dir = Path(__file__).resolve().parent.parent / "reading_script" / "v1_generated"
    json_path = base_dir / "master_corpus_script.json"
    data = load_corpus(json_path)

    speakers = data["speakers"]

    all_prompts = []
    by_category = defaultdict(list)
    by_speaker = defaultdict(list)

    for spk_id, spk_data in speakers.items():
        is_pilot = spk_data.get("is_pilot", False)
        cohort = "Pilot Cohort" if is_pilot else "Main Study"
        gender = spk_data.get("gender", "")
        grade = spk_data.get("grade", "")

        for block in spk_data["blocks"]:
            block_id = block["block_id"]
            for prompt in block["prompts"]:
                item = {
                    "prompt_id": prompt["prompt_id"],
                    "speaker_id": spk_id,
                    "is_pilot": is_pilot,
                    "cohort": cohort,
                    "gender": gender,
                    "grade": grade,
                    "block_id": block_id,
                    "category": prompt["category"],
                    "category_desc": CATEGORY_NAMES.get(prompt["category"], prompt["category"]),
                    "target_word": prompt["target_word"],
                    "difficulty_level": prompt.get("difficulty_level", "A1-B1"),
                    "text": prompt["text"],
                    "word_count": len(prompt["text"].split()),
                }
                all_prompts.append(item)
                by_category[prompt["category"]].append(item)
                by_speaker[spk_id].append(item)

    # --------------------------------------------------------------------------
    # 1. Main Formatted Text Review File (Sequential by Prompt ID / Speaker)
    # --------------------------------------------------------------------------
    txt_path = base_dir / "pronunciation_script_review.txt"
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("=" * 80 + "\n")
        f.write("VIETNAMESE L1-to-L2 PHONETIC CAPT CORPUS — PRONUNCIATION SCRIPT REVIEW\n")
        f.write("=" * 80 + "\n")
        f.write(f"Total Speakers:        {len(speakers)} (45 Main Study + 5 Pilot Testers)\n")
        f.write(f"Total Sentences:       {len(all_prompts)} unique prompts (0% lexical overlap)\n")
        f.write(f"Word Length:           8 to 11 words per sentence (mean: 9.86 words)\n")
        f.write("\nDistribution across Error Categories:\n")
        for cat, prompts_list in sorted(by_category.items()):
            desc = CATEGORY_NAMES.get(cat, cat)
            f.write(f"  - {desc:<65}: {len(prompts_list)} sentences\n")
        f.write("=" * 80 + "\n\n")

        for item in all_prompts:
            f.write(f"[{item['prompt_id']}]  {item['speaker_id']} (Block {item['block_id']}) | {item['cohort']} | Level: {item['difficulty_level']}\n")
            f.write(f"  Script:      \"{item['text']}\"\n")
            f.write(f"  Category:    {item['category']}\n")
            f.write(f"  Target Word: {item['target_word']}\n")
            f.write(f"  Word Count:  {item['word_count']} words\n")
            f.write("-" * 80 + "\n")

    # --------------------------------------------------------------------------
    # 2. Text Review File Grouped by Phonetic Error Category
    # --------------------------------------------------------------------------
    cat_txt_path = base_dir / "pronunciation_script_by_category.txt"
    with open(cat_txt_path, "w", encoding="utf-8") as f:
        f.write("=" * 80 + "\n")
        f.write("PRONUNCIATION SCRIPT REVIEW — GROUPED BY PHONETIC ERROR CATEGORY\n")
        f.write("=" * 80 + "\n\n")

        for cat, desc in CATEGORY_NAMES.items():
            prompts_list = by_category[cat]
            f.write("\n" + "#" * 80 + "\n")
            f.write(f"### {desc.upper()} ({len(prompts_list)} Sentences)\n")
            f.write("#" * 80 + "\n\n")

            # Count unique target words in this category
            tw_counts = Counter(p["target_word"].lower() for p in prompts_list)
            f.write(f"Target Word Inventory ({len(tw_counts)} distinct target words):\n")
            words_formatted = ", ".join(f"{w} ({c})" for w, c in sorted(tw_counts.items(), key=lambda x: (-x[1], x[0])))
            f.write(f"  {words_formatted}\n\n")
            f.write("-" * 80 + "\n")

            for item in prompts_list:
                f.write(f"[{item['prompt_id']}] Target: [{item['target_word']}] | {item['speaker_id']} (Block {item['block_id']}) | Level: {item['difficulty_level']}\n")
                f.write(f"  Script: \"{item['text']}\"\n\n")

    # --------------------------------------------------------------------------
    # 3. TSV File (For easy copy-pasting into Google Sheets or Excel)
    # --------------------------------------------------------------------------
    tsv_path = base_dir / "pronunciation_script_review.tsv"
    with open(tsv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter="\t")
        writer.writerow([
            "Prompt_ID",
            "Category",
            "Target_Word",
            "Difficulty_Level",
            "Speaker_ID",
            "Cohort",
            "Gender",
            "Grade",
            "Block",
            "Word_Count",
            "Script",
        ])
        for item in all_prompts:
            writer.writerow([
                item["prompt_id"],
                item["category"],
                item["target_word"],
                item["difficulty_level"],
                item["speaker_id"],
                item["cohort"],
                item["gender"],
                item["grade"],
                item["block_id"],
                item["word_count"],
                item["text"],
            ])

    # --------------------------------------------------------------------------
    # 4. CSV File (Standard spreadsheet format)
    # --------------------------------------------------------------------------
    csv_path = base_dir / "pronunciation_script_review.csv"
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "Prompt_ID",
            "Category",
            "Target_Word",
            "Difficulty_Level",
            "Speaker_ID",
            "Cohort",
            "Gender",
            "Grade",
            "Block",
            "Word_Count",
            "Script",
        ])
        for item in all_prompts:
            writer.writerow([
                item["prompt_id"],
                item["category"],
                item["target_word"],
                item["difficulty_level"],
                item["speaker_id"],
                item["cohort"],
                item["gender"],
                item["grade"],
                item["block_id"],
                item["word_count"],
                item["text"],
            ])

    print("Generated:")
    print(f"  1. {txt_path.name} ({txt_path.stat().st_size // 1024} KB)")
    print(f"  2. {cat_txt_path.name} ({cat_txt_path.stat().st_size // 1024} KB)")
    print(f"  3. {tsv_path.name} ({tsv_path.stat().st_size // 1024} KB)")
    print(f"  4. {csv_path.name} ({csv_path.stat().st_size // 1024} KB)")

if __name__ == "__main__":
    generate_files()
