cd /home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download

# 依赖（socksio 必需 —— 环境配了 SOCKS 代理，huggingface_hub 走 httpx，缺它直接 ImportError）
pip install huggingface_hub socksio pyarrow pillow

# FFHQ Part1：10,000 张 1024×1024 PNG，≈13.6GB
cd ffhq_download/scripts
nohup bash download_ffhq.sh Part1 > ../logs/download_part1.log 2>&1 &


# 脚本 = hf download + 环境变量 + 429 重试循环
#   HF_ENDPOINT=https://hf-mirror.com   huggingface.co 直连返回 000，必须走镜像
#   HF_HUB_DISABLE_XET=1                Xet 要逐文件请求 /xet-read-token，
#                                       7 万个文件把镜像打成 429。关掉走经典 CDN
#   --max-workers 4                     并发再高容易撞限流

# CelebAMask-HQ 要算两份：下载的 parquet 留在盘上，解包又写一份 jpg/png。
# 不想留 parquet 的话解包后可以删 outputs/data/。

# 全量下载命令

# cd /home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download
# pip install huggingface_hub socksio pyarrow pillow

# # FFHQ 全部 7 个 part（≈95GB）—— 不带参数就是全量
# # 7个（Part1-Part7），每一片10,000 张/13.6G，一共7w/95G
# cd ffhq_download/scripts
# nohup bash download_ffhq.sh > ../logs/download_all.log 2>&1 &

# # CelebAMask-HQ 全部 6 片（≈7.8GB）—— 不带参数就是全量
# # 6 个（0~5），每片 5,000 张 ≈476MB，共 30,000 张，parquet ≈2.9GB + 解包出的图 ≈4.9GB = 7.8GB
# cd ../../celebamaskhq_download/scripts
# nohup bash download_celebamaskhq.sh > ../logs/download_all.log 2>&1 &

# 两个脚本不带参数就是全量，参数是用来缩小范围的。

# 分批的话

# # FFHQ 按 part 追加
# bash download_ffhq.sh Part2 Part3

# # CelebAMask-HQ 按分片追加
# bash download_celebamaskhq.sh 1 2 3

# 断点续传是按文件粒度的：FFHQ 已下好的 png 跳过，CelebAMask 已下好的 parquet 跳过、已解包的 jpg
# 跳过。所以先跑最小单位、之后再补全量不会重下。

# 撞 429 限流的话：脚本自带指数退避重试（20 次，最长等 300s），还不行就再降并发
# MAX_WORKERS=2 bash download_ffhq.sh Part1

# 磁盘 3.8T 可用，两个全量加起来 ≈103GB，没压力。
