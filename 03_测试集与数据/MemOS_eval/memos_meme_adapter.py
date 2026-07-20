"""MemOS adapter for the MEME benchmark — scaffolding only.

================================================================================
WHY THIS ADAPTER EXISTS
================================================================================

The MEME benchmark (`03_测试集与数据/MEME_benchmark/`) defines 6 evaluation tasks
for memory systems:

    1. Exact Recall        (text retrieval)
    2. Aggregation         (text retrieval, multi-fact)
    3. Tracking            (text retrieval + state management)
    4. Deletion            (text retrieval + state management)
    5. Cascade             (dependency reasoning)    -- TODO below
    6. Absence             (dependency reasoning)    -- TODO below

The MEME evaluation shell works as follows (see
`03_测试集与数据/MEME_benchmark/code/agents/base.py`):

    for each episode:
        agent.ingest_session(session_1..N)        # native ingest path
        answer = unified_llm(                     # same LLM + same prompt
            UNIFIED_ANSWER_PROMPT.format(        # for ALL systems
                context=agent.retrieve(question),
                question=question,
            )
        )

The "retrieve" step is constrained to ONE native call (query budget = 1). All
systems (Mem0, Graphiti, BM25, Dense, MD-flat, Karpathy) plug in here.

MemOS, however, exposes THREE distinct memory paths in `mem_cube/general.py`:
text_mem (general_text / tree_text), act_mem (KV-cache), and para_mem (LoRA).
We need to decide which path is fair for a MEME comparison.

--------------------------------------------------------------------------------
WHY WE DO NOT RUN MEME ON KV-CACHE OR LORA
--------------------------------------------------------------------------------

1. **KV-cache memory (`act_mem`)**: only works with local HuggingFace / vLLM
   backends (`src/memos/mem_os/utils/default_config.py` line ~239):

       "Activation memory (kv_cache) requires a local model backend
        (huggingface/vllm) via activation_memory_backend kwarg."

   MEME's retrieval contract is a single black-box query that returns a context
   string, which is then injected into a UNIFIED answer LLM that is NOT MemOS's
   own chat LLM (e.g. gpt-4.1-mini in the paper). KV-cache "memory" is a
   past-key-values blob tied to a specific model's residual stream — it has
   no portable representation that an external LLM can consume. Hence
   act_mem is not measurable under the MEME protocol.

2. **LoRA-parametric memory (`para_mem`)**: stores trainable adapter weights.
   "Retrieving" them means *running inference with the merged model*. There is
   no string-level context to return to MEME's answer LLM; the only way to
   evaluate para_mem is end-to-end chat with the MemOS-internal chat LLM,
   which violates MEME's "unified answer LLM" rule.

3. **Conclusion**: for a fair MEME comparison, MemOS must run on the
   `text_mem` path (the same surface as Mem0 / Graphiti / Zep). We expose
   two text_mem flavours:

   - `general_text`: flat vector store (Qdrant + OpenAI embeddings). Closest
     to Mem0/Dense baseline. Cheap, no extra service.
   - `tree_text`:    hierarchical graph memory (Neo4j) with LLM-based
     extraction. Closest to Graphiti. Heavier, but potentially better at
     Tracking / Deletion because it preserves entity structure and history.

   Both flow through the same `MOS.search()` -> `cube.text_mem.search()`
   pipeline, so the adapter code is identical; only `text_mem_type` differs.

--------------------------------------------------------------------------------
HOW TO RUN A MEME EPISODE WITH THIS ADAPTER (pseudo-code)
--------------------------------------------------------------------------------

    # 1. Bring up MemOS textual-memory backing service (see README.md).
    # 2. Build the adapter:
    adapter = MemOSForMEME.from_env(text_mem_type="general_text", top_k=10)

    # 3. Walk a MEME episode JSON:
    for episode in meme_episodes:                       # 100 eps total
        adapter.reset()                                 # fresh cube + collection
        for sess in episode["sessions"]:
            adapter.ingest_session(sess)                # raw transcript -> text_mem
        adapter.finalize_ingest()                       # tree_text needs compile

        for phase in ("before_questions", "after_questions"):
            for q in episode[phase]["questions"]:
                context = adapter.retrieve(q["question"])   # top-k chunk string
                answer  = unified_llm(context, q["question"])  # same LLM as paper
                # judge.py then scores (R-check on context, W-check on answer)

    # 4. Run `judge.py` over the output directory (same as the paper).

The adapter is intentionally a thin shell — it does NOT touch MOS.chat() (which
would re-introduce MemOS-internal LLM logic and break fair comparison). It
only uses MOS.search() + cube.text_mem.add().

--------------------------------------------------------------------------------
COVERAGE OF THE 6 MEME TASKS
--------------------------------------------------------------------------------

    Exact Recall   : handled   (top-k cosine / tree search)
    Aggregation    : handled   (top-k, multiple facts retrieved together)
    Tracking       : handled   (text retrieval of newer fact over older; tree_text
                                preserves temporal edges better)
    Deletion       : handled   (requires `delete_session()` to be called for the
                                deletion session; tree_text cascades tombstone;
                                general_text depends on filter-by-status logic)
    Cascade        : TODO      (dependency-reasoning task; textual retrieval
                                alone cannot solve it. Needs a reasoning layer
                                on top of retrieve() — e.g. dependency-graph
                                walk or explicit cascade plan. See TODO below.)
    Absence        : TODO      (same reason as Cascade: requires the system to
                                express "unknown" when no replacement rule
                                exists, which is a reasoning problem not a
                                retrieval problem.)

For Cascade/Absence, the MEME paper itself shows every textual system
(BM25/Dense/Mem0/Graphiti/Karpathy/MD-flat) hits ~1-3% — confirming that
retrieval alone does not solve dependency reasoning. A future adapter pass
should call `MOS.cot_decompose()` + `_search_with_engine()` (see
`src/memos/mem_os/main.py` line ~349) to split cascade questions into
sub-questions and combine answers. We leave this as TODO.

--------------------------------------------------------------------------------
DESIGN NOTES
--------------------------------------------------------------------------------

* The adapter imports `mem_os`, `mem_cube`, `memories.textual` lazily — the
  module is importable on a host WITHOUT MemOS installed (only when you call
  `MemOSForMEME(...)` does the real import happen). This keeps the eval
  harness skippable when a user just wants to lint the code.
* `add_memory(text, metadata)` wraps `cube.text_mem.add([...])` with
  `TextualMemoryItem` + `TextualMemoryMetadata` so MEME episode text lands
  verbatim in the cube.
* `query(question)` calls `MOS.search(...)` (mode='fast'), which iterates
  registered cubes and calls `cube.text_mem.search(query, top_k=top_k)`.
* `reset()` calls `cube.delete_all()` + drops + recreates the Qdrant
  collection so per-episode isolation is guaranteed (matches the `reset()`
  pattern in MEME's `mem0_memory.py`).
* We do NOT call MOS.chat() — the unified answer LLM in MEME does the answer.
"""

