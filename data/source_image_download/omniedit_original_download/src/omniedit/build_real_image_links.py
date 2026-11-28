"""Build the C05-facing natural-image reference without changing official SRC/TGT."""
import argparse
import json
import os
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / 'outputs/manifests/omniedit_original'

def atomic_write(path, rows):
    tmp = path.with_name(path.name + '.partial')
    with tmp.open('w', encoding='utf-8') as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
        f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--output', type=Path, default=MANIFEST / 'real_image_links.jsonl')
    args = ap.parse_args()
    pairs = {}
    for line in (MANIFEST / 'omniedit_pairs.jsonl').open(encoding='utf-8'):
        row = json.loads(line)
        pairs[row['omni_edit_id']] = row
    rows = []
    counts = Counter()
    for line in (MANIFEST / 'case_image_links.jsonl').open(encoding='utf-8'):
        link = json.loads(line)
        pair = pairs[link['omni_edit_id']]
        task = pair['official_metadata']['task']
        oid = link['omni_edit_id']
        if oid.startswith('task_obj_add_'):
            category, side, basis = 'object_addition', 'tgt', 'user_confirmed_category_rule'
        elif oid.startswith('task_obj_remove_'):
            category, side, basis = 'object_removal', 'src', 'user_confirmed_category_rule'
        elif oid.startswith('task_style_'):
            category, side, basis = 'style_transfer', 'src', 'user_confirmed_category_rule'
        elif oid.startswith(('task_obj_swap_joint_mask_', 'task_obj_swap_rand_mask_')):
            if task != 'swap':
                raise ValueError(f'{oid}: expected official task swap, got {task}')
            category, side, basis = 'swap_unresolved_replacement_or_background', 'tgt', 'user_confirmed_swap_direction_rule_with_category_unresolved'
        else:
            raise ValueError(f'Unsupported retained prefix: {oid}')
        ref = link['tgt_path'] if side == 'tgt' else link['src_path']
        if not ref or link['association_status'] != 'complete':
            raise ValueError(f'Incomplete image link: {link}')
        row = {
            'gie_uid': link['gie_uid'],
            'omni_edit_id': oid,
            'official_task': task,
            'category_for_real_image_rule': category,
            'real_image_side': side,
            'real_image_ref': ref,
            'src_path': link['src_path'],
            'tgt_path': link['tgt_path'],
            'selection_basis': basis,
            'category_status': 'unresolved_within_official_swap' if task == 'swap' else 'category_rule_applied',
            'instruction_pair_status': 'unverified',
        }
        rows.append(row); counts[(category, side)] += 1
    rows.sort(key=lambda r: r['gie_uid'])
    atomic_write(args.output, rows)
    summary = {
        'output': str(args.output),
        'records': len(rows),
        'unique_gie_uids': len({r['gie_uid'] for r in rows}),
        'unique_omni_edit_ids': len({r['omni_edit_id'] for r in rows}),
        'counts_by_category_and_side': {f'{k[0]}__{k[1]}': v for k, v in sorted(counts.items())},
        'rule': {'object_addition': 'tgt', 'object_removal': 'src', 'style_transfer': 'src', 'official_swap_replacement_or_background': 'tgt'},
        'limitations': ['official task=swap does not distinguish replacement from background swap', 'official SRC/TGT are unchanged', 'instruction_pair_status remains unverified'],
    }
    summary_path = args.output.with_suffix('.summary.json')
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(summary, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
