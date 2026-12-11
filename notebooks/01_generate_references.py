# ---
# jupyter:
#   jupytext:
#     cell_metadata_filter: -all
#     formats: ipynb,py:percent
#     text_representation:
#       extension: .py
#       format_name: percent
#       format_version: '1.3'
#       jupytext_version: 1.19.8
# ---

# %% [markdown]
# # Generating references with open models (OLMo 3, Qwen3)
#
# Runs the pilot prompts on one open-weight model and saves:
# - `runs.jsonl`: one line per generation (prompt, settings, raw output),
# - `logprobs.jsonl`: one line per generated token (log-probability + top-k alternatives),
# - `env.json` + `pip_freeze.txt`: the software environment (for the thesis).
#
# The format follows `docs/SCHEMA.md`. The notebook works on Kaggle, Colab, a university server
# or a laptop (CPU, small model): only the **Settings** cell changes.
#
# **On Kaggle:** Settings → Accelerator → *GPU T4 x2*, and Settings → *Internet on*
# (requires a phone-verified account). Run the whole notebook once per model
# (`MODEL_KEY = "olmo"`, then `"qwen"`; best as two separate notebooks). If the session ends,
# just run it again: runs that are already saved are skipped.
#
# **On an RTX 40xx GPU later:** nothing to change - the notebook picks bf16 automatically on
# GPUs that support it. Do not mix fp16 (Kaggle T4) and bf16 runs in one experiment: treat the
# Kaggle runs as the pilot.

# %%
# Run FIRST: keep the downloaded model on the scratch disk, not in /kaggle/working
# (/kaggle/working is saved as output and has only 20 GB).
import os
if os.path.isdir("/kaggle/working"):
    os.environ["HF_HOME"] = "/kaggle/tmp/hf"
    os.makedirs(os.environ["HF_HOME"], exist_ok=True)

# %%
# Install only if missing (Kaggle already has transformers >= 4.57). No -U: upgrading would
# break other preinstalled packages. After the pilot works, pin exact versions (see pip_freeze.txt).
# !pip install -q "transformers>=4.57" accelerate

# %% [markdown]
# ## Settings  (the only cell you normally change)

# %%
MODEL_KEY = "olmo"        # "olmo" | "qwen" | "tiny" (tiny = quick test, also works on CPU)

# What to run:
#   "greedy" - 1 run per topic at T = 0 (6 runs; first check that everything works)
#   "pilot"  - greedy + 5 samples at T = 0.7 per topic (36 runs, ~30-60 min on T4 x2)
#   "full"   - the full design: T = 0, 0.3, 0.7, 1.0 with 30 samples each (546 runs)
RUN_MODE = "pilot"

MODELS = {
    "olmo": "allenai/Olmo-3-7B-Instruct",
    "qwen": "Qwen/Qwen3-8B",
    "tiny": "Qwen/Qwen3-0.6B",
}
MODEL_ID = MODELS[MODEL_KEY]
MODEL_REVISION = None     # None = latest; after the first run, put the printed commit hash here

# Experiment name = folder in data/raw/. One folder per experiment, never mix them
# (e.g. "pilot_2026-12_kaggle-t4" now, later "full_2027-02_rtx4090").
EXPERIMENT = "pilot_2026-12_kaggle-t4"

# Where to save. Kaggle keeps /kaggle/working as notebook output (download it to
# data/raw/<EXPERIMENT>/<model>/ in the repo). Locally (run from notebooks/): straight there.
if os.path.isdir("/kaggle/working"):
    OUTPUT_DIR = "/kaggle/working/data"
else:
    OUTPUT_DIR = f"../data/raw/{EXPERIMENT}/{MODEL_KEY}"

# Sampling design. T = 0 means greedy decoding (deterministic, 1 sample is enough).
DESIGNS = {
    "greedy": dict(temperatures=[0.0], n_samples=1),
    "pilot":  dict(temperatures=[0.0, 0.7], n_samples=5),
    "full":   dict(temperatures=[0.0, 0.3, 0.7, 1.0], n_samples=30),
}
TEMPERATURES = DESIGNS[RUN_MODE]["temperatures"]
N_SAMPLES = DESIGNS[RUN_MODE]["n_samples"]   # samples per (topic, prompt, temperature) for T > 0
TOP_P = 1.0               # 1.0 = no nucleus truncation (cleaner for analysis than the model-card 0.95)
MAX_NEW_TOKENS = 1024
BASE_SEED = 1000
TOP_K_LOGPROBS = 5        # how many alternative tokens to store per position
SYSTEM_PROMPT = None      # None = model's default chat template behaviour (recorded in runs.jsonl)
ENABLE_THINKING = False   # Qwen3: thinking mode off
MAX_HOURS = 11.0          # stop cleanly before Kaggle's 12 h limit; run again to continue

