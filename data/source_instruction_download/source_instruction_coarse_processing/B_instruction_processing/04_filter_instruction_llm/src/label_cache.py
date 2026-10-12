# encoding=utf-8
"""跨数据集共享的「指令 -> 标注」缓存（SQLite）。

**为什么需要它。** 04 改成一个数据集一个目录后，去重只会在单个叶子内部发生。
实测：按叶子独立跑需要 942,537 次 LLM 调用，全局去重只需 895,299 次 ——
同一句 "remove the background" 在 gie 和 imgedit 各标一次，多花 47,238 次（5.0%）。
把去重状态提到阶段级缓存，跑每个叶子前先查、只把 miss 送 LLM，标完写回，
跨叶子的重复就只标一次。顺带回答「新数据集接进来怎么只标新增部分」：
天然只有 miss 会送 LLM。

**为什么主键不能只是指令哈希。** 标注是 f(指令, prompt, taxonomy, 模型) 的函数。
只用指令哈希的话，将来改了 prompt.py 的系统提示或 taxonomy.py 的 enum，缓存会照旧
命中，把旧 taxonomy 下的标注贴到新流程上 —— 静默错位，不报错、条数还全对得上。
所以主键是三元组 (prompt_version, engine, key_sha256)。

prompt_version 由代码算出而非手工维护版本号 —— 手工的迟早忘了改。
build_system_prompt() 已经把 taxonomy 的 PARTS/OPERATIONS/ASPECTS 插值进去了，
所以哈希它的输出就同时覆盖了 prompt 和 taxonomy 两个文件。
"""

import hashlib
import json
import os
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS labels (
    prompt_version TEXT NOT NULL,
    engine         TEXT NOT NULL,
    key_sha256     TEXT NOT NULL,
    instruction    TEXT NOT NULL,
    label_json     TEXT NOT NULL,
    PRIMARY KEY (prompt_version, engine, key_sha256)
) WITHOUT ROWID;
"""


def key_hash(instruction_key_text):
    """指令键的 sha256。

    用哈希而非原文做主键：键最长 1,882 字符、4.6% 含换行，定长好索引。
    原文另存一列 —— 缓存要能自证、能人工核查，不能只剩哈希。
    """
    return hashlib.sha256(instruction_key_text.encode("utf-8")).hexdigest()


def prompt_fingerprint():
    """当前 prompt + taxonomy 的指纹（sha256 前 12 位）。

    改了提示词或 enum，指纹自动变，旧标注自动不命中 —— 不必问 LLM，
    也不必记得改版本号。
    """
    from . import prompt as prompt_mod

    return hashlib.sha256(
        prompt_mod.build_system_prompt().encode("utf-8")
    ).hexdigest()[:12]


class LabelCache:
    """(prompt_version, engine, key_sha256) -> label

    并发：多个叶子同时跑时各自开连接，写入用 INSERT OR IGNORE，
    WAL 模式下读写不互斥。
    """

    def __init__(self, path, prompt_version=None, engine=None):
        self.path = str(path)
        parent = os.path.dirname(self.path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        self.prompt_version = prompt_version or prompt_fingerprint()
        self.engine = engine
        self.conn = sqlite3.connect(self.path, timeout=60)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def _engine(self, engine):
        e = engine or self.engine
        if not e:
            raise ValueError("engine 未指定 —— 不同模型的标注不该互相顶替")
        return e

    def get_many(self, keys, engine=None, also_engines=()):
        """批量查。返回 {instruction_key: label}，未命中的键不出现在结果里。

        also_engines：额外接受哪些 engine 的标注。默认空 —— 不同模型的结果
        不该互相顶替。唯一的正当用法是存量那 895,299 条，它的 engine 是
        "gemini-3.5-flash-lite + gemini-3.6-flash"：首轮全量用 3.5-flash-lite，
        3.6-flash 只用于 non_human 重标补漏，逐条区分不出来，所以两个名字都写在
        engine 里 —— 至少能看出是哪两个模型混的。要用就在命令行显式写出来，
        别设默认值。

        本 engine 的优先级最高，also_engines 按给定顺序兜底。
        """
        e = self._engine(engine)
        order = [e] + [x for x in also_engines if x != e]
        out = {}
        keys = list(keys)
        for src in order:
            todo = [k for k in keys if k not in out]
            if not todo:
                break
            for i in range(0, len(todo), 500):
                chunk = todo[i : i + 500]
                by_hash = {key_hash(k): k for k in chunk}
                qs = ",".join("?" * len(by_hash))
                sql = (
                    "SELECT key_sha256, label_json FROM labels "
                    "WHERE prompt_version=? AND engine=? AND key_sha256 IN ({0})".format(qs)
                )
                for h, label_json in self.conn.execute(
                    sql, [self.prompt_version, src] + list(by_hash)
                ):
                    out[by_hash[h]] = json.loads(label_json)
        return out

    def put_many(self, rows, engine=None):
        """批量写。rows: [(instruction_key, label_dict), ...]

        INSERT OR IGNORE —— 并发跑多个叶子时同一句可能被两边同时标出来，
        先到先得即可，不必报错。
        """
        e = self._engine(engine)
        payload = [
            (
                self.prompt_version,
                e,
                key_hash(k),
                k,
                json.dumps(label, ensure_ascii=False),
            )
            for k, label in rows
            if k and label
        ]
        if not payload:
            return 0
        cur = self.conn.executemany(
            "INSERT OR IGNORE INTO labels "
            "(prompt_version, engine, key_sha256, instruction, label_json) "
            "VALUES (?,?,?,?,?)",
            payload,
        )
        self.conn.commit()
        return cur.rowcount

    def count(self, engine=None):
        if engine is None and self.engine is None:
            row = self.conn.execute(
                "SELECT COUNT(*) FROM labels WHERE prompt_version=?",
                (self.prompt_version,),
            ).fetchone()
        else:
            row = self.conn.execute(
                "SELECT COUNT(*) FROM labels WHERE prompt_version=? AND engine=?",
                (self.prompt_version, self._engine(engine)),
            ).fetchone()
        return row[0]

    def engines(self):
        """库里有哪些 (prompt_version, engine) 组合，各多少条。"""
        return [
            (pv, e, n)
            for pv, e, n in self.conn.execute(
                "SELECT prompt_version, engine, COUNT(*) FROM labels "
                "GROUP BY prompt_version, engine ORDER BY COUNT(*) DESC"
            )
        ]

    def close(self):
        self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
