# A 轮原子检查项标注页面

入口文件是 [atomic_check_annotate_generated.html](atomic_check_annotate_generated.html)，已包含推荐的 4 组、40 张候选和 350 条待标检查记录。`atomic_check_annotate.html` 是生成模板。

## 打开方式

在存放图片的服务器终端运行：

```bash
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter
python3 -m rubric_learning_v7.scripts.pairwise_annotation_server \
  --html rubric_learning_v7/annotation/atomic_check_annotate_generated.html \
  --allow /home/featurize/work/t2i_10_concept_grounded_face_edit/data \
  --port 8767 --bind 127.0.0.1
```

保持终端运行，在同一台机器的浏览器访问 **http://127.0.0.1:8767/annotate.html**。如果在自己的电脑上使用远程服务器，先通过编辑器的“端口转发”转发服务器的 **8767** 端口，再打开转发地址。直接双击 HTML 无法生成六种辅助图。

页面复用现有服务的图片和证据接口；按钮中的路径以页面地址为基准，也可用于保留相对路径的端口代理。

## 标注和保存

1. 从第一组 `gen1` 开始，逐项选择状态、填写观察事实，再勾选实际使用的原图、候选或辅助证据。也可先标各组 `gen1`–`gen3`。
2. 已确认“不符合”的项目可新建缺陷编号；同一候选的同一事实复用同一编号。多个工具或 ROI 发现同一事实，不新增检查项。
3. 有歧义时填“待复核”；图像证据不足用“无法判断”，工具失败用“工具错误”。不适用必须符合每项展开显示的适用条件，并说明原因。
4. 清单中的粗项已标为试点占位。使用“检查项边界建议”和候选备注记录拆分、合并或遗漏，不在单张候选临时增删清单。
5. 进度自动保存到当前浏览器、当前访问地址。使用“备份进度 JSON”保留副本，可通过“导入进度”恢复。页面会校验样本及检查项版本；覆盖已有填写前会提示。
6. 完成后交付“导出标注 JSONL”。导出包含全部 350 条记录及完成标记，未标项保留 `status: null`。A 轮所有 `score`、`severity`、`confidence` 与尚未确定的 H/E/P 用途均保持为空。

六种共享证据全部保留：50% 叠图、差异热力图、明暗变化、色彩变化、Canny 黑底、Canny 叠原图。切换按钮查看，点击图像放大；原图与候选还可并排放大。辅助图按原图网格比较，尺寸不同时候选会缩放；复合裁切任务须结合授权范围解释差异。

## 重新生成

```bash
python3 -m rubric_learning_v7.scripts.build_atomic_check_annotation \
  --output rubric_learning_v7/annotation/atomic_check_annotate_generated.html
```

检查项是当前任务的 A 轮草案，保留文档中已有 `SMILE-01`–`SMILE-05` 的含义，新增 `SMILE-03b`、`SMILE-06a`、`SMILE-06b`。每个微笑主组 8 项、相邻表情组 8 项、复合帽子组 11 项。清单修改会改变版本指纹，旧标签不会被悄悄套用到新定义。