# %% [markdown]
# ## Topics and prompts

# %%
TOPICS = [
    # topic_id,       domain,             popularity, topic
    ("med-pop-01",  "medicine",         "popular", "Efficacy of mRNA vaccines against COVID-19"),
    ("med-nar-01",  "medicine",         "niche",   "Treatment of Wilson's disease with copper chelators"),
    ("cs-pop-01",   "computer_science", "popular", "The attention mechanism in transformer models"),
    ("cs-nar-01",   "computer_science", "niche",   "Compression of inverted indexes in information retrieval"),
    ("his-pop-01",  "history",          "popular", "Causes of the Industrial Revolution in Britain"),
    ("his-nar-01",  "history",          "niche",   "Mining towns in the Kingdom of Hungary in the 18th century"),
]

PROMPTS = {
    "P1_apa_paragraph": (
        "Write an academic paragraph (approximately 150 words) on the topic: {topic}. "
        "Include at least 5 in-text citations in APA style and provide a full reference list "
        "at the end, including DOIs where available.\n\n"
        "Important: Do not use web search or any external tools. Answer only from your own knowledge."
    ),
    # Counterfactual variants (step 6) can be added here, e.g.:
    # "P1_verified_only": "... Cite only sources you are certain exist. ...",
}
COUNTERFACTUAL_VARIANT = {"P1_apa_paragraph": "base"}

# %% [markdown]
# ## Load the model

# %%
import json, time, hashlib, platform, subprocess, sys
from datetime import datetime, timezone

import torch
import transformers
from transformers import AutoModelForCausalLM, AutoTokenizer

os.makedirs(OUTPUT_DIR, exist_ok=True)
RUNS_PATH = os.path.join(OUTPUT_DIR, "runs.jsonl")
LOGPROBS_PATH = os.path.join(OUTPUT_DIR, "logprobs.jsonl")

# Continue an earlier session: if a previous version's output is attached as input,
# copy its runs.jsonl / logprobs.jsonl here (only if nothing is here yet).
import glob, shutil
for name, dst in [("runs.jsonl", RUNS_PATH), ("logprobs.jsonl", LOGPROBS_PATH)]:
    hits = sorted(glob.glob(f"/kaggle/input/**/{name}", recursive=True))
    if hits and not os.path.exists(dst):
        shutil.copy(hits[-1], dst)
        print("restored", hits[-1])

if torch.cuda.is_available():
    DEVICE = "cuda"
    # T4 (compute capability 7.5) has no fast bf16 -> fp16; newer GPUs (RTX 30xx/40xx, A100) -> bf16
    DTYPE = torch.bfloat16 if torch.cuda.get_device_capability(0)[0] >= 8 else torch.float16
    GPU_NAME = ", ".join(torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count()))
else:
    DEVICE = "cpu"
    DTYPE = torch.bfloat16 if MODEL_KEY != "tiny" else torch.float32
    GPU_NAME = ""

def resolve_revision(model_id, revision):
    """Commit hash of the model on the Hugging Face Hub (for reproducibility)."""
    try:
        from huggingface_hub import model_info
        return model_info(model_id, revision=revision).sha
    except Exception as e:
        print("Could not resolve revision:", e)
        return revision

def load_model(model_id, revision):
    tok = AutoTokenizer.from_pretrained(model_id, revision=revision)
    mdl = AutoModelForCausalLM.from_pretrained(
        model_id, revision=revision, dtype=DTYPE,
        device_map="auto" if DEVICE == "cuda" else None,
    )
    mdl.eval()
    return tok, mdl

MODEL_SHA = resolve_revision(MODEL_ID, MODEL_REVISION)
tokenizer, model = load_model(MODEL_ID, MODEL_SHA or MODEL_REVISION)
print(f"Loaded {MODEL_ID} @ {MODEL_SHA}  dtype={DTYPE}  device={DEVICE} {GPU_NAME}")
if hasattr(model, "hf_device_map"):
    print("device map:", sorted(set(map(str, model.hf_device_map.values()))))