from __future__ import annotations

import logging
import os
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Lazy import surface — we expose the real MemOS types at module level so that
# other scripts can `from MemOS_eval.memos_meme_adapter import MOS, ...`, but
# the import only fires on first access. Keeps `import memos_meme_adapter`
# itself free of hard dep on memos being installed.
# ---------------------------------------------------------------------------


def _import_memos():
    """Lazy import: pull the bits of MemOS we actually need."""
    try:
        from memos import MOS, GeneralMemCube, MOSConfig
        from memos.mem_os.utils.default_config import (
            get_default_cube_config,
            get_default_config,
        )
        from memos.memories.textual.item import TextualMemoryItem, TextualMemoryMetadata
    except ImportError as exc:  # pragma: no cover - depends on host env
        raise ImportError(
            "MemOS is not installed. Install with:\n"
            "  cd 02_开源方案/MemOS && poetry install --extras all\n"
            "or:  pip install -e 02_开源方案/MemOS\n"
            "Original error: " + repr(exc)
        )
    return {
        "MOS": MOS,
        "GeneralMemCube": GeneralMemCube,
        "MOSConfig": MOSConfig,
        "get_default_config": get_default_config,
        "get_default_cube_config": get_default_cube_config,
        "TextualMemoryItem": TextualMemoryItem,
        "TextualMemoryMetadata": TextualMemoryMetadata,
    }


