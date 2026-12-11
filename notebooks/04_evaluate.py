"""Part 3: compares the checkers, analyses the pilot and writes report.md.

Run from notebooks/:  py 04_evaluate.py
"""

import math
import os

import pandas as pd

from common import (RESULTS_FOLDER, TABLES_FOLDER, load_runs, load_tokens,
                    title_similarity, write_jsonl)
from labels import CHECKERS

LABELS = ["OK", "ERRORS", "FAKE", "UNKNOWN"]
FIELDS = ["authors", "title", "venue", "year", "doi", "volume/issue/pages"]
FAKE_CLASSES = ["fabricated", "chimera", "doi_hijack"]
REAL_CLASSES = ["correct", "real_with_errors"]


def read_table(name):
    """A table of part 1 or 2 with every value as text (empty cells = ""), or None."""
    path = f"{TABLES_FOLDER}/{name}"
    if not os.path.exists(path):
        return None
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def label_table(references):
    """One row per reference, with the label and the wrong fields of every checker."""
    table = references[["ref_id", "run_id", "raw_reference"]].copy()
    checkers = []
    for name, (file_name, to_label, to_wrong_fields) in CHECKERS.items():
        results = read_table(file_name)
        if results is None:
            continue
        checkers.append(name)
        labels, wrong_fields = {}, {}
        for _, row in results.iterrows():
            labels[row["ref_id"]] = to_label(row)
            wrong_fields[row["ref_id"]] = " ; ".join(sorted(to_wrong_fields(row)))
        table[name] = table["ref_id"].map(labels).fillna("UNKNOWN")
        table[f"{name}_fields"] = table["ref_id"].map(wrong_fields).fillna("")

    table["consensus"] = table[checkers].apply(majority_label, axis=1)
    table["all_agree"] = table[checkers].nunique(axis=1) == 1
    return table, checkers


def majority_label(labels):
    """The label more than half of the deciding checkers gave, or DISAGREE."""
    votes = [label for label in labels if label != "UNKNOWN"]
    if not votes:
        return "UNKNOWN"
    top = max(set(votes), key=votes.count)
    return top if votes.count(top) > len(votes) / 2 else "DISAGREE"


def cohen_kappa(a, b):
    """Agreement corrected for chance: 1 = perfect, 0 = no better than chance."""
    a, b = list(a), list(b)
    if not a:
        return float("nan")
    observed = sum(x == y for x, y in zip(a, b)) / len(a)
    expected = sum(a.count(c) / len(a) * b.count(c) / len(b) for c in set(a) | set(b))
    return 1.0 if expected == 1 else (observed - expected) / (1 - expected)


def kappa_in_words(kappa):
    """Landis & Koch (1977)."""
    if kappa != kappa:
        return "-"
    for limit, words in [(0, "poor"), (0.2, "slight"), (0.4, "fair"), (0.6, "moderate"), (0.8, "substantial")]:
        if kappa <= limit:
            return words
    return "almost perfect"


def checker_pairs(checkers):
    return [(a, b) for i, a in enumerate(checkers) for b in checkers[i + 1:]]


def compare_checkers(table, checkers):
    rows = []
    for a, b in checker_pairs(checkers):
        confusion = pd.crosstab(table[a], table[b]).reindex(index=LABELS, columns=LABELS, fill_value=0)
        confusion.to_csv(f"{RESULTS_FOLDER}/confusion_{a}_vs_{b}.csv")

        both_decided = table[(table[a] != "UNKNOWN") & (table[b] != "UNKNOWN")]
        rows.append({
            "pair": f"{a} vs. {b}",
            "agreement": (table[a] == table[b]).mean(),
            "kappa": cohen_kappa(table[a], table[b]),
            "kappa_without_unknown": cohen_kappa(both_decided[a], both_decided[b]),
            "n_without_unknown": len(both_decided),
            "kappa_fake_vs_rest": cohen_kappa(both_decided[a] == "FAKE", both_decided[b] == "FAKE"),
        })
    return pd.DataFrame(rows)


def compare_fields(table, checkers):
    """For references both checkers found (OK or ERRORS): do they mark the same fields?"""
    rows = []
    for a, b in checker_pairs(checkers):
        found = table[table[a].isin(["OK", "ERRORS"]) & table[b].isin(["OK", "ERRORS"])]
        for field in FIELDS:
            wrong_a = found[f"{a}_fields"].str.contains(field, regex=False)
            wrong_b = found[f"{b}_fields"].str.contains(field, regex=False)
            rows.append({"pair": f"{a} vs. {b}", "field": field, "found_by_both": len(found),
                         "wrong_by_a": int(wrong_a.sum()), "wrong_by_b": int(wrong_b.sum()),
                         "wrong_by_both": int((wrong_a & wrong_b).sum()),
                         "kappa": cohen_kappa(wrong_a, wrong_b)})
    return pd.DataFrame(rows)


