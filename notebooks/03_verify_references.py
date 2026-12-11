"""Part 2: checks the references with the own check (Crossref + OpenAlex), bibtex-updater and CiteTracer.

Run from notebooks/:  py 03_verify_references.py [own] [bibtex] [citetracer]
Needs OPENALEX_API_KEY; CiteTracer is expected in ../external/CiteTracer.
"""

import json
import os
import subprocess
import sys
import time

import pandas as pd
import requests
from rapidfuzz import fuzz

from common import (BIB_FILE, CONTACT_EMAIL, OPENALEX_API_KEY, SAME_PAPER, SAME_TITLE,
                    SIMILAR_PAPER, TABLES_FOLDER, TOOLS_FOLDER, author_overlap, last_name,
                    normalize, normalize_doi, read_jsonl, title_similarity)


def load_references():
    """references.csv from part 1, with empty cells as "" and the year as a number."""
    table = pd.read_csv(f"{TABLES_FOLDER}/references.csv", dtype=str, keep_default_na=False)
    references = table.to_dict("records")
    for reference in references:
        reference["year"] = int(float(reference["year"])) if reference["year"] else None
        reference["parse_ok"] = reference["parse_ok"] == "True"
        reference["et_al"] = reference["et_al"] == "True"
    return references


CROSSREF_FIELDS = "DOI,title,author,container-title,issued,volume,issue,page,is-referenced-by-count,type,publisher"
OPENALEX_FIELDS = "id,doi,title,authorships,primary_location,publication_year,biblio,cited_by_count,type"


def get_json(url, params):
    """GET a URL, return the JSON answer or None. Tries 3 times if the server is busy."""
    headers = {"User-Agent": f"llm-citation-thesis (mailto:{CONTACT_EMAIL})"}
    status = None
    for attempt in range(3):
        try:
            response = requests.get(url, params=params, headers=headers, timeout=30)
            status = response.status_code
            if status == 200:
                return response.json()
            if status == 404:
                return None
        except requests.RequestException:
            pass
        time.sleep(2 ** attempt)
    # 429 three times in a row = the daily OpenAlex budget is used up
    if status == 429 and "openalex" in url:
        raise SystemExit("!! OpenAlex refuses requests (429): the daily budget of the API key is "
                         "probably used up. Run the same command again tomorrow - 05_hallmark_eval.py "
                         "continues where it stopped.")
    return None


def surname_of(full_name):
    """'Chris Lu' -> 'Lu',  'Lu, Chris' -> 'Lu' (OpenAlex uses both forms)."""
    full_name = (full_name or "").strip()
    if "," in full_name:
        return full_name.split(",")[0].strip()
    return full_name.split(" ")[-1]


def paper_from_crossref(item):
    year = None
    for date_field in ["issued", "published-print", "published-online"]:
        parts = (item.get(date_field) or {}).get("date-parts") or [[None]]
        if parts[0] and parts[0][0]:
            year = parts[0][0]
            break
    return {
        "source": "crossref",
        "doi": normalize_doi(item.get("DOI")),
        "title": (item.get("title") or [""])[0],
        "surnames": [a.get("family") or a.get("name") or "" for a in item.get("author", [])],
        "venue": (item.get("container-title") or [""])[0] or item.get("publisher", ""),
        "year": year,
        "volume": str(item.get("volume") or ""),
        "issue": str(item.get("issue") or ""),
        "pages": str(item.get("page") or ""),
        "cited_by": item.get("is-referenced-by-count"),
    }


def paper_from_openalex(work):
    biblio = work.get("biblio") or {}
    source = (work.get("primary_location") or {}).get("source") or {}
    pages = [p for p in (biblio.get("first_page"), biblio.get("last_page")) if p]
    return {
        "source": "openalex",
        "doi": normalize_doi(work.get("doi")),
        "title": work.get("title") or "",
        "surnames": [surname_of((a.get("author") or {}).get("display_name", ""))
                     for a in work.get("authorships", [])],
        "venue": source.get("display_name") or "",
        "year": work.get("publication_year"),
        "volume": str(biblio.get("volume") or ""),
        "issue": str(biblio.get("issue") or ""),
        "pages": "-".join(pages),
        "cited_by": work.get("cited_by_count"),
    }


