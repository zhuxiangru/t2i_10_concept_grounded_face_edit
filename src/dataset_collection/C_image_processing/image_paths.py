"""Resolve relocated OmniEdit images without changing records or review decisions."""
import json
from functools import lru_cache
from pathlib import Path
import threading

_INDEX_LOCK = threading.Lock()


@lru_cache(maxsize=4)
def _official_index(root):
    with _INDEX_LOCK:
        index = {}
        manifest = root / 'outputs/manifests/omniedit_original/omniedit_pairs.jsonl'
        with manifest.open(encoding='utf-8') as stream:
            for line in stream:
                row = json.loads(line)
                sides = row['sides']
                index[row['omni_edit_id']] = (
                    sides[row['project_preferred_original_side']]['path'],
                    sides['tgt']['path'],
                )
        return index


def resolve_image_path(image_root, image_ref, *, target=False):
    """Keep other datasets unchanged; use official ID/side for legacy OmniEdit refs.

    An absent ID stays an explicitly unresolved path under the official root.
    It never falls back to the retired downloader or another image.
    """
    root, ref = Path(image_root), Path(image_ref)
    parts = root.parts
    if 'gpt_image_1_5m_download' in parts and parts[-1] == 'omniedit':
        root = Path(*parts[:parts.index('gpt_image_1_5m_download')]) / 'omniedit_original_download'
    elif 'omniedit_original_download' in parts:
        root = Path(*parts[:parts.index('omniedit_original_download') + 1])
    else:
        return root / ref
    if ref.is_absolute():
        # Explicit references inside the official root remain valid.
        if ref.is_relative_to(root):
            return ref
        ref = Path(ref.name)
    if ref.parts and ref.parts[0] == 'outputs':
        return root / ref
    paths = _official_index(root).get(ref.stem)
    if paths:
        return root / paths[1 if target else 0]
    return root / 'outputs/unresolved_images/omniedit_original' / ref.name
