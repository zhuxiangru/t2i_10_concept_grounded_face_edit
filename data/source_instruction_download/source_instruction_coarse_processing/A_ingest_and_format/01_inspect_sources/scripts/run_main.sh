# ImgEdit 请从本阶段目录使用 bash scripts/run_imgedit.sh；以下为旧操作备忘。
# Phase 1

cd /home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_instruction_download/source_instruction_coarse_processing/A_ingest_and_format/01_inspect_sources

nohup python3 scripts/run_inspect_all.py --sample_size 100 --output reports/all_sources.html > outputs/run_phase1.log 2>&1 &
