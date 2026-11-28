#!/usr/bin/env bash
# 历史归档：包含已撤销的旧入口，不属于当前 07/08 运行链；仅保留用于追溯。
# 拿 06 定稿的正向指令，在自然图 A 上挑出一张**判过且合格**的编辑图 A'。
#
# 三步：
#   1. reuse_existing_targets --pool_kind edited_ref    在池子一里找，只写索引不复制图
#   2. reuse_existing_targets --pool_kind source_hash   在池子二里找，同上
#   3. select_target                                    阶梯 + 判定 + 判不过就重生成
#
# 阶梯顺序（先便宜后贵）：池子一那张 → 池子二那张 → 自己调 API 生成（最多 3 次）。
# 每一档都要过 judge_one，头一个判过的赢，写进 selected_images.jsonl。
# 池子那两档判不过不消耗生成次数（白捡的），所以一条记录最多判 2 + 3 = 5 次。
#
# 前两步不花钱也不落图 —— 判不过的图不该占盘，而且「池子一判不过才轮到池子二」
# 这个顺序，一落盘就没法表达了。新生成的图直接落进 --gen_pool_dir，不复制。
#
# 用的是 fix_info.instruction（forward: A → A'），**不是** verify_info.instruction
# —— 后者是反向指令 A' → A，那条是训练时喂给模型的 prompt，不是用来合成图的。
# 生成和判定共用这一条。
# 最终训练对：输入 = 这一步选出的 A'，输出 = 自然图 A，指令 = verify_info.instruction。
#
# 联网的事（装环境、探通 API）在 run_online.sh 里，跑过一次就不用再跑。
#
# --- ⚠ 06 重跑过就得连图一起挖 -------------------------------------------
#
# 04 改了 fix_info.instruction，这一步的三份状态全部作废，要一起挖：
#   pipeline_state/targets.jsonl        进度，不挖就当这条已经定了、直接跳过
#   pipeline_state/judge_detail.jsonl   判图明细
#   selected_images.jsonl               选中结果
#
# **还有第四份，在别的目录，最容易漏**：
#   <gen_pool_dir>/<uid>/gen<N>.png     旧指令生成的图
#
# 02 的 do_generate 是「盘上有就不重新花钱」，所以挖了状态、图留着的话，会从
# gen1 重新开始、在盘上捡到旧指令那张图当新指令的结果 —— 不花钱、不报错、
# 静默用错图，产出里看不出来。挖状态时同步把这些 uid 目录移走。
#
# 2026-08-29 干过一次（04 于 8/29 重跑，07 的 sft 是 8/28 跑的）：
# 562 条进度只有 129 条指令一字未改，挖掉 433 条；隔离旧图 85 个 uid / 183 张
# （移到 round0/png_stale_20260829/，跟 png/ 同级，02 扫不到）。
# reuse_*.jsonl 不用挖，那两步不花钱、每次整份重写。
#
#   bash scripts/run.sh pico sft
#   bash scripts/run.sh pico all
#
# --- 并发怎么调 ------------------------------------------------------------
#
# 判定的并发是**两层相乘**的，压到端点上的是两者的积：
#
#   外层 JUDGE_CONCURRENCY   同时判几条记录（select_target 的线程池）
#   内层 JUDGE_WORKERS       每条记录内部 judge 开几个 worker（Phase C 每 ROI 一个）
#   在飞 = 外层 x 内层 ≤ MAX_INFLIGHT
#
# 内层默认**自动算**：待判条数少于外层上限时，外层那些槽位是空的，省下的预算
# 转给内层。默认 MAX_INFLIGHT=36 下的分配：
#
#   待判 1 条  → 1 x 12 = 12 在飞     待判 6 条   → 6 x 6  = 36
#   待判 2 条  → 2 x 12 = 24          待判 12+ 条 → 12 x 3 = 36（= 老的行为）
#   待判 3 条  → 3 x 12 = 36
#
# 所以只跑一两条时不用手动改什么，内层会自己从 3 提到 12 —— Phase C 曾占单条
# case 延迟的 61%，这一段并行开大，单条墙钟时间明显下来。
#
#   MAX_INFLIGHT=18 bash scripts/run.sh pico all    # 端点在返 500，压低总量
#   JUDGE_WORKERS=6 bash scripts/run.sh pico sft    # 不信自动分配，内层写死 6
#   JUDGE_CONCURRENCY=24 MAX_INFLIGHT=72 bash scripts/run.sh pico all   # 端点扛得住，整体放大
#
# MAX_INFLIGHT=36 是照搬老的 12x3 得来的，**不是实测出的端点上限** —— judge 那边
# 只留了句「高压下返回过 500」，没给数。真正的上限得跑批量时看到 500 再往下调。
#
# 图像生成那条闸（GEN_CONCURRENCY）和这两个数无关，是另一个池子，见下面。

