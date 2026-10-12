# 数据源统一处理重构计划

## 目标

1. **彻底检查**每个数据源的原始字段和抽取字段
2. **拆分处理逻辑**：每个数据源独立解析代码
3. **统一输出 schema**：支持 single-turn 和 multi-turn
4. **保留完整信息**：source_info 字段保留原始数据
5. **灵活调度**：支持顺序/并行处理所有数据源

## 数据源清单

### Single-Turn 数据源（relation: "single"）

| 数据源 | 子集 | 规模 | 状态 |
|--------|------|------|------|
| GPT-Image-Edit-1.5M | hqedit/edit | ~? | 待检查 |
| GPT-Image-Edit-1.5M | hqedit/generate | ~? | 待检查 |
| GPT-Image-Edit-1.5M | omniedit/original | ~? | 待检查 |
| GPT-Image-Edit-1.5M | omniedit/rewrite | ~? | 待检查 |
| GPT-Image-Edit-1.5M | omniedit/complex | ~? | 待检查 |
| GPT-Image-Edit-1.5M | ultraedit | ~? | 待检查 |
| Pico-Banana-400K | pico/sft | ~? | 待检查 |
| Pico-Banana-400K | pico/preference | ~? | 待检查 |
| ImgEdit | 多个子集 | ~? | 待检查 |
| SEED-Data-Edit | Part-1, Part-2 | ~? | 待检查 |
| FFHQ-Makeup | bare2makeup (parallel) | ~18K | 待检查 |
| SFHQ-T2I | 合成人脸 | ~122K | 待检查 |
| FFE-Bench | 表情编辑 | ~6K | 待检查 |

### Multi-Turn 数据源（relation: "sequential"）

| 数据源 | 子集 | 规模 | 状态 |
|--------|------|------|------|
| Pico-Banana-400K | pico/multi-turn | 77K 序列<br>306K turns | ✅ 已修复 |
| Inter-Edit | 交互式编辑 | 11.6K | 待检查 |
| SEED-Data-Edit | 可能有多轮？ | ~? | 待确认 |
| ImgEdit | motion-change？ | ~? | 待确认 |

## 统一 Schema 设计

### 核心字段（所有数据源共用）

```python
{
  # === 基本信息 ===
  "uid": str,                    # 唯一标识
  "source_dataset": str,         # 数据集名称 (pico-banana-400k, gpt-image-edit-1.5m, ...)
  "source_subset": str,          # 子集名称 (pico/sft, hqedit/edit, ...)
  
  # === 任务类型 ===
  "task_type": str,              # "edit" | "generation"
  "relation": str,               # "single" | "sequential" | "parallel"
  
  # === Single-turn 字段 ===
  "instruction": str,            # 单条指令（relation="single" 时使用）
  "src_image_ref": str,          # 源图片路径/URL
  "tgt_image_ref": str | list,   # 目标图片（single时str, parallel时list）
  
  # === Multi-turn 字段 ===
  "instructions": list[str],     # 多条指令（relation="sequential" 时使用）
  "intermediate_images": list[str],  # 中间图片
  "final_image_ref": str,        # 最终图片
  "turn_index": int | None,      # Turn 索引（展开后的记录）
  "previous_turns": list[str],   # 前序指令
  "parent_sequence_uid": str | None,  # 指向序列的 UID
  
  # === 元信息 ===
  "edit_type": str | None,       # 编辑类型 (makeup, pose, style, ...)
  "source_info": dict,           # 原始数据（原封不动保留）
  
  # === 可选扩展字段（数据源特定） ===
  "extra": dict                  # 数据源特有字段
}
```

### Relation 类型说明

```python
# Single: 单步编辑
{
  "relation": "single",
  "instruction": "Make the person smile",
  "src_image_ref": "img1.jpg",
  "tgt_image_ref": "img2.jpg"
}

# Sequential: 链式多步编辑
{
  "relation": "sequential",
  "instructions": ["step1", "step2", "step3"],
  "src_image_ref": "img0.jpg",
  "intermediate_images": ["img1.jpg", "img2.jpg"],
  "final_image_ref": "img3.jpg"
}

# Parallel: 并行多分支（如 FFHQ-Makeup）
{
  "relation": "parallel",
  "instructions": ["", "", ""],  # 待填充
  "src_image_ref": "bare.jpg",
  "tgt_image_ref": ["makeup1.jpg", "makeup2.jpg", "makeup3.jpg"]
}
```

## 重构步骤

### Phase 1: 检查阶段（为每个数据源建立档案）

