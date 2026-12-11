"""Accuracy of the checkers on the HALLMARK benchmark (Reizinger & Brendel, 2026).

Run from notebooks/:  py 05_hallmark_eval.py [--split dev_public] [--sample 150] [--tools own,bibtex,citetracer] [--evaluate-only]
HALLMARK data must be in ../external/hallmark.
"""

import argparse
import importlib.util
import json
import math
import os
import random
import re

import pandas as pd

import common
from common import normalize_doi, read_jsonl
from labels import CHECKERS

HALLMARK_DATA = "../external/hallmark/data/v1.2"

spec = importlib.util.spec_from_file_location("verify_references", "03_verify_references.py")
verify_references = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify_references)

TO_HALLMARK = {"OK": "VALID", "ERRORS": "HALLUCINATED", "FAKE": "HALLUCINATED", "UNKNOWN": "UNCERTAIN"}


def load_entries(split, sample_size):
    """All entries of the split, or a random sample with the same share of valid ones."""
    entries = read_jsonl(f"{HALLMARK_DATA}/{split}.jsonl")
    if not sample_size or sample_size >= len(entries):
        return entries
    generator = random.Random(1)  # fixed seed, the same sample every run
    sample = []
    for label in ["VALID", "HALLUCINATED"]:
        group = [e for e in entries if e["label"] == label]
        sample += generator.sample(group, round(sample_size * len(group) / len(entries)))
    return sample


def write_bibtex(entries, path):
    blocks = []
    for entry in entries:
        lines = [f"@{entry['bibtex_type']}{{{entry['bibtex_key']},"]
        for name, value in entry["fields"].items():
            value = " ".join(str(value).split())
            if value.count("{") != value.count("}"):
                value = value.replace("{", "").replace("}", "")
            if value:
                lines.append(f"  {name} = {{{value}}},")
        blocks.append("\n".join(lines + ["}"]))
    with open(path, "w", encoding="utf-8") as file:
        file.write("\n\n".join(blocks) + "\n")


def surname(name):
    """'Vaswani, Ashish' -> 'Vaswani',  'Ashish Vaswani' -> 'Vaswani'"""
    name = name.replace("{", "").replace("}", "").strip()
    if "," in name:
        return name.split(",")[0].strip()
    return name.split()[-1]


def to_reference(entry):
    """One HALLMARK entry as a row of references.csv (the format of part 1)."""
    fields = entry["fields"]
    names = [n.strip() for n in re.split(r"\s+and\s+", fields.get("author", "")) if n.strip()]
    surnames = [surname(n) for n in names if n.lower() != "others"]
    year = re.search(r"\d{4}", str(fields.get("year", "")))
    return {
        "ref_id": entry["bibtex_key"],
        "parse_ok": True,
        "ref_type": "book" if entry["bibtex_type"] == "book" else "article",
        "authors": " ; ".join(surnames),
        "first_author": surnames[0] if surnames else "",
        "et_al": "others" in [n.lower() for n in names],
        "title": str(fields.get("title", "")).replace("{", "").replace("}", ""),
        "venue": fields.get("booktitle") or fields.get("journal") or "",
        "year": int(year.group()) if year else None,
        "volume": fields.get("volume", ""),
        "issue": fields.get("number", ""),
        "pages": fields.get("pages", ""),
        "doi": normalize_doi(fields.get("doi", "")),
    }


def run_own_check(references, folder):
    """The own check. Every answer is saved at once, so an interrupted run can continue."""
    progress_file = f"{folder}/own_progress.jsonl"
    done = {}
    if os.path.exists(progress_file):
        done = {row["ref_id"]: row for row in read_jsonl(progress_file)}
    todo = [r for r in references if r["ref_id"] not in done]
    print(f"Own check: {len(done)} done before, {len(todo)} to do (~${len(todo) * 0.001:.2f} of OpenAlex budget)")
    if not common.OPENALEX_API_KEY:
        print("!! OPENALEX_API_KEY is not set - OpenAlex will answer only a few requests.")

    with open(progress_file, "a", encoding="utf-8") as file:
        for number, reference in enumerate(todo, start=1):
            row = verify_references.verify(reference)
            done[row["ref_id"]] = row
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
            file.flush()
            if number % 25 == 0:
                print(f"  {number} of {len(todo)}")
    pd.DataFrame([done[r["ref_id"]] for r in references]).to_csv(f"{folder}/verification_own.csv", index=False)


