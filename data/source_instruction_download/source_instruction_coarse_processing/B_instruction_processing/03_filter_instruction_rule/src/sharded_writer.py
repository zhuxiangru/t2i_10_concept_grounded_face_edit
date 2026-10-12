# encoding=utf-8
"""按 (source_name, source_subset) 把 03 的四路产出分发到各自目录。

直接照搬 A_ingest_and_format/02_unified_parser/src/dispatcher.py 的 ShardedWriter，
只把「两个 role」换成「四条路」。落盘规则与 02 完全一致，不另立一套。
"""

import json
from pathlib import Path

# 路 -> 输出文件名。四条路各一个文件，下游 glob `**/hc_pending.jsonl`
# 就精确拿到待判的那批，不必再维护「哪个文件是哪一路」的对照表。
ROUTE_FILENAME = {
    "keep": "hc_keep.jsonl",
    "pending": "hc_pending.jsonl",
    "bypass": "hc_bypass.jsonl",
    "drop": "hc_drop_samples.jsonl",
}


class ShardedWriter:
    """按 (source_name, source_subset) 把记录分发到各自目录。

    落盘路径 `<root>/<source_name>/<source_subset>/<路对应文件名>`，两段都是
    记录里的**字段原值**，不做任何加工 —— 路径和字段一对一可逆，下游不需要
    知道额外规则。代价是 `pico-banana-400k/pico/sft` 这类前缀会重复一次。

    subset 含 `/`（如 `hqedit/edit`）时自然成为多层目录，因此各数据集的目录深度
    不齐（`ultraedit/` 两层、`hqedit/edit/` 三层）。下游 glob 一律用 `**` 配文件名，
    不要按固定层数写。

    文件句柄惰性打开：一次全量会落到 21 个目录，但单个数据源只碰自己那几个。

    与 02 的差别只有一处：drop 路不落全量，只按 reason 限额抽样，且**限额按叶子计**
    —— 拆开之后每个叶子都要能独立人工核查误杀，共用一个全局限额会让小数据集抽不到样。
    """

    def __init__(self, root, drop_samples_per_reason=200):
        self.root = Path(root)
        self.drop_samples_per_reason = drop_samples_per_reason
        self._handles = {}
        self.counts = {}
        # 叶子 -> {reason: 已抽样数}，drop 限额按叶子独立计
        self._drop_sampled = {}
        # 叶子 -> 各类明细计数，close() 时写进该叶子的 hc_stats.json
        self.detail = {}

    @staticmethod
    def _segments(value, field):
        """把字段值切成路径段，拒绝会跳出 root 的取值。"""
        parts = [p for p in str(value or "").split("/") if p]
        if not parts:
            raise ValueError("{0} 为空，无法定位输出目录".format(field))
        for p in parts:
            if p == ".." or p.startswith("/"):
                raise ValueError("{0} 含非法路径段 {1!r}".format(field, p))
        return parts

    def _key(self, rec):
        name = self._segments(rec.get("source_name"), "source_name")
        subset = self._segments(rec.get("source_subset"), "source_subset")
        return tuple(name + subset)

    def _detail(self, key):
        d = self.detail.get(key)
        if d is None:
            d = {
                "source_name": key[0],
                "source_subset": "/".join(key[1:]),
                "verdicts": {},
                "keep_by_category": {},
                "bypass_by_reason": {},
                "drop_by_reason": {},
            }
            self.detail[key] = d
        return d

    @staticmethod
    def _bump(counter, name):
        counter[name] = counter.get(name, 0) + 1

    def _open(self, key, route):
        handle = self._handles.get((key, route))
        if handle is None:
            leaf = self.root.joinpath(*key)
            leaf.mkdir(parents=True, exist_ok=True)
            handle = open(leaf / ROUTE_FILENAME[route], "w", encoding="utf-8")
            self._handles[(key, route)] = handle
            self.counts[(key, route)] = 0
        return handle

    def write(self, rec, route, reason=None, category=None):
        """写一条记录。

        drop 路只在该叶子该 reason 未超限额时落盘，但**计数一律照记** ——
        统计要的是全量 drop 数，抽样只是留档。
        """
        if route not in ROUTE_FILENAME:
            raise ValueError("未知路 {0!r}，无法决定输出文件名".format(route))
        key = self._key(rec)
        detail = self._detail(key)
        self._bump(detail["verdicts"], route)

        if route == "keep":
            if category is not None:
                self._bump(detail["keep_by_category"], category)
        elif route == "bypass":
            if reason is not None:
                self._bump(detail["bypass_by_reason"], reason)
        elif route == "drop":
            if reason is not None:
                self._bump(detail["drop_by_reason"], reason)
            # 抽样限额按 (叶子, reason) 计
            sampled = self._drop_sampled.setdefault(key, {})
            if sampled.get(reason, 0) >= self.drop_samples_per_reason:
                return
            sampled[reason] = sampled.get(reason, 0) + 1

        handle = self._open(key, route)
        handle.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self.counts[(key, route)] += 1

    def close(self):
        """关闭所有句柄，并在每个叶子目录写一份 hc_stats.json 供对账。

        统计以 detail 为准而非文件行数 —— drop 路的落盘数是抽样后的，
        与真实 drop 数不同，混用会让全局对账对不上。
        """
        for handle in self._handles.values():
            handle.close()
        for key, detail in self.detail.items():
            leaf = self.root.joinpath(*key)
            leaf.mkdir(parents=True, exist_ok=True)
            verdicts = detail["verdicts"]
            stats = dict(detail)
            stats["total_records"] = sum(verdicts.values())
            stats["drop_samples_written"] = self.counts.get((key, "drop"), 0)
            with open(leaf / "hc_stats.json", "w", encoding="utf-8") as f:
                json.dump(stats, f, ensure_ascii=False, indent=2)
        self._handles.clear()

    def leaves(self):
        """已写出的叶子目录（相对 root），按路径排序。"""
        return sorted("/".join(key) for key in self.detail)
