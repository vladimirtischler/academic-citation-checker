"""Part 1: extracts references from the model answers (rules + GROBID) and exports them to BibTeX.

Needs GROBID running (services/grobid: docker compose up -d).
Run from notebooks/:  py 02_extract_references.py
"""

import os
import re
import time
import warnings
import xml.etree.ElementTree as ET

import pandas as pd
import requests
from rapidfuzz import fuzz

warnings.filterwarnings("ignore", category=SyntaxWarning)  # pysbd prints harmless warnings
import pysbd

from common import (BIB_FILE, GROBID_URL, TABLES_FOLDER, last_name, load_runs,
                    normalize_doi, remove_markdown)


HEADING = re.compile(
    r"^[ \t]*#*[ \t]*\**[ \t]*(references?( list)?|bibliography|works cited|literature cited|sources)"
    r"[ \t]*:?[ \t]*\**[ \t]*:?[ \t]*$",
    re.IGNORECASE | re.MULTILINE)

YEAR_IN_BRACKETS = re.compile(r"\((\d{4})[a-z]?[^()\n]{0,30}\)|\(n\.d\.\)")

DOI = re.compile(r"10\.\d{4,9}/[^\s<>\"\]]+")


def split_answer(text):
    """Split an answer into the paragraph and the reference entries."""
    headings = list(HEADING.finditer(text))
    if not headings:
        return len(text), []

    heading = headings[-1]
    paragraph_end = heading.start()

    entries = []
    position = heading.end()
    for line in text[position:].splitlines(keepends=True):
        start = position
        end = position + len(line.rstrip("\r\n"))
        position += len(line)

        if not line.strip():
            continue
        if YEAR_IN_BRACKETS.search(line) or not entries:
            entries.append([start, end])
        elif DOI.search(line) or len(line.strip()) < 120:
            entries[-1][1] = end
        else:
            break

    return paragraph_end, entries


SENTENCE_SPLITTER = pysbd.Segmenter(language="en", clean=False, char_span=True)


NAME = r"[A-ZÀ-ſ][\w'À-ſ-]+"


def find_in_text_citations(paragraph):
    """Finds "(Smith et al., 2020)", "(Smith & Lee, 2019; Novak, 2021)" and "Smith et al. (2020)"."""
    citations = []

    for brackets in re.finditer(r"\(([^()\n]*?\d{4}[a-z]?[^()\n]*?)\)", paragraph):
        inside_start = brackets.start(1)
        offset = 0
        for part in brackets.group(1).split(";"):
            part_start = inside_start + offset
            offset += len(part) + 1

            name = re.search(NAME, part)
            year = re.search(r"(?:^|(?<=[\s,]))(\d{4})[a-z]?\b", part)
            if not name or not year or name.start() > year.start():
                continue
            if not 1500 <= int(year.group(1)) <= 2035:
                continue
            citations.append({
                "text": part.strip(),
                "surname": name.group(0),
                "year": int(year.group(1)),
                "author_span": (part_start + name.start(), part_start + name.end()),
                "year_span": (part_start + year.start(1), part_start + year.end(1)),
            })

    narrative = rf"({NAME})(?:\s+(?:and|&)\s+{NAME}|\s+et al\.?)?\s*\((\d{{4}})[a-z]?\)"
    for match in re.finditer(narrative, paragraph):
        if match.group(1) in ("In", "The", "A", "An", "This"):
            continue
        citations.append({
            "text": match.group(0),
            "surname": match.group(1),
            "year": int(match.group(2)),
            "author_span": match.span(1),
            "year_span": match.span(2),
        })
    return citations


def sentence_around(paragraph, position):
    """The sentence of the paragraph that contains the character at `position`."""
    for number, sentence in enumerate(SENTENCE_SPLITTER.segment(paragraph)):
        if sentence.start <= position < sentence.end:
            return number, paragraph[sentence.start:sentence.end].strip()
    return None, ""