def kinds_of_disagreement(table, checkers):
    """What the checkers disagree about, e.g. {"ERRORS vs. FAKE": 10}."""
    kinds = {}
    for _, row in table[~table["all_agree"]].iterrows():
        labels = {row[c] for c in checkers}
        if "UNKNOWN" in labels:
            kind = "one checker undecided"
        else:
            kind = " vs. ".join(sorted(labels))
        kinds[kind] = kinds.get(kind, 0) + 1
    return kinds


def pilot_table(runs, references, own):
    """References + own check + topic information of the answer they come from."""
    run_info = runs[["run_id", "topic_id", "domain", "popularity", "temperature", "cell_id"]]
    table = references.merge(own, on="ref_id").merge(run_info, on="run_id")
    table["temperature"] = table["temperature"].astype(float)
    return table


def field_errors(table):
    """How often each field is wrong in references to real papers (that have the field)."""
    real = table[table["class"].isin(REAL_CLASSES)]
    rows = []
    for field in ["authors", "title", "venue", "year", "volume", "issue", "pages", "doi"]:
        with_field = real[real[field] != ""]
        wrong = with_field["error_fields"].str.contains(rf"\b{field}\b")
        rows.append({"field": field, "real_refs_with_field": len(with_field),
                     "wrong": int(wrong.sum()), "share_wrong": wrong.mean() if len(with_field) else float("nan")})
    return pd.DataFrame(rows)


def doi_numbers(table):
    with_doi = table[table["doi"] != ""]
    right = with_doi["class"].isin(REAL_CLASSES) & ~with_doi["error_fields"].str.contains(r"\bdoi\b")
    return {"written": len(with_doi), "right": int(right.sum()),
            "other_paper": int((with_doi["class"] == "doi_hijack").sum())}


def fake_share(table, column):
    """Share of fake references per value of a column, e.g. {"niche": 0.88, "popular": 0.64}."""
    return table.assign(fake=table["class"].isin(FAKE_CLASSES)).groupby(column)["fake"].mean().to_dict()


def tokens_to_fields(runs, tokens, positions):
    """Assign each token to the reference field it overlaps most."""
    answer_length = {run["run_id"]: len(run["raw_output"]) for run in runs}
    fields_in_run = {}
    for _, p in positions.iterrows():
        fields_in_run.setdefault(p["run_id"], []).append((p["ref_id"], p["field"], int(p["start"]), int(p["end"])))
    tokens_in_run = {}
    for token in tokens:
        tokens_in_run.setdefault(token["run_id"], []).append(token)

    for run_id, run_tokens in tokens_in_run.items():
        run_tokens.sort(key=lambda t: t["token_idx"])
        for i, token in enumerate(run_tokens):
            start = token["char_start"]
            end = run_tokens[i + 1]["char_start"] if i + 1 < len(run_tokens) else answer_length[run_id]
            token["ref_id"], token["ref_field"] = "", ""
            best_overlap = 0
            for ref_id, field, field_start, field_end in fields_in_run.get(run_id, []):
                overlap = min(end, field_end) - max(start, field_start)
                if overlap <= 0:
                    continue
                if field == "entry":
                    if best_overlap == 0:
                        token["ref_id"], token["ref_field"] = ref_id, "other"
                elif overlap > best_overlap:
                    token["ref_id"], token["ref_field"] = ref_id, field
                    best_overlap = overlap
    return tokens


def field_confidence(tokens):
    """Per (reference, field): probability of the first and of the least likely token."""
    field_names = ["in_text_author", "in_text_year", "authors", "year", "title",
                   "venue", "volume", "issue", "pages", "doi"]
    groups = {}
    for token in sorted(tokens, key=lambda t: (t["run_id"], t["token_idx"])):
        if token.get("ref_field") in field_names:
            groups.setdefault((token["ref_id"], token["ref_field"]), []).append(token)
    rows = []
    for (ref_id, field), field_tokens in groups.items():
        probabilities = [math.exp(t["logprob"]) for t in field_tokens]
        lowest = probabilities.index(min(probabilities))
        rows.append({"ref_id": ref_id, "ref_field": field, "n_tokens": len(field_tokens),
                     "first_prob": probabilities[0], "min_prob": probabilities[lowest],
                     "min_prob_token": field_tokens[lowest]["token"]})
    return pd.DataFrame(rows)