set -u

cd "$(dirname "$0")/.."

project_dir="/home/featurize/work/t2i_10_concept_grounded_face_edit"
image_dir="${project_dir}/data/source_image_download"

module_dir="${project_dir}/src/dataset_collection/C_image_processing/07_generate_tgt_image/" # 代码目录在这里

input_dir="${project_dir}/src/dataset_collection/C_image_processing/06_match_src_image_instruction/outputs/05_verify_reverse_instruction/"

MODE=$1
SUBSET=$2

# 图像 API 要花钱。设 1 是有意的：判定是串在生成后面的，一条记录判不过才生成
# 下一张，并发开大只会让同一条记录的后几张白生成出来又被判掉。
GEN_CONCURRENCY="${GEN_CONCURRENCY:-1}"
# 判定 p50 ~184 s，比生成慢一个量级，所以并发开大些。
# 判定的并发是两层相乘的：外层 N 条记录同时判 x 内层每条 W 个 worker = 压到端点上的请求数。
# JUDGE_CONCURRENCY 是外层上限，MAX_INFLIGHT 是 N x W 的总预算（端点高压下返回过 500）。
# 待判条数少于外层上限时，省下的预算自动转给内层 —— 只跑 1 条时内层直接开到 12，
# 单条墙钟时间能明显下来（Phase C 曾占 case 延迟的 61%）。
JUDGE_CONCURRENCY="${JUDGE_CONCURRENCY:-12}"
# 总在飞预算，默认 36 = 老的 12x3。端点撑不住就调小
MAX_INFLIGHT="${MAX_INFLIGHT:-36}"
# 内层写死几个 worker；0 = 按上面两个数自动算
JUDGE_WORKERS="${JUDGE_WORKERS:-0}"
# 自己生成最多几次（池子那两档不算在内）
MAX_GEN="${MAX_GEN:-3}"
# min-of-DP 分数线：7 = 严格 pass；5 = 连 border-pass 一起收
MIN_SCORE="${MIN_SCORE:-7}"
# 只做 [START_IDX, END_IDX) 这一段（END_IDX=0 表示做到末尾）。
# 分批跑用：START_IDX=100 END_IDX=200 bash scripts/run.sh pico sft
START_IDX="${START_IDX:-0}"
END_IDX="${END_IDX:-0}"
# 从**待处理**里随机抽这么多条做，0 = 全做。放量前先抽一小批人工看：
#
#   SAMPLE_N=20 bash scripts/run.sh pico sft     # 抽 20 条
#   bash scripts/preview.sh pico sft             # 渲染成 html，scp 下来看
#   bash scripts/run.sh pico sft                 # 看着行就放量，抽过的那批不重跑
#
# 抽样在扣掉「已经定了的」之后做，所以配额全花在真要干的活上。种子固定
# （SAMPLE_SEED，默认 0）：重跑抽到同一批，两次人工检查才可比；想换一批就换种子。
SAMPLE_N="${SAMPLE_N:-0}"
SAMPLE_SEED="${SAMPLE_SEED:-0}"

