
cd scripts
  
# 首次运行 100 条 # 一键运行（3×100 条）
bash run_pipeline.sh

# 扩展到 1000 条
bash run_pipeline.sh 1000

# 扩展到 5000 条
bash run_pipeline.sh 5000
  
# # 或手动分步
# python3 -m sample_source_pool --dataset ffhq --target 100 --output ../outputs/ffhq/sampled_uids.jsonl
# python3 -m download_images --input ../outputs/ffhq/sampled_uids.jsonl --output-dir ../outputs/ffhq/images/
# python3 -m generate_complex_inst --input ../outputs/ffhq/sampled_uids.jsonl --images ../outputs/ffhq/images/ --output ../outputs/ffhq/generated_instructions.jsonl --model gemini-2.0-flash-exp
# python3 -m validate_with_04 --input ../outputs/ffhq/generated_instructions.jsonl --output ../outputs/ffhq/validated.jsonl

# 扩展到 1000 条
python3 -m sample_source_pool --dataset ffhq --target 1000 --output ../outputs/ffhq/sampled_uids.jsonl
# 其他步骤自动跳过已完成的


# 清理失败记录
rm -rf ../outputs/*/download_failed.jsonl

# 只测试 Step 2（复制图片）
cd ../src
python3 -m download_images \
  --input ../outputs/ffhq/sampled_uids.jsonl \
  --output-dir ../outputs/ffhq/images/ \
  --dataset ffhq