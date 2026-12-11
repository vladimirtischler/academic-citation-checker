"""Settings and helpers shared by the scripts 02-06."""

import json
import os
import re
import unicodedata

from rapidfuzz import fuzz


EXPERIMENT = "pilot_2026-12_kaggle-t4"
INPUT_FOLDER = f"../data/raw/{EXPERIMENT}"
TABLES_FOLDER = f"../data/processed/{EXPERIMENT}"
TOOLS_FOLDER = f"{TABLES_FOLDER}/tools"
RESULTS_FOLDER = f"../results/{EXPERIMENT}"

BIB_FILE = f"{TABLES_FOLDER}/references.bib"

GROBID_URL = "http://localhost:8072"
CONTACT_EMAIL = "tischler.vladimir@gmail.com"
OPENALEX_API_KEY = os.environ.get("OPENALEX_API_KEY")

# title similarity thresholds (0..1)
SAME_TITLE = 0.97
SAME_PAPER = 0.85
SIMILAR_PAPER = 0.50

FIELD_NAMES = ["in_text_author", "in_text_year",
               "authors", "year", "title", "venue", "volume", "issue", "pages", "doi"]


def read_jsonl(path):
    """Read a JSON-lines file (UTF-8, or cp1252 written by some Windows tools)."""
    for encoding in ("utf-8", "cp1252"):
        try:
            with open(path, encoding=encoding) as file:
                return [json.loads(line) for line in file if line.strip()]
        except UnicodeDecodeError:
            continue
    raise ValueError(f"cannot read {path}: neither UTF-8 nor cp1252")


def write_jsonl(rows, path):
    with open(path, "w", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")


def remove_markdown(text):
    return re.sub(r"[*_`]", "", text or "").strip()


def normalize(text):
    """Lowercase text without accents and punctuation, for comparing."""
    text = unicodedata.normalize("NFKD", remove_markdown(str(text or "")))
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = re.sub(r"[^a-z0-9]+", " ", text.lower())
    return " ".join(text.split())


def normalize_doi(doi):
    """'https://doi.org/10.1056/NEJMoa2034577.' -> '10.1056/nejmoa2034577'"""
    doi = str(doi or "").strip().lower()
    doi = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", doi)
    return doi.rstrip(".,;)]*_")


def last_name(name):
    """'El Sahly' -> 'sahly',  'Vaswani' -> 'vaswani'"""
    words = normalize(name).split(" ")
    return words[-1] if words else ""


def title_similarity(title_a, title_b):
    """0..1, word order is ignored."""
    a, b = normalize(title_a), normalize(title_b)
    if not a or not b:
        return 0.0
    return fuzz.token_sort_ratio(a, b) / 100


def author_overlap(names_a, names_b):
    """Share of last names that two author lists have in common (0..1)."""
    a = set(last_name(n) for n in names_a if n)
    b = set(last_name(n) for n in names_b if n)
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def load_runs():
    runs = []
    for model in sorted(os.listdir(INPUT_FOLDER)):
        path = os.path.join(INPUT_FOLDER, model, "runs.jsonl")
        if os.path.exists(path):
            runs += read_jsonl(path)
    return runs


def load_tokens():
    tokens = []
    for model in sorted(os.listdir(INPUT_FOLDER)):
        path = os.path.join(INPUT_FOLDER, model, "logprobs.jsonl")
        if os.path.exists(path):
            tokens += read_jsonl(path)
    return tokens