# ---- 06 的产出路径：两层阈值目录 ----
# 06 的产出从 2026-08-31 起分了两层，原来那个扁平的 <subset>/hc_labeled.jsonl
# 没有了：
#     <subset>/<TIER>/<MIN_IMAGE_AESTHETIC>/hc_labeled.jsonl
#     TIER = <MIN_SHORT_SIDE>_<MIN_AESTHETIC_SCORE 点换下划线>   01/02 就分到这层
#     MIN_IMAGE_AESTHETIC                                        03/04/05 再分一层
# 这三个数**必须跟跑 06 时用的一致**，否则读不到输入。
#
# 默认 1024_5_5 / 6，跟 06 的默认值对齐（preview.sh 也是这个默认，两边必须一样，
# 否则 preview 渲染的是另一档的产出）。各档的量差一个数量级，sft 为例：
#     512_5_5    2906 行 / 312 条有 reverse_info   ← 07 头两批（56+25 条）跑的是这档
#     1024_5_5    100 行 /  13 条有 reverse_info
# **换档不用重烧钱**：01 之前那步 00_adopt_other_tiers 会扫别的档，把指令一字未
# 改的判定结果搬过来。判据是 fix_info.instruction 逐字相等（targets.jsonl 和
# judge_detail.jsonl 每行都记着当时用的指令），不是赌 uid 相同。
#
# 核对过：fix_info.instruction（02 拿它生成图的那条）在旧扁平 / 512 / 1024
# 三份里**逐字一致**，所以 2026-08-31 那次分目录**不用挖图**。变的只有 4 条
# verify_info.instruction，那是反向指令、不参与生成。
MIN_SHORT_SIDE="${MIN_SHORT_SIDE:-1024}"
MIN_AESTHETIC_SCORE="${MIN_AESTHETIC_SCORE:-5.5}"
MIN_IMAGE_AESTHETIC="${MIN_IMAGE_AESTHETIC:-6}"
TIER="${MIN_SHORT_SIDE}_${MIN_AESTHETIC_SCORE//./_}"

if [ "$SUBSET" = "all" ]; then
    if [ "$MODE" = "pico" ]; then
        all_subsets=(sft preference multi-turn)
    fi
else
    all_subsets=("$SUBSET")
fi

