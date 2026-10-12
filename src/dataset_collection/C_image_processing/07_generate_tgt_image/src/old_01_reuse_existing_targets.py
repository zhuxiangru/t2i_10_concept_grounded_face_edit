# encoding=utf-8
"""在已有的编辑图池子里**找** A'，写进记录的 reuse_info 字段。

图像生成要花钱，能捞就别再调 API。这一步扫两个池子（edited_ref + source_hash），
把找到的图的路径写进 `reuse_info`，02 按这个字段去判。

两个池子，找图的方式完全不同：

--- edited_ref：按记录里的编辑图字段找 -----------------------------------------

`pico_download/` 的 tgt 池，Apple 用 nano-banana 生成的那批，58,315 张，按 pico 自己的
相对路径存（`positive-edit/279747.png`），和记录里的 `tgt_image_ref` 字面对得上。

哪张是编辑图：数据集里成对的是 src / tgt，自然图 A 是其中一侧 —— 是哪一侧由
`--image_key` 指的那个字段决定，另一侧就是 A'。pico 的 A 在 src 侧
（`src_image_ref` 是 Flickr 原图 URL，`real_image_ref` 是同一张图在 Open Images
里的落盘名），所以 A' 取 tgt 侧。反过来构造的数据集就取 src 侧 —— 靠比对
`--image_key` 的值和 tgt 侧的文件名自动判，不用多给参数。

--- source_hash：按源图的 hash 找，**再核对指令** -----------------------------

`data/generated_image_pool/<数据集>/`，我们自己用 gpt-image-2 生成过的那批，
pico 侧 23,077 张（gie 侧另有 34,294 张），文件名是 `pico_<hash>.png`。

池子按 `<子集>/<类目>/` 收纳，子集层数各家不一样（pico 一层 `sft`，gie 两层
`omniedit/original`），所以定位不靠拼固定层数的通配，而是递归找 `all.jsonl` ——
png 就在它同级的 `attempts/generator/<generator>/round0/png/` 底下。
`--pool_root` 给到数据集那一层，子集全扫：捞图的判据是「同一张源图 + 指令
一字不差」，跟这张图当初从哪个子集抽出来的无关。

这个 hash 是**源图**的 id，不是记录的 id，得查映射：

    记录[--image_key] = <ImageID>.jpg
        ↓  pico_download/outputs/manifests/src_manifest.jsonl: image_id → uid
    pico_<hash>
        ↓  文件名
    池子里的 png

**hash 对上还不够，指令也要逐字对上。** 池子里一张源图只有一张 A'，是照
`all.jsonl` 里那**一条**指令生成的；而同一张源图在 pico 里挂着 2~3 条互不相干的
编辑（10.7% 的源图如此），池子当初只随机挑了一条。hash 对上只说明「同一张照片」，
不说明「同一个编辑」—— 实测放开指令会多捞 38.6%，那批 `edit_type` 100% 不同类、
文本相似度中位数 0.04，是彻底另一个编辑，从产物上完全看不出来。

比的是记录的 `instructions[0]`（pico 原句，**fix 之前**那条），池子侧的
`all.jsonl` 也是 pico 原文一个字没改，两边同一个版本，所以逐字比（只压空白）
是刚好的粒度。只比这一条：不看 `fix_info.instruction`，也不管记录一共几步。

另外挡一种：池子里那张是 multi-turn 生成的（`all.jsonl` 的 `is_multi_turn`，
9,085 张）—— 那批图本身就是错的，不能用。

输出到 --output_file：原记录 + reuse_info。**不删记录**

    python3 -m src.01_reuse_existing_targets \\
        --input_file  .../06_.../hc_labeled.jsonl \\
        --image_key   real_image_ref \\
        --edited_ref_pool_dir    .../pico_download/outputs/target_images/generator/nano-banana/round0/png \\
        --source_hash_pool_root  .../generated_image_pool/pico-banana-400k \\
        --hash_manifest          .../pico_download/outputs/manifests/src_manifest.jsonl \\
        --output_file outputs/pico-banana-400k/pico/sft/hc_labeled.jsonl
"""
import argparse
import glob
import json
import logging
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)


def _stem(ref):
    """取文件名主干，用来判两个 ref 是不是同一张图。ref 可能是路径也可能是 URL。"""
    return Path(str(ref).split("?")[0]).stem if ref else ""


