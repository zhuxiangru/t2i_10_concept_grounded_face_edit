# Phase 2：统一解析
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_instruction_download/source_instruction_coarse_processing/A_ingest_and_format/02_unified_parser/scripts

# 全量（14 个数据源 -> 28 个叶子目录，1~1.5 小时）
nohup python3 run_parser.py --all --out-dir ../outputs > ../outputs/parse_run.log 2>&1 &
tail -f ../outputs/parse_run.log

# 单个数据源重跑（只覆盖它自己的叶子目录，不影响其他数据集）
# python3 run_parser.py --source pico_sft --out-dir ../outputs
# python3 run_parser.py --source gie --subset hqedit/edit --out-dir ../outputs
# python3 run_parser.py --source imgedit --out-dir ../outputs

# 冒烟测试（写到 /tmp，不碰正式产出）
# python3 run_parser.py --all --limit 20 --out-dir /tmp/smoke
