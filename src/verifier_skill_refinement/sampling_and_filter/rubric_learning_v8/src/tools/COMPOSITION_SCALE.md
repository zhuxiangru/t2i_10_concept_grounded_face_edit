# `composition_scale` 构图尺度测量工具

`composition_scale` 与 SIFT/RANSAC 配准是两条不同的证据路径。配准寻找源图像素与候选图像素的对应关系；本工具分别在两张图中检测人物或人脸，再比较检测框相对画布的尺寸和位置。它适用于“放大人物”“镜头更近”“裁到肩部以上”等构图要求，即使背景、衣服或其他实体已经被大幅改写，也可以提供构图事实。

工具只返回检测框和几何比值，不判断指令是否授权，不产生质量分、H/E/P 或原子缺陷。检测到多个主体时，结果会标记 `review_status: needs_subject_binding`；最大框只是临时主检测，不能当作已经完成对象绑定。

## Python 调用

```python
from rubric_learning_v7.tools.composition_scale import measure_composition_scale

result = measure_composition_scale(source_path, target_path, subject="face")
if result["status"] == "estimated":
    print(result["measurements"])
```

默认 `subject="face"` 使用 OpenCV 自带的正面人脸 Haar 分类器，并在 Haar 框可疑时用 OpenCV 眼睛级联的成对检测补充脸框，不需要下载模型。这个补充用于降低帽子等高对比物体的误检，但仍需要查看 `review_status`。每个返回的人脸框还带有 `feature_support` 观察字段，记录眼睛、嘴部、脸框边缘、肤色区域和可能的遮挡提示；这些字段用于校对候选框，不是额外的质量分或硬门槛。`subject="person"` 使用 OpenCV 自带 HOG 人体检测器；它对姿态、遮挡和风格化图像更容易返回 `unavailable`，因此只作为可选诊断。

当前没有内置鼻子级联，`feature_support.nose` 会明确写出 `available=false`，不能把它解释成“鼻子不存在”。如果需要五点关键点来估计局部人脸变换，可使用独立的 [`face_landmark_registration.py`](face_landmark_registration.py)；它需要显式提供 YuNet ONNX 模型。本工具不会静默下载模型，也不会自动把不同后端的结果混成一个质量判断。

## 输出含义

关键字段如下：

| 字段 | 含义 |
|---|---|
| `status` | 工具状态：`estimated`、`unavailable`、`error` |
| `source_detections` / `target_detections` | 各图独立检测到的全部候选框 |
| `primary_source` / `primary_target` | 当前按面积最大的临时主框 |
| `*.feature_support` | 每个脸框的眼睛、嘴部、边缘、肤色和遮挡观察事实；缺失特征不转成分数 |
| `measurements.width_ratio_target_over_source` | 候选框宽度占画布比例 ÷ 源图框宽度占画布比例 |
| `measurements.height_ratio_target_over_source` | 对应的高度比例 |
| `measurements.area_ratio_target_over_source` | 对应的面积比例 |
| `measurements.center_delta_normalized_xy` | 主框中心相对画布位置的变化 |
| `review_status` | `pending` 或 `needs_subject_binding` |

这些比值是几何观察量，不是“放大合格”或“放大失败”。是否达到任务要求需要结合 instruction contract 和人工/MLLM 复核；当前没有内置统一阈值。

## CLI

```bash
python -m rubric_learning_v7.tools.composition_scale source.png target.png
python -m rubric_learning_v7.tools.composition_scale source.png target.png --subject person
```

退出码：`estimated=0`、`unavailable=2`、`error=1`。JSON 输出到标准输出，不写入输入图，也不生成叠图。若需要可视化检测框，应由调用方另行绘制，避免把检测框误认为像素对齐结果。

## 边界

- 人脸框变大可以支持“面部在画面中占比变大”的观察，但不能单独证明摄影机真实移动；
- 场景替换、服装变化和人物姿态变化不会自动变成缺陷；它们只会降低像素配准的适用性；
- 没有可靠检测或主体对应关系不清时，保留 `unavailable`/`needs_subject_binding`，不能填入数值质量分；
- 该工具暂不接入标注页面，也不自动替代 MLLM 或人工语义判断。