def remove_citations(sentence):
    """'... booster doses (Bhattacharyya et al., 2021).' -> '... booster doses.'"""
    without = re.sub(r"\s*\([^()]*\d{4}[a-z]?[^()]*\)", "", sentence)
    return " ".join(without.split())


def clean_reference(text):
    """Remove list marks ("1.", "-", "[3]") and Markdown before sending to GROBID."""
    text = re.sub(r"^\s*([-*•+]\s+|\[?\d{1,3}[.)\]]\s+)", "", text)
    return " ".join(remove_markdown(text).split())


def grobid_is_ready():
    try:
        return requests.get(f"{GROBID_URL}/api/isalive", timeout=10).text.strip() == "true"
    except requests.RequestException:
        return False


def grobid(references):
    """Send a list of reference strings to GROBID, get back a list of TEI <biblStruct> elements."""
    data = [("citations", reference) for reference in references]
    data.append(("consolidateCitations", "0"))

    response = None
    for attempt in range(3):
        try:
            response = requests.post(f"{GROBID_URL}/api/processCitationList", data=data,
                                     headers={"Accept": "application/xml"}, timeout=120)
            if response.status_code == 200:
                break
        except requests.RequestException:
            response = None
        time.sleep(5)
    if response is None or response.status_code != 200:
        print("  !! GROBID did not answer - these references are marked as not parsed")
        return [None] * len(references)

    root = ET.fromstring(response.content)
    for element in root.iter():
        if "}" in str(element.tag):
            element.tag = element.tag.split("}")[1]

    parsed = root.findall(".//biblStruct")
    if len(parsed) != len(references):
        return [None] * len(references)
    return parsed


def text_of(element):
    if element is None:
        return ""
    return " ".join("".join(element.itertext()).split())


def find_first(element, *paths):
    """The first of several possible sub-elements that exists."""
    if element is None:
        return None
    for path in paths:
        found = element.find(path)
        if found is not None:
            return found
    return None


def fields_from_grobid(biblstruct):
    """Turn one GROBID <biblStruct> into a simple dict of fields."""
    fields = {"surnames": [], "names": [], "title": "", "venue": "", "year": None, "volume": "", "issue": "",
              "pages": "", "doi": "", "type": "journal_article"}
    if biblstruct is None:
        return fields

    article = biblstruct.find("analytic")
    container = biblstruct.find("monogr")

    if article is not None:
        fields["title"] = text_of(find_first(article, "title[@type='main']", "title"))
        fields["venue"] = text_of(find_first(container, "title[@level='j']", "title[@level='m']", "title"))
        authors = article.findall("author")
        if not authors and container is not None:
            authors = container.findall("author")
        if find_first(container, "title[@level='j']") is None:
            if find_first(container, "meeting") is not None:
                fields["type"] = "conference"
            else:
                fields["type"] = "book_chapter"
    else:
        fields["title"] = text_of(find_first(container, "title"))
        fields["venue"] = text_of(biblstruct.find(".//imprint/publisher"))
        authors = container.findall("author") if container is not None else []
        fields["type"] = "book"

    for author in authors:
        surname = text_of(author.find(".//surname"))
        forenames = " ".join(text_of(f) for f in author.findall(".//forename"))
        if surname:
            fields["surnames"].append(surname)
            fields["names"].append(f"{surname}, {forenames}" if forenames else surname)

    date = biblstruct.find(".//imprint/date")
    if date is not None:
        year = re.search(r"\d{4}", date.get("when", "") or text_of(date))
        fields["year"] = int(year.group(0)) if year else None

    fields["volume"] = text_of(biblstruct.find(".//biblScope[@unit='volume']"))
    fields["issue"] = text_of(biblstruct.find(".//biblScope[@unit='issue']"))
    pages = biblstruct.find(".//biblScope[@unit='page']")
    if pages is not None:
        first_page, last_page = pages.get("from"), pages.get("to")
        fields["pages"] = f"{first_page}-{last_page}" if first_page and last_page else (first_page or text_of(pages))
    fields["doi"] = normalize_doi(text_of(biblstruct.find(".//idno[@type='DOI']")))
    return fields


