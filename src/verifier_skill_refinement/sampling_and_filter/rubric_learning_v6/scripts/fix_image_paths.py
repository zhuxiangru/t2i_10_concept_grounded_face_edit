"""修复 sft_train_pass_only.jsonl 中失效的图片路径

旧路径: /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/03_source_image_download/...
新路径: /home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/...

Usage:
    cd ~/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter
    python3 rubric_learning_v6/scripts/fix_image_paths.py
"""
import json
from pathlib import Path

INPUT = Path("rubric_learning_v6/rounds/round3/sft_train_pass_only.jsonl")
OUTPUT = Path("rubric_learning_v6/rounds/round3/sft_train_pass_only_fixed.jsonl")

def fix_path(path):
    """修复图片路径"""
    if not path:
        return path

    # 替换旧路径模式
    old_pattern = "/src/dataset_collection/03_source_image_download/"
    new_pattern = "/data/source_image_download/"

    if old_pattern in path:
        return path.replace(old_pattern, new_pattern)

    return path

def main():
    total = 0
    fixed_src = 0
    fixed_tgt = 0

    with open(INPUT) as fin, open(OUTPUT, 'w') as fout:
        for line in fin:
            if line.strip():
                total += 1
                d = json.loads(line)

                # 修复源图路径
                old_src = d.get('src_path', '')
                new_src = fix_path(old_src)
                if old_src != new_src:
                    d['src_path'] = new_src
                    fixed_src += 1
                    # 同时修复 full_result 中的路径
                    if 'full_result' in d and 'src_path' in d['full_result']:
                        d['full_result']['src_path'] = new_src

                # 修复目标图路径（虽然目前没有失效）
                old_tgt = d.get('tgt_path', '')
                new_tgt = fix_path(old_tgt)
                if old_tgt != new_tgt:
                    d['tgt_path'] = new_tgt
                    fixed_tgt += 1
                    if 'full_result' in d and 'tgt_path' in d['full_result']:
                        d['full_result']['tgt_path'] = new_tgt

                fout.write(json.dumps(d, ensure_ascii=False) + '\n')

    print(f"总样本数: {total}")
    print(f"修复源图路径: {fixed_src}")
    print(f"修复目标图路径: {fixed_tgt}")
    print(f"\n输出文件: {OUTPUT}")

    # 验证修复后的路径
    print("\n验证修复结果...")
    invalid_src = 0
    invalid_tgt = 0
    with open(OUTPUT) as f:
        for line in f:
            if line.strip():
                d = json.loads(line)
                src = d.get('src_path', '')
                tgt = d.get('tgt_path', '')
                if src and not Path(src).exists():
                    invalid_src += 1
                if tgt and not Path(tgt).exists():
                    invalid_tgt += 1

    print(f"修复后源图路径失效: {invalid_src} ({invalid_src/total*100:.1f}%)")
    print(f"修复后目标图路径失效: {invalid_tgt} ({invalid_tgt/total*100:.1f}%)")

if __name__ == "__main__":
    main()