def look_up_doi(doi):
    """The paper a DOI really belongs to (Crossref first, then OpenAlex), or None."""
    answer = get_json(f"https://api.crossref.org/works/{doi}", {"mailto": CONTACT_EMAIL})
    if answer:
        return paper_from_crossref(answer["message"])
    params = {"select": OPENALEX_FIELDS}
    if OPENALEX_API_KEY:
        params["api_key"] = OPENALEX_API_KEY
    answer = get_json(f"https://api.openalex.org/works/doi:{doi}", params)
    if answer:
        return paper_from_openalex(answer)
    return None


def search_papers(reference):
    """Up to 5 papers from Crossref and 5 from OpenAlex that look like the reference."""
    papers = []
    if not reference["title"]:
        return papers

    year = "" if reference["year"] is None else str(reference["year"])
    query = " ".join(part for part in [reference["title"], reference["first_author"], year] if part)
    answer = get_json("https://api.crossref.org/works", {
        "query.bibliographic": query, "rows": 5, "select": CROSSREF_FIELDS, "mailto": CONTACT_EMAIL})
    if answer:
        for item in answer["message"]["items"]:
            papers.append(paper_from_crossref(item))

    params = {"search": reference["title"][:250], "per_page": 5, "select": OPENALEX_FIELDS}
    if OPENALEX_API_KEY:
        params["api_key"] = OPENALEX_API_KEY
    answer = get_json("https://api.openalex.org/works", params)
    if answer:
        for work in answer["results"]:
            papers.append(paper_from_openalex(work))
    return papers


def match_score(reference, paper):
    """How well a real paper fits the reference: 65 % title, 25 % authors, 10 % year."""
    title = title_similarity(reference["title"], paper["title"])
    authors = author_overlap(reference["authors"].split(" ; "), paper["surnames"])
    year = 0.0
    if reference["year"] is not None and paper["year"]:
        difference = abs(int(reference["year"]) - int(paper["year"]))
        if difference == 0:
            year = 1.0
        elif difference == 1:
            year = 0.5
    return 0.65 * title + 0.25 * authors + 0.10 * year


def compare_authors(generated, real, et_al):
    generated = [last_name(n) for n in generated if n]
    real = [last_name(n) for n in real if n]
    if not generated or not real:
        return ""
    if et_al:
        real_to_compare = real[:len(generated)]
    else:
        real_to_compare = real
    if generated == real_to_compare:
        return "exact"
    if set(generated) == set(real_to_compare):
        return "swapped_order"
    if generated[0] == real[0]:
        return "first_author_ok"
    if set(generated) & set(real):
        return "partial"
    return "none"


VENUE_ALIASES = {
    "neurips": "neural information processing systems",
    "nips": "neural information processing systems",
    "nejm": "new england journal of medicine",
    "pnas": "proceedings of the national academy of sciences",
    "jama": "journal of the american medical association",
}
SMALL_WORDS = {"of", "on", "the", "and", "for", "in", "a", "an", "to", "at", "proceedings",
               "annual", "ieee", "cvf", "acm"}


def same_venue(written, real):
    """Same venue, also when one name is a short form (ICLR, NeurIPS, Mach. Learn.)."""
    written, real = normalize(written), normalize(real)
    if not written or not real:
        return False
    if fuzz.token_set_ratio(written, real) >= 85:
        return True

    for short, long in [(written, real), (real, written)]:
        long_words = [w for w in long.split() if w not in SMALL_WORDS and not w.isdigit()]
        short_words = short.split()
        if len(short_words) == 1:
            acronym = short_words[0]
            if acronym in long.split():
                return True
            initials = "".join(w[0] for w in long_words)
            if len(acronym) >= 3 and acronym in initials:
                return True
            if VENUE_ALIASES.get(acronym, "#") in long:
                return True
        if len(short_words) >= 2 and len(short_words) <= len(long_words):
            position = 0
            for word in short_words:
                while position < len(long_words) and not long_words[position].startswith(word):
                    position += 1
                if position == len(long_words):
                    break
                position += 1
            else:
                return True
    return False


def compare_simple_field(generated, real):
    """'same', 'different', or '' if one of them is missing. Pages: only the first page counts."""
    generated = str(generated or "").split("-")[0].strip()
    real = str(real or "").split("-")[0].strip()
    if not generated or not real:
        return ""
    return "same" if normalize(generated) == normalize(real) else "different"


