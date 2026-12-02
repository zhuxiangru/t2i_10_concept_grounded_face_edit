"""JSONL 的低内存读取和有界任务调度。"""
import json
import errno
import logging
import os
import time
from concurrent.futures import FIRST_COMPLETED, wait


class StableReader:
    """ESTALE 后按完整行边界重开；文件身份或内容元数据变化则停止。"""

    def __init__(self, path, signature=None, offset=0):
        self.path = path
        self.signature = signature
        self.offset = offset
        self.stream = None

    def close(self):
        stream, self.stream = self.stream, None
        if stream is not None:
            try:
                stream.close()
            except OSError as exc:
                if exc.errno != errno.ESTALE:
                    raise

    def readline(self):
        for attempt in range(4):
            try:
                if self.stream is None:
                    self.stream = open(self.path, "rb")
                    st = os.fstat(self.stream.fileno())
                    signature = (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)
                    if self.signature is not None and signature != self.signature:
                        self.close()
                        raise RuntimeError(f"读取期间文件已变化，不能按旧偏移续读：{self.path}；请停止并发写入后重跑")
                    self.signature = signature
                    self.stream.seek(self.offset)
                line = self.stream.readline()
                self.offset += len(line)
                return line
            except OSError as exc:
                if exc.errno != errno.ESTALE:
                    raise
                self.close()
                if attempt == 3:
                    raise
                logging.warning("文件句柄失效，%s 秒后从字节 %d 重开（%d/3）：%s",
                                attempt + 1, self.offset, attempt + 1, self.path)
                time.sleep(attempt + 1)


def iter_jsonl(path):
    reader = StableReader(path)
    try:
        while line := reader.readline():
            if line.strip():
                yield json.loads(line)
    finally:
        reader.close()


class JsonlOffsetIndex:
    """只保留 UID 和字节偏移；重复 UID 与原字典加载器一样取最后一条。"""

    def __init__(self, path):
        self.path = path
        self.offsets = {}
        reader = StableReader(path)
        try:
            while True:
                offset = reader.offset
                line = reader.readline()
                if not line:
                    break
                if line.strip():
                    record = json.loads(line)
                    if "uid" in record:
                        self.offsets[record["uid"]] = offset
            self.signature = reader.signature
        finally:
            reader.close()

    def __len__(self):
        return len(self.offsets)

    def get(self, uid, default=None):
        offset = self.offsets.get(uid)
        if offset is None:
            return default
        reader = StableReader(self.path, self.signature, offset)
        try:
            return json.loads(reader.readline())
        finally:
            reader.close()


class MultiFileOffsetIndex:
    """Map UID to its last eligible record across ordered JSONL files."""

    def __init__(self):
        self.locations = {}

    def __len__(self):
        return len(self.locations)

    def add(self, path, needed_uids=None, accept=None):
        if not os.path.isfile(path):
            return
        reader = StableReader(path)
        try:
            while True:
                offset = reader.offset
                line = reader.readline()
                if not line:
                    break
                if not line.strip():
                    continue
                record = json.loads(line)
                uid = record.get("uid")
                if uid and (needed_uids is None or uid in needed_uids) and (accept is None or accept(record)):
                    self.locations[uid] = (path, reader.signature, offset)
        finally:
            reader.close()

    def get(self, uid, default=None):
        location = self.locations.get(uid)
        if location is None:
            return default
        path, signature, offset = location
        reader = StableReader(path, signature, offset)
        try:
            return json.loads(reader.readline())
        finally:
            reader.close()


def bounded_completed(records, submit, limit):
    """消费一个已完成任务后才补充任务，不保留全部输入或全部 Future。"""
    records = iter(records)
    pending = {}
    exhausted = False
    while pending or not exhausted:
        while not exhausted and len(pending) < limit:
            try:
                record = next(records)
            except StopIteration:
                exhausted = True
                break
            pending[submit(record)] = record
        if pending:
            done, _ = wait(pending, return_when=FIRST_COMPLETED)
            while done:
                future = done.pop()
                yield future, pending.pop(future)
