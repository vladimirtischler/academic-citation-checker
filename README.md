# Automatic Citation Integrity Verification for LLM-Assisted Academic Writing

**Diplomová práca** · Bc. Vladimír Tischler · školiteľ Mgr. Marek Šuppa
Katedra aplikovanej informatiky, FMFI UK Bratislava · študijný program Aplikovaná informatika

Jazykové modely pri písaní odborných textov často uvádzajú referencie, ktoré vyzerajú vierohodne,
no neexistujú alebo majú nesprávne údaje. Nástroje, ktoré rozhodnú, či je referencia skutočná, už
existujú. Táto práca sa pýta, **prečo** model napíše práve konkrétneho autora, rok alebo DOI.
Referencie analyzuje pole po poli na modeli **OLMo 3 7B**, ktorý má otvorené váhy aj tréningové dáta.

## Obsah

- [Priebežný stav](#priebežný-stav)
- [Materiály k bodom 1–5](#materiály-k-bodom-15)
- [Ako to funguje](#ako-to-funguje)
- [Spustenie](#spustenie)
- [Zdrojové kódy](#zdrojové-kódy)
- [Použité knižnice a nástroje](#použité-knižnice-a-nástroje)

## Priebežný stav

Plán práce po fázach: ✅ hotové · 🔄 práve prebieha · ⬜ čaká ma.

### 1. Rešerš a zameranie práce ✅
- ✅ štúdium literatúry o vymyslených referenciách (Walters & Wilder, GhostCite, CiteME a ďalšie)
- ✅ prehľad existujúcich nástrojov (CiteTracer, bibtex-updater, RefChecker, GPTZero…) a benchmarkov (HALLMARK, CiteAudit)
- ✅ rozhodnutie: nevyvíjať ďalší klasifikátor „skutočná/vymyslená“, ale skúmať, **prečo** model vymyslí konkrétne pole
- ✅ výber open-source modelu s otvorenými váhami aj tréningovými dátami

### 2. Návrh metodiky ✅
- ✅ postup analýzy v 7 krokoch (zber, overenie polí, polia voči odboru, stabilita, istota tokenov, zmeny promptu, mechanistická analýza)
- ✅ triedy referencií: správna, skutočná s chybami, chiméra, DOI inej práce, vymyslená, neoveriteľná
- ✅ existujúce nástroje ako nezávislí hodnotitelia

### 3. Pilotný experiment ✅
- ✅ generovanie na Kaggle: 6 tém, 36 odpovedí, 190 referencií, pravdepodobnosti tokenov
- ✅ extrakcia referencií (pravidlá + GROBID) a citácií v texte
- ✅ overenie polí voči Crossref a OpenAlex
- ✅ analýza: triedy, chybné polia, istota modelu, stabilita
- ✅ porovnanie s bibtex-updater a CiteTracer

### 4. Overenie presnosti a výber nástroja ✅
- ✅ porovnanie vlastnej kontroly s nástrojmi bibtex-updater a CiteTracer na vzorke 150 záznamov benchmarku HALLMARK (`dev_public`)
- ✅ rozhodnutie: namiesto ďalšieho ladenia vlastnej kontroly **prepoužijeme existujúci nástroj, ktorý už spoľahlivo funguje** – pre nás najlepšia cesta, keďže cieľom práce nie je klasifikátor, ale otázka, prečo model chybné pole vymyslí

### 5. Hlavný experiment ⬜ ← ďalší krok
- ⬜ generovanie na RTX 40xx v presnosti bf16, viac tém a vzoriek
- ⬜ ďalší open-source model (Qwen), ak zostane čas
- ⬜ polia voči realite odboru (autori z témy, typické časopisy, vzor DOI vydavateľa)

### 6. Analýza príčin ⬜
- ⬜ kontrafaktuálne prompty (bez požiadavky na DOI, iný počet citácií, príbuzná téma…)
- ⬜ mechanistická analýza vybraných chimér (logit lens, activation patching, atribúcia)
- ⬜ vyhľadanie fragmentov referencií v tréningových dátach

### 7. Text práce 🔄
- ✅ šablóna FMFI, predné listy, abstrakty, zoznam literatúry
- ✅ úvod, súčasný stav, cieľ, metodika, prvá verzia výsledkov, diskusie a záveru
- ✅ prezentácia na predobhajobu
- ⬜ rozšírenie a dopísanie kapitol podľa výsledkov hlavného experimentu
- ⬜ preklad práce do angličtiny (podľa zadania)
- ⬜ návrh softvérového diela (kapitola 5), manuál v prílohe

**Zistenia pilotu** (predbežné, automatické označenia pred ručnou kontrolou):

- 76 % referencií je vymyslených, chimérických alebo s DOI inej práce (úzke témy 88 %, populárne 64 %).
- Pri skutočných prácach model spoľahlivo píše autorov a názov, ale chybuje v mieste publikovania,
  roku a čísle. Z 161 uvedených DOI patria k citovanej práci len 4.
- Vymyslené polia model píše s nízkou istotou (autori: medián 0,08 oproti 0,68 pri správnych)
  a vymyslené referencie sa pri opakovanom generovaní nevracajú (4 % oproti 80 %).

## Materiály k bodom 1–5

### 1. Predobhajoba (Projektový seminár 2)

- Prezentácia: [PowerPoint](thesis/Predobhajoba%20Tischler.pptx) · [PDF](thesis/Predobhajoba%20Tischler.pdf)
- 14 snímok: problém, cieľ, metodika, implementácia, pilot, výsledky, HALLMARK, ďalšie kroky.
  Poznámky pre rečníka sú v súbore PowerPoint.

### 2. Súhlas školiteľa

- [ ] E-mail školiteľa na durikovic@fmph.uniba.sk so súhlasom s kvalitou prezentácie
  a hodnotením práce (odoslaný: *doplniť dátum*)

### 3. Text diplomovej práce (LaTeX)

- Aktuálna verzia: [Diplomova_praca.pdf](thesis/Diplomova_praca.pdf) · zdrojový LaTeX:
  [thesis/dokument/](thesis/dokument/) (šablóna FMFI, `main.tex`)
- Predné listy: obálka, titulný list, zadanie, čestné prehlásenie, poďakovanie, abstrakt
  a abstract s kľúčovými slovami, obsah; zoznam literatúry podľa normy (`plainnat`,
  [literatura.bib](thesis/dokument/literatura.bib)).
- Kapitoly:
  1. Úvod
  2. **Súčasný stav riešenej problematiky** – ucelená kapitola: vymyslené referencie vo výstupoch
     modelov a v literatúre, typológie chýb, nástroje a benchmarky na overovanie, metódy analýzy modelu
  3. Cieľ práce
  4. Metodika práce a metódy skúmania (postup v 7 krokoch, hodnotitelia, pilotný experiment)
  5. Návrh softvérového diela
  6. **Výskum a výsledky** – rozpísaná kapitola s výsledkami pilotu a HALLMARK
  7. Interpretácia výsledkov a diskusia
  8. Záver

### 4. Implementácia, obrázky a ukážky

- Zdrojové kódy: [notebooks/](notebooks/) (popis nižšie)
- Spustiteľná ukážka: [notebooks/demo.py](notebooks/demo.py) overí päť príkladov referencií
  (správna, zlý rok, chiméra, cudzie DOI, vymyslená)
- Vygenerované obrázky: [results/pilot_2026-12_kaggle-t4/figures/](results/pilot_2026-12_kaggle-t4/figures/)
- Výsledky: [report pilotu](results/pilot_2026-12_kaggle-t4/report.md) ·
  [report HALLMARK](results/hallmark_dev_public_sample150/report.md)

**Triedy 190 referencií z pilotu** – väčšina referencií neexistuje:

![Triedy referencií](results/pilot_2026-12_kaggle-t4/figures/classes.png)

**Chybné polia v referenciách na skutočné práce** – model si pamätá kto a čo, nie kde a kedy:

![Chybné polia](results/pilot_2026-12_kaggle-t4/figures/field_errors.png)

**Istota modelu v jednotlivých poliach** – vymyslené polia model píše s nízkou pravdepodobnosťou:

![Istota modelu](results/pilot_2026-12_kaggle-t4/figures/field_min_prob.png)

### 5. Kľúčové preštudované články

| článok | o čom je |
|---|---|
| Li, Lin & Ma (2026): *Source or It Didn't Happen: A Multi-Agent Framework for Citation Hallucination Detection* (CiteTracer). [arXiv:2605.08583](https://arxiv.org/abs/2605.08583) | Agentový nástroj, ktorý referencie overuje v databázach a na webe a chyby triedi po poliach (H1–H6); jeden z hodnotiteľov v práci. |
| Sakai, Kamigaito & Watanabe (2026): *HalluCiteChecker: A Lightweight Toolkit for Hallucinated Citation Detection and Verification in the Era of AI Scientists*. [arXiv:2604.26835](https://arxiv.org/abs/2604.26835) | Odľahčená sada nástrojov, ktorá úlohu delí na extrakciu citácií, ich overenie a párovanie so záznamami v databázach. |
| Abbonato (2026): *CheckIfExist: Detecting Citation Hallucinations in the Era of AI-Generated Content*. [arXiv:2602.15871](https://arxiv.org/abs/2602.15871) | Nástroj, ktorý referenciu súčasne overuje voči Crossref, Semantic Scholar a OpenAlex. |
| Shmatko & Esau (2026): *How does GPTZero's Hallucination Check detector work: A technical report*. [GPTZero](https://gptzero.me/news/how-does-gptzeros-hallucination-check-detector-work-a-technical-report/) | Komerčný nástroj: viacstupňové vyhľadávanie a jazykový model len v nejasných prípadoch; pri každej citácii ukáže najbližší nájdený zdroj. |
| Reizinger & Brendel (2026): *HALLMARK: How to Diagnose LLM Citation Verifiers and When to Deploy Them*. [arXiv:2607.18360](https://arxiv.org/abs/2607.18360) | **Benchmark** 2 526 záznamov BibTeX so 14 typmi halucinácií na meranie overovačov citácií; ukazuje, že o použiteľnosti rozhoduje miera falošných poplachov. Používam ho na porovnanie nástrojov. |

Zhrnutia ďalších článkov z prvého semestra (Walters & Wilder, CiteME a ďalšie): [docs/summarization_of_papers.pdf](docs/summarization_of_papers.pdf).
Celý zoznam literatúry je v práci. PDF článkov nie sú v repozitári pre autorské práva.

## Ako to funguje

```
01 generovanie (Kaggle, OLMo)  ->  odpovede + pravdepodobnosti tokenov
02 extrakcia (pravidlá + GROBID)  ->  references.csv, citácie v texte, references.bib
03 overenie  ->  vlastné (Crossref, OpenAlex) · bibtex-updater · CiteTracer
04 vyhodnotenie  ->  spoločná škála, zhoda (Cohenovo kappa), analýza pilotu, report.md
05 HALLMARK  ->  presnosť hodnotiteľov so známou správnou odpoveďou
06 obrázky  ->  grafy do textu práce
```

Vlastné overenie nájde ku každej referencii najbližšiu skutočnú prácu (skóre 0,65 · názov +
0,25 · autori + 0,10 · rok), porovná všetky polia a zaradí referenciu do triedy: správna,
skutočná s chybami, chiméra, DOI inej práce, vymyslená alebo neoveriteľná.

## Spustenie

Python 3.11+ a Windows, Linux alebo macOS. Príkazy sa spúšťajú z koreňa repozitára.

```bash
pip install -r requirements.txt

# ukážka (potrebuje internet; ideálne aj bezplatný kľúč OpenAlex v premennej OPENALEX_API_KEY)
cd notebooks
python demo.py
```

Celá pipeline (dáta pilotu nie sú v gite, sú archivované mimo repozitára):

```bash
cd services/grobid && docker compose up -d && cd ../..     # GROBID na http://localhost:8072
cd notebooks
python 02_extract_references.py
python 03_verify_references.py          # own, bibtex, citetracer
python 04_evaluate.py
python 06_figures.py
python 05_hallmark_eval.py --sample 150 # HALLMARK; --split test_public pre záverečné meranie
```

Generovanie odpovedí (`notebooks/01_generate_references.ipynb`) beží na Kaggle s GPU.
CiteTracer a HALLMARK sa klonujú do `external/` (pozri [Použité knižnice](#použité-knižnice-a-nástroje)).

## Zdrojové kódy

```
notebooks/
  01_generate_references   generovanie odpovedí modelu (Kaggle, GPU)
  02_extract_references    rozdelenie odpovede, citácie v texte, GROBID, export do BibTeX
  03_verify_references     vlastné overenie, bibtex-updater, CiteTracer
  04_evaluate              porovnanie hodnotiteľov a analýza pilotu
  05_hallmark_eval         presnosť na benchmarku HALLMARK
  06_figures               obrázky pilotu
  common.py, labels.py     nastavenia, pomocné funkcie, spoločná škála tried
  demo.py                  krátka ukážka
services/                  GROBID (Docker), konfigurácia CiteTracer bez LLM
results/                   reporty a obrázky
thesis/                    text práce (LaTeX), PDF a prezentácia
docs/                      formát dát, zhrnutia literatúry, animácia
```

## Použité knižnice a nástroje

| čo | na čo | odkaz |
|---|---|---|
| OLMo 3 7B Instruct | skúmaný model | [Hugging Face](https://huggingface.co/allenai/Olmo-3-7B-Instruct) |
| Transformers, PyTorch | generovanie a pravdepodobnosti tokenov | [transformers](https://github.com/huggingface/transformers) · [pytorch.org](https://pytorch.org) |
| GROBID | rozdelenie referencií na polia | [github.com/kermitt2/grobid](https://github.com/kermitt2/grobid) |
| Crossref, OpenAlex | bibliografické databázy | [api.crossref.org](https://api.crossref.org) · [openalex.org](https://openalex.org) |
| bibtex-updater | hodnotiteľ | [github.com/rpatrik96/bibtexupdater](https://github.com/rpatrik96/bibtexupdater) |
| CiteTracer | hodnotiteľ (bez LLM) | [github.com/aaFrostnova/CiteTracer](https://github.com/aaFrostnova/CiteTracer) |
| HALLMARK | benchmark | [github.com/rpatrik96/hallmark](https://github.com/rpatrik96/hallmark) |
| RapidFuzz, pySBD | podobnosť textov, delenie na vety | [RapidFuzz](https://github.com/rapidfuzz/RapidFuzz) · [pySBD](https://github.com/nipunsadvilkar/pySBD) |
| pandas, requests, matplotlib | tabuľky, API, grafy | [requirements.txt](requirements.txt) |

---
Kontakt: Bc. Vladimír Tischler · tischler.vladimir@gmail.com
