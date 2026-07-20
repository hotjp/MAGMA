# MemOS for MEME — Evaluation Scaffold

This directory contains a thin adapter that plugs **MemOS** into the
[MEME benchmark](../MEME_benchmark/) for fair comparison against Mem0,
Graphiti, BM25, Dense, MD-flat, and Karpathy.

> Status: **scaffold only** (not a full run). The code imports cleanly even
> on a host where MemOS is not installed; instantiating the adapter requires
> a real LLM API key + Qdrant (or Neo4j for `tree_text`).

## What's here

| File | Purpose |
|------|---------|
| `memos_meme_adapter.py` | `MemOSForMEME` class — wraps `MOS` + `GeneralMemCube` + `text_mem` so MEME's `BaseMemorySystem` interface can call `ingest_session()` / `retrieve()` / `get_memory_snapshot()` / `reset()`. |
| `README.md` | This file. |

## 1. Install MemOS

MemOS lives at `02_开源方案/MemOS/`. Two install paths:

```bash
# Option A: full extras (recommended for MEME)
cd 02_开源方案/MemOS
poetry install --extras all

# Option B: Makefile wrapper (uses poetry under the hood)
make install

# Option C: pip editable (lightest)
pip install -e 02_开源方案/MemOS
```

`tree_text` mode additionally needs a running Neo4j instance (the MEME
docker-compose already provides one). For `general_text` only, you need
a Qdrant instance — easiest is:

```bash
docker run -d --name qdrant_meme -p 6333:6333 qdrant/qdrant:latest
```

## 2. Configure environment

MemOS reads `OPENAI_API_KEY` (and optionally `OPENAI_API_BASE` /
`OPENAI_BASE_URL`) plus several `MOS_*` knobs. Create a `.env` somewhere
or `export` them:

```bash
# Required
export OPENAI_API_KEY="sk-..."

# Optional
export OPENAI_API_BASE="https://api.openai.com/v1"
export MOS_CHAT_MODEL="gpt-4o-mini"            # LLM used by MemReader extraction
export MOS_EMBEDDER_MODEL="text-embedding-3-large"
export MOS_TEXT_MEM_TYPE="general_text"        # or "tree_text"
export MEMOS_TOP_K="10"                        # retrieval depth per query

# tree_text only
export NEO4J_URI="bolt://localhost:7687"
export NEO4J_USER="neo4j"
export NEO4J_PASSWORD="12345678"
```

The adapter auto-loads these via `MemOSForMEME.from_env()`. You can also
override per-instance:

```python
from MemOS_eval.memos_meme_adapter import MemOSForMEME, AdapterConfig
adapter = MemOSForMEME(
    AdapterConfig(
        text_mem_type="general_text",   # or "tree_text"
        top_k=10,
        openai_api_key="sk-...",
    )
)
```

## 3. Run MEME on the adapter

Pseudocode for plugging this adapter into MEME's existing
`code/eval/run_agent.py` orchestrator (we do NOT ship a fork — keep MEME
unmodified; just subclass `BaseMemorySystem` in a new file under MEME's
`agents/` directory if you want to invoke `run_agent.py` directly):

```python
import json
from pathlib import Path
from openai import OpenAI

from MemOS_eval.memos_meme_adapter import MemOSForMEME
from agents.base import UNIFIED_ANSWER_PROMPT  # from MEME_benchmark

answer_client = OpenAI()
answer_model   = "gpt-4.1-mini"

adapter = MemOSForMEME.from_env(text_mem_type="general_text", top_k=10)

for ep_path in sorted(Path("MEME_benchmark/code/data/filler32k_pl").glob("episode_*.json")):
    ep = json.loads(ep_path.read_text())
    adapter.reset()

    # Phase 1: ingest up to before-questions.
    before_pos = ep["before_questions"]["position_after_session"] + 1
    for sess in ep["sessions"][:before_pos]:
        adapter.ingest_session(sess)
    adapter.finalize_ingest()

    # Phase 2: before-questions.
    for q in ep["before_questions"]["questions"]:
        ctx = adapter.retrieve(q["question"])
        ans = answer_client.chat.completions.create(
            model=answer_model,
            messages=[{"role": "user", "content": UNIFIED_ANSWER_PROMPT.format(
                context=ctx, question=q["question"])}],
            temperature=0, max_tokens=500,
        ).choices[0].message.content.strip()
        # record {q, ctx, ans} for judge.py

    # Phase 3: ingest the rest.
    after_pos = ep["after_questions"]["position_after_session"] + 1
    for sess in ep["sessions"][before_pos:after_pos]:
        adapter.ingest_session(sess)
    adapter.finalize_ingest()

    # Phase 4: after-questions (same loop as Phase 2).

# Then run MEME's judge.py over the output directory exactly as for any
# other system. The judge is system-agnostic — it only needs
# `agent_answer` + `retrieved_context` + `gold_facts`.
```

## 4. Expected output

For each MEME task, MEME's `judge.py` produces:

