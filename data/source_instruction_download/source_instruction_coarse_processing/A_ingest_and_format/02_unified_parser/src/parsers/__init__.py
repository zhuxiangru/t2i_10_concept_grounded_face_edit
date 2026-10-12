# encoding=utf-8
"""Parsers 包初始化：自动导入所有 Parser 触发 @register 装饰器。"""

from .registry import get_parser, get_parser_class, list_parsers, register
from .base import BaseParser

# 导入所有 Parser 模块，触发 @register
# 注：SEED / FFHQ-Makeup / FFE-Bench 三个人脸数据集已于 2026-08-11 从 pipeline 移除
# （理由见 configs/sources_config.py 末尾），parser、reader、配置条目一并删除；
# 磁盘上的原始数据仍保留。人脸源图改用 face_pool_parser（FFHQ / CelebAMask-HQ）。
from . import (
    gie_parser,
    pico_parser,
    interedit_parser,
    imgedit_parser,
    sfhq_parser,
    face_pool_parser,
)

__all__ = [
    "BaseParser",
    "register",
    "get_parser",
    "get_parser_class",
    "list_parsers",
]