if [ "$MODE" = "pico" ]; then
    for sub in "${all_subsets[@]}"; do
        echo "[all] ===== ${MODE} / ${sub} ====="

        source_name="pico-banana-400k"

        # input file：06 的最终产物
        input_file="${input_dir}/${source_name}/pico/${sub}/${TIER}/${MIN_IMAGE_AESTHETIC}/hc_labeled.jsonl"

        # input images：自然图 A
        input_image_dir="${image_dir}/pico_download/outputs/source_images"

        # 记录里存图片文件名的字段
        image_key="real_image_ref"

        # 拿哪条指令去生成
        instruction_key="fix_info.instruction"

        # 池子一：Apple 用 nano-banana 生成的那批，按记录里的 tgt_image_ref 找
        tgt_pool_dir="${image_dir}/pico_download/outputs/target_images/generator/nano-banana/round0/png"

        # 池子二：我们自己用 gpt-image-2 生成过的那批，按源图 hash 找 + 核对指令
        # 指到数据集这一层，底下的 <子集>/<类目>/ 由代码递归找 all.jsonl 定位，
        # 不限子集 —— 捞图的判据是「同一张源图 + 指令一字不差」，跟这张图当初
        # 从哪个子集抽出来的无关。multi-turn 那批是坏图，代码里另有一道闸挡着。
        gen_pool_root="${project_dir}/data/generated_image_pool/${source_name}"
        # 源图落盘名是 ImageID，池子文件名是 pico_<hash>，靠这个 manifest 中转
        hash_manifest="${image_dir}/pico_download/outputs/manifests/src_manifest.jsonl"

        # output dir：核心产出和中间产物的根目录，**跟 06 一样按档分**。
        # 分档是为了账清楚 —— selected_images.jsonl 里只有 {uid, pool_path,
        # accepted_from, min_score}，不记这条是哪一档跑出来的。混在一个目录里，
        # 以后 06 在某一档上重跑 04、两档指令分家，就分不清哪条属于哪档了。
        #
        # 分档**不会**让人重烧钱：换档跑之前先跑 00_adopt_other_tiers，它扫别的
        # 档，把「指令一字未改」的结果搬进当前档（见下面那一步）。判据是指令逐字
        # 相等，不是 uid 相等 —— targets/judge_detail 每行都记着当时的 instruction。
        output_dir="${module_dir}/outputs/${source_name}/pico/${sub}/${TIER}/${MIN_IMAGE_AESTHETIC}"

        # 捞别的档时往这一层底下扫（<子集>/，底下是各档目录）
        scan_root="${module_dir}/outputs/${source_name}/pico/${sub}"

        # 核心产出：判过合格的 A'，每行 {uid, pool_path, accepted_from, min_score}
        selected_file="${output_dir}/selected_images.jsonl"

        # 中间产物目录：断点续传状态、判定详情、池子索引
        state_dir="${output_dir}/pipeline_state"

        # 新生成的图直接落进这个目录，按 <uid>/gen<N>.png 存放
        gen_pool_dir="${project_dir}/data/generated_image_pool/${source_name}/${sub}/attempts/generator/gpt-image-2/round0/png"

        # display
        echo "input file:      ${input_file}"
        echo "tier:            ${TIER} / ${MIN_IMAGE_AESTHETIC}（必须跟跑 06 时一致）"
        echo "input images:    ${input_image_dir}"
        echo "image_key:       ${image_key}"
        echo "instruction_key: ${instruction_key}"
        echo "sample_n:        ${SAMPLE_N}（0 = 全做）  seed ${SAMPLE_SEED}"
        echo "tgt_pool_dir:    ${tgt_pool_dir}"
        echo "gen_pool_root:   ${gen_pool_root}"
        echo "gen_pool_dir:    ${gen_pool_dir}"
        echo "--- 产出 ---"
        echo "selected_file:   ${selected_file}   ← 核心产出"
        echo "state_dir:       ${state_dir}        ← 中间产物"
        echo "output_dir:      ${output_dir}"

        # 输入不在就当场停。06 从 2026-08-31 起按档分目录，档写错就会读到一个
        # 不存在的路径 —— 底下三个脚本会各报一次 FileNotFoundError，看着像代码
        # 坏了，其实是档不对。在这里一次说清。
        if [ ! -f "${input_file}" ]; then
            echo "ERROR: 输入文件不在: ${input_file}" >&2
            echo "       06 的产出按阈值档分目录。这个子集现有的档：" >&2
            ls -1 "${input_dir}/${source_name}/pico/${sub}/" 2>/dev/null | sed 's/^/         /' >&2
            echo "       用 MIN_SHORT_SIDE=<数> MIN_AESTHETIC_SCORE=<数> MIN_IMAGE_AESTHETIC=<数> 指定" >&2
            echo "       当前 TIER=${TIER} MIN_IMAGE_AESTHETIC=${MIN_IMAGE_AESTHETIC}" >&2
            exit 1
        fi

        # ---- 换档跑的话，先把别的档判过的结果捞进来 ----
        # 不花钱、不调 API、不复制图，只搬索引和判定结果。判据是
        # fix_info.instruction 逐字相等 —— 一样才捞，04 重跑过的不捞。
        # 头一次在某个档上跑时这一步扫不到东西，直接过。
        # ADOPT_DRY_RUN=1 只报告能捞多少不真搬。
        if [ "${ADOPT_OTHER_TIERS:-1}" = "1" ]; then
            python -m src.00_adopt_other_tiers \
                --input_file "${input_file}" \
                --output_dir "${output_dir}" \
                --scan_root "${scan_root}" \
                --instruction_key "${instruction_key}" \
                ${ADOPT_DRY_RUN:+--dry_run}
        fi

        # ---- 先在两个池子里找现成的 A'，只写索引，图一张都不复制 ----
        # 顺序在 select_target 的阶梯里，不在这两步的先后 —— 这两步互不影响，
        # 各写自己的 pipeline_state/reuse_<pool_kind>.jsonl，每次整份重写（幂等，重跑不堆行）
        python -m src.01_reuse_existing_targets \
            --pool_kind edited_ref \
            --input_file "${input_file}" \
            --image_key "${image_key}" \
            --pool_dir "${tgt_pool_dir}" \
            --output_dir "${output_dir}" \
            --state_dir "${state_dir}"

        python -m src.01_reuse_existing_targets \
            --pool_kind source_hash \
            --input_file "${input_file}" \
            --image_key "${image_key}" \
            --pool_root "${gen_pool_root}" \
            --hash_manifest "${hash_manifest}" \
            --output_dir "${output_dir}" \
            --state_dir "${state_dir}"

        # ---- 阶梯：判池子一 → 判池子二 → 自己生成再判（最多 MAX_GEN 次）----
        # 头一个判过的赢，写进 selected_file（含池子里的绝对路径）。
        # 全判不过就跳过，试过的地址记在 pipeline_state/targets.jsonl 的 attempted_paths 里
        python -m src.02_select_target \
            --input_file "${input_file}" \
            --image_key "${image_key}" \
            --input_image_dir "${input_image_dir}" \
            --instruction_key "${instruction_key}" \
            --output_dir "${output_dir}" \
            --selected_file "${selected_file}" \
            --state_dir "${state_dir}" \
            --gen_pool_dir "${gen_pool_dir}" \
            --min_score ${MIN_SCORE} \
            --max_gen ${MAX_GEN} \
            --gen_concurrency ${GEN_CONCURRENCY} \
            --judge_concurrency ${JUDGE_CONCURRENCY} \
            --judge_workers ${JUDGE_WORKERS} \
            --max_inflight ${MAX_INFLIGHT} \
            --start_idx ${START_IDX} \
            --end_idx ${END_IDX} \
            --sample_n ${SAMPLE_N} \
            --sample_seed ${SAMPLE_SEED}

        # ---- 拿 A 和刚判出来的 A' 两张真图，复核 06 写的反向指令 ----
        # reverse_info.restored_state 是 04 对 A' 的猜测，写的时候 A' 还不存在。
        # 现在 A' 判出来了，第一次能拿真图核对。只改文本、不碰图，不会触发
        # 02 重新生成。产出字段是 verify_on_target_info，不覆盖 06 的
        # verify_info。VERIFY_ON_TARGET=0 可以整段跳过（比如只想看 02 的结果）。
        VERIFY_ON_TARGET="${VERIFY_ON_TARGET:-1}"
        VERIFY_WORKERS="${VERIFY_WORKERS:-4}"
        verify_on_target_file="${output_dir}/verify_on_target.jsonl"

        if [ "${VERIFY_ON_TARGET}" = "1" ]; then
            echo "verify_on_target: ${verify_on_target_file}"
            python "${project_dir}/src/dataset_collection/C_image_processing/08_generate_reverse_instruction/src/old_03_verify_on_target.py" \
                --input_file "${input_file}" \
                --selected_file "${selected_file}" \
                --input_image_dir "${input_image_dir}" \
                --image_key "${image_key}" \
                --output_file "${verify_on_target_file}" \
                --workers ${VERIFY_WORKERS}
        fi
    done
else
    echo "Usage: $0 {pico} {sft|preference|multi-turn|all}"
    exit 1
fi