def _norm(s):
    """压掉空白差异再比指令。"""
    return " ".join(str(s or "").split())


# ---------------------------------------------------------------------------
# JSONL 工具函数（与 06 的 01/02/03 共享同一套约定）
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


def load_jsonl_file_uid2info_map(filepath, key_field="uid"):
    """读取 JSONL 文件，返回 {key: record} 字典"""
    existing_records = load_jsonl_records(filepath)
    existing_values = {}
    for item in existing_records:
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
    """检查记录是否有完整的 reuse_info 字段"""
    # 新增字段：r["reuse_info"]
    if not isinstance(r, dict):
        return False
    if "reuse_info" not in r:
        return False
    reuse_info = r["reuse_info"]
    if not isinstance(reuse_info, dict):
        return False
    # reuse_info 必须有 pools 字段（dict，记录每个池子的查找结果）
    return "pools" in reuse_info and isinstance(reuse_info["pools"], dict)


def split_has_complete_and_todo(input_records, completed_uid2info_dict, uid_key="uid"):
    """拆分交集（已有且完整）和差集（待处理）

    返回：
      - has_complete: 在输入中、在输出中且字段完整的记录（用输出中的版本）
      - to_process: 需要处理的记录（用输入中的版本）
    """
    has_complete_results = []
    to_process_records = []
    for r in input_records:
        uid = r[uid_key]
        if uid in completed_uid2info_dict and has_complete_field(completed_uid2info_dict[uid]):
            has_complete_results.append(completed_uid2info_dict[uid])
        else:
            to_process_records.append(r)
    return has_complete_results, to_process_records


# --------------------------------------------------------------------------
# edited_ref：按记录里的编辑图字段找
# --------------------------------------------------------------------------

def build_ref_index(pool_dir):
    """扫池子，建 {相对路径: 绝对路径}。相对路径就是记录里 ref 剥掉 images/ 的样子。"""
    if not pool_dir:
        return {}
    pool_dir = Path(pool_dir)
    if not pool_dir.exists():
        log.warning("edited_ref 池子不存在：%s", pool_dir)
        return {}
    index = {str(p.relative_to(pool_dir)): p
             for p in pool_dir.rglob("*.png")
             if p.is_file() and not p.name.startswith(".")}
    log.info("池子（edited_ref）: %d 张图 ← %s", len(index), pool_dir)
    return index


def resolve_edited_ref(rec, image_key):
    """这条记录的 A' 是哪张。返回 (ref, 从哪个字段来的)；找不到返回 (None, 原因)。

    tgt 侧有三种形态 —— 同一个数据集里三个子集存法就不一样：
      tgt_image_ref      sft / preference，一张编辑图
      final_image_ref    multi-turn 父记录，A' 是整串做完那张
      raw.files[i]       multi-turn 子记录，A' 是它那一轮的图（i = chain_position.index）
    """
    tgt, from_field = None, ""

    refs = rec.get("tgt_image_ref") or []
    if isinstance(refs, str):
        refs = [refs]
    if refs:
        tgt, from_field = refs[0], "tgt_image_ref"
    elif rec.get("final_image_ref"):
        tgt, from_field = rec["final_image_ref"], "final_image_ref"
    else:
        cp = rec.get("chain_position") or {}
        files = ((rec.get("source_info") or {}).get("raw") or {}).get("files") or []
        i = cp.get("index")
        if isinstance(i, int) and 0 <= i < len(files):
            tgt, from_field = files[i].get("url"), "raw.files[{0}]".format(i)

    # A 就是 tgt 侧那张 → 编辑图在 src 侧（反向构造的数据集会走这支）
    real = rec.get(image_key)
    if tgt and real and _stem(real) == _stem(tgt):
        if rec.get("src_image_ref"):
            return rec["src_image_ref"], "src_image_ref"
        return None, "A 就是 tgt 侧，但没有 src_image_ref"

    if not tgt:
        return None, "记录里找不到编辑图字段"
    return tgt, from_field


def lookup_edited_ref(rec, image_key, index):
    """返回 {"status": ..., "pool_path": ... 或其他字段}。"""
    ref, how = resolve_edited_ref(rec, image_key)
    if not ref:
        return {"status": "no_ref", "why": how}
    rel = str(ref)
    if rel.startswith("images/"):  # 记录里带 images/ 前缀，池子落盘时剥掉了
        rel = rel[len("images/"):]
    path = index.get(rel)
    if path is None:
        return {"status": "not_in_pool", "ref": ref, "from": how}
    return {"status": "found", "pool_path": str(path), "ref": ref, "from": how}


