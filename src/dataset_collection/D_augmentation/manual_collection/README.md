# D_augmentation/manual_collection

**人工/Agent 采集的原始编辑对数据**

本目录存放通过 MCP、agent 调用桌面软件（美图秀秀、盒子蛋糕等）采集的图像编辑数据。

---

## 目录结构

```
D_augmentation/manual_collection/
├── meitu_xiuxiu/          美图秀秀采集的编辑对
├── box_cake/              盒子蛋糕采集的编辑对
└── README.md              本文件
```

---

## 为什么需要这个目录

现有数据集（Pico/ImgEdit/InterEdit 等）都是**学术数据集**，编辑类型和质量有限：
- **Pico/ImgEdit**: 基于 Stable Diffusion / InstantStyle 生成，伪影明显
- **InterEdit**: SDXL Inpainting，质量稍好但仍有 SD 特征
- **缺失类目严重**: `face/makeup`、`face/skin`、`hair/accessories` 在现有数据里几乎为零

**商业软件产出的编辑对**（美图秀秀、盒子蛋糕）：
- 真实用户场景的编辑类型（美颜、磨皮、染发、贴纸）
- 质量远高于 SD 生成（专业模型 + 人工后处理）
- 正好覆盖学术数据集缺失的类目

---

## 数据格式

每个子目录下放置：

### 1. 图像文件
```
meitu_xiuxiu/
├── images/
│   ├── case_001_src.jpg
│   ├── case_001_tgt.jpg
│   ├── case_002_src.jpg
│   ├── case_002_tgt.jpg
│   └── ...
```

### 2. 元数据 JSONL
```jsonl
{"uid": "meitu_001", "src": "images/case_001_src.jpg", "tgt": "images/case_001_tgt.jpg", "instruction": "美白磨皮", "software": "meitu_xiuxiu", "collected_at": "2026-08-15"}
{"uid": "meitu_002", "src": "images/case_002_src.jpg", "tgt": "images/case_002_tgt.jpg", "instruction": "染发成棕色", "software": "meitu_xiuxiu", "collected_at": "2026-08-15"}
```

**必需字段**：
- `uid`: 唯一标识符（格式：`<source>_<序号>`）
- `src`: 原图相对路径
- `tgt`: 编辑后图像相对路径
- `instruction`: 编辑指令（中文或英文）
- `software`: 采集来源（`meitu_xiuxiu` / `box_cake` / ...）
- `collected_at`: 采集日期（YYYY-MM-DD）

**可选字段**：
- `collector`: 采集者（人名或 agent ID）
- `notes`: 备注（操作步骤、参数等）
- `quality_score`: 质量评分（1-5）

---

## 采集方式

### Agent MCP 调用

通过 MCP (Model Context Protocol) 调用桌面软件 API：
1. Agent 打开软件
2. 加载原图
3. 执行编辑操作（根据指令）
4. 保存结果图
5. 记录元数据到 JSONL

示例命令（伪代码）：
```python
# Agent 通过 MCP 调用美图秀秀
result = mcp.call("meitu_xiuxiu.beautify", {
    "input_image": "src.jpg",
    "operation": "skin_smooth",
    "intensity": 0.8
})
# 保存 result["output_image"]，记录到 metadata.jsonl
```

### 人工操作记录

如果软件没有 API：
1. 人工在软件里完成编辑
2. 保存 src/tgt 图对
3. 手动填写 `metadata.jsonl`

---

## 接入 Pipeline

采集完成后，数据回流到上游 `A_ingest_and_format` 做统一解析，再走 `B_instruction_processing` 的筛选：

1. **编写 Parser** — 在 `A_ingest_and_format/02_unified_parser/src/parsers/` 下新建：
   - `meitu_parser.py`
   - `boxcake_parser.py`

2. **注册数据源** — 在 `02_unified_parser/configs/sources_config.py` 添加：
   ```python
   {
       "key": "meitu",
       "name": "Meitu Xiuxiu / Manual Collection",
       "path": "{0}/../D_augmentation/manual_collection/meitu_xiuxiu/metadata.jsonl".format(DATA_BASE),
       "fmt": "jsonl",
       "enabled": True,
   }
   ```

3. **重跑 02-04** — 新数据会自动走完 parse → rule filter → LLM 标注

---

## 当前状态

🚧 **待采集** — 目录结构已建立，等待数据采集开始

**预期规模**（每个软件）：
- 最小测试：30 条（验证 pipeline）
- 中等规模：500-1000 条（补充缺失类目）
- 理想规模：5000+ 条（成为主要数据源之一）

---

## 备注

- **版权**: 采集的原图应来自无版权限制的数据集（FFHQ、CelebA 等）或自拍照（获得授权）
- **不存代码**: 本目录只存**数据**（图像 + 元数据），采集脚本/agent 代码放在其他地方
- **Agent 日志**: 如果通过 agent 采集，可选地保留操作日志到 `logs/` 子目录