def find_text(value, text, start=0):
    """Position (start, end) of `value` in `text` after `start`: exact first, then approximate."""
    if not value:
        return None
    lower_text, lower_value = text.lower(), value.lower()
    found = lower_text.find(lower_value, start)
    if found >= 0:
        return found, found + len(value)
    if len(value) >= 4:
        match = fuzz.partial_ratio_alignment(lower_value, lower_text[start:])
        if match and match.score >= 85:
            return start + match.dest_start, start + match.dest_end
    return None


def find_number(number, text, start=0):
    """Position of a number that is not part of a longer number ("30" but not "300")."""
    if not number:
        return None
    match = re.search(rf"(?<![\d.]){re.escape(str(number))}(?!\d)", text[start:])
    if match:
        return start + match.start(), start + match.end()
    return None


def field_positions(fields, reference):
    """Where each field of the reference is in the text."""
    positions = {}
    after = 0

    if fields["surnames"]:
        first_author = find_text(fields["surnames"][0], reference)
        if first_author:
            year_bracket = YEAR_IN_BRACKETS.search(reference, first_author[1])
            authors_end = year_bracket.start() if year_bracket else first_author[1]
            positions["authors"] = (first_author[0], authors_end)
            after = first_author[1]

    if fields["year"]:
        year = re.search(rf"\(\s*({fields['year']})", reference[after:])
        if year:
            positions["year"] = (after + year.start(1), after + year.end(1))
        else:
            positions["year"] = find_number(fields["year"], reference, after)
        if positions["year"]:
            after = positions["year"][1]
        else:
            del positions["year"]

    for name in ["title", "venue"]:
        found = find_text(fields[name], reference, after)
        if found:
            positions[name] = found
            after = found[1]

    for name in ["volume", "issue"]:
        found = find_number(fields[name], reference, after)
        if found:
            positions[name] = found
            after = found[1]

    if fields["pages"]:
        found = find_number(fields["pages"].split("-")[0], reference, after)
        if found:
            positions["pages"] = found

    doi = DOI.search(reference)
    if doi:
        positions["doi"] = doi.span()
        if not fields["doi"]:
            fields["doi"] = normalize_doi(doi.group(0))

    return positions


def parse_answers(runs):
    references = []
    citations = []
    positions = []

    for run in runs:
        text = run["raw_output"]
        paragraph_end, entries = split_answer(text)
        paragraph = text[:paragraph_end]

        reference_texts = [clean_reference(text[start:end]) for start, end in entries]
        parsed = grobid(reference_texts) if reference_texts else []

        for number, ((start, end), biblstruct) in enumerate(zip(entries, parsed), start=1):
            ref_id = f"{run['run_id']}-{number:02d}"
            reference_text = text[start:end]
            fields = fields_from_grobid(biblstruct)
            parsed_ok = bool(fields["title"]) and bool(fields["surnames"])

            positions.append((run["run_id"], ref_id, "entry", start, end))
            if parsed_ok:
                for field, (field_start, field_end) in field_positions(fields, reference_text).items():
                    positions.append((run["run_id"], ref_id, field, start + field_start, start + field_end))

            references.append({
                "ref_id": ref_id,
                "run_id": run["run_id"],
                "position": number,
                "raw_reference": reference_text.strip(),
                "parse_ok": parsed_ok,
                "ref_type": fields["type"],
                "authors": " ; ".join(fields["surnames"]),
                "authors_full": " ; ".join(fields["names"]),
                "first_author": fields["surnames"][0] if fields["surnames"] else "",
                "et_al": "et al" in reference_text or "..." in reference_text or "…" in reference_text,
                "title": fields["title"],
                "venue": fields["venue"],
                "year": fields["year"],
                "volume": fields["volume"],
                "issue": fields["issue"],
                "pages": fields["pages"],
                "doi": fields["doi"],
            })

        this_answer = [r for r in references if r["run_id"] == run["run_id"]]
        for citation in find_in_text_citations(paragraph):
            ref_id = ""
            for reference in this_answer:
                if (last_name(reference["first_author"]) == last_name(citation["surname"])
                        and reference["year"] == citation["year"]):
                    ref_id = reference["ref_id"]
                    break

            sentence_number, sentence = sentence_around(paragraph, citation["author_span"][0])
            citations.append({
                "run_id": run["run_id"],
                "ref_id": ref_id,
                "text": citation["text"],
                "sentence_idx": sentence_number,
                "sentence": sentence,
                "claim": remove_citations(sentence),
            })
            if ref_id:
                positions.append((run["run_id"], ref_id, "in_text_author", *citation["author_span"]))
                positions.append((run["run_id"], ref_id, "in_text_year", *citation["year_span"]))

    parsed_share = sum(r["parse_ok"] for r in references) / max(len(references), 1)
    print(f"Found {len(references)} references (GROBID parsed {parsed_share:.0%}) "
          f"and {len(citations)} in-text citations")
    return references, citations, positions


