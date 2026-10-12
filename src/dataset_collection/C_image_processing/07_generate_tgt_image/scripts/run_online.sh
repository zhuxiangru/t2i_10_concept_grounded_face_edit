#!/usr/bin/env bash
# 联网的事：装环境 + 探通图像 API + 探通判定那套。跑完一次就不用再跑了。
#
# 注意 07 和前面几步不一样 —— run.sh 本身也要联网（它在调图像 API 和判定 API）。
# 这里管的是**一次性**的那部分：装依赖、确认 key 和 base_url 是通的，
# 免得开着并发跑到一半才发现 key 没配。
#
#   bash scripts/run_online.sh pico sft

mode=$1
subset=$2

cd "$(dirname "$0")/.."

# --- 环境 ---
# 没有本地模型。requests + tqdm 是我们自己要的；opencv / numpy / Pillow 是
# rubric_learning_v6 那套判定要的（它用 cv2 量像素、裁 ROI）
conda create -y -n imgedit python=3.11
conda activate imgedit
pip install requests tqdm opencv-python numpy pillow

# --- 探通图像 API ---
# key 取值顺序和 generate_targets.py 一致：环境变量 OPENAI_API_KEY 优先，
# 否则读 src/config.py 的 GPT_IMAGE_API_KEY。两个都没有就别往下跑了。
# 注意 config.py 里还有个 GPT_54_API_KEY，那是 gpt-5.4 那套的，分组不同，
# 拿错了图像调用会 503「无可用渠道」。
# 不回显 key 本身。
python - <<'PY'
import sys, os, requests
sys.path.insert(0, "src")
import config

key = (os.environ.get("OPENAI_API_KEY")
       or getattr(config, "GPT_IMAGE_API_KEY", None)
       or getattr(config, "API_KEY", None))
if not key:
    sys.exit("没有 API key：设 OPENAI_API_KEY 或填 src/config.py 的 GPT_IMAGE_API_KEY")

print("base_url: {0}".format(config.BASE_URL))
print("model:    {0}".format(config.MODEL))
print("api_key:  {0} (来自 {1})".format(
    "*" * 8 + key[-4:], "环境变量" if os.environ.get("OPENAI_API_KEY") else "config.py"))

r = requests.get(config.BASE_URL.rstrip("/") + "/models",
                 headers={"Authorization": "Bearer " + key}, timeout=30)
print("GET /models -> HTTP {0}".format(r.status_code))
if r.status_code == 401:
    sys.exit("key 不对")
if r.status_code >= 500:
    sys.exit("上游挂了，等会儿再试")
PY

# --- 探通判定 ---
# judge 用的是 rubric_learning_v6 自己那套 key（tools/llm_client/config.py），
# 和上面图像 API 那个 key 是两套，各自配。这里只确认 import 通、开关是什么。
# 实测过一次端点全挂：7291 条里 4763 条 "All Detector runs failed" —— 所以
# 开跑前值得先看一眼引擎是哪个。
python - <<'PY'
import sys
sys.path.insert(0, "/home/featurize/work/t2i_10_concept_grounded_face_edit/"
                   "src/verifier_skill_refinement/sampling_and_filter")
try:
    from rubric_learning_v6.orchestrator.judge_one import judge_one   # noqa: F401
    from rubric_learning_v6.tools.llm_client import config as jcfg
except Exception as e:
    sys.exit("判定那套 import 不了：{0}: {1}".format(type(e).__name__, e))
import cv2
print("judge import ok (cv2 {0})".format(cv2.__version__))
print("  engine   : {0}".format(jcfg.ENGINE))
print("  detector : {0}".format(getattr(jcfg, "DETECTOR_ENGINE", None)))
print("  arbiter  : {0} / spatial: {1}".format(
    jcfg.ENABLE_ARBITER, jcfg.ENABLE_SPATIAL_VERIFIER))
PY

# 生成要花钱、一次判定 ~184 s，全量跑之前先拿两条试：
#   END_IDX=2 bash scripts/run.sh $mode $subset

echo "done. 接下来: bash scripts/run.sh $mode $subset"
