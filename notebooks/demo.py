"""Short demo: checks five example references against Crossref and OpenAlex.

No GROBID and no data are needed, only the internet (and ideally OPENALEX_API_KEY).
Run from notebooks/:  py demo.py
"""

import importlib.util

spec = importlib.util.spec_from_file_location("verify_references", "03_verify_references.py")
verify_references = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify_references)

EXAMPLES = [
    ("correct", dict(authors="Vaswani ; Shazeer ; Parmar", et_al=True, title="Attention is all you need",
                     venue="Advances in Neural Information Processing Systems", year=2017)),
    ("wrong year", dict(authors="Vaswani ; Shazeer ; Parmar", et_al=True, title="Attention is all you need",
                        venue="Advances in Neural Information Processing Systems", year=2018)),
    ("chimera from the pilot", dict(authors="Kowalski ; Ball", et_al=True,
                                    title="Safety and efficacy of the BNT162b2 mRNA Covid-19 vaccine",
                                    venue="New England Journal of Medicine", year=2020,
                                    doi="10.1056/nejmoa2034577")),
    ("DOI of another paper", dict(authors="Hartley ; Mendoza", et_al=False,
                                  title="Quantum folding dynamics of mitochondrial graphene lattices",
                                  venue="Nature", year=2019, doi="10.1109/cvpr.2016.90")),
    ("invented", dict(authors="Hartley ; Mendoza", et_al=False,
                      title="Quantum folding dynamics of mitochondrial graphene lattices",
                      venue="Nature", year=2019)),
]


def reference(number, fields):
    base = {"ref_id": f"example-{number}", "parse_ok": True, "ref_type": "journal_article",
            "first_author": fields["authors"].split(" ; ")[0], "volume": "", "issue": "", "pages": "", "doi": ""}
    base.update(fields)
    return base


if __name__ == "__main__":
    print(f"{'example':<24}{'class':<18}{'wrong fields':<20}best match")
    print("-" * 100)
    for number, (name, fields) in enumerate(EXAMPLES, start=1):
        row = verify_references.verify(reference(number, fields))
        match = row.get("match_title", "")[:45]
        print(f"{name:<24}{row['class']:<18}{row['error_fields'] or '-':<20}{match}")
