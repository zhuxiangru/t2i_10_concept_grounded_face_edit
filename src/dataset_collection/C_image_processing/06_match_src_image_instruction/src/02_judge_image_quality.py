# encoding=utf-8
"""读图判这张源图值不值得要。要开 VLM。**纯图片级：只看图，不看指令。**

判两件事：
  1. **是不是人像** —— 风景、建筑、静物、画作里站着个小人儿，美归美，
     可编辑的区域小到没意义，不是我们要找的东西。
  2. **好不好看，1-10 分** —— 5 分是不美不丑。8-9 分对着的是单反人像、
     杂志封面、电影剧照、插画完稿这一档。打的是**作为人像作品**好不好：
     雕像、蜡像、人偶、海报上的脸、模糊掉色的老照片，拍得再好也压在 3 分
     以下 —— 它们是好的静物/翻拍作品，不是我们要收的人像。

**按图去重。** 同一张图被多条记录引用是常态（6,289 条只有 3,703 张不同的图），
同一张图只判一次，分数复用给引用它的所有记录。图级判定映射从所有
subset 的已有输出文件读盘构建 —— 每次运行都能重建，不依赖单独的缓存文件。

**没有 verdict**，硬门槛只剩 is_portrait 一条。分数也不做判定，原样存着，
松紧留到 03 用 --min_aesthetic_portrait 卡 —— 改一次线不用重跑一遍 VLM。

不在 01 体系内的记录（classify_info.in_taxonomy=false）原样写出，不判图。
同一张图只要有一条记录在体系内就得判。

输出到 --output_file：原记录 + real_image_ref_portrait_info（体系内的记录）。**不删记录**

    python3 -m src.02_judge_image_quality \\
        --input_file          outputs/01_classify_instruction_in_taxonomy/.../hc_labeled.jsonl \\
        --image_key           real_image_ref \\
        --input_image_dir     .../pico_download/outputs/source_images \\
        --output_scan_root    outputs/02_judge_image_quality/<source_name> \\
        --output_file         outputs/02_judge_image_quality/.../hc_labeled.jsonl \\
        --min_short_side      1024 \\
        --min_aesthetic_clip  5.5
"""
import argparse
import copy
import json
import logging
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys as _image_path_sys
_image_path_sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from image_paths import resolve_image_path
import os
import time

from .llm_client.llm_client import call_mllm_refine
from .taxonomy import JUDGE_IMAGE_QUALITY_PROMPT
from .streaming_records import MultiFileOffsetIndex, bounded_completed, iter_jsonl

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

ENGINE = "gpt-5.6-luna"

SCORE_MIN, SCORE_MAX = 1, 10


# ---------------------------------------------------------------------------
# JSONL 工具函数（与 01 共享同一套约定）
# ---------------------------------------------------------------------------

