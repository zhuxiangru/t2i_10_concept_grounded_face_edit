"""筛选出 annotated_10000.jsonl 中 verdict='pass' 的样本，作为 SFT 训练集。

Usage:
    cd ~/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter
    python3 rubric_learning_v6/scripts/filter_pass_samples.py
"""
import json
from pathlib import Path

# 输入输出路径
INPUT = Path("rubric_learning_v6/rounds/round3/annotated_10000.jsonl")
OUTPUT = Path("rubric_learning_v6/rounds/round3/sft_train_pass_only.jsonl")

def main():
    pass_samples = []
    total = 0
    ok_count = 0
    pass_count = 0

    with open(INPUT, 'r') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue

            total += 1
            d = json.loads(line)

            if d.get('status') == 'ok':
                ok_count += 1

                # 只保留 verdict='pass' 的样本（不包括 border-pass）
                if d.get('verdict') == 'pass':
                    pass_count += 1
                    pass_samples.append(d)

    # 写入输出文件
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT, 'w') as f:
        for sample in pass_samples:
            f.write(json.dumps(sample, ensure_ascii=False) + '\n')

    print(f"输入文件: {INPUT}")
    print(f"输出文件: {OUTPUT}")
    print(f"")
    print(f"总条目数: {total}")
    print(f"成功标注: {ok_count}")
    print(f"严格通过 (pass): {pass_count}")
    print(f"通过率: {pass_count / ok_count * 100:.1f}%")
    print(f"")
    print(f"已保存 {pass_count} 条高质量样本到: {OUTPUT}")


if __name__ == "__main__":
    main()
