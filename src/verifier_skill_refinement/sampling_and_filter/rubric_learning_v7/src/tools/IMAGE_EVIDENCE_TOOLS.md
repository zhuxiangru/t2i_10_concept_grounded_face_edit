# 独立配准与视觉证据工具

2026-09-13：按用户要求，把配准、对齐叠图和原来的六种共享证据拆成独立工具。每个工具有单独的 Python 模块、函数入口和命令行入口。它们可单独调用，也可由标注页面或其他上层流程组合。

## 1. 独立配准/证据工具与构图测量工具

| 工具模块 | Python 入口 | 职责与输入 |
|---|---|---|
| [zoom_registration.py](zoom_registration.py) | `estimate_zoom_registration` | 两张图片 → 统一缩放与横纵平移的几何估计 |
| [similarity_registration.py](similarity_registration.py) | `estimate_similarity_registration` | 两张图片 → 允许旋转的相似变换估计 |
| [aligned_blend_50.py](aligned_blend_50.py) | `create_aligned_blend_50` | 两张图片＋已计算的配准结果 → 对齐后 50% 叠图 |
| [blend_50.py](blend_50.py) | `create_blend_50` | 两张图片 → 原坐标 50% 叠图 |
| [difference_heatmap.py](difference_heatmap.py) | `create_difference_heatmap` | 两张图片 → 差异热力图 |
| [lightness_change.py](lightness_change.py) | `create_lightness_change` | 两张图片 → 有方向的明暗变化图 |
| [chroma_change.py](chroma_change.py) | `create_chroma_change` | 两张图片 → Lab 色彩变化幅度图 |
| [canny_black.py](canny_black.py) | `create_canny_black` | 两张图片 → 黑底 Canny 边缘比较图 |
| [canny_overlay.py](canny_overlay.py) | `create_canny_overlay` | 两张图片 → Canny 叠原图 |
| [composition_scale.py](composition_scale.py) | `measure_composition_scale` | 两张图片 → 独立检测主体框、画布比例和尺度变化量 |
| [face_landmark_registration.py](face_landmark_registration.py) | `estimate_face_landmark_registration` | 两张图片＋显式 YuNet 模型 → 五点人脸关键点的 zoom/similarity 几何估计 |

两种配准工具有不同的模型和独立入口，不做自动相互回退。`aligned_blend_50` 不执行特征匹配，也不重新估计或修改变换；它只消费调用方提供的结果。

`composition_scale` 是另一条证据路径：它不做像素配准，而是在源图和候选图中独立检测人脸或人物，返回检测框相对画布的宽高、面积、中心和目标/源比值。人脸框还会带有眼睛、嘴部、脸缘和肤色等 `feature_support` 观察字段，帮助发现帽子误检或遮挡情况；这些字段不产生质量分。它适用于指令明确要求放大、近距离取景或裁切的构图检查；检测失败或主体绑定不清时保留状态，不能用来产生质量分。若级联模型在代表性样本上仍不稳定，可在后续增加 YuNet 或 MediaPipe 后端，但应保持后端可选且显式记录。详见 [`COMPOSITION_SCALE.md`](COMPOSITION_SCALE.md)。

`face_landmark_registration` 是独立的人脸关键点配准路径，不会自动回退到 SIFT，也不会自动下载模型。它需要 OpenCV Zoo 的 YuNet ONNX 模型（建议保存为 `tools/models/face_detection_yunet_2023mar.onnx`），利用双眼、鼻子和双嘴角五个有序关键点估计 zoom 或允许旋转的 similarity 变换。缺少模型、脸部检测失败或少于三个关键点支持时返回 `unavailable`；成功结果仍是待复核的几何假设，不是质量分。

### Zoom 指令的证据覆盖规则

当 instruction 明确要求放大、镜头靠近或裁切时，检查 zoom 后的局部属性或保持范围只能使用已经估计并人工确认的对齐证据：`aligned_sift_zoom`、`aligned_yunet_zoom`；若任务明确允许头部旋转/倾斜，则可使用对应的 `aligned_*_similarity`。这些叠图把源图映射到候选画布后再比较局部。

