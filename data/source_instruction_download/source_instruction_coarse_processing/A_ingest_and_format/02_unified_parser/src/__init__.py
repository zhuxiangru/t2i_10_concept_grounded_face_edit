# encoding=utf-8
"""统一解析器包（Phase 2）。

把所有数据源解析成 UNIFIED_SCHEMA_V3 定义的统一格式。

模块划分：
  schema.py     统一 schema 定义 + 校验
  readers.py    原始格式读取（JSON/JSONL/CSV/Parquet/目录）
  parsers/      每个数据源的字段映射
  dispatcher.py 按配置批量调度
"""