def field_status(row):
    """Was this field correct, wrong, or part of a fake reference?"""
    if row["class"] in FAKE_CLASSES:
        return "fake reference"
    if row["class"] == "unverifiable":
        return None
    field = {"in_text_author": "authors", "in_text_year": "year"}.get(row["ref_field"], row["ref_field"])
    return "wrong field" if field in row["error_fields"].split(" ; ") else "correct field"


def confidence_by_field(confidence, table):
    """Median of the lowest token probability, per field and status."""
    data = confidence.merge(table[["ref_id", "class", "error_fields"]], on="ref_id")
    data["status"] = data.apply(field_status, axis=1)
    data = data.dropna(subset=["status"])
    return data.pivot_table(index="ref_field", columns="status", values="min_prob", aggfunc="median").round(2)


def stability(table):
    """Does a reference of the greedy answer (T = 0) come back in the samples (T > 0)?"""
    table = table.assign(group=table["cell_id"].str.replace(r"_T[\d.]+$", "", regex=True))
    rows = []
    for _, greedy in table[table["temperature"] == 0].iterrows():
        samples = table[(table["group"] == greedy["group"]) & (table["temperature"] > 0)]
        n_samples = samples["run_id"].nunique()
        if n_samples == 0:
            continue
        runs_with_it = {s["run_id"] for _, s in samples.iterrows()
                        if title_similarity(greedy["title"], s["title"]) >= 0.9}
        rows.append({"ref_id": greedy["ref_id"], "topic_id": greedy["topic_id"], "class": greedy["class"],
                     "title": greedy["title"], "recurrence": len(runs_with_it) / n_samples})
    return pd.DataFrame(rows)


def manual_check_sample(table, checkers):
    """All references the checkers disagree on, plus 5 of every label they agree on."""
    parts = [table[~table["all_agree"]]]
    agree = table[table["all_agree"]]
    for label in LABELS:
        same_label = agree[agree["consensus"] == label]
        parts.append(same_label.sample(min(5, len(same_label)), random_state=1))
    sample = pd.concat(parts)
    columns = ["ref_id", "consensus"] + checkers + [f"{c}_fields" for c in checkers] + ["raw_reference"]
    return sample[columns].assign(manual_label="", manual_wrong_fields="", note="")


def cell(value):
    if isinstance(value, float):
        return "-" if value != value else f"{value:.2f}"
    return str(value)


def markdown(frame, index=False):
    frame = frame.reset_index() if index else frame
    lines = ["| " + " | ".join(str(c) for c in frame.columns) + " |",
             "|" + "---|" * len(frame.columns)]
    for _, row in frame.astype(object).iterrows():
        cells = [cell(value) for value in row]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def percent(part, whole):
    return f"{part / whole:.0%}" if whole else "-"