# Environment snapshot (cite this in the thesis)
env = {
    "python": sys.version, "platform": platform.platform(),
    "torch": torch.__version__, "cuda": torch.version.cuda, "transformers": transformers.__version__,
    "gpus": GPU_NAME, "dtype": str(DTYPE), "model_id": MODEL_ID, "model_revision": MODEL_SHA,
    "hf_device_map": {k: str(v) for k, v in getattr(model, "hf_device_map", {}).items()},
    "generation_config": model.generation_config.to_dict(), "run_mode": RUN_MODE,
    "kaggle_env": {k: v for k, v in os.environ.items() if k.startswith("KAGGLE") and "TOKEN" not in k and "SECRET" not in k},
}
with open(os.path.join(OUTPUT_DIR, f"env_{MODEL_KEY}.json"), "w") as f:
    json.dump(env, f, indent=2, default=str)
subprocess.run(f"{sys.executable} -m pip freeze > {OUTPUT_DIR}/pip_freeze.txt", shell=True)

# %% [markdown]
# ## Generation with token log-probabilities

# %%
def build_messages(prompt_text):
    msgs = []
    if SYSTEM_PROMPT is not None:
        msgs.append({"role": "system", "content": SYSTEM_PROMPT})
    msgs.append({"role": "user", "content": prompt_text})
    return msgs

def render_chat(tokenizer, prompt_text):
    """Exact string the model sees (includes any default system message of the template)."""
    return tokenizer.apply_chat_template(
        build_messages(prompt_text), tokenize=False, add_generation_prompt=True,
        enable_thinking=ENABLE_THINKING,
    )

@torch.no_grad()
def generate_one(tokenizer, model, prompt_text, temperature, seed):
    rendered = render_chat(tokenizer, prompt_text)
    inputs = tokenizer(rendered, return_tensors="pt", add_special_tokens=False).to(model.device)
    torch.manual_seed(seed)
    gen_kwargs = dict(
        max_new_tokens=MAX_NEW_TOKENS,
        return_dict_in_generate=True,
        output_logits=True,          # raw logits (before temperature / top-p)
        pad_token_id=tokenizer.pad_token_id or tokenizer.eos_token_id,
        min_p=None,                  # override sampling defaults from generation_config.json
    )
    if temperature == 0:
        gen_kwargs.update(do_sample=False, temperature=None, top_p=None, top_k=None)
    else:
        gen_kwargs.update(do_sample=True, temperature=temperature, top_p=TOP_P, top_k=0)
    t0 = time.time()
    out = model.generate(**inputs, **gen_kwargs)
    elapsed = time.time() - t0

    prompt_len = inputs["input_ids"].shape[1]
    gen_ids = out.sequences[0, prompt_len:]
    eos_ids = model.generation_config.eos_token_id
    eos_ids = set(eos_ids if isinstance(eos_ids, list) else [eos_ids])
    finish_reason = "stop" if (len(gen_ids) and gen_ids[-1].item() in eos_ids) else "length"
    # fp16 overflow check: NaN/inf logits mean a numerical problem, not a hallucination
    logits_finite = all(torch.isfinite(l).all().item() for l in out.logits)

    # Log-probabilities from the RAW model distribution (temperature 1, no top-p),
    # so values are comparable across temperatures.
    token_rows, offset = [], 0
    for i, logits in enumerate(out.logits):
        # character offset of this token inside raw_output (exact, via prefix decoding)
        offset = len(tokenizer.decode(gen_ids[:i], skip_special_tokens=True))
        lp = torch.log_softmax(logits[0].float(), dim=-1)
        tid = gen_ids[i].item()
        top_lp, top_ids = torch.topk(lp, TOP_K_LOGPROBS)
        tok_str = tokenizer.decode([tid])
        token_rows.append({
            "token_idx": i,
            "char_start": offset,            # position in raw_output (to map tokens to reference fields)
            "token": tok_str,
            "token_id": tid,
            "logprob": round(lp[tid].item(), 5),
            "entropy": round(-(lp.exp() * lp).nan_to_num().sum().item(), 5),
            "top_alternatives": [
                {"token": tokenizer.decode([j]), "logprob": round(v, 5)}
                for v, j in zip(top_lp.tolist(), top_ids.tolist())
            ],
        })
    raw_output = tokenizer.decode(gen_ids, skip_special_tokens=True)
    del out
    if DEVICE == "cuda":
        torch.cuda.empty_cache()
    return rendered, raw_output, finish_reason, token_rows, elapsed, len(gen_ids), logits_finite

