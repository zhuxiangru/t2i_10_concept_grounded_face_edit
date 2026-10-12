#!/usr/bin/env python3
"""数据加载工具

统一的测试数据加载接口，支持多种格式。
"""

import json
import os
from pathlib import Path
from typing import List, Dict, Any


def load_test_cases(data_path: str) -> List[Dict[str, Any]]:
    """加载测试数据

    支持三种格式：
    1. 目录路径 - 加载目录下所有 .json 文件
    2. JSON 文件 - 单个 case
    3. JSONL 文件 - 每行一个 case

    Args:
        data_path: 数据文件路径或目录路径

    Returns:
        测试 case 列表
    """
    if os.path.isdir(data_path):
        # 目录：加载所有 JSON 文件
        cases = []
        for filename in sorted(os.listdir(data_path)):
            if filename.endswith('.json'):
                filepath = os.path.join(data_path, filename)
                with open(filepath, 'r') as f:
                    cases.append(json.load(f))
        return cases
    elif data_path.endswith('.json'):
        # 单个 JSON 文件
        with open(data_path, 'r') as f:
            return [json.load(f)]
    elif data_path.endswith('.jsonl'):
        # JSONL 文件
        cases = []
        with open(data_path, 'r') as f:
            for line in f:
                line = line.strip()
                if line:
                    cases.append(json.loads(line))
        return cases
    else:
        raise ValueError(f"不支持的数据路径格式: {data_path}")


def load_single_case(case_path: str) -> Dict[str, Any]:
    """加载单个测试 case

    Args:
        case_path: JSON 文件路径

    Returns:
        单个测试 case
    """
    with open(case_path, 'r') as f:
        return json.load(f)