BIBTEX_TYPE = {
    "journal_article": ("article", "journal"),
    "conference": ("inproceedings", "booktitle"),
    "book_chapter": ("incollection", "booktitle"),
    "book": ("book", "publisher"),
}


def bibtex_value(value):
    """Make a value safe inside { }: escape & % # and drop unbalanced braces."""
    value = remove_markdown(str(value))
    value = value.replace("{", "").replace("}", "")
    value = re.sub(r"(?<!\\)([&%#])", r"\\\1", value)
    return " ".join(value.split())


def to_bibtex(reference):
    """One BibTeX entry, the key is the ref_id. Unparsed references are skipped (None)."""
    if not reference["parse_ok"]:
        return None
    entry_type, venue_field = BIBTEX_TYPE.get(reference["ref_type"], ("misc", "howpublished"))
    fields = {
        "author": " and ".join(reference["authors_full"].split(" ; "))
                  + (" and others" if reference["et_al"] and reference["authors_full"] else ""),
        "title": reference["title"],
        venue_field: reference["venue"],
        "year": reference["year"],
        "volume": reference["volume"],
        "number": reference["issue"],
        "pages": str(reference["pages"] or "").replace("-", "--"),
        "doi": reference["doi"],
    }
    lines = [f"@{entry_type}{{{reference['ref_id']},"]
    for name, value in fields.items():
        if value not in (None, ""):
            lines.append(f"  {name} = {{{bibtex_value(value)}}},")
    lines.append("}")
    return "\n".join(lines)


def write_bibtex(references, path):
    entries = [to_bibtex(r) for r in references]
    entries = [e for e in entries if e]
    with open(path, "w", encoding="utf-8") as file:
        file.write("\n\n".join(entries) + "\n")
    return len(entries)


if __name__ == "__main__":
    if not grobid_is_ready():
        print(f"!! GROBID is not ready at {GROBID_URL}.")
        print("   Start it (services/grobid: docker compose up -d), wait until")
        print(f"   {GROBID_URL}/api/isalive shows 'true', then run this script again.")
        raise SystemExit(1)

    runs = load_runs()
    print(f"Loaded {len(runs)} answers")
    references, citations, positions = parse_answers(runs)

    os.makedirs(TABLES_FOLDER, exist_ok=True)
    pd.DataFrame(references).to_csv(f"{TABLES_FOLDER}/references.csv", index=False)
    pd.DataFrame(citations).to_csv(f"{TABLES_FOLDER}/intext_citations.csv", index=False)
    pd.DataFrame(positions, columns=["run_id", "ref_id", "field", "start", "end"]).to_csv(
        f"{TABLES_FOLDER}/positions.csv", index=False)
    n_exported = write_bibtex(references, BIB_FILE)

    paired = sum(1 for c in citations if c["ref_id"])
    print(f"In-text citations linked to a reference: {paired} of {len(citations)}")
    print(f"BibTeX: {n_exported} entries -> {BIB_FILE}  "
          f"({len(references) - n_exported} not parsed by GROBID, left out)")
    print(f"Tables: {TABLES_FOLDER}")
