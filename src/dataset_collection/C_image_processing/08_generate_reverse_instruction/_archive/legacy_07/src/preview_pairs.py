# encoding=utf-8
"""把选出来的训练对渲染成一张 HTML，用来人工看质量。

**这一步纯只读**，不碰 `selected_images.jsonl`、不碰池子、不调任何 API。
产出是一个**自包含**的 html（图 base64 内嵌、缩到 --max_px、没有外链），
scp 下来双击就能看 —— 服务器上没有浏览器，所以不能用相对路径或 file:// 引图。

两个方向都摆出来，别看混：

    A  + forward（fix_info.instruction）  →  A'      07 这一步做的事
    A' + reverse（verify_info.instruction）  →  A     训练时真喂的那对

页面里左边是 A'、右边是 A，所以中间那列 reverse 是 ──▶、forward 是 ◀──。
绿色那条（reverse）才是训练 prompt，橙色那条（forward）是生成 + 判定用的。
检查质量时容易只盯着"图改对没有"（那是 forward 的事、judge 已经判过了），但真正
决定这条数据有没有用的是**反向那句话在 A' 上说不说得通** —— 06 写它的时候 A'
还不存在，是照 A + forward 推的，没人在真图上验过。

三份输入按 uid 拼：

    selected_images.jsonl   pool_path / accepted_from / min_score   ← 核心，决定渲染哪些
    pipeline_state/targets.jsonl  src_path / op（同 uid 取最后一行）
    06 的 hc_labeled.jsonl  verify / fix / 原句指令、edit_type

超过 --sample_n 条就随机抽，**种子固定**（--seed，默认 0）—— 同一份产出重跑
得到同一批样本，不然"上次看着还行"和"这次看着不行"没法比。想换一批就换种子。

    python3 -m src.preview_pairs \\
        --selected_file outputs/.../selected_images.jsonl \\
        --input_file    .../06_.../hc_labeled.jsonl \\
        --state_dir     outputs/.../pipeline_state \\
        --output_file   outputs/.../preview.html
"""
import argparse
import base64
import html
import io
import json
import logging
import random
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

try:
    from PIL import Image
except ImportError:
    Image = None


def load_jsonl(path):
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def last_by_uid(rows):
    """同 uid 取最后一行 —— targets.jsonl 是 append 的，一条记录每档写一行。"""
    out = {}
    for r in rows:
        if r.get("uid"):
            out[r["uid"]] = r
    return out


def dig(rec, dotted):
    """点号路径取值，取不到返回 None。"""
    cur = rec
    for part in dotted.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


def resolve_src(rec, tgt, image_dir, image_key):
    """自然图 A 在哪。两个来源，谁在盘上用谁。

    `targets.jsonl` 里的 `src_path` 是**判定当时**那条路径，图库改过名就作废了
    （实测：老行写的是 `pico_image_download/outputs/oi_all/images/`，现在叫
    `pico_download/outputs/source_images/`）。所以拿 `--input_image_dir` 现拼一条
    当准，targets 那条只作补充；两条都不在盘上时报现拼这条，免得照着一个早就
    不存在的目录去找图。
    """
    fresh = None
    if rec.get(image_key):
        fresh = (str(Path(image_dir) / rec[image_key]) if image_dir
                 else str(rec[image_key]))
    stale = tgt.get("src_path")
    for c in (fresh, stale):
        if c and Path(c).exists():
            return c
    return fresh or stale


def embed(path, max_px, quality):
    """图 → data URI。缩到长边 max_px 再转 JPEG，不然 20 对图能撑出几百 MB。"""
    p = Path(path) if path else None
    if not p or not p.exists():
        return None, "文件不在盘上"
    try:
        if Image is None:  # 没 Pillow 就原样内嵌，大是大了点但能看
            raw = p.read_bytes()
            mime = "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
            return "data:{0};base64,{1}".format(
                mime, base64.b64encode(raw).decode()), None
        im = Image.open(p)
        im = im.convert("RGB")
        w, h = im.size
        if max(w, h) > max_px:
            s = max_px / float(max(w, h))
            im = im.resize((max(1, int(w * s)), max(1, int(h * s))), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=quality)
        return "data:image/jpeg;base64,{0}".format(
            base64.b64encode(buf.getvalue()).decode()), "{0}x{1}".format(w, h)
    except Exception as e:  # 坏图不该让整张表打不出来
        return None, "{0}: {1}".format(type(e).__name__, e)


