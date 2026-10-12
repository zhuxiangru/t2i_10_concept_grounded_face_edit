"""task_context_registry — read/write registry + auto-extend on unseen ID.

Registry file: rubric_learning_v6/tools/task_context_registry.json
Schema per entry:
  {
    description: str,
    strictness: "STRICT" | "MEDIUM" | "LOOSE",
    authorization_sources: [str, ...],
    default_when_ambiguous: "M" | "P" | "F",
    strictness_block: str,   # 2-3 sentence guidance injected into Classifier prompt
    created_by: "human" | "auto",
    created_at: ISO date
  }

Public API:
  get_task_rules(task_id) -> dict          # loads, auto-extends if missing
  register_task(task_id, entry, by="human")
  list_tasks() -> [str, ...]

Auto-extend uses the configured legacy-DP evidence engine (currently
gpt-6-astra) for a text-only call. On failure, raises so caller can
fall back to precision_edit.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

REGISTRY_PATH = Path(__file__).parent / "task_context_registry.json"
DEFAULT_TASK = "precision_edit"

_lock = threading.Lock()


def _load() -> Dict:
    if not REGISTRY_PATH.exists():
        return {}
    with REGISTRY_PATH.open() as f:
        return json.load(f)


def _save(reg: Dict) -> None:
    tmp = REGISTRY_PATH.with_suffix(".json.tmp")
    with tmp.open("w") as f:
        json.dump(reg, f, ensure_ascii=False, indent=2)
    tmp.replace(REGISTRY_PATH)


def list_tasks() -> List[str]:
    return list(_load().keys())


def register_task(task_id: str, entry: Dict, by: str = "human") -> None:
    """Insert or overwrite a task entry."""
    with _lock:
        reg = _load()
        entry = dict(entry)
        entry.setdefault("created_by", by)
        entry.setdefault("created_at", datetime.utcnow().date().isoformat())
        reg[task_id] = entry
        _save(reg)


def get_task_rules(task_id: str, allow_autogen: bool = True) -> Dict:
    """Return rules dict for task_id.

    Double-check lock: fast path reads registry without lock; slow path
    re-loads inside the lock so concurrent workers (CASE_WORKERS=3) don't
    autogen the same task_id twice.

    If unknown and allow_autogen=True, call LLM to synthesize new entry,
    persist it, and return. If autogen fails or disabled, raise KeyError
    so caller can decide (fallback to precision_edit typical).
    """
    reg = _load()
    if task_id in reg:
        return reg[task_id]
    if not allow_autogen:
        raise KeyError(f"task_context '{task_id}' not registered")
    with _lock:
        reg = _load()
        if task_id in reg:
            return reg[task_id]
        entry = _autogen_entry(task_id, reg)
        entry = dict(entry)
        entry.setdefault("created_by", "auto")
        entry.setdefault("created_at", datetime.utcnow().date().isoformat())
        reg[task_id] = entry
        _save(reg)
        return entry


# --- Auto-generation via LLM ---------------------------------------------

_AUTOGEN_PROMPT = """You are extending the task_context_registry for an
image-edit evaluation pipeline. Given a new task_context_id "{task_id}",
produce a JSON entry with:
  - description: what this task type is about (1-2 sentences)
  - strictness: STRICT | MEDIUM | LOOSE
  - authorization_sources: subset of
      ["explicit_instruction",
       "inferable_from_instruction",
       "ambient_scene_defaults",
       "genre_conventions"]
  - default_when_ambiguous: "M" | "P" | "F" (usually P)
  - strictness_block: 2-3 sentence guidance for the classifier prompt
    describing what qualifies as F under this task context.

Registered entries so far (for reference):
{existing}

Output ONLY the new entry JSON, no wrapper, no explanation."""


def _autogen_entry(task_id: str, existing: Dict) -> Dict:
    """Call the configured evidence engine to synthesize a task_context entry.

    Depends on llm_client.call_llm_refine (same client used by
    instruction_scope_parser).
    """
    from .llm_client.llm_client import call_llm_refine  # lazy import

    def _validate(json_obj=None, **_kwargs):
        obj = json_obj
        if not isinstance(obj, dict):
            return False, None, "not a dict"
        required = {"description", "strictness", "authorization_sources",
                    "default_when_ambiguous", "strictness_block"}
        missing = required - set(obj.keys())
        if missing:
            return False, None, f"Missing fields: {missing}"
        if obj["strictness"] not in ("STRICT", "MEDIUM", "LOOSE"):
            return False, None, "strictness must be STRICT/MEDIUM/LOOSE"
        if obj["default_when_ambiguous"] not in ("M", "P", "F"):
            return False, None, "default_when_ambiguous must be M/P/F"
        return True, obj, None

    prompt = _AUTOGEN_PROMPT.format(
        task_id=task_id,
        existing=json.dumps(existing, ensure_ascii=False, indent=2),
    )
    entry = call_llm_refine(
        prompt=prompt,
        post_verification_func=_validate,
        max_web_retries=5,
        max_parse_retries=3,
    )
    return entry