# --------------------------------------------------------------------------
# source_hash：按源图 hash 找，再核对指令
# --------------------------------------------------------------------------

def build_hash_index(pool_root, generator):
    """{pico_<hash>: (png 路径, 指令, 是不是 multi-turn 生成的)}。

    池子是 `<数据集>/<子集>/`（op 层已拍平），子集层数各家不一样（pico 一层 `sft`，
    gie 两层 `omniedit/original`），所以不拼固定层数的通配，而是递归找
    `all.jsonl` —— png 就在它同级的 `attempts/generator/<gen>/round0/png/<uid>/gen1.png`。

    每个 uid 对应一个子目录，取其中第一个 gen*.png（通常是 gen1.png）。
    顺带在同一趟里把指令和 `is_multi_turn` 读出来，不必为元数据再扫一遍。
    `all.jsonl` 是**候选**清单，多数条目没真生成，所以只收目录里确实有 png 的。
    """
    if not pool_root:
        return {}
    pool_root = Path(pool_root)
    if not pool_root.exists():
        log.warning("source_hash 池子不存在：%s", pool_root)
        return {}

    index = {}
    n_rec = 0
    for f in glob.glob(str(pool_root / "**" / "all.jsonl"), recursive=True):
        png_dir = Path(f).parent / "attempts" / "generator" / generator / "round0" / "png"
        # uid -> 子目录里排序最小的 gen*.png
        have = {}
        if png_dir.is_dir():
            for entry in png_dir.iterdir():
                if entry.is_dir():
                    gens = sorted(entry.glob("gen*.png"))
                    if gens:
                        have[entry.name] = gens[0]
        with open(f, encoding="utf-8") as fin:
            for line in fin:
                if line.strip():
                    r = json.loads(line)
                    n_rec += 1
                    uid = r["uid"]
                    if uid in have:
                        index[uid] = (have[uid],
                                      r.get("instruction", ""),
                                      bool(r.get("is_multi_turn")))
    log.info("池子（source_hash）: %d 条候选 → %d 张有图 ← %s",
             n_rec, len(index), pool_root)
    return index