def run_external_tools(tools, folder):
    """bibtex-updater and CiteTracer on entries.bib, with the functions of part 2."""
    verify_references.BIB_FILE = f"{folder}/entries.bib"
    verify_references.TOOLS_FOLDER = f"{folder}/tools"
    os.makedirs(verify_references.TOOLS_FOLDER, exist_ok=True)
    if "bibtex" in tools:
        rows = verify_references.run_bibtex_updater()
        if rows:
            pd.DataFrame(rows).to_csv(f"{folder}/verification_bibtex_updater.csv", index=False)
    if "citetracer" in tools:
        rows = verify_references.run_citetracer()
        if rows:
            pd.DataFrame(rows).to_csv(f"{folder}/verification_citetracer.csv", index=False)


def load_answers(folder):
    """{checker: {bibtex_key: (answer, reason)}} for every checker that has results."""
    answers = {}
    for name, (file_name, to_label, _) in CHECKERS.items():
        path = f"{folder}/{file_name}"
        if not os.path.exists(path):
            continue
        results = pd.read_csv(path, dtype=str, keep_default_na=False)
        answers[name] = {}
        for _, row in results.iterrows():
            answer = TO_HALLMARK[to_label(row)]
            answers[name][row["ref_id"]] = (answer, reason(name, row))
    return answers


def reason(checker, row):
    if checker == "own":
        return f"{row['class']} {row['error_fields']}".strip()
    if checker == "bibtex_updater":
        return row["status"]
    return f"{row['verdict']} {row['codes']}".strip()


def score(entries, answers):
    """Detection rate, false-positive rate, F1 ... UNCERTAIN answers are left out."""
    tp = fp = tn = fn = uncertain = 0
    for entry in entries:
        answer = answers.get(entry["bibtex_key"], ("UNCERTAIN", ""))[0]
        hallucinated = entry["label"] == "HALLUCINATED"
        if answer == "UNCERTAIN":
            uncertain += 1
        elif answer == "HALLUCINATED" and hallucinated:
            tp += 1
        elif answer == "HALLUCINATED":
            fp += 1
        elif hallucinated:
            fn += 1
        else:
            tn += 1

    def divide(a, b):
        return a / b if b else float("nan")

    mcc_denominator = math.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
    return {"coverage": 1 - uncertain / len(entries),
            "detection_rate": divide(tp, tp + fn),
            "false_positive_rate": divide(fp, fp + tn),
            "precision": divide(tp, tp + fp),
            "f1": divide(2 * tp, 2 * tp + fp + fn),
            "mcc": divide(tp * tn - fp * fn, mcc_denominator),
            "tp": tp, "fp": fp, "tn": tn, "fn": fn, "uncertain": uncertain}


def detection_by(entries, all_answers, key):
    """Detection rate per hallucination type or per difficulty tier."""
    hallucinated = [e for e in entries if e["label"] == "HALLUCINATED"]
    rows = []
    for group in sorted({e[key] for e in hallucinated}, key=str):
        members = [e for e in hallucinated if e[key] == group]
        row = {key: group, "n": len(members)}
        for checker, answers in all_answers.items():
            row[checker] = score(members, answers)["detection_rate"]
        rows.append(row)
    return pd.DataFrame(rows)


def false_positives(entries, all_answers):
    """Valid entries a checker called hallucinated, with its reason."""
    rows = []
    for entry in entries:
        if entry["label"] != "VALID":
            continue
        for checker, answers in all_answers.items():
            answer, why = answers.get(entry["bibtex_key"], ("UNCERTAIN", ""))
            if answer == "HALLUCINATED":
                rows.append({"checker": checker, "bibtex_key": entry["bibtex_key"], "reason": why,
                             "title": entry["fields"].get("title", ""),
                             "venue": entry["fields"].get("booktitle") or entry["fields"].get("journal", "")})
    return pd.DataFrame(rows, columns=["checker", "bibtex_key", "reason", "title", "venue"])


def published_scores(split):
    """HALLMARK's own published results on the same split, for comparison."""
    rows = []
    for name, file_name in [("DOI-only", "doi_only"),
                            ("bibtex-updater (co-designed with HALLMARK)", "bibtexupdater"),
                            ("Claude Sonnet 4.6, no databases", "llm_openrouter_claude_sonnet_4_6"),
                            ("GPT-5.4, no databases", "llm_openai_gpt54")]:
        path = f"{HALLMARK_DATA}/baseline_results/{file_name}_{split}.json"
        if os.path.exists(path):
            with open(path, encoding="utf-8") as file:
                result = json.load(file)
            rows.append({"checker": name, "detection_rate": result["detection_rate"],
                         "false_positive_rate": result["false_positive_rate"],
                         "f1": result["f1_hallucination"], "mcc": result["mcc"]})
    return pd.DataFrame(rows)