原坐标的 `blend_50`、`difference_heatmap`、`lightness_change`、`chroma_change`、`canny_black` 和 `canny_overlay` 在 zoom/crop 任务中会把合法的整体位移误显示为差异，因此不能作为该任务局部保持或编辑质量的判断证据。它们可以保留作工具诊断或非 zoom 任务的共享证据；不能用来否定对齐叠图的观察。`composition_scale` 仍可提供人物占画布比例这一独立几何事实，但不替代对齐局部比较。

共同的 SIFT 匹配、读图、几何序列化在私有模块 `_registration_common.py` 中；读图、Lab、边缘着色和 PNG 编码等基础操作在 `_visualization_common.py` 中。实际配准模型和每一种证据图的生成逻辑各自在对应工具模块中。

## 2. 函数调用

配准函数返回可 JSON 序列化的字典。图像函数返回 OpenCV BGR 顺序的 `uint8` 数组，不写文件；需要 PNG 时由调用方编码、保存或通过命令行生成。

```python
import cv2
from rubric_learning_v7.tools.zoom_registration import estimate_zoom_registration
from rubric_learning_v7.tools.aligned_blend_50 import create_aligned_blend_50
from rubric_learning_v7.tools.difference_heatmap import create_difference_heatmap

registration = estimate_zoom_registration("source.png", "target.png")
if registration["status"] == "estimated":
    overlay = create_aligned_blend_50(
        "source.png", "target.png", registration=registration
    )
    cv2.imwrite("aligned_overlay.png", overlay)

heatmap = create_difference_heatmap("source.png", "target.png")
cv2.imwrite("heatmap.png", heatmap)
```

旋转场景单独调用 `estimate_similarity_registration`。上层依据任务允许的几何变化选择工具。所有工具只提供几何或图像证据；不解释任务要求，不产生图片质量分、H/E/P 分或原子缺陷标签。

## 3. 独立命令行

在 `sampling_and_filter` 目录中运行。两种配准工具将 JSON 输出到标准输出：

```bash
python -m rubric_learning_v7.tools.zoom_registration source.png target.png > zoom.json
python -m rubric_learning_v7.tools.similarity_registration source.png target.png > similarity.json
```

七种图像工具各自写一个 PNG，并输出生成结果 JSON：

```bash
python -m rubric_learning_v7.tools.aligned_blend_50 source.png target.png aligned.png --registration zoom.json
python -m rubric_learning_v7.tools.blend_50 source.png target.png blend.png
python -m rubric_learning_v7.tools.difference_heatmap source.png target.png heatmap.png
python -m rubric_learning_v7.tools.lightness_change source.png target.png lightness.png
python -m rubric_learning_v7.tools.chroma_change source.png target.png chroma.png
python -m rubric_learning_v7.tools.canny_black source.png target.png canny_black.png
python -m rubric_learning_v7.tools.canny_overlay source.png target.png canny_overlay.png
```

构图测量工具输出 JSON，不写 PNG：

```bash
python -m rubric_learning_v7.tools.composition_scale source.png target.png
python -m rubric_learning_v7.tools.composition_scale source.png target.png --subject person
```

YuNet 人脸关键点配准也输出 JSON；选择模型后分别运行两种模式：

```bash
python -m rubric_learning_v7.tools.face_landmark_registration source.png target.png \
  --mode zoom --model-path tools/models/face_detection_yunet_2023mar.onnx
python -m rubric_learning_v7.tools.face_landmark_registration source.png target.png \
  --mode similarity --model-path tools/models/face_detection_yunet_2023mar.onnx
```

图像输出目录应已存在。默认不覆盖已有输出；显式使用 `--overwrite` 可以替换输出文件，输入图片和配准 JSON 始终受保护。

配准 CLI 的退出码为：估计成功 `0`、证据不足 `2`、调用错误 `1`。图像工具成功为 `0`、错误为 `1`。图像 Python 函数在输入无效时抛出异常，不生成表示“没有问题”的占位图。

## 4. 配准结果的含义

两个配准工具采用同一结果结构：