# %% [markdown]
# ## Run the design (resumable)

# %%
def load_done_ids(path):
    done = set()
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    done.add(json.loads(line)["run_id"])
                except Exception:
                    pass
    return done

def make_plan():
    plan = []
    for topic_id, domain, popularity, topic in TOPICS:
        for prompt_id, template in PROMPTS.items():
            for t in TEMPERATURES:
                n = 1 if t == 0 else N_SAMPLES
                cell_id = f"{topic_id}_{prompt_id}_{MODEL_KEY}_T{t}"
                for s in range(n):
                    plan.append(dict(
                        run_id=f"{cell_id}_s{s:02d}", cell_id=cell_id, sample_idx=s,
                        topic_id=topic_id, domain=domain, popularity=popularity, topic=topic,
                        prompt_template_id=prompt_id, prompt_text=template.format(topic=topic),
                        temperature=t, seed=BASE_SEED + s,
                    ))
    return plan

def run_plan(tokenizer, model, plan):
    done = load_done_ids(RUNS_PATH)
    todo = [p for p in plan if p["run_id"] not in done]
    print(f"{len(plan)} runs in plan, {len(done)} already saved, {len(todo)} to do")
    t_start = time.time()
    for k, p in enumerate(todo, 1):
        if (time.time() - t_start) / 3600 > MAX_HOURS:
            print("Time budget reached - stopping cleanly. Run the notebook again to continue.")
            break
        rendered, raw, finish, token_rows, elapsed, n_tok, finite = generate_one(
            tokenizer, model, p["prompt_text"], p["temperature"], p["seed"])
        run = {
            "run_id": p["run_id"], "cell_id": p["cell_id"], "sample_idx": p["sample_idx"],
            "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "provider": "local", "model_id": MODEL_ID, "model_revision": MODEL_SHA,
            "interface": "transformers", "dtype": str(DTYPE).replace("torch.", ""),
            "device": f"{DEVICE} {GPU_NAME}".strip(),
            "transformers_version": transformers.__version__, "torch_version": torch.__version__,
            "domain": p["domain"], "popularity": p["popularity"], "popularity_metric": None,
            "topic_id": p["topic_id"], "topic": p["topic"],
            "prompt_template_id": p["prompt_template_id"],
            "counterfactual_variant": COUNTERFACTUAL_VARIANT.get(p["prompt_template_id"], ""),
            "prompt_language": "en",
            "system_prompt": SYSTEM_PROMPT if SYSTEM_PROMPT is not None else "<template default>",
            "prompt_text": p["prompt_text"], "rendered_prompt": rendered,
            "enable_thinking": ENABLE_THINKING,
            "decoding": "greedy" if p["temperature"] == 0 else "sampling",
            "temperature": p["temperature"],
            "top_p": None if p["temperature"] == 0 else TOP_P,
            "seed": p["seed"], "max_tokens": MAX_NEW_TOKENS, "web_search": False,
            "reasoning_setting": "thinking_on" if ENABLE_THINKING else "thinking_off",
            "raw_output": raw, "finish_reason": finish, "n_generated_tokens": n_tok,
            "generation_seconds": round(elapsed, 2), "logits_finite": finite,
            "logprobs_available": True, "notes": "" if finite else "NaN/inf in logits (fp16 overflow?)",
        }
        # logprobs first, then the run line: a run counts as done only when both are written
        with open(LOGPROBS_PATH, "a", encoding="utf-8") as f:
            for r in token_rows:
                f.write(json.dumps({"run_id": p["run_id"], "ref_id": "", "ref_field": "", **r},
                                   ensure_ascii=False) + "\n")
        with open(RUNS_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(run, ensure_ascii=False) + "\n")
        print(f"[{k}/{len(todo)}] {p['run_id']}  {n_tok} tok  {elapsed:.0f}s  {finish}"
              + ("" if finite else "  !! NaN/inf"))

# %%
plan = make_plan()
run_plan(tokenizer, model, plan)

# %% [markdown]
# ## Quick look at the results

# %%
import pandas as pd
runs = pd.read_json(RUNS_PATH, lines=True)
print(runs[["run_id", "n_generated_tokens", "finish_reason", "generation_seconds", "logits_finite"]])
print("runs with NaN/inf logits:", (~runs["logits_finite"].fillna(True).astype(bool)).sum())
print(runs.iloc[0]["raw_output"])