CSS = """
* { box-sizing: border-box; }
body { margin: 0; padding: 24px; background: #14161a; color: #e6e6e6;
       font: 14px/1.6 -apple-system, "Segoe UI", "PingFang SC",
             "Microsoft YaHei", sans-serif; }
h1 { font-size: 20px; margin: 0 0 4px; }
.sub { color: #8b939c; font-size: 13px; margin-bottom: 20px; }
.stats { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 24px; }
.stat { background: #1e2128; border: 1px solid #2c313a; border-radius: 6px;
        padding: 8px 14px; }
.stat b { font-size: 18px; display: block; }
.stat span { color: #8b939c; font-size: 12px; }
.card { background: #1a1d23; border: 1px solid #2c313a; border-radius: 8px;
        padding: 18px; margin-bottom: 22px; }
.head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
        margin-bottom: 14px; }
.uid { font-family: ui-monospace, Menlo, Consolas, monospace; color: #9fb4d0; }
.badge { font-size: 12px; padding: 2px 9px; border-radius: 10px; }
.gen { background: #4a2f13; color: #f0b661; }      /* 花钱生成的 */
.pool { background: #163a2b; color: #6ad19b; }     /* 白捡的 */
.score { background: #223047; color: #86a9dd; }
.warn { background: #452029; color: #e0899b; }
.pair { display: grid; grid-template-columns: 1fr 76px 1fr; gap: 10px;
        align-items: center; }
.pane { text-align: center; }
.pane img { max-width: 100%; border-radius: 6px; display: block; margin: 0 auto;
            background: #000; }
.pane .cap { color: #8b939c; font-size: 12px; margin-top: 6px; }
.pane .role { font-size: 12px; font-weight: 600; margin-bottom: 6px; }
.in { color: #f0b661; }
.out { color: #6ad19b; }
.arrow { text-align: center; line-height: 1.2; }
.arrow .a { font-size: 20px; }
.arrow .t { font-size: 10px; letter-spacing: .5px; }
.arrow .rev { color: #6ad19b; }
.arrow .fwd { color: #c78b5e; margin-top: 16px; }
.missing { border: 1px dashed #45301f; border-radius: 6px; padding: 40px 10px;
           color: #c78b5e; font-size: 12px; }
.prompt { margin-top: 14px; background: #12151a; padding: 10px 14px;
          border-radius: 0 6px 6px 0; }
.prompt .lbl { font-size: 12px; margin-bottom: 4px; }
.rev-p { border-left: 3px solid #6ad19b; }
.rev-p .lbl { color: #6ad19b; }
.fwd-p { border-left: 3px solid #c78b5e; color: #a9b0b8; font-size: 13px; }
.fwd-p .lbl { color: #c78b5e; }
details { margin-top: 10px; }
summary { cursor: pointer; color: #8b939c; font-size: 12px; outline: none; }
table { width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 13px; }
td { padding: 5px 8px; border-top: 1px solid #262a32; vertical-align: top; }
td:first-child { color: #8b939c; white-space: nowrap; width: 130px; }
.path { font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 11px;
        color: #6f7883; word-break: break-all; }
"""