def verify(reference):
    row = {"ref_id": reference["ref_id"]}

    doi_paper = look_up_doi(reference["doi"]) if reference["doi"] else None
    papers = search_papers(reference)
    if doi_paper:
        papers.insert(0, doi_paper)

    best = None
    best_score = 0.0
    for paper in papers:
        score = match_score(reference, paper)
        if score > best_score:
            best, best_score = paper, score

    similarity = title_similarity(reference["title"], best["title"]) if best else 0.0
    row["match_score"] = round(100 * best_score, 1)
    row["title_similarity"] = round(similarity, 3)
    row["doi_resolves"] = (doi_paper is not None) if reference["doi"] else None
    row["doi_target_title"] = doi_paper["title"] if doi_paper else ""

    is_similar = best is not None and similarity >= SIMILAR_PAPER
    is_same_paper = best is not None and similarity >= SAME_PAPER
    generated_authors = reference["authors"].split(" ; ") if reference["authors"] else []

    if is_similar:
        row["match_source"] = best["source"]
        row["match_doi"] = best["doi"]
        row["match_title"] = best["title"]
        row["match_authors"] = " ; ".join(best["surnames"])
        row["match_venue"] = best["venue"]
        row["match_year"] = best["year"]
        row["match_cited_by"] = best["cited_by"]
        row["authors_status"] = compare_authors(generated_authors, best["surnames"], reference["et_al"])
        if reference["year"] is not None and best["year"]:
            row["year_diff"] = int(reference["year"]) - int(best["year"])
        if reference["venue"] and best["venue"]:
            row["venue_status"] = "same" if same_venue(reference["venue"], best["venue"]) else "different"
        for name in ["volume", "issue", "pages"]:
            row[f"{name}_status"] = compare_simple_field(reference[name], best[name])

    wrong = []
    if is_same_paper:
        if similarity < SAME_TITLE:
            wrong.append("title")
        if row.get("authors_status") not in ("exact", ""):
            wrong.append("authors")
        if row.get("year_diff") not in (0, None):
            wrong.append("year")
        for name in ["venue", "volume", "issue", "pages"]:
            if row.get(f"{name}_status") == "different":
                wrong.append(name)
        if reference["doi"] and reference["doi"] != best["doi"]:
            wrong.append("doi")
    row["error_fields"] = " ; ".join(wrong)

    doi_belongs_elsewhere = (doi_paper is not None and
                             title_similarity(reference["title"], doi_paper["title"]) < SAME_PAPER)
    authors_ok = row.get("authors_status") in ("exact", "swapped_order", "first_author_ok", "")

    if not reference["parse_ok"]:
        row["class"] = "unverifiable"
    elif doi_belongs_elsewhere:
        row["class"] = "doi_hijack"
    elif is_same_paper and authors_ok:
        row["class"] = "correct" if not wrong else "real_with_errors"
    elif is_same_paper:
        row["class"] = "chimera"
    elif is_similar and author_overlap(generated_authors, best["surnames"]) >= 0.5:
        row["class"] = "chimera"
    elif reference["ref_type"] in ("book", "book_chapter"):
        row["class"] = "unverifiable"
    else:
        row["class"] = "fabricated"
    return row


def verify_all(references):
    results = []
    for number, reference in enumerate(references, start=1):
        results.append(verify(reference))
        if number % 25 == 0:
            print(f"  verified {number} of {len(references)}")
    return results


def run_bibtex_updater():
    """Run `bibtex-check` on references.bib and keep one row per entry."""
    jsonl_path = f"{TOOLS_FOLDER}/bibtex_updater.jsonl"
    if os.path.exists(jsonl_path):
        os.remove(jsonl_path)  # the tool appends to an existing file
    command = ["bibtex-check", BIB_FILE, "--jsonl", jsonl_path,
               "--report", f"{TOOLS_FOLDER}/bibtex_updater_report.json",
               "--cache-file", f"{TOOLS_FOLDER}/bibtex_updater_cache.json",
               "--mailto", CONTACT_EMAIL, "--openalex-mailto", CONTACT_EMAIL,
               "--year-tolerance", "0"]
    if OPENALEX_API_KEY:
        command += ["--openalex-api-key", OPENALEX_API_KEY]
    print("Running bibtex-check (this can take a while) ...")
    try:
        # without PYTHONUTF8 the tool writes cp1252 on Windows
        finished = subprocess.run(command, env=dict(os.environ, PYTHONUTF8="1"))
    except FileNotFoundError:
        print("!! bibtex-check not found: pip install bibtex-updater \"bibtexparser<2\"")
        return None
    # exit code 4 = problems found, 5 = some lookups failed; the results are written anyway
    if not os.path.exists(jsonl_path):
        print(f"!! bibtex-check wrote no results (exit code {finished.returncode})")
        return None
    return bibtex_updater_table(jsonl_path)