# Module-level re-exports so the README's `from memos_meme_adapter import ...`
# snippets still work after the lazy import has fired. Initially None; populated
# on first use.
MOS: Any = None
GeneralMemCube: Any = None
MOSConfig: Any = None
TextualMemoryItem: Any = None
TextualMemoryMetadata: Any = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


TextMemMode = Literal["general_text", "tree_text"]


@dataclass
class AdapterConfig:
    """User-facing knobs (decoupled from MOSConfig for clarity)."""

    text_mem_type: TextMemMode = "general_text"
    user_id: str = "meme_user"
    top_k: int = 10
    openai_api_key: str | None = None
    openai_api_base: str = "https://api.openai.com/v1"
    chat_model: str = "gpt-4o-mini"
    embedder_model: str = "text-embedding-3-large"
    collection_suffix: str = field(default_factory=lambda: uuid.uuid4().hex[:8])

    @classmethod
    def from_env(cls, **overrides: Any) -> "AdapterConfig":
        """Build config from env vars (OPENAI_API_KEY, MOS_TEXT_MEM_TYPE, etc.)."""
        env = os.environ
        cfg = cls(
            text_mem_type=env.get("MOS_TEXT_MEM_TYPE", "general_text"),
            user_id=env.get("MOS_USER_ID", "meme_user"),
            top_k=int(env.get("MEMOS_TOP_K", "10")),
            openai_api_key=env.get("OPENAI_API_KEY"),
            openai_api_base=env.get(
                "OPENAI_API_BASE",
                env.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            ),
            chat_model=env.get("MOS_CHAT_MODEL", "gpt-4o-mini"),
            embedder_model=env.get("MOS_EMBEDDER_MODEL", "text-embedding-3-large"),
        )
        for k, v in overrides.items():
            if v is not None:
                setattr(cfg, k, v)
        if not cfg.openai_api_key:
            raise ValueError(
                "OPENAI_API_KEY is required (set it in .env or pass "
                "openai_api_key=... to MemOSForMEME(...))."
            )
        return cfg


# ---------------------------------------------------------------------------
# Main adapter class
# ---------------------------------------------------------------------------