目录结构：
```
src/dataset_collection/02_inspect_all_sources/
├── README.md
├── inspect/
│   ├── inspect_gie_hqedit.py
│   ├── inspect_gie_omniedit.py
│   ├── inspect_pico_sft.py
│   ├── inspect_pico_multiturn.py
│   ├── inspect_interedit.py
│   ├── inspect_imgedit.py
│   ├── inspect_seed.py
│   ├── inspect_ffhq_makeup.py
│   └── ...
├── reports/
│   ├── gie_hqedit_fields.md
│   ├── pico_sft_fields.md
│   ├── pico_multiturn_fields.md
│   └── ...
└── scripts/
    └── run_all_inspections.sh
```

每个 inspect 脚本做什么：
1. 读取原始数据（前100条样本）
2. 列出所有字段及其类型
3. 统计字段覆盖率
4. 生成示例记录
5. 输出 report

### Phase 2: 统一抽取层（Unified Parser）

目录结构：
```
src/dataset_collection/03_unified_parser/
├── README.md
├── schema.py                  # 统一 Schema 定义
├── parsers/
│   ├── __init__.py
│   ├── base.py               # BaseParser 抽象类
│   ├── gie_parser.py         # GPT-Image-Edit 解析器
│   ├── pico_parser.py        # Pico-Banana 解析器（single + multi）
│   ├── interedit_parser.py   # Inter-Edit 解析器
│   ├── imgedit_parser.py     # ImgEdit 解析器
│   ├── seed_parser.py        # SEED 解析器
│   ├── ffhq_parser.py        # FFHQ-Makeup 解析器
│   └── ...
├── registry.py               # 数据源注册表
├── dispatcher.py             # 调度器（顺序/并行）
└── tests/
    └── test_all_parsers.py
```

### Phase 3: 执行层

```
src/dataset_collection/04_run_unified_extraction/
├── configs/
│   ├── all_sources.yaml      # 所有数据源配置
│   ├── single_turn_only.yaml
│   └── multi_turn_only.yaml
├── run.py                    # 主执行脚本
└── outputs/
    ├── unified_all.jsonl     # 所有数据统一格式
    ├── unified_single.jsonl  # 只有 single-turn
    └── unified_multi.jsonl   # 只有 multi-turn
```

## 详细设计

### 1. BaseParser 抽象类

```python
# src/dataset_collection/03_unified_parser/parsers/base.py

from abc import ABC, abstractmethod
from typing import Iterator, Dict, Any

class BaseParser(ABC):
    """所有数据源解析器的基类"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.dataset_name = self.get_dataset_name()
    
    @abstractmethod
    def get_dataset_name(self) -> str:
        """返回数据集名称"""
        pass
    
    @abstractmethod
    def parse(self, input_path: str) -> Iterator[Dict[str, Any]]:
        """
        解析原始数据，返回统一格式的记录
        
        每个记录必须包含：
        - uid
        - source_dataset
        - source_subset
        - relation
        - source_info (原始数据)
        - ... 其他统一字段
        """
        pass
    
    def validate_record(self, record: Dict[str, Any]) -> bool:
        """验证记录是否符合 schema"""
        required_fields = ['uid', 'source_dataset', 'relation', 'source_info']
        return all(field in record for field in required_fields)
```

### 2. 数据源注册表

```python
# src/dataset_collection/03_unified_parser/registry.py

from typing import Dict, Type
from .parsers.base import BaseParser
from .parsers.gie_parser import GIEParser
from .parsers.pico_parser import PicoSingleParser, PicoMultiParser
# ... 其他导入

class ParserRegistry:
    """数据源解析器注册表"""
    
    _parsers: Dict[str, Type[BaseParser]] = {
        # GPT-Image-Edit-1.5M
        "gie:hqedit": GIEParser,
        "gie:omniedit": GIEParser,
        "gie:ultraedit": GIEParser,
        
        # Pico-Banana
        "pico:sft": PicoSingleParser,
        "pico:preference": PicoSingleParser,
        "pico:multi-turn": PicoMultiParser,
        
        # Inter-Edit
        "interedit": InterEditParser,
        
        # ... 其他数据源
    }
    
    @classmethod
    def get_parser(cls, source_key: str, config: dict) -> BaseParser:
        """根据数据源 key 获取对应的解析器"""
        parser_class = cls._parsers.get(source_key)
        if parser_class is None:
            raise ValueError(f"Unknown source: {source_key}")
        return parser_class(config)
    
    @classmethod
    def list_sources(cls) -> list:
        """列出所有已注册的数据源"""
        return list(cls._parsers.keys())
```

### 3. 调度器（支持并行）