def cell(value):
    if isinstance(value, float):
        return "-" if value != value else f"{value:.2f}"
    return str(value)


def markdown(frame):
    lines = ["| " + " | ".join(str(c) for c in frame.columns) + " |", "|" + "---|" * len(frame.columns)]
    for _, row in frame.astype(object).iterrows():
        cells = [cell(v) for v in row]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def write_report(path, split, entries, scores, published, per_type, per_tier, fp_table):
    n_hallucinated = sum(e["label"] == "HALLUCINATED" for e in entries)
    lines = [f"# HALLMARK evaluation ({split})", "",
             f"{len(entries)} entries: {n_hallucinated} hallucinated, {len(entries) - n_hallucinated} valid.",
             "OK -> VALID, ERRORS and FAKE -> HALLUCINATED, UNKNOWN -> UNCERTAIN. "
             "UNCERTAIN answers are left out of the scores (lower coverage).", "",
             "## Scores", "",
             markdown(scores[["checker", "coverage", "detection_rate", "false_positive_rate",
                              "precision", "f1", "mcc"]]), ""]
    if len(published):
        lines += ["Published HALLMARK results on the whole split (not comparable with a sample):", "",
                  markdown(published), ""]
    lines += ["## Detection rate per hallucination type", "", markdown(per_type), "",
              "## Detection rate per difficulty tier (1 easy, 3 hard)", "", markdown(per_tier), "",
              "## Why valid entries were flagged", ""]
    for checker, group in fp_table.groupby("checker"):
        top = group["reason"].value_counts().head(5)
        lines.append(f"- **{checker}**: " + "; ".join(f"`{r}` {n}x" for r, n in top.items()))
    lines += ["", "All of them: `false_positives.csv`.", "",
              "## Notes", "",
              "- HALLMARK has only machine-learning papers; the pilot also has medicine and history.",
              "- bibtex-updater was built together with HALLMARK, so its score is an upper bound.",
              "- CiteTracer runs without an LLM.",
              "- The own check gets the BibTeX fields directly, so this measures verification only, not GROBID.", ""]
    with open(path, "w", encoding="utf-8") as file:
        file.write("\n".join(lines))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default="dev_public")
    parser.add_argument("--sample", type=int, default=150, help="random sample size (0 = whole split)")
    parser.add_argument("--tools", default="own,bibtex,citetracer")
    parser.add_argument("--evaluate-only", action="store_true")
    args = parser.parse_args()

    if not os.path.exists(f"{HALLMARK_DATA}/{args.split}.jsonl"):
        raise SystemExit(f"!! {HALLMARK_DATA}/{args.split}.jsonl not found - "
                         "git clone https://github.com/rpatrik96/hallmark ../external/hallmark")
    name = f"hallmark_{args.split}" + (f"_sample{args.sample}" if args.sample else "")
    folder, results = f"../data/processed/{name}", f"../results/{name}"
    os.makedirs(folder, exist_ok=True)
    os.makedirs(results, exist_ok=True)

    tools = args.tools.split(",")
    entries = load_entries(args.split, args.sample)
    print(f"HALLMARK {args.split}: {len(entries)} entries")

    if not args.evaluate_only:
        write_bibtex(entries, f"{folder}/entries.bib")
        references = [to_reference(e) for e in entries]
        pd.DataFrame(references).to_csv(f"{folder}/references.csv", index=False)
        if "own" in tools:
            run_own_check(references, folder)
        run_external_tools(tools, folder)

    all_answers = load_answers(folder)
    if not all_answers:
        raise SystemExit(f"!! No checker results in {folder} yet - run without --evaluate-only first.")

    scores = pd.DataFrame([{"checker": checker, **score(entries, answers)}
                           for checker, answers in all_answers.items()])
    per_type = detection_by(entries, all_answers, "hallucination_type")
    per_tier = detection_by(entries, all_answers, "difficulty_tier")
    fp_table = false_positives(entries, all_answers)
    published = published_scores(args.split) if not args.sample else pd.DataFrame()

    scores.to_csv(f"{results}/scores.csv", index=False)
    per_type.to_csv(f"{results}/per_type.csv", index=False)
    per_tier.to_csv(f"{results}/per_tier.csv", index=False)
    fp_table.to_csv(f"{results}/false_positives.csv", index=False)
    write_report(f"{results}/report.md", args.split, entries, scores, published, per_type, per_tier, fp_table)

    print(scores[["checker", "coverage", "detection_rate", "false_positive_rate", "f1"]].round(3).to_string(index=False))
    print(f"\nReport: {results}/report.md")