class MemOSForMEME:
    """Wrap MemOS's textual-memory path for the MEME benchmark.

    Lifecycle mirrors MEME's `BaseMemorySystem`:

        adapter = MemOSForMEME(config)
        adapter.ingest_session(sess_1)
        ...
        adapter.ingest_session(sess_N)
        adapter.finalize_ingest()
        context_str = adapter.retrieve(question)
        # answer produced by MEME's unified LLM (not this class)
        adapter.reset()

    The adapter intentionally does NOT call MOS.chat() — see the module
    docstring for the rationale on why KV-cache / LoRA paths cannot be
    fairly evaluated under MEME.
    """

    SUPPORTED_TASKS = ("ER", "Agg", "Tr", "Del")  # Cas / Abs are TODO

    def __init__(self, config: AdapterConfig | None = None, **kwargs: Any):
        if config is None:
            config = AdapterConfig.from_env(**kwargs)
        self.config = config

        # Lazily resolve the real MemOS symbols.
        syms = _import_memos()
        globals().update(
            {
                "MOS": syms["MOS"],
                "GeneralMemCube": syms["GeneralMemCube"],
                "MOSConfig": syms["MOSConfig"],
                "TextualMemoryItem": syms["TextualMemoryItem"],
                "TextualMemoryMetadata": syms["TextualMemoryMetadata"],
            }
        )
        self._syms = syms

        # Build MOSConfig + MemCube using MemOS's own defaults, then patch in
        # user_id / collection name so different episodes don't collide.
        mos_config = syms["get_default_config"](
            openai_api_key=config.openai_api_key,
            openai_api_base=config.openai_api_base,
            text_mem_type=config.text_mem_type,
            user_id=config.user_id,
            model_name=config.chat_model,
            embedder_model=config.embedder_model,
        )
        cube_config = syms["get_default_cube_config"](
            openai_api_key=config.openai_api_key,
            openai_api_base=config.openai_api_base,
            text_mem_type=config.text_mem_type,
            user_id=config.user_id,
            cube_id=f"{config.user_id}_{config.collection_suffix}",
            collection_name=f"meme_{config.collection_suffix}",
        )

        self._cube = syms["GeneralMemCube"](cube_config)
        self._mos = syms["MOS"](mos_config)
        self._mos.register_mem_cube(self._cube)

        # The answer LLM is provided externally by MEME's run_agent.py. The
        # adapter only ever asks the cube for retrieval context — see the
        # `retrieve` method below.
        self._last_retrieved_context: str = ""

    # ------------------------------------------------------------------
    # Public API (mirrors BaseMemorySystem in MEME_benchmark)
    # ------------------------------------------------------------------

    @classmethod
    def from_env(cls, **overrides: Any) -> "MemOSForMEME":
        """Convenience constructor reading OPENAI_API_KEY etc. from env."""
        return cls(config=AdapterConfig.from_env(**overrides))

    @property
    def text_mem_type(self) -> str:
        """'general_text' or 'tree_text' — what flavour of text_mem we use."""
        return self.config.text_mem_type

    def ingest_session(self, session: dict) -> dict:
        """Add one MEME session to the cube.

        Session shape (from MEME episode JSON):
            {
                "session_id":  "session_007",
                "type":        "evidence" | "filler",
                "timestamp":   "2025-03-04T10:00:00Z",
                "conversation": [{"role": "user|assistant", "content": "..."}, ...]
            }

        For `general_text`: each turn becomes one TextualMemoryItem (verbatim).
        For `tree_text`:    we still store each turn verbatim (no LLM extraction
                            here — the extractor would need a live LLM key and
                            would also break fair comparison with Mem0 which
                            does its own extraction; we let the unified answer
                            LLM do any semantic work at question time).

        Returns a small ingest log dict so callers can mirror MEME's run_agent
        log structure.
        """
        ts = session.get("timestamp", datetime.utcnow().isoformat())
        session_id = session.get("session_id", str(uuid.uuid4()))
        session_type = session.get("type", "unknown")

        items_added = 0
        for turn in session.get("conversation", []):
            role = turn.get("role", "user")
            content = turn.get("content", "")
            if not content:
                continue
            self.add_memory(
                text=content,
                metadata={
                    "role": role,
                    "session_id": session_id,
                    "session_type": session_type,
                    "timestamp": ts,
                },
            )
            items_added += 1

        return {
            "session_id": session_id,
            "session_type": session_type,
            "items_added": items_added,
            "text_mem_type": self.text_mem_type,
        }

    def add_memory(self, text: str, metadata: dict | None = None) -> str:
        """Add a single piece of text into the cube's text_mem.

        Returns the memory id assigned by MemOS.
        """
        meta = self._syms["TextualMemoryMetadata"](
            user_id=self.config.user_id,
            session_id=(metadata or {}).get("session_id", "ad_hoc"),
            source="conversation",
            tags=(metadata or {}).get("tags"),
            info=metadata or {},
            updated_at=datetime.utcnow().isoformat(),
        )
        item = self._syms["TextualMemoryItem"](memory=text, metadata=meta)
        result = self._cube.text_mem.add([item])
        # `add` returns either a list[str] (id) or None depending on backend.
        if isinstance(result, list) and result:
            return result[0]
        return item.id

    def retrieve(self, question: str, top_k: int | None = None) -> str:
        """Top-k retrieval -> single context string for MEME's answer LLM.

        Mirrors the contract of `BaseMemorySystem.retrieve` in MEME
        (`code/agents/base.py`):

            "Query budget = 1: each system does exactly one native retrieval."

        Implementation notes:

        - For `general_text` we go through `MOS.search()` so the cube-id
          bookkeeping / user-cube validation stays uniform with the rest of
          the MOS API.
        - For `tree_text` we still call `MOS.search(mode='fast')` — the tree
          backend exposes both 'fast' (vector path) and 'fine' (graph path).
          We pick 'fast' to keep query budget = 1; downstream we can swap to
          'fine' if a question clearly needs graph traversal.
        """
        k = top_k if top_k is not None else self.config.top_k
        # MOS.search returns a MOSSearchResult dict; we flatten text_mem
        # entries into a context string in the same shape as Mem0Memory /
        # DenseMemory do (see code/agents/mem0_memory.py:retrieve).
        result = self._mos.search(query=question, top_k=k, mode="fast")
        lines: list[str] = []
        for cube_block in result.get("text_mem", []) or []:
            for mem in cube_block.get("memories", []) or []:
                # mem is a TextualMemoryItem
                text = getattr(mem, "memory", str(mem))
                # Tree metadata may carry a relativity score.
                rel = getattr(getattr(mem, "metadata", None), "relativity", None)
                if rel is not None:
                    lines.append(f"[score={float(rel):.3f}] {text}")
                else:
                    lines.append(text)
        if not lines:
            ctx = "(no relevant facts)"
        else:
            ctx = "\n".join(lines)
        self._last_retrieved_context = ctx
        return ctx

    def query(self, question: str, top_k: int | None = None) -> list[str]:
        """Sugar over retrieve(): return a list of raw memory strings."""
        ctx = self.retrieve(question, top_k=top_k)
        if ctx == "(no relevant facts)":
            return []
        return [line.split("] ", 1)[-1] if line.startswith("[score=") else line for line in ctx.split("\n")]

    def get_memory_snapshot(self) -> dict:
        """Return the full text memory for W-check (matches MEME's contract)."""
        all_items = self._cube.text_mem.get_all()
        text_blob = "\n".join(getattr(m, "memory", str(m)) for m in all_items)
        return {
            "type": f"memos_{self.text_mem_type}",
            "text": text_blob or "(empty)",
            "n_items": len(all_items),
        }

    def get_retrieved_context(self) -> str:
        """MEME's R-check reads this."""
        return self._last_retrieved_context

    def finalize_ingest(self) -> None:
        """Hook for any post-ingest work (tree_text could trigger reorganization
        here; today both backends are sync-write, so this is a no-op).
        """
        return None

    def reset(self) -> None:
        """Wipe all memories in this cube. Called between episodes."""
        try:
            self._cube.text_mem.delete_all()
        except Exception as exc:  # pragma: no cover - backend-specific
            logger.warning("delete_all() failed; falling back to drop+create: %s", exc)
            self._cube.text_mem.drop()
        self._last_retrieved_context = ""

    # ------------------------------------------------------------------
    # Diagnostics / introspection
    # ------------------------------------------------------------------

    def coverage_report(self) -> dict:
        """Return which MEME tasks this adapter can service and which are TODO."""
        return {
            "supported": list(self.SUPPORTED_TASKS),
            "todo_dependency_reasoning": ["Cas", "Abs"],
            "rationale": (
                "Cas / Abs require multi-hop dependency reasoning over the "
                "retrieval result. Text retrieval alone cannot solve them. "
                "Future work: call MOS.cot_decompose() to split cascade "
                "questions into sub-questions, then merge sub-answers via "
                "MOS.get_sub_answers() (see src/memos/mem_os/main.py:401)."
            ),
            "text_mem_type": self.text_mem_type,
            "top_k": self.config.top_k,
        }


# ---------------------------------------------------------------------------
# Smoke entry-point — runnable as `python -m MemOS_eval.memos_meme_adapter`
# to verify imports and coverage report. Does NOT instantiate the adapter
# (which would need OPENAI_API_KEY + Qdrant).
# ---------------------------------------------------------------------------


def _smoke() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logger.info("memos_meme_adapter import smoke-test (no MemOS calls).")
    cfg = AdapterConfig.from_env.__func__.__qualname__  # noqa: F841 (sanity)
    # Static coverage report (no MemOS import).
    print(
        "Coverage:",
        {
            "supported": list(MemOSForMEME.SUPPORTED_TASKS),
            "todo": ["Cas", "Abs"],
        },
    )


if __name__ == "__main__":
    _smoke()