def write_report(table, checkers, agreement, fields_agreement, pilot, errors, dois,
                 confidence, recurrence, n_answers, n_sample):
    n = len(table)
    classes = pilot["class"].value_counts().to_dict()
    label_counts = pd.DataFrame({c: table[c].value_counts() for c in checkers + ["consensus"]})
    label_counts = label_counts.reindex(LABELS + ["DISAGREE"]).fillna(0).astype(int).T.rename_axis("checker")

    n_fake = sum(classes.get(c, 0) for c in FAKE_CLASSES)
    n_real = sum(classes.get(c, 0) for c in REAL_CLASSES)
    all_fake = (table[checkers] == "FAKE").all(axis=1).sum()

    lines = [
        "# Pilot evaluation report", "",
        f"{n_answers} model answers, {n} references. Checkers: {', '.join(checkers)}.",
        "All labels are automatic; the conclusions are preliminary until the manual check is done.", "",
        "## 1. Labels of every checker", "", markdown(label_counts, index=True), "",
        "## 2. Agreement between the checkers", "", markdown(agreement), "",
        "Fields marked as wrong (references both checkers found):", "", markdown(fields_agreement), "",
        "## 3. The pilot (own check)", "",
        markdown(pd.DataFrame({"class": list(classes), "count": list(classes.values())})), "",
        "Wrong fields in references to real papers:", "", markdown(errors), "",
        "Median of the lowest token probability in the field:", "", markdown(confidence, index=True), "",
    ]
    if len(recurrence):
        stable = recurrence.groupby("class")["recurrence"].agg(["mean", "count"])
        lines += ["How often a reference of the greedy answer comes back in the samples:", "",
                  markdown(stable, index=True), ""]

    lines += ["## 4. Conclusions", "",
              f"1. The own check finds {n_fake} of {n} references ({percent(n_fake, n)}) fabricated, mixed "
              f"(chimera) or with the DOI of another paper; {classes.get('correct', 0)} are fully correct.",
              f"2. {classes.get('real_with_errors', 0)} of {n_real} references to real papers "
              f"({percent(classes.get('real_with_errors', 0), n_real)}) have at least one wrong field.",
              f"3. Of {dois['written']} written DOIs, {dois['right']} ({percent(dois['right'], dois['written'])}) "
              f"belong to the cited paper and {dois['other_paper']} lead to another existing paper.",
              f"4. All checkers call {all_fake} references ({percent(all_fake, n)}) FAKE."]
    if len(agreement):
        best = agreement.sort_values("kappa").iloc[-1]
        lines.append(f"5. Highest agreement: {best['pair']}, kappa {best['kappa']:.2f} "
                     f"({kappa_in_words(best['kappa'])}). Disagreements: "
                     + ", ".join(f"{k} {v}x" for k, v in kinds_of_disagreement(table, checkers).items()) + ".")
    if "correct field" in confidence and "fake reference" in confidence:
        lower = (confidence["fake reference"] < confidence["correct field"]).sum()
        lines.append(f"6. In {lower} of {len(confidence)} fields the model was less sure in fake references "
                     "than in correct fields (lowest token probability).")
    if len(recurrence):
        mean = recurrence.groupby("class")["recurrence"].mean()
        lines.append(f"7. Fabricated references come back in {mean.get('fabricated', float('nan')):.0%} of the "
                     f"samples, fully correct ones in {mean.get('correct', float('nan')):.0%}.")
    for column in ["domain", "popularity"]:
        shares = fake_share(pilot, column)
        lines.append(f"- Fake references by {column}: " + ", ".join(f"{k} {v:.0%}" for k, v in shares.items()) + ".")
    lines += ["", "## 5. Next steps", "",
              f"- Check by hand the {n_sample} references in `manual_check_sample.csv` "
              "(fill `manual_label` with OK / ERRORS / FAKE).",
              "- Measure how accurate every checker is on HALLMARK: `py 05_hallmark_eval.py`.", ""]

    with open(f"{RESULTS_FOLDER}/report.md", "w", encoding="utf-8") as file:
        file.write("\n".join(lines))


if __name__ == "__main__":
    os.makedirs(RESULTS_FOLDER, exist_ok=True)
    references = read_table("references.csv")
    own = read_table("verification_own.csv")
    if references is None or own is None:
        raise SystemExit("!! Run 02_extract_references.py and 03_verify_references.py first.")

    table, checkers = label_table(references)
    table.to_csv(f"{RESULTS_FOLDER}/labels_all_tools.csv", index=False)
    agreement = compare_checkers(table, checkers)
    agreement.to_csv(f"{RESULTS_FOLDER}/agreement.csv", index=False)
    fields_agreement = compare_fields(table, checkers)
    fields_agreement.to_csv(f"{RESULTS_FOLDER}/field_agreement.csv", index=False)

    runs = load_runs()
    pilot = pilot_table(pd.DataFrame(runs).astype({"temperature": str}), references, own)
    pd.crosstab(pilot["topic_id"], pilot["class"]).to_csv(f"{RESULTS_FOLDER}/classes_by_topic.csv")
    errors = field_errors(pilot)
    errors.to_csv(f"{RESULTS_FOLDER}/field_errors.csv", index=False)
    dois = doi_numbers(pilot)

    tokens = tokens_to_fields(runs, load_tokens(), read_table("positions.csv"))
    write_jsonl(tokens, f"{TABLES_FOLDER}/logprobs_mapped.jsonl")
    confidence = field_confidence(tokens)
    confidence.to_csv(f"{TABLES_FOLDER}/field_stats.csv", index=False)
    confidence = confidence_by_field(confidence, pilot)
    confidence.to_csv(f"{RESULTS_FOLDER}/confidence_by_field.csv")
    recurrence = stability(pilot)
    recurrence.to_csv(f"{RESULTS_FOLDER}/stability.csv", index=False)

    sample = manual_check_sample(table, checkers)
    sample.to_csv(f"{RESULTS_FOLDER}/manual_check_sample.csv", index=False)
    write_report(table, checkers, agreement, fields_agreement, pilot, errors, dois,
                 confidence, recurrence, len(runs), len(sample))

    print(table[checkers + ["consensus"]].apply(lambda column: column.value_counts()).fillna(0).astype(int))
    print()
    print(agreement[["pair", "agreement", "kappa", "kappa_fake_vs_rest"]].round(2).to_string(index=False))
    print(f"\nReport: {RESULTS_FOLDER}/report.md")