def render_card(item):
    e = html.escape
    slot = item["accepted_from"] or ""
    slot_cls = "gen" if slot.startswith("gen") else "pool"
    score = item["min_score"]

    parts = ['<div class="card">']
    parts.append('<div class="head"><span class="uid">{0}</span>'.format(e(item["uid"])))
    parts.append('<span class="badge {0}">{1}</span>'.format(
        slot_cls, e(slot or "?")))
    parts.append('<span class="badge score">min_score {0}</span>'.format(
        e(str(score)) if score is not None else "?"))
    if item.get("op"):
        parts.append('<span class="badge score">{0}</span>'.format(e(item["op"])))
    else:
        parts.append('<span class="badge warn">op 缺失</span>')
    parts.append("</div>")

    parts.append('<div class="pair">')
    for role, cls, uri, note, path in (
        ("输入 A'（编辑图）", "in", item["tgt_uri"], item["tgt_note"], item["tgt_path"]),
        ("输出 A（自然摄影图）", "out", item["src_uri"], item["src_note"], item["src_path"]),
    ):
        parts.append('<div class="pane"><div class="role {0}">{1}</div>'.format(cls, e(role)))
        if uri:
            parts.append('<img src="{0}" alt="{1}">'.format(uri, e(role)))
            parts.append('<div class="cap">{0}</div>'.format(e(note or "")))
        else:
            parts.append('<div class="missing">图没渲染出来<br>{0}<br>'
                         '<span class="path">{1}</span></div>'.format(
                             e(note or "?"), e(str(path or ""))))
        parts.append("</div>")
        if cls == "in":
            # 两个方向都画出来：左 A'、右 A，所以 reverse 是 →，forward 是 ←
            parts.append('<div class="arrow">'
                         '<div class="rev"><div class="a">──▶</div>'
                         '<div class="t">reverse</div></div>'
                         '<div class="fwd"><div class="a">◀──</div>'
                         '<div class="t">forward</div></div></div>')
    parts.append("</div>")

    parts.append('<div class="prompt rev-p"><div class="lbl">'
                 'reverse：A\' + 这句 → A　（<b>训练时真喂的 prompt</b>）'
                 '</div>{0}</div>'.format(e(item["reverse"] or "（缺）")))
    parts.append('<div class="prompt fwd-p"><div class="lbl">'
                 'forward：A + 这句 → A\'　（07 拿它生成、也拿它判定）'
                 '</div>{0}</div>'.format(e(item["forward"] or "（缺）")))

    parts.append("<details><summary>展开：原句、路径</summary><table>")
    for k, v, is_path in (
        ("pico 原句（fix 之前）", item["origin"], False),
        ("subject_ref", item["subject_ref"], False),
        ("edit_type", item["edit_type"], False),
        ("A' 路径", item["tgt_path"], True),
        ("A 路径", item["src_path"], True),
    ):
        if not v:
            continue
        cls = ' class="path"' if is_path else ""
        parts.append("<tr><td>{0}</td><td{1}>{2}</td></tr>".format(
            e(k), cls, e(str(v))))
    parts.append("</table></details></div>")
    return "\n".join(parts)