- **R-check (Recall)** — fraction of gold facts present in
  `retrieved_context`. This measures retrieval quality.
- **W-check (Wanda)** — fraction of questions whose `agent_answer` exactly
  matches `gold_answer`. This measures end-to-end retrieval + answer-LLM
  composition.

Reference numbers to expect (text-only retrieval, from the MEME paper):
text-retrieval systems cluster at ~85-90% (ER), ~70-75% (Agg),
~60-68% (Tr), ~5-12% (Del), ~2-4% (Cas), ~1% (Abs).

**MemOS-specific expectations**:

| text_mem_type | Why try it |
|---------------|-----------|
| `general_text` | Closest to Mem0/Dense baseline. Should cluster around the same numbers as Dense. Useful as a control to confirm the adapter is wired correctly. |
| `tree_text`   | Adds Neo4j-backed entity graph + history edges. Theoretically should improve Tracking / Deletion (history traversal is native) but probably still flat on Cascade / Absence (those are reasoning problems). |

## 5. Task coverage in the adapter

| MEME tag | Task               | Status |
|----------|--------------------|--------|
| `ER`     | Exact Recall       | handled |
| `Agg`    | Aggregation        | handled |
| `Tr`     | Tracking           | handled |
| `Del`    | Deletion           | handled |
| `Cas`    | Cascade            | **TODO** — see below |
| `Abs`    | Absence            | **TODO** — see below |

### Why Cascade and Absence are TODO

These two tasks are explicitly **dependency-reasoning** problems (see
`04_对比分析/MEME_6任务_方案对比表.md`). The MEME paper shows that every
text-retrieval system (BM25/Dense/Mem0/Graphiti/Karpathy/MD-flat) scores
**1-3%** on them — proving retrieval alone cannot solve them.

To handle Cas/Abs on MemOS, the next iteration should:

1. Call `MOS.cot_decompose(question)` (see
   `src/memos/mem_os/main.py:349`) to split the cascade question into
   sub-questions.
2. For each sub-question, call `MOS.get_sub_answers()` (see
   `src/memos/mem_os/main.py:401`) which already runs per-sub-question
   retrieval + LLM answer.
3. Synthesize a final answer across the sub-answers.

This still depends on the cascade / absence rule being encoded in the
memory graph (a separate problem from the adapter itself). Even with
that, expect Cascade to top out around 10-15% on `tree_text` — well
below FluxMem's 41% (which is the current SOTA and uses an explicitly
designed heterogeneous temporal graph).

### Why not KV-cache or LoRA?

- `act_mem` (KV-cache) only works with local HuggingFace/vLLM backends and
  produces past-key-values tensors — there's no portable string context
  to hand to MEME's unified answer LLM.
- `para_mem` (LoRA) stores trainable adapter weights; "retrieval" means
  running inference with the merged model, again violating MEME's
  "retrieve → unified LLM" contract.

Both paths are intentionally not wrapped by this adapter. See the
module docstring in `memos_meme_adapter.py` for the long-form rationale.

## 6. Quick smoke test (no LLM needed)

```bash
python -c "
import ast
ast.parse(open('memos_meme_adapter.py').read())
print('syntax ok')
"

# Or run the module's built-in smoke entry:
python -m MemOS_eval.memos_meme_adapter
# => Coverage: {'supported': ['ER', 'Agg', 'Tr', 'Del'], 'todo': ['Cas', 'Abs']}
```

To smoke-test with real MemOS loaded (needs the package installed):

```bash
cd /Users/king/Kcode/记忆调研
PYTHONPATH=02_开源方案/MemOS/src:03_测试集与数据 \
python -c "
from MemOS_eval.memos_meme_adapter import MemOSForMEME, _import_memos
syms = _import_memos()
print('memos imports ok:', syms['MOS'].__name__, syms['GeneralMemCube'].__name__)
print('coverage:', MemOSForMEME(['x','y','z'][0]).SUPPORTED_TASKS)
"
```

> Note: instantiating `MemOSForMEME(...)` itself needs `OPENAI_API_KEY`
> set and Qdrant reachable — that part is the actual run, which this
> scaffold intentionally does NOT execute.

## 7. Next steps for the user

1. **Pick text_mem_type**: start with `general_text` (cheapest, closest
   to Mem0) to validate the adapter end-to-end; then try `tree_text`
   for the Tracking / Deletion comparison.
2. **Run on a single episode first**: don't parallelize until you've
   confirmed ingest + retrieve + reset work for `episode_001.json`.
3. **Bring up Qdrant (or Neo4j)**: see section 1.
4. **Plug into MEME's run_agent.py**: subclass
   `BaseMemorySystem` in MEME's `agents/` directory and import
   `MemOSForMEME` from this module. Don't modify MEME itself.
5. **Judge with MEME's judge.py**: same as for any other system — the
   judge is system-agnostic.
6. **(TODO) Cascade / Absence**: implement the CoT-decompose path
   described in section 5 and benchmark against FluxMem / H-MEM.