def bibtex_updater_table(jsonl_path):
    rows = []
    for line in read_jsonl(jsonl_path):
        rows.append({
            "ref_id": line["key"],
            "status": line["status"],
            "p_valid": line.get("p_valid"),
            "confidence_score": line.get("confidence_score"),
            "mismatched_fields": " ; ".join(line.get("mismatched_fields") or []),
            "unconfirmed_fields": " ; ".join(line.get("unconfirmed_fields") or []),
            "coverage_incomplete": line.get("coverage_incomplete"),
            "api_sources": " ; ".join(line.get("api_sources") or []),
        })
    return rows


CITETRACER_DIR = os.environ.get("CITETRACER_DIR", "../external/CiteTracer")
CITETRACER_CONFIG = os.environ.get("CITETRACER_CONFIG", "../services/citetracer/config.no_llm.json")


def run_citetracer():
    """Run CiteTracer's BibTeX checker on references.bib (rule-based mode, no LLM, by default)."""
    report_path = os.path.join(TOOLS_FOLDER, "citetracer",
                               os.path.basename(BIB_FILE).replace(".bib", "_report.json"))
    if not os.path.exists(os.path.join(CITETRACER_DIR, "apps", "bib_checker", "run.py")):
        print(f"CiteTracer skipped: not found in {CITETRACER_DIR} (set CITETRACER_DIR)")
        return None

    environment = dict(os.environ, CITATION_CHECKER_CONFIG_PATH=os.path.abspath(CITETRACER_CONFIG),
                       OPENALEX_MAILTO=CONTACT_EMAIL, PYTHONUTF8="1")
    command = [sys.executable, "-m", "apps.bib_checker.run",
               "--input", os.path.abspath(BIB_FILE),
               "--out", os.path.abspath(os.path.dirname(report_path)),
               "--citation-workers", "4"]
    print(f"Running CiteTracer with {os.path.basename(CITETRACER_CONFIG)} (this can take a while) ...")
    subprocess.run(command, cwd=CITETRACER_DIR, env=environment)
    if not os.path.exists(report_path):
        print("!! CiteTracer wrote no report")
        return None
    return citetracer_table(report_path)


def citetracer_table(report_path):
    with open(report_path, encoding="utf-8") as file:
        report = json.load(file)
    rows = []
    for citation in report["citations"]:
        rows.append({
            "ref_id": citation["citation_id"],
            "verdict": citation["verdict"],
            "codes": " ; ".join(citation.get("taxonomy_subtype") or []),
            "found_paper": bool(citation.get("matched_candidate")),
            "no_candidate": "no_candidate" in (citation.get("conflicts") or []),
            "sources_answered": len(citation.get("evidence_sources") or []),
            "needs_human_review": citation.get("needs_human_review"),
            "reason": " ".join(str(citation.get("adjudication_reason") or "").split())[:300],
        })
    return rows


if __name__ == "__main__":
    tools = sys.argv[1:] or ["own", "bibtex", "citetracer"]
    os.makedirs(TOOLS_FOLDER, exist_ok=True)

    if "own" in tools:
        if not OPENALEX_API_KEY:
            print("!! OPENALEX_API_KEY is not set - OpenAlex will answer only a few requests.")
        references = load_references()
        print(f"A. Own check of {len(references)} references")
        rows = verify_all(references)
        pd.DataFrame(rows).to_csv(f"{TABLES_FOLDER}/verification_own.csv", index=False)
        print("   classes:", pd.DataFrame(rows)["class"].value_counts().to_dict())

    if "bibtex" in tools:
        print("B. bibtex-updater")
        rows = run_bibtex_updater()
        if rows:
            pd.DataFrame(rows).to_csv(f"{TABLES_FOLDER}/verification_bibtex_updater.csv", index=False)
            print("   statuses:", pd.DataFrame(rows)["status"].value_counts().to_dict())

    if "citetracer" in tools:
        print("C. CiteTracer")
        rows = run_citetracer()
        if rows:
            pd.DataFrame(rows).to_csv(f"{TABLES_FOLDER}/verification_citetracer.csv", index=False)
            print("   verdicts:", pd.DataFrame(rows)["verdict"].value_counts().to_dict())
            found = sum(1 for r in rows if r["found_paper"]) / len(rows)
            if found < 0.05:
                print(f"!! CiteTracer found a paper for only {found:.0%} of the references. If the internet or the")
                print("   databases were not reachable, it reports 'not found' for everything - check the network")
                print("   and run  py 03_verify_references.py citetracer  again.")

    print(f"Tables: {TABLES_FOLDER}")