```python
# src/dataset_collection/03_unified_parser/dispatcher.py

from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import List, Dict
import json

class Dispatcher:
    """统一调度器，支持顺序/并行执行"""
    
    def __init__(self, config_file: str):
        self.config = self._load_config(config_file)
        self.sources = self.config['sources']
    
    def run_sequential(self, output_file: str):
        """顺序执行所有数据源"""
        with open(output_file, 'w') as fout:
            for source_key, source_config in self.sources.items():
                print(f"[INFO] Processing {source_key}...")
                parser = ParserRegistry.get_parser(source_key, source_config)
                
                for record in parser.parse(source_config['input_path']):
                    if parser.validate_record(record):
                        fout.write(json.dumps(record, ensure_ascii=False) + '\n')
    
    def run_parallel(self, output_dir: str, max_workers: int = 4):
        """并行执行所有数据源（每个输出到单独文件）"""
        with ProcessPoolExecutor(max_workers=max_workers) as executor:
            futures = {}
            
            for source_key, source_config in self.sources.items():
                future = executor.submit(
                    self._process_source,
                    source_key,
                    source_config,
                    f"{output_dir}/{source_key.replace(':', '_')}.jsonl"
                )
                futures[future] = source_key
            
            for future in as_completed(futures):
                source_key = futures[future]
                try:
                    n_records = future.result()
                    print(f"[DONE] {source_key}: {n_records} records")
                except Exception as e:
                    print(f"[ERROR] {source_key}: {e}")
    
    @staticmethod
    def _process_source(source_key: str, config: dict, output_file: str) -> int:
        """处理单个数据源（用于并行执行）"""
        parser = ParserRegistry.get_parser(source_key, config)
        n_records = 0
        
        with open(output_file, 'w') as fout:
            for record in parser.parse(config['input_path']):
                if parser.validate_record(record):
                    fout.write(json.dumps(record, ensure_ascii=False) + '\n')
                    n_records += 1
        
        return n_records
```

### 4. 配置文件示例

```yaml
# src/dataset_collection/04_run_unified_extraction/configs/all_sources.yaml

sources:
  # GPT-Image-Edit-1.5M
  gie:hqedit:
    input_path: ../03_source_image_download/gie_download/hqedit_gpt_edit.json
    subset: hqedit/edit
    enabled: true
  
  gie:omniedit:
    input_path: ../03_source_image_download/gie_download/omniedit_gpt.json
    subset: omniedit/original
    enabled: true
  
  # Pico-Banana
  pico:sft:
    input_path: ../03_source_image_download/pico_download/sft.jsonl
    subset: pico/sft
    enabled: true
  
  pico:multi-turn:
    input_path: ../03_source_image_download/pico_download/multi-turn.jsonl
    subset: pico/multi-turn
    output_mode: both  # sequences + turns
    enabled: true
  
  # Inter-Edit
  interedit:
    input_path: ../03_source_image_download/interedit_download/data/metadata/
    enabled: true
  
  # ... 其他数据源

output:
  unified_all: outputs/unified_all.jsonl
  unified_single: outputs/unified_single.jsonl
  unified_multi_seq: outputs/unified_multi_sequences.jsonl
  unified_multi_turns: outputs/unified_multi_turns.jsonl
```

## 执行计划

### Step 1: 检查所有数据源（1-2天）
```bash
cd src/dataset_collection/
mkdir -p 02_inspect_all_sources/{inspect,reports,scripts}

# 为每个数据源写检查脚本
# 运行所有检查
bash 02_inspect_all_sources/scripts/run_all_inspections.sh

# 生成 reports
```

### Step 2: 实现统一解析层（2-3天）
```bash
mkdir -p 03_unified_parser/{parsers,tests}

# 实现 schema.py
# 实现 base.py
# 为每个数据源实现 Parser
# 实现 registry.py 和 dispatcher.py
# 编写测试
```

### Step 3: 运行统一抽取（1天）
```bash
mkdir -p 04_run_unified_extraction/{configs,outputs}

# 配置所有数据源
# 运行顺序/并行抽取
python -m run --config configs/all_sources.yaml --mode parallel

# 验证输出
```

### Step 4: 集成到现有 pipeline
```bash
# 替换 01_filter_user_text_experiments 的输入
# 更新后续处理脚本使用统一格式
```

## 优先级

### 高优先级（立即执行）
1. ✅ Pico multi-turn（已完成修复）
2. ⬜ GIE 所有子集（数据量大）
3. ⬜ Pico single-turn (sft, preference)
4. ⬜ Inter-Edit（multi-turn）

### 中优先级
5. ⬜ ImgEdit
6. ⬜ SEED-Data-Edit
7. ⬜ FFHQ-Makeup

### 低优先级
8. ⬜ SFHQ-T2I
9. ⬜ FFE-Bench

## 输出目标

最终得到：
- ✅ 每个数据源的完整字段档案
- ✅ 统一的 schema（支持 single/sequential/parallel）
- ✅ 独立的解析器（每个数据源一个）
- ✅ 灵活的调度器（顺序/并行）
- ✅ 完整保留 source_info
- ✅ 可扩展架构（添加新数据源只需实现新 Parser）

这样我们就有了一个可维护、可扩展的数据处理 pipeline！