def load_hash_map(manifest_path):
    """{ImageID: [pico_<hash>, ...]}。源图落盘名是 ImageID，池子文件名是 hash，靠它中转。

    **一个 ImageID 会对上多个 hash**（42.4% 如此，最多 9 个）—— hash 是 Flickr 原图
    URL 算的，同一张 Open Images 照片在 pico 里可以由好几个 URL 引到。所以这里存
    列表不存单值：只留一个的话，池子里能命中的 18,484 张会漏掉 4,233 张（22.9%）。
    """
    if not manifest_path or not Path(manifest_path).exists():
        log.warning("hash 映射文件不存在：%s", manifest_path)
        return {}
    m = {}
    with open(manifest_path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                if r.get("status") == "ok" and r.get("image_id"):
                    m.setdefault(r["image_id"], []).append(r["uid"])
    log.info("hash 映射: %d 个 ImageID → %d 个 pico_<hash>",
             len(m), sum(len(v) for v in m.values()))
    return m


def lookup_source_hash(rec, image_key, index, hash_map):
    """返回 {"status": ..., "pool_path": ... 或其他字段}。源图 hash 对上、且指令逐字对上才捞。

    比的是 `instructions[0]`（pico 原句，fix 之前那条）—— 池子侧的 `all.jsonl`
    也是 pico 原文，两边同一个版本，所以逐字比是刚好的粒度。只比这一条，不看
    `fix_info.instruction`，也不管记录一共几步。

    另外挡一种：池子里那张是 multi-turn 生成的 —— 那批图本身就是错的，不能用。
    一个 ImageID 挂多个 hash 时，逐个试，谁的指令对得上用谁。
    """
    image_id = _stem(rec.get(image_key))
    hashes = hash_map.get(image_id) or []
    if not hashes:
        return {"status": "no_hash", "why": "映射里没有 {0}".format(image_id)}

    cands = [h for h in hashes if h in index]
    if not cands:
        return {"status": "not_in_pool", "hash": hashes[0]}

    live = [h for h in cands if not index[h][2]]
    if not live:
        return {"status": "multi_turn_pool", "hash": cands[0]}

    steps = rec.get("instructions") or []
    want = _norm(steps[0]) if steps else None
    hit = next((h for h in live if want and _norm(index[h][1]) == want), None)
    if hit is None:
        # 同一张源图上的另一个编辑：图是对的人对的景，但做的不是这条指令
        return {"status": "instruction_differs", "hash": live[0],
                "pool_instruction": index[live[0]][1]}

    info = {"status": "found", "pool_path": str(index[hit][0]), "hash": hit}
    if len(cands) > 1:
        info["n_candidates"] = len(cands)
    return info


# --------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(
        description="在已有的编辑图池子里找 A'，写进记录的 reuse_info 字段")
    ap.add_argument("--input_file", required=True, help="06 的产物 hc_labeled.jsonl")
    ap.add_argument("--image_key", default="real_image_ref",
                    help="记录里存自然图 A 的字段名 —— 决定 A' 取 src 侧还是 tgt 侧")
    ap.add_argument("--output_file", required=True,
                    help="产出文件，原记录 + reuse_info")

    # edited_ref 池子
    ap.add_argument("--edited_ref_pool_dir", default=None,
                    help="edited_ref: 编辑图目录，递归扫 *.png")

    # source_hash 池子
    ap.add_argument("--source_hash_pool_root", default=None,
                    help="source_hash: data/generated_image_pool/<数据集>，子集全扫")
    ap.add_argument("--generator", default="gpt-image-2",
                    help="source_hash: 取哪个生成器那一支（池子的目录名，"
                         "和我们自己调的模型名无关）")
    ap.add_argument("--hash_manifest", default=None,
                    help="source_hash: manifests/src_manifest.jsonl，ImageID → pico_<hash>")
    args = ap.parse_args()

    # 1. 读取输入
    input_records = load_jsonl_records(args.input_file)
    log.info("读入 %d 条记录 ← %s", len(input_records), args.input_file)

    # 2. 查找已有的结果
    # 2.1 读取输出文件已有记录
    completed_uid2info_dict = load_jsonl_file_uid2info_map(args.output_file, "uid")

    # 2.2/2.3 跨 subset 去重：01 不需要（没有跨 subset 复用的概念）

    # 2.4 拆分交集/差集
    has_complete_results, to_process_records = split_has_complete_and_todo(
        input_records, completed_uid2info_dict, "uid")

    log.info("断点续传：输出文件已有 %d 条完整记录", len(has_complete_results))
    log.info("待处理 %d 条", len(to_process_records))

    # 2.5 【写文件】写入交集
    write_new_jsonl_file(args.output_file, has_complete_results)

    if not to_process_records:
        log.info("没有待处理的记录。")
        return 0

    # 3. 处理差集
    # 3.1 阈值筛选：01 不需要（纯元数据操作，不花钱，所有记录都处理）

    # 3.2 构建索引
    ref_index = build_ref_index(args.edited_ref_pool_dir)
    hash_index = build_hash_index(args.source_hash_pool_root, args.generator)
    hash_map = load_hash_map(args.hash_manifest)

    # 3.3 处理每条记录
    n_found_ref = n_found_hash = n_miss = 0

    with open(args.output_file, "a", encoding="utf-8") as fout:
        for r in to_process_records:
            uid = r.get("uid")

            # 查两个池子
            ref_result = lookup_edited_ref(r, args.image_key, ref_index)
            hash_result = lookup_source_hash(r, args.image_key, hash_index, hash_map)

            # 新增字段：r["reuse_info"]
            r["reuse_info"] = {
                "pools": {
                    "edited_ref": ref_result,
                    "source_hash": hash_result,
                }
            }

            # 统计
            if ref_result["status"] == "found":
                n_found_ref += 1
                log.info("%s ← edited_ref: %s", uid, Path(ref_result["pool_path"]).name)
            if hash_result["status"] == "found":
                n_found_hash += 1
                log.info("%s ← source_hash: %s", uid, Path(hash_result["pool_path"]).name)
            if ref_result["status"] != "found" and hash_result["status"] != "found":
                n_miss += 1

            fout.write(json.dumps(r, ensure_ascii=False) + "\n")
            fout.flush()

    log.info("→ %s", args.output_file)
    log.info("共 %d 条：edited_ref 找到 %d / source_hash 找到 %d / 两个都没有 %d",
             len(to_process_records), n_found_ref, n_found_hash, n_miss)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
