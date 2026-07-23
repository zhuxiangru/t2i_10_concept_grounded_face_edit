# encoding=utf-8
"""Surface suspect scorings from a scored JSONL file — to triage prompt issues
without having to read all records.

Heuristics:
  H1: score=5 but no named_entity AND no factual_concept     (likely over-rated)
  H2: score=0 but >=5 entities                               (under-rated?)
  H3: score>=4 but instruction <= 8 words                    (suspicious)
  H4: needs_image_to_judge=true but instruction has named_entity flag
      (image probably not actually needed — knowledge is in text)
  H5: score=null AND instruction is text-rich (>=15 words) AND no obvious image-deictic word
      (prompt may be over-flagging)
  H6: relations is empty but instruction implies action verb (chasing, hugging, etc.)
  H7: factual_concept=true but knowledge_required is empty   (inconsistent)
  H8: contains a proper noun (capitalized multi-word) but named_entity=false

Usage:
    python -m src.analysis.audit_suspects data/scored_all_for_review.jsonl
"""

import json
import re
import sys
from collections import defaultdict


IMAGE_DEICTIC = re.compile(
    r"\b(this|the\s+(scene|image|background|surroundings|lighting|colou?rs?|mood|"
    r"current|existing))\b|match the|fit the|matches the|like (the|its)",
    re.IGNORECASE,
)
ACTION_VERBS = re.compile(
    r"\b(chasing|hugging|holding|riding|fighting|dancing|kissing|fleeing|"
    r"talking to|reaching for|pointing at|attacking|kneeling)\b",
    re.IGNORECASE,
)
PROPER_NOUN = re.compile(r"\b([A-Z][a-z]{2,}(?:\s+[A-Z][a-z]+){1,3})\b")
COMMON_BIGRAMS = {  # ignore these "proper-noun-looking" stop phrases
    "Make This", "The Image", "Replace The", "Add A", "Change The",
    "Remove The", "Place A", "Show The", "Make It",
}


def words(s):
    return re.findall(r"\w+", s or "")


def audit(rec):
    issues = []
    s = rec.get("llm_score") or {}
    if "_error" in s:
        return issues
    instr = rec.get("instruction") or ""
    sc = s.get("overall_score")
    cats = s.get("categories") or {}
    ents = s.get("entities") or []
    rels = s.get("relations") or []
    kn = s.get("knowledge_required") or []

    if sc == 5 and not cats.get("named_entity") and not cats.get("factual_concept"):
        issues.append(("H1", "score=5 but no named_entity AND no factual_concept"))

    if sc == 0 and len(ents) >= 5:
        issues.append(("H2", f"score=0 but {len(ents)} entities"))

    if sc is not None and sc >= 4 and len(words(instr)) <= 8:
        issues.append(("H3", f"score={sc} but instruction has {len(words(instr))} words"))

    if s.get("needs_image_to_judge") and cats.get("named_entity"):
        issues.append(("H4", "needs_image=true but named_entity also true"))

    if (sc is None and s.get("needs_image_to_judge")
            and len(words(instr)) >= 15
            and not IMAGE_DEICTIC.search(instr)):
        issues.append(("H5", "needs_image=true but instruction is long & no deictic word"))

    if not rels and ACTION_VERBS.search(instr):
        m = ACTION_VERBS.search(instr)
        issues.append(("H6", f"action verb '{m.group(0)}' present but relations=[]"))

    if cats.get("factual_concept") and len(kn) == 0:
        issues.append(("H7", "factual_concept=true but knowledge_required=[]"))

    if not cats.get("named_entity"):
        # check proper nouns in instruction
        for m in PROPER_NOUN.findall(instr):
            if m not in COMMON_BIGRAMS:
                issues.append(("H8", f"proper noun '{m}' but named_entity=false"))
                break

    return issues


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "data/scored_all_for_review.jsonl"
    rows = [json.loads(l) for l in open(path) if l.strip()]
    by_h = defaultdict(list)
    n_issues = 0

    for r in rows:
        for h, msg in audit(r):
            by_h[h].append((r, msg))
            n_issues += 1

    print(f"\n[FILE] {path}  ({len(rows)} records)")
    print(f"[ISSUES] {n_issues} flags across {sum(len(v) > 0 for v in by_h.values())} heuristics\n")

    H_NAMES = {
        "H1": "score=5 但既非 named_entity 也非 factual_concept （可能过高）",
        "H2": "score=0 但 ≥5 entities （可能过低）",
        "H3": "score≥4 但指令很短（≤8 词）（可疑）",
        "H4": "needs_image=true 同时 named_entity=true （矛盾）",
        "H5": "needs_image=true 但指令很长且无指代词 （可能过度标记）",
        "H6": "动作动词存在但 relations 为空 （遗漏）",
        "H7": "factual_concept=true 但 knowledge_required=[] （不一致）",
        "H8": "指令含专有名词但 named_entity=false （遗漏）",
    }

    for h in ["H1", "H2", "H3", "H4", "H5", "H6", "H7", "H8"]:
        items = by_h.get(h, [])
        if not items:
            continue
        print("=" * 90)
        print(f"{h}: {H_NAMES[h]}    ({len(items)} cases)")
        print("=" * 90)
        for r, msg in items[:5]:
            sc = (r.get("llm_score") or {}).get("overall_score")
            print(f"  [{r['source_subset']:<22}] score={sc}  | {msg}")
            print(f"    > {r['instruction'][:160]}")
        if len(items) > 5:
            print(f"  ... ({len(items) - 5} more)")
        print()


if __name__ == "__main__":
    main()