| 字段 | 含义 |
|---|---|
| `tool` / `model` | 明确记录调用了哪个工具，以及是否允许旋转 |
| `status` | 工具执行状态：`estimated`、`unavailable`、`error` |
| `reason_code` / `reason` | 未匹配、读取失败等原因 |
| `src_path` / `tgt_path` / `source_size` / `target_size` | 本次输入与解码后像素尺寸 |
| `transform` | 正向、反向矩阵；像素缩放倍数；平移；旋转角度 |
| `source_region.polygon_xy` | 候选四角映射回原图后的区域；顺序对应左上、右上、右下、左下 |
| `source_region.bounds_xyxy` | 上述多边形的轴对齐包围框；有旋转时不能把它当成精确裁剪框 |
| `valid_overlap` | 两图有效重合多边形及其占候选画布的几何面积比例 |
| `matching` | 特征点数、匹配数、内点数、残差及内点分布范围 |
| `correspondences` | 每一对匹配点的坐标、描述子距离、内点状态和重投影残差 |
| `review_status` | 得到估计后为 `pending`，表示尚未确认整个受保护区域是否都适用此变换 |

这里的 `status` 属于配准执行结果，不是原子检查项的 `pass/fail`。缺少支持时，`transform` 和区域信息为空，不返回恒等矩阵假装对齐成功。内点比例与残差是几何支持信息，不能转成质量分。

像素坐标基于 OpenCV 解码后的图像；连续图像范围记为 `[0, width] × [0, height]`。矩阵方向为源图到候选。`rotation_degrees_ccw` 的正方向与 OpenCV `getRotationMatrix2D` 相同。像素倍数不自动代表内容放大程度，还需结合两图分辨率和返回区域解释。

当前沿用已审阅试验的 SIFT 设置：最多 8000 个特征、对比度阈值 0.02、双向距离比 0.75，重复点对合并。缩放搜索范围为 `(0.2, 10)`。配准入口可指定重投影容差（默认 5 个候选像素）、RANSAC 迭代上限（默认 6000）和随机种子；这些是估计参数，不是图片质量门槛。

## 5. 图像坐标与证据解释

原来的六种图保持已有行为：以源图为网格，候选尺寸不同时进行双线性缩放，不做特征配准。热力图沿用每对图片内部归一化的 HOT 映射；明暗图保留变亮／变暗方向；色彩图只表示 Lab a/b 变化幅度；Canny 使用 40/120，红色为源图边缘、青色为候选边缘、白色为重合边缘，叠原图底图亮度为 28%。对于明确 zoom/crop 指令，这六种原坐标图不用于局部保持判断，局部判断改用对齐叠图。

`aligned_blend_50` 使用候选画布，把源图按给定矩阵映射过去，只在有效重合区域中混合 50%。无源图支持的像素保留候选自身，避免用黑色填充造成伪暗边。它核对配准结果的输入路径、尺寸和模型，拒绝失败结果、其他图片的结果、剪切及不符合模型的旋转。

现有标注服务的六个 `kind` 路由已改为调用这些独立工具；`spatial_geometry_verifier._build_visualisations` 仅作为旧调用方的组装兼容层。新增的配准与对齐叠图有独立入口，尚未增加自动调度或新的页面按钮。

## 6. 验证与后续范围

```bash
python -m pytest -q rubric_learning_v7/tests
```

覆盖已知裁剪放大、局部编辑干扰、已知旋转、无特征与错误输入、旋转区域反推、叠图有效重合区、错误配准绑定及输出文件保护。六种旧图另做提取前后像素一致性核对。

2026-09-13 验证结果：v7 全部 **60 项测试通过**；同尺寸与不同尺寸两组输入的六种旧图共 12 份输出，与拆分前逐像素一致。三个已审阅 zoom 样本的倍数与平移估计也与原试验一致（倍数约 1.910247、1.902620、1.863296）。构图测量工具新增独立测试，结果只记录检测事实和比例，不参与评分。

继续沿用用户已认可的当前效果。更多真实样本的泛化能力在后续实际使用中观察，遇到不能解决的 case 再定向修改。