def main():
    ap = argparse.ArgumentParser(
        description="把选出来的训练对渲染成一张自包含 HTML，用来人工看质量（只读）")
    ap.add_argument("--selected_file", required=True,
                    help="核心输入：07 的 selected_images.jsonl，决定渲染哪些 uid")
    ap.add_argument("--input_file", required=True,
                    help="06 的 hc_labeled.jsonl，取 verify / fix / 原句指令")
    ap.add_argument("--state_dir", default=None,
                    help="pipeline_state 目录，取 targets.jsonl 里的 src_path 和 op。"
                         "不给就靠 --input_image_dir 拼源图路径")
    ap.add_argument("--input_image_dir", default=None,
                    help="自然图 A 的目录，targets.jsonl 里没有该 uid 时用它拼")
    ap.add_argument("--image_key", default="real_image_ref",
                    help="记录里存自然图 A 文件名的字段")
    ap.add_argument("--output_file", required=True, help="产出的 html")
    ap.add_argument("--title", default="", help="页面标题，一般是 <数据集>/<子集>")
    ap.add_argument("--sample_n", type=int, default=20,
                    help="超过这么多条就随机抽，0 = 全渲染（图多了 html 会很大）")
    ap.add_argument("--seed", type=int, default=0,
                    help="抽样种子。固定住是有意的：同一份产出重跑得到同一批样本，"
                         "两次人工检查才可比。想换一批就换种子")
    ap.add_argument("--max_px", type=int, default=768,
                    help="内嵌前把图长边缩到这么大")
    ap.add_argument("--quality", type=int, default=82, help="内嵌 JPEG 质量")
    args = ap.parse_args()

    selected = list(last_by_uid(load_jsonl(args.selected_file)).values())
    if not selected:
        log.warning("%s 里一条都没有 —— 还没跑出合格的 A'，或者路径给错了",
                    args.selected_file)

    records = last_by_uid(load_jsonl(args.input_file))
    targets = {}
    if args.state_dir:
        targets = last_by_uid(load_jsonl(Path(args.state_dir) / "targets.jsonl"))

    # 统计用整份 targets，不是抽样那一份 —— 抽样只影响看几条，不影响通过率
    n_input = len(records)
    n_accepted = sum(1 for r in targets.values() if r.get("done") == "accepted")
    n_exhausted = sum(1 for r in targets.values() if r.get("done") == "exhausted")
    n_nosrc = sum(1 for r in targets.values() if r.get("done") == "no_src")
    n_pending = n_input - n_accepted - n_exhausted - n_nosrc

    total = len(selected)
    if args.sample_n and total > args.sample_n:
        random.Random(args.seed).shuffle(selected)
        shown = sorted(selected[:args.sample_n], key=lambda r: r["uid"])
        note = "共 {0} 条，随机抽了 {1} 条（seed={2}）".format(
            total, len(shown), args.seed)
    else:
        shown = sorted(selected, key=lambda r: r["uid"])
        note = "共 {0} 条，全在这儿".format(total)
    log.info("%s", note)

    items = []
    for i, s in enumerate(shown, 1):
        uid = s["uid"]
        rec = records.get(uid) or {}
        tgt = targets.get(uid) or {}

        src_path = resolve_src(rec, tgt, args.input_image_dir, args.image_key)

        tgt_uri, tgt_note = embed(s.get("pool_path"), args.max_px, args.quality)
        src_uri, src_note = embed(src_path, args.max_px, args.quality)
        log.info("[%d/%d] %s", i, len(shown), uid)

        steps = rec.get("instructions") or []
        et = rec.get("source_edit_type") or rec.get("edit_type")
        items.append({
            "uid": uid,
            "accepted_from": s.get("accepted_from"),
            "min_score": s.get("min_score"),
            "op": tgt.get("op") or rec.get("hc_pre_operation_type"),
            "tgt_path": s.get("pool_path"), "tgt_uri": tgt_uri, "tgt_note": tgt_note,
            "src_path": src_path, "src_uri": src_uri, "src_note": src_note,
            "reverse": dig(rec, "verify_info.instruction"),
            "forward": dig(rec, "fix_info.instruction"),
            "origin": steps[0] if steps else None,
            "subject_ref": dig(rec, "verify_info.subject_ref"),
            "edit_type": et if isinstance(et, str) else None,
        })

    e = html.escape
    title = args.title or Path(args.selected_file).parent.name
    body = [
        "<!DOCTYPE html><html lang=\"zh\"><head><meta charset=\"utf-8\">",
        "<title>08 反向指令训练对预览 · {0}</title>".format(e(title)),
        "<style>{0}</style></head><body>".format(CSS),
        "<h1>08 反向指令训练对预览 · {0}</h1>".format(e(title)),
        '<div class="sub">{0}　　A + <span style="color:#c78b5e">forward</span> → A\''
        '（07 做的）　｜　A\' + <span style="color:#6ad19b">reverse</span> → A'
        '（<b>训练时真喂的那对</b>）</div>'.format(e(note)),
        '<div class="stats">',
        '<div class="stat"><b>{0}</b><span>06 给的记录</span></div>'.format(n_input),
        '<div class="stat"><b>{0}</b><span>判过合格（{1}）</span></div>'.format(
            n_accepted, "{0:.1f}%".format(100.0 * n_accepted / n_input) if n_input else "-"),
        '<div class="stat"><b>{0}</b><span>阶梯走完还是不行</span></div>'.format(n_exhausted),
        '<div class="stat"><b>{0}</b><span>源图不在盘上</span></div>'.format(n_nosrc),
        '<div class="stat"><b>{0}</b><span>还没判完（重跑接着走）</span></div>'.format(
            max(0, n_pending)),
        "</div>",
    ]
    body.extend(render_card(it) for it in items)
    if not items:
        body.append('<div class="card">这个子集还没有判过合格的 A\'。'
                    '请提供旧格式 selected_images.jsonl；当前 v10 输出需先适配。</div>')
    body.append("</body></html>")

    out = Path(args.output_file)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(body), encoding="utf-8")
    log.info("→ %s（%.1f MB，%d 对）",
             out, out.stat().st_size / 1024.0 / 1024.0, len(items))


if __name__ == "__main__":
    main()
