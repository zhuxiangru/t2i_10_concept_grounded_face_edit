# 图片无损保存规范 + 各数据集原生分辨率核实 (2026-07-30)

本项目所有数据集图片**必须无损保存**：保持来源原生分辨率与原始编码字节，
**绝不二次压缩、绝不缩放**。本文档记录已核实结论与待下载数据集的强制规则。

## 铁律：只写原始字节，绝不 PIL re-save

- ✅ 允许：`f.write(raw_bytes)`、`tar.extractfile(member)` 直抽、`iter_content` 流式写、
  `rsync -a`、`unzip`（都不解码不重编码，byte 级一致）。
- ❌ 禁止：`Image.open(...).save(...)`、`resize`、`thumbnail`、`convert` 后落盘、
  任何带 `quality=` 的重编码。这些会二次压缩，即使肉眼看不出也损失了原始信息。
- parquet 内嵌图（HF `image` = struct{bytes,path}）：直接取 `rec['bytes']` 写文件，
  **不要**经 PIL。已用 MD5 验证 byte-identical（见 FFE-Bench）。

## 已核实：8 个数据集，已落盘图全部原生分辨率、无重压缩

| # | 数据集 | 角色 | 落盘方式 | 原生分辨率 | 核实 |
|---|---|---|---|---|---|
| 1 | GPT-Image-Edit-1.5M (HQ-Edit+OmniEdit+UltraEdit) | 编辑数据 | tar extractfile / parquet 直写字节 | 多样, 采样至 1920×1080 | ✅ 代码无 re-save + 实测 |
| 2 | Pico-Banana-400K | 编辑数据 | iter_content 流式写 | 多样, 长边多为 1024 | ✅ 代码无 re-save + 实测 |
| 3 | Inter-Edit-Train | 编辑数据 | **图待下** (tar extractfile) | 源为原始 PNG | ⏳ 下载时守铁律 |
| 4 | ImgEdit | 编辑数据 | **图待下** (Singleturn tar extractfile) | 源在 tar, parquet 仅存路径 | ⏳ 下载时守铁律 |
| 5 | SEED-20K | 序列编辑 | unzip 原文件 | 512×512 (官方上限) | ✅ 实测 |
| 6 | FFHQ-Makeup | 源图池 | unzip 原文件 | 512×512 (官方上限) | ✅ 实测 |
| 7 | SFHQ-T2I | 源图池 | rsync -a (byte 一致) | 1024×1024 | ✅ 实测 |
| 8 | FFE-Bench (human) | 源图池 | parquet bytes 直写 | 多样 688×1536~1600×656 | ✅ MD5 byte-identical |

## 注意点

- **512 是天花板不是我们压的**：FFHQ-Makeup / SEED 官方只发布到 512×512，
  更高清版本上游未提供，非本项目丢失。
- **最高分辨率源**：SFHQ-T2I 1024²（源图池高保真首选）；FFE 最高边 1536。
- **待下两个 (Inter-Edit / ImgEdit)**：写下载脚本时必须用 `tar.extractfile` 直抽字节
  落盘，禁止任何 PIL 重存。下载后需抽样复核 byte 级一致。