def load_jsonl_records(filepath):
    """加载 JSONL 文件为列表；若文件不存在则返回空列表"""
    p = Path(filepath)
    if not p.exists():
        return []
    records = []
    with open(p, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                records.append(json.loads(line))
    return records


def iter_jsonl_records(filepath):
    """缓存扫描逐行解析；处理完一行即可释放其他字段，不构造整文件记录列表。"""
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def load_jsonl_file_uid2info_map(filepath, key_field="uid"):
    """读取 JSONL 文件，返回 {key: record} 字典"""
    existing_values = {}
    if not Path(filepath).exists():
        return existing_values
    with open(filepath, "r", encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                item = json.loads(line)
                if key_field in item:
                    existing_values[item[key_field]] = item
    return existing_values


def write_new_jsonl_file(path, records):
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        f.flush()

def append_new_jsonl_file(path, records):
    with open(path, "a", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        f.flush()


def has_complete_field(r):
    """检查记录是否有完整的 real_image_ref_portrait_info 字段"""
    # 新增字段：r["real_image_ref_portrait_info"]
    if not isinstance(r, dict):
        return False
        
    if "real_image_ref_portrait_info" not in r:
        return False
    real_image_ref_portrait_info = r["real_image_ref_portrait_info"]
    if not isinstance(real_image_ref_portrait_info, dict):
        return False
    return ("is_portrait" in real_image_ref_portrait_info and
            "aesthetic_score" in real_image_ref_portrait_info and
            "aesthetic_note" in real_image_ref_portrait_info)


def split_has_complete_and_todo(input_records, completed_uid2info_dict, imagepath2info_dict, uid_key="uid", image_path_key="real_image_ref"):
    """根据已有记录比对并校验字段完整性，拆分为交集（已有且完整）和差集（待处理）

    返回：
      - has_complete: 在输入中、在输出中且字段完整的记录（用输出中的版本）
      - to_process: 需要处理的记录（用输入中的版本）
    """
    has_complete_results = []
    to_process_records = []
    
    for r in input_records:
        uid = r[uid_key]
        image_path = r[image_path_key]
        
        existing = completed_uid2info_dict.get(uid)
        if existing is not None and has_complete_field(existing):
            # 已有的完整记录，本身就是从盘里读出来的，也建议 copy 一下避免污染源字典
            has_complete_results.append(existing)

        # 一张图可能被多条记录使用
        # 和01，03，04不一样的是，这里只判断图片本身，而不判断编辑指令。所以需要去重，不能只依靠uid。
        elif image_path in imagepath2info_dict and has_complete_field(imagepath2info_dict[image_path]):
            # 命中图片缓存复用：必须深拷贝 r，否则多个 r 共享同一个 real_image_ref_portrait_info 引用
            r_copied = copy.deepcopy(r)
            real_image_ref_portrait_info = imagepath2info_dict[image_path]["real_image_ref_portrait_info"]
            r_copied["real_image_ref_portrait_info"] = real_image_ref_portrait_info
            has_complete_results.append(r_copied)
            
        else:
            # 待处理的差集，同样建议做个深拷贝再丢进去，防止后面并发处理时互相干扰
            to_process_records.append(r)
            
    return has_complete_results, to_process_records


# ---------------------------------------------------------------------------
# 筛选工具函数
# ---------------------------------------------------------------------------

def filter_records(input_records, min_short_side, min_aesthetic_clip, log_stats=True):
    """按阈值筛选记录，返回 (满足条件的列表, 不满足条件的列表, 各类筛除统计)。
    不满足条件的记录原样保留，由调用方直接写出——输入多少条，输出就多少条。

    02 在 01 的基础上额外过滤 in_taxonomy=false 的记录（这些不需要判图）。
    注意：同一张图只要有一条记录在体系内就得判，所以筛选是记录级的，不是图级的。
    """
    passed_records = []
    filtered_out_records = []
    filter_stats = {"non_human": 0, "short_side": 0, "aesthetic_clip": 0, "not_in_taxonomy": 0}
    for r in input_records:
        if not r.get("label", {}).get("is_human_centric"):
            filter_stats["non_human"] += 1
            filtered_out_records.append(r)
        elif r.get("real_image_ref_info", {}).get("size", {}).get("short_side", 0) < min_short_side:
            filter_stats["short_side"] += 1
            filtered_out_records.append(r)
        elif r.get("real_image_ref_info", {}).get("aesthetic_clipscore", 0) < min_aesthetic_clip:
            filter_stats["aesthetic_clip"] += 1
            filtered_out_records.append(r)
        elif not (r.get("classify_info") or {}).get("in_taxonomy"):
            filter_stats["not_in_taxonomy"] += 1
            filtered_out_records.append(r)
        else:
            passed_records.append(r)

    if log_stats:
        log.info("阈值筛选：读入 %d 条", len(input_records))
        log.info("  非人像               砍 %6d", filter_stats["non_human"])
        log.info("  短边 < %-5d         砍 %6d", min_short_side, filter_stats["short_side"])
        log.info("  CLIP美学 < %-5.2f     砍 %6d", min_aesthetic_clip, filter_stats["aesthetic_clip"])
        log.info("  不在taxonomy体系内     砍 %6d", filter_stats["not_in_taxonomy"])
        log.info("  保留                 %6d (%.2f%%)", len(passed_records),
                 len(passed_records) / max(len(input_records), 1) * 100)

    return passed_records, filtered_out_records, filter_stats


# ---------------------------------------------------------------------------
# 跨 subset 去重
# ---------------------------------------------------------------------------

def load_subset_seen_uid2info_map(own_path, scan_root, needed_uids=None):
    if not scan_root:
        return {}
        
    seen_map = {}
    target_name = Path(own_path).name  # 用 own_path 提取目标文件名（如 hc_labeled.jsonl）
    
    for p in sorted(Path(scan_root).rglob(target_name)):
        n = n_skip = 0
        with open(p, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                # 冗余过滤（复制自 01，在 02 里不影响正确性但也不必要）：
                # filter_records 已经把 in_taxonomy=false 的记录挡在 to_process_records 之外，
                # 就算放进 seen_map，has_complete_field 也会因为缺 real_image_ref_portrait_info 而把它们重新打回差集。
                if not (r.get("classify_info") or {}).get("in_taxonomy"):
                    n_skip += 1
                    continue
                uid = r.get("uid")
                # UID 复用只保留当前输入会查找的记录；图片跨 subset 复用由独立图片缓存负责。
                if needed_uids is not None and uid not in needed_uids:
                    continue
                if uid:
                    seen_map[uid] = r  # 存入字典，key 是 uid，value 是整条 r
                    n += 1
        
        log.info("  读整个subset 产出 %s（收下 %d 条，跳过判 fail 的 %d 条，累计 %d 个键）", 
                 p, n, n_skip, len(seen_map))
                 
    return seen_map


def merge_and_deduplicate_uid_dicts(first_class_dict, second_class_dict):
    """
    合并两个 uid 字典并去重。
    如果存在相同的 uid，以 existing_dict 为准。
    """
    # 先把优先级低的 second_class_dict 放进去，再用 first_class_dict 覆盖
    # 这样如果有重复的 uid，first_class_dict 里的 value 会把前面的替换掉
    merged_dict = {**second_class_dict, **first_class_dict}
    return merged_dict


# ---------------------------------------------------------------------------
# 图级判定缓存：从已有输出文件读盘构建，不依赖单独缓存文件
# ---------------------------------------------------------------------------

def load_subset_seen_imagepath2info(own_path, scan_root, image_key="real_image_ref", needed_images=None):
    """扫描 scan_root 底下所有 subset 的输出文件，构建 imageid -> real_image_ref_portrait_info 映射。

    每次运行都能重建，内容随各 subset 产出增加而增加。自己那份也包含在内（最后加载，
    优先级最高）。
    """
    # 保留跨 subset 图片复用，但仅存判图字段的包装字典，兼容原有完整性检查和复用代码。
    # needed_images 仅限制本次需要的图片；仍扫描所有 subset，其他 subset 首次命中优先，
    # 当前 subset 最后加载并覆盖；不改变缺失/不完整结果原有的选择规则。
    imageid2info_dict = {}
    own = Path(own_path).resolve()

    for p in sorted(Path(scan_root).rglob(Path(own_path).name)):
        if p.resolve() == own:
            continue
        for r in iter_jsonl_records(str(p)):
            img_path = r.get(image_key)
            if needed_images is not None and img_path not in needed_images:
                continue
            if img_path and has_complete_field(r) and img_path not in imageid2info_dict:
                imageid2info_dict[img_path] = {"real_image_ref_portrait_info": r["real_image_ref_portrait_info"]}
        log.info("  读 %s（图级缓存累计 %d 张）", p, len(imageid2info_dict))

    if own.exists():
        n_before = len(imageid2info_dict)
        for r in iter_jsonl_records(str(own)):
            img_path = r.get(image_key)
            if needed_images is not None and img_path not in needed_images:
                continue
            if img_path and has_complete_field(r):
                imageid2info_dict[img_path] = {"real_image_ref_portrait_info": r["real_image_ref_portrait_info"]}
        log.info("  读自己 %s（覆盖优先，图级缓存累计 %d 张，新增 %d 张）",
                 own, len(imageid2info_dict), len(imageid2info_dict) - n_before)

    return imageid2info_dict


# ---------------------------------------------------------------------------
# LLM 分类
# ---------------------------------------------------------------------------

def verify_response(json_obj, **kwargs):
    """校验判图回包。"""
    def _as_score(v):
        """把分数收成 1-10 的 int。模型爱回 "7"、7.0、7 三种写法，都收下。"""
        if isinstance(v, bool):
            return None
        if isinstance(v, int):
            return v
        if isinstance(v, float) and v == int(v):
            return int(v)
        if isinstance(v, str):
            try:
                return _as_score(float(v.strip()))
            except ValueError:
                return None
        return None
    
    if json_obj is None:
        return False, None, "response is None or unparseable"
    if not isinstance(json_obj, dict):
        return False, None, (
            "expected a JSON object, got {0}".format(type(json_obj).__name__))

    if not str(json_obj.get("photo", "")).strip():
        return False, None, (
            "'photo' must describe what the picture actually shows, in plain "
            "words, before any judgement")

    if not isinstance(json_obj.get("is_portrait"), bool):
        return False, None, "'is_portrait' must be true or false"
    if not json_obj["is_portrait"] and not str(json_obj.get("portrait_note", "")).strip():
        return False, None, (
            "'is_portrait' is false — 'portrait_note' must say what the picture "
            "really is and how small the person is in it")

    score = _as_score(json_obj.get("aesthetic_score"))
    if score is None or not SCORE_MIN <= score <= SCORE_MAX:
        return False, None, (
            "'aesthetic_score' must be a whole number from {0} to {1}; "
            "{2} is 'neither beautiful nor ugly'".format(
                SCORE_MIN, SCORE_MAX, (SCORE_MIN + SCORE_MAX) // 2))
    json_obj["aesthetic_score"] = score
    if not str(json_obj.get("aesthetic_note", "")).strip():
        return False, None, (
            "'aesthetic_note' must name what earns or costs it the score")

    return True, json_obj, None

def judge_one(image_path, engine):
    """判断一张原图是否为人像及其美感，供 main 写入 real_image_ref_portrait_info。

    参数：image_path 为原图路径，engine 为判断模型；提示词只看图片。
    返回：模型结果字典；调用或校验失败时抛异常。

    real_image_ref_portrait_info 包含 photo（画面描述）、is_portrait（布尔值）、
    portrait_note（非人像时说明）、aesthetic_score（整数美感分）和
    aesthetic_note（评分依据）。同图记录的结果由 main 复用。
    """
    image_file = Path(image_path).name
    log.info("→ %s", image_file)
    return call_mllm_refine(
        prompt=JUDGE_IMAGE_QUALITY_PROMPT,
        image_paths=[str(image_path)],
        engine=engine,
        post_verification_func=verify_response,
    )
    
    
# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="读图判人像质量")
    ap.add_argument("--input_file", required=True,
                    help="01 分类产出的 hc_labeled.jsonl")
    ap.add_argument("--input_image_dir", required=True,
                    help="图片根目录")
    ap.add_argument("--output_file", required=True)
    ap.add_argument("--output_scan_root", required=True,
                    help="扫描根：递归找所有 subset 的 hc_labeled.jsonl，"
                         "构建图级判定映射和跨 subset 去重。"
                         "指到 <source_name> 那一层，与 --output_file 同源")
    ap.add_argument("--image_key", default="real_image_ref",
                    help="记录里存图片文件名的字段名")
    ap.add_argument("--min_short_side", type=int, required=True,
                    help="图片短边下限（像素）")
    ap.add_argument("--min_aesthetic_clip", type=float, required=True,
                    help="CLIP 美学分下限（1-10）")
    ap.add_argument("--engine", default=ENGINE)
    ap.add_argument("--worker", type=int, default=1,
                    help="并发判图线程数")
    ap.add_argument("--uid_key", default="uid", help="断点续传用的唯一键")
    args = ap.parse_args()

    # =====================================================================
    # 原子写入：先写到临时文件，最后 rename
    # =====================================================================
    timestamp = int(time.time())
    out_path_tmp = Path(f"{args.output_file}.tmp_{timestamp}")
    out_path_tmp.parent.mkdir(parents=True, exist_ok=True)

    log.info("临时输出文件: %s", out_path_tmp)
    log.info("最终输出文件: %s", args.output_file)

    if args.worker < 1:
        ap.error("--worker 必须 >= 1")

    # 1. 第一遍只收集 UID 和图片路径，保留图片级缓存的去重能力。
    needed_uids = set()
    needed_images = set()
    with open(args.input_file, encoding="utf-8") as source:
        for line in source:
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get(args.uid_key):
                needed_uids.add(record[args.uid_key])
            if record.get(args.image_key):
                needed_images.add(record[args.image_key])
    log.info("输入文件包含 %d 个 UID、%d 张图片", len(needed_uids), len(needed_images))

    # UID 快速通道仍保留原先语义；图像缓存单独按 real_image_ref 查找。
    # 外部 subset 按路径顺序扫描，当前 subset 最后加入，保持当前输出优先。
    uid_history = MultiFileOffsetIndex()
    own_path = Path(args.output_file).resolve()
    for path in sorted(Path(args.output_scan_root).rglob(own_path.name)):
        if path.resolve() == own_path:
            continue
        uid_history.add(path, needed_uids=needed_uids,
                        accept=lambda row: bool((row.get("classify_info") or {}).get("in_taxonomy")))
    uid_history.add(args.output_file, needed_uids=needed_uids)
    log.info("UID 历史索引已有 %d 条", len(uid_history))

    log.info("构建图级判定映射（扫描 %s）...", args.output_scan_root)
    image_cache = load_subset_seen_imagepath2info(
        args.output_file, args.output_scan_root, args.image_key, needed_images=needed_images)
    log.info("图级判定映射：已有 %d 张", len(image_cache))
    del needed_uids, needed_images

    pending_db_path = Path(f"{args.output_file}.pending_{timestamp}.sqlite3")
    if pending_db_path.exists():
        pending_db_path.unlink()
    db = sqlite3.connect(pending_db_path)
    db.execute("CREATE TABLE jobs (image_key TEXT PRIMARY KEY, image_ref TEXT NOT NULL, representative TEXT NOT NULL)")
    db.execute("CREATE TABLE records (image_key TEXT NOT NULL, record_json TEXT NOT NULL)")
    db.execute("CREATE INDEX records_by_image ON records(image_key)")

    input_count = complete_count = filtered_count = pending_count = 0
    filter_totals = {}
    with open(out_path_tmp, "w", encoding="utf-8") as target:
        for record in iter_jsonl(args.input_file):
            input_count += 1
            complete, todo = split_has_complete_and_todo(
                [record], uid_history, image_cache, args.uid_key, args.image_key)
            for item in complete:
                target.write(json.dumps(item, ensure_ascii=False) + "\n")
                complete_count += 1
            if not todo:
                continue

            passed, filtered, stats = filter_records(
                todo, args.min_short_side, args.min_aesthetic_clip, log_stats=False)
            for key, value in stats.items():
                filter_totals[key] = filter_totals.get(key, 0) + value
            for item in filtered:
                target.write(json.dumps(item, ensure_ascii=False) + "\n")
                filtered_count += 1
            for item in passed:
                image_ref = item[args.image_key]
                image_key = json.dumps(image_ref, ensure_ascii=False, sort_keys=True)
                record_json = json.dumps(item, ensure_ascii=False)
                db.execute("INSERT INTO records VALUES (?, ?)", (image_key, record_json))
                db.execute("INSERT OR IGNORE INTO jobs VALUES (?, ?, ?)",
                           (image_key, json.dumps(image_ref, ensure_ascii=False), record_json))
                pending_count += 1
            if input_count % 10000 == 0:
                log.info("已扫描 %d 条：UID/图级复用 %d，筛掉 %d，待判记录 %d，待判唯一图 %d",
                         input_count, complete_count, filtered_count, pending_count,
                         db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0])
        target.flush()
        os.fsync(target.fileno())
    db.commit()
    unique_image_count = db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
    log.info("读入 %d 条：UID/图级复用 %d，筛掉 %d，待判记录 %d，待判唯一图 %d；筛选统计 %s",
             input_count, complete_count, filtered_count, pending_count,
             unique_image_count, filter_totals)
    del uid_history, image_cache

    os.replace(str(out_path_tmp), args.output_file)
    log.info("✓ 完成交集和筛选结果写入：%s", args.output_file)

    n_judged = n_not_portrait = n_failed_images = 0
    hist = {}
    images_dir = Path(args.input_image_dir)
    log.info("开始判定 %d 张未缓存图片，覆盖 %d 条记录...", unique_image_count, pending_count)

    def pending_jobs():
        cursor = db.execute("SELECT image_key, image_ref, representative FROM jobs")
        for image_key, image_ref, representative in cursor:
            yield {"image_key": image_key, "image_ref": json.loads(image_ref),
                   "representative": json.loads(representative)}

    with open(args.output_file, "a", encoding="utf-8") as fout:
        with ThreadPoolExecutor(max_workers=args.worker) as pool:
            def submit_job(job):
                image_path = resolve_image_path(images_dir, job["image_ref"])
                return pool.submit(judge_one, image_path, args.engine)

            tasks = bounded_completed(pending_jobs(), submit_job, args.worker)
            for index, (future, job) in enumerate(tasks, 1):
                try:
                    info = future.result()
                except Exception as exc:
                    n_failed_images += 1
                    log.error("判图失败，图片 %s 的 %d 条记录保留原样，重跑会重判：%s: %s",
                              job["image_ref"],
                              db.execute("SELECT COUNT(*) FROM records WHERE image_key=?",
                                         (job["image_key"],)).fetchone()[0],
                              type(exc).__name__, exc)
                    info = None
                else:
                    n_judged += 1
                    score = info["aesthetic_score"]
                    hist[score] = hist.get(score, 0) + 1
                    if not info["is_portrait"]:
                        n_not_portrait += 1
                    log.info("[%d/%d] %s 美感 %d — %s",
                             index, unique_image_count, job["image_ref"], score,
                             info.get("aesthetic_note", ""))

                cursor = db.execute("SELECT record_json FROM records WHERE image_key=?",
                                    (job["image_key"],))
                for (record_json,) in cursor:
                    original_r = json.loads(record_json)
                    if info is not None:
                        original_r["real_image_ref_portrait_info"] = info
                    fout.write(json.dumps(original_r, ensure_ascii=False) + "\n")
                fout.flush()
                os.fsync(fout.fileno())

    db.close()
    pending_db_path.unlink(missing_ok=True)
    log.info("新判 %d 张图（其中不是人像 %d 张，失败 %d 张）",
             n_judged, n_not_portrait, n_failed_images)
    if hist:
        log.info("美感分分布: %s", " ".join("{0}分×{1}".format(score, hist[score]) for score in sorted(hist)))
    log.info("→ %s", args.output_file)
    log.info("总计输入：%d 条；UID/图级复用 %d + 筛掉 %d + 待判记录 %d = %d 条",
             input_count, complete_count, filtered_count, pending_count,
             complete_count + filtered_count + pending_count)
    if input_count == complete_count + filtered_count + pending_count:
        log.info("输入输出数目匹配")
    else:
        log.error("输入输出数目不匹配！！！")



if __name__ == "__main__":
    main()
