# DP11: Agent Hallucination Self-Check — 视觉幻觉自检

**Trigger**: 永远触发
**What to check**: 主 agent 或前面几个 subagent 的判断，有没有"说丢了但没丢"或"说没有但有"的幻觉？

---

## 为什么单列这个 DP

用户在两轮 rationale 里多次揭示 agent 的**视觉幻觉**问题:
- s1 (`gie_a094072f9e66e5cd`): agent 说海报文字丢了，实际没丢
- gie_587e17043d5dbe0f: agent 说原图和 tgt 图都没找到叶子，但原图有

这是 subagent 层的**判断可靠性**问题，不是判分标准问题。V4 强制在流程末尾加一个 "sanity check" subagent，独立复验前面 subagent 的**存在性/缺失性**判断。

---

## 触发时机

DP11 是 Phase 2 汇总之后的**元层校验**，不是与其他 DP 并行。执行流程：

1. 收集前面 DP1-DP10 subagent 的所有 evidence
2. 提取里面所有的**存在性/缺失性 claim**:
   - "X is missing in tgt"
   - "X is not present in src"
   - "X was removed"
   - "X was added"
3. 起 DP11 subagent, 让它**只针对这些 claim** 复验

## 判分规则

**DP11.1 — 双向复验：包括所有变化 claim, 不只是存在性**

对上游 subagent (DP1/3/4/5/9/10 等) 的**每个 evidence_item**独立复验:

**存在性/缺失性 claim**:
- "X missing in tgt" → DP11 看 tgt 图, X 真的没有吗？
- "X added in tgt" → DP11 看 src 图, X 真的原本没有吗？
- "X removed" → DP11 看 tgt 图, X 真的消失吗？

**变化 claim (关键, 治幻觉主要靠这个)**:
上游 evidence_item 的 src 描述和 tgt 描述, DP11 都要复核:
- 上游说 "src 面部平滑, tgt 面部有细节" → DP11 看两图, 差异真的存在吗?
- 上游说 "src 皮草领大, tgt 皮草领缩小" → 尺寸真的变了吗?
- 上游说 "src PUMA logo 清晰, tgt logo 变糊" → 真的变糊吗?

**DP11.1b — 数字/百分比强制独立复测 (关键)**:

如果上游 evidence_item 里的 src/tgt 描述含**具体数字或百分比**（如 "17-19%", "10-15% enlargement", "距顶 100px", "增大 20%"）:

- DP11 subagent **必须**独立看两图, 自己给出对应数字/百分比
- 比较上游数字 vs 独立数字:
  - **差 ≤ 20%** (相对): 保留原 certainty
  - **差 20-50%**: certainty **降一级** (certain → plausible → speculative)
  - **差 > 50% 或方向相反**: certainty **降到 speculative** (视为幻觉)
- 上游报 "certain" 但独立测量落在阈值边界 (如 SOP 说 "10-15%" 判 fail, 独立测量正好 ~10%): certainty **必须降到 plausible**

原因: 上游 subagent 常给"具体数字"给自己壮胆报 certain, 实际是目测估算, 误差大. 只有 DP11 独立复测才能校准.

**DP11.2b — spatial claim 必须像素工具验证 (治 co-hallucination)**:

vision model 估算图像内像素坐标/百分比时 **两个 subagent 会共同高估**同一现象
(相似 model, 相似先验). DP11 独立视觉复测**不够独立**. 因此 spatial DP
(DP6 主体位置/尺寸, DP13 aspect) 的 certain-level claim **必须**用像素工具验证:

**触发条件**:
- 上游是 DP6/DP13/DP12
- Evidence 含**位置/尺寸百分比**或**像素坐标**
- 上游 certainty = "certain"
- shift 幅度在 10-30% 之间 (>30% 视觉估算相对可靠)

**Subagent Bash 环境可用工具** (已预装, 可直接 import):
- Pillow 12.1 (`from PIL import Image, ImageChops`)
- OpenCV 4.13 (`import cv2`, 含 Haar cascade / SIFT / ORB / template matching)
- NumPy 2.4
- scikit-image 0.26 (`from skimage.feature import ORB, match_descriptors`, `from skimage.transform import AffineTransform`, `from skimage.measure import ransac`)
- matplotlib

**验证方法 (推荐几种, 由具体 claim 类型选)**:

**方案 1 — 主体位置漂移** (推荐, 用 ORB + RANSAC 算 affine):
```python
import cv2, numpy as np
src = cv2.imread('<src_path>', cv2.IMREAD_GRAYSCALE)
tgt = cv2.imread('<tgt_path>', cv2.IMREAD_GRAYSCALE)
orb = cv2.ORB_create(nfeatures=1000)
k1, d1 = orb.detectAndCompute(src, None)
k2, d2 = orb.detectAndCompute(tgt, None)
bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
matches = sorted(bf.match(d1, d2), key=lambda m: m.distance)[:100]
src_pts = np.array([k1[m.queryIdx].pt for m in matches], dtype=np.float32)
tgt_pts = np.array([k2[m.trainIdx].pt for m in matches], dtype=np.float32)
# 归一化坐标 (除以 frame 尺寸) 再算 affine, 结果就是 frame fraction 单位
src_norm = src_pts / [src.shape[1], src.shape[0]]
tgt_norm = tgt_pts / [tgt.shape[1], tgt.shape[0]]
M, inliers = cv2.estimateAffinePartial2D(src_norm, tgt_norm, method=cv2.RANSAC,
                                         ransacReprojThreshold=0.02)
# M 是 2x3 affine [[a, b, tx], [c, d, ty]]
# tx/ty 是 frame fraction 单位的位移, sqrt(a**2+b**2) 是 scale
```

**方案 2 — 人脸检测** (仅当主体是人脸):
```python
import cv2
for img_path in [src_path, tgt_path]:
    img = cv2.imread(img_path)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    cascade = cv2.CascadeClassifier(cv2.data.haarcascades +
                                    'haarcascade_frontalface_default.xml')
    faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5)
    for (x, y, w, h) in faces:
        print(f'face at ({x/img.shape[1]:.2f}, {y/img.shape[0]:.2f}), '
              f'size ({w/img.shape[1]:.2f}, {h/img.shape[0]:.2f})')
```

**方案 3 — 模板匹配** (在 tgt 里找 src 的某个 crop):
```python
import cv2
src = cv2.imread(src_path)
tgt = cv2.imread(tgt_path)
# 从 src 裁一个 subject 区域, 在 tgt 里搜索
tpl = src[y0:y1, x0:x1]
result = cv2.matchTemplate(tgt, tpl, cv2.TM_CCOEFF_NORMED)
_, max_val, _, max_loc = cv2.minMaxLoc(result)
# max_loc 是 tgt 里最匹配位置的左上角坐标
```

**方案 4 — 简单 aspect + 尺寸对比** (最简, 只查外框):
```bash
sips -g pixelWidth -g pixelHeight <src>
sips -g pixelWidth -g pixelHeight <tgt>
```

**判定规则**:
- 无法用像素工具验证 (缺 face detection 等) → certainty 强制降到 plausible
- 像素工具确认与上游数字吻合 (差 <5pp) → 保留 certain
- 像素工具确认差 5-15pp → 降 certain → plausible
- 像素工具确认差 >15pp → 降到 speculative

**DP11.2b 逃生舱 — Haar 在 stylize/illustration 图上不可靠 (v4.9)**:

**背景**: OpenCV Haar cascade 是在 realistic frontal face 上训练的, 遇到
stylize/illustration/cartoon 类图会失败:
- 漏检**小尺寸风格化头** (v4.9 smoke5b case 2 pico_7dff9f12c4cadba9: src
  头部只占 1-2% 面积, Haar 完全漏)
- 在**深色 texture**上误触发 (case 2: Haar 在下方 body 上误报 y=0.429 for src)
- 只检测**部分 stylized face** 边缘 (case 2 tgt: Haar 报 y_top=0.062 但实际
  脸延伸到 y=0.50, 部分脸误认为"脸出框")

v4.9 实证: 两个错误 Haar 数字合起来让 v4.9 subagent 判 "face out-of-frame",
DP1=1 severe, verdict fail severe — 实际应 pass. **纯工具错误导致 verdict 翻转**.

**触发跳过 Haar 的条件** (任一满足):
1. op 前缀是 `stylize_*` (stylize_preserve_id / stylize_symbolic)
2. 指令含 "cartoon / anime / illustration / painting / stylize / animation" 类风格词
3. src 图**主体面积 < 5%** (Haar 训练集里的脸通常 >10% 图像)
4. src 图**平均色饱和度 > 0.6** (卡通/插画通常高饱和)
5. src 图**Laplacian variance < 100** (低细节, 平坦色块 = 插画特征)

Bash 检测代码:
```python
import cv2, numpy as np
src = cv2.imread(src_path)
hsv = cv2.cvtColor(src, cv2.COLOR_BGR2HSV)
sat_mean = hsv[:,:,1].mean() / 255.0
gray = cv2.cvtColor(src, cv2.COLOR_BGR2GRAY)
lap_var = cv2.Laplacian(gray, cv2.CV_64F).var()
is_stylized = sat_mean > 0.6 or lap_var < 100
print(f"src stylize check: sat_mean={sat_mean:.2f}, lap_var={lap_var:.0f}, is_stylized={is_stylized}")
```

**触发后 fallback**:
1. 优先用 **ORB/SIFT feature-match** 替代 Haar (更稳健, 不依赖训练类别)
2. ORB 也失败 (<20 matches) → 走**视觉判断** (Read 图, subagent 主观描述 bbox)
3. 记录 `"tool_verification": "tool_unreliable_for_stylized"` + reason
4. certainty 强制降到 **plausible** (不允许基于不可靠 tool 数字判 certain)

**Anchor**: `pico_7dff9f12c4cadba9` (v4.9 smoke5b case 2)
- src Haar 报 y_top=0.429 (**误报**, 实际 y_top≈0), tgt Haar 报 0.062 (**部分脸**)
- v4.9 subagent 拿错误数字算 shift → 判 face out-of-frame → DP1=1 severe
- v4.9 manual verify (fresh subagent 视觉复看) 确认 tgt 脸完整, DP1 应 = 7-8 pass
- v4.10 逃生舱触发: 指令含 "stylized" → 跳 Haar → 用 ORB 或视觉 → 得 pass ✓

原因: v4.2 case1 (pico_ea85) 证明单纯"视觉独立复测"抓不住 co-hallucination.
v4.2 subagent 和 DP11 两个 vision model 都报"右侧主体位移 24-29%",
独立第三方视觉测量报"位移 5-6%". 只有工具级像素测量能提供 ground truth.
但 v4.9 case 2 反过来揭示: **工具本身也可能不可靠, 特定 domain (stylize) 必须
识别并绕过**.

**DP11.2c — 非空间物件 claim 用 SSIM 复测 (治 DP4/DP9 co-hallucination)**:

v4.3 case1 (pico_ea85) 暴露: DP11.2b 只治了 spatial claim, 但**非空间**的
claim (物件形状/文字/表情/纹理) 仍靠视觉复核, 两个 vision subagent 依然
共同幻觉 (笑容/耳环/海报字都被误报为"变了"实际没变).

**触发条件**:
- 上游是 DP4/DP9 (preserve 类, 非空间)
- Evidence 描述**特定物件的形状/身份/文字/纹理** (**不含整体色调/明暗**, 那是 HSV/LAB 的活)
- 上游 certainty 是 certain 或 plausible

**验证方法** — **SSIM + Color histogram 双轴对比** (v4.5, 治 SSIM 结构导向问题):

v4.4 实测发现: 分辨率不同的两图, SSIM 完全没变的物件也只有 0.83-0.88;
真色差变化 (夹克棕→黑) 也只有 0.84. 两者差 0.01, SSIM 单轴不可分辨.

必须同时算**结构相似度** (SSIM) 和**颜色相似度** (Bhattacharyya distance)
才能区分 "真没变" vs "色变结构没变" vs "真变了".

```python
import cv2
import numpy as np
from skimage.metrics import structural_similarity as ssim

src_gray = cv2.imread(src_path, cv2.IMREAD_GRAYSCALE)
tgt_gray = cv2.imread(tgt_path, cv2.IMREAD_GRAYSCALE)
src_color = cv2.imread(src_path)  # BGR
tgt_color = cv2.imread(tgt_path)

def compute_ssim_color(src_g, tgt_g, src_c, tgt_c):
    """Return (ssim, color_dist) for a matched crop pair (already sized)."""
    ssim_val = ssim(src_g, tgt_g, data_range=255)
    src_hsv = cv2.cvtColor(src_c, cv2.COLOR_BGR2HSV)
    tgt_hsv = cv2.cvtColor(tgt_c, cv2.COLOR_BGR2HSV)
    hs = cv2.calcHist([src_hsv], [0,1], None, [50,60], [0,180,0,256])
    ht = cv2.calcHist([tgt_hsv], [0,1], None, [50,60], [0,180,0,256])
    cv2.normalize(hs, hs); cv2.normalize(ht, ht)
    cd = cv2.compareHist(hs, ht, cv2.HISTCMP_BHATTACHARYYA)
    return ssim_val, cd

# Step 0 (v4.6, 一次性): 选未修改控制区算 baseline
# 例: 天花板/车顶/背景边缘 - 指令未提及, 全图 tone shift 都会体现
# control_bbox 由 subagent 手动指定 (基于 evidence context) 或用简单启发式:
#   如: 图像顶部 15% 一条 (天花板/天空), 或左上角 20x20 patch
ctrl_sx, ctrl_sy, ctrl_sw, ctrl_sh = <control_bbox_src>
ctrl_tx, ctrl_ty, ctrl_tw, ctrl_th = <control_bbox_tgt>
ctrl_h = min(ctrl_sh, ctrl_th)
ctrl_w = min(ctrl_sw, ctrl_tw)
ctrl_src_g = cv2.resize(src_gray[ctrl_sy:ctrl_sy+ctrl_sh, ctrl_sx:ctrl_sx+ctrl_sw], (ctrl_w, ctrl_h))
ctrl_tgt_g = cv2.resize(tgt_gray[ctrl_ty:ctrl_ty+ctrl_th, ctrl_tx:ctrl_tx+ctrl_tw], (ctrl_w, ctrl_h))
ctrl_src_c = cv2.resize(src_color[ctrl_sy:ctrl_sy+ctrl_sh, ctrl_sx:ctrl_sx+ctrl_sw], (ctrl_w, ctrl_h))
ctrl_tgt_c = cv2.resize(tgt_color[ctrl_ty:ctrl_ty+ctrl_th, ctrl_tx:ctrl_tx+ctrl_tw], (ctrl_w, ctrl_h))
baseline_ssim, baseline_color_dist = compute_ssim_color(ctrl_src_g, ctrl_tgt_g, ctrl_src_c, ctrl_tgt_c)
print(f"BASELINE (control region): SSIM={baseline_ssim:.3f}, color_dist={baseline_color_dist:.3f}")

# Step 1: 定位 evidence.location crop bbox
sx, sy, sw, sh = <src_crop_bbox>
tx, ty, tw, th = <tgt_crop_bbox>  # 同 src 或 template match 找

src_gray_crop = src_gray[sy:sy+sh, sx:sx+sw]
tgt_gray_crop = tgt_gray[ty:ty+th, tx:tx+tw]
src_color_crop = src_color[sy:sy+sh, sx:sx+sw]
tgt_color_crop = tgt_color[ty:ty+th, tx:tx+tw]

# Step 2: resize 对齐
h_target = min(src_gray_crop.shape[0], tgt_gray_crop.shape[0])
w_target = min(src_gray_crop.shape[1], tgt_gray_crop.shape[1])
src_g_r = cv2.resize(src_gray_crop, (w_target, h_target))
tgt_g_r = cv2.resize(tgt_gray_crop, (w_target, h_target))
src_c_r = cv2.resize(src_color_crop, (w_target, h_target))
tgt_c_r = cv2.resize(tgt_color_crop, (w_target, h_target))

# Step 3-4: SSIM + color_dist (用 compute_ssim_color helper)
ssim_val, color_dist = compute_ssim_color(src_g_r, tgt_g_r, src_c_r, tgt_c_r)

# Step 5 (v4.6): excess 值 = crop 值 - baseline
excess_ssim = ssim_val - baseline_ssim
excess_color = color_dist - baseline_color_dist

print(f"crop SSIM={ssim_val:.3f} (excess {excess_ssim:+.3f}), "
      f"color_dist={color_dist:.3f} (excess {excess_color:+.3f})")
```

**判定规则** (SSIM + color_dist 组合 → certainty 修正):

**分辨率不同图对 SSIM 天花板 ~0.88, 完全 identical 也难到 0.9.
所以阈值放宽:**

| SSIM | color_dist | 判定 | 例子 |
|---|---|---|---|
| > 0.80 | < 0.35 | **speculative** (结构+颜色都相似, 幻觉) | 笑容/耳环没变 |
| > 0.80 | > 0.50 | **certain-color-only** (结构没变但颜色变了, 真色差) | 夹克棕→黑 |
| > 0.80 | 0.35-0.50 | plausible (中间态) | 轻微色差 |
| 0.65-0.80 | < 0.35 | plausible (结构轻微变, 颜色没变) | 分辨率/风格漂移 |
| 0.65-0.80 | > 0.35 | plausible (结构+颜色都轻变) | 中等变化 |
| < 0.65 | 任意 | 保留原 certainty (结构真变) | 窗外场景全变 |
| **crop 定位失败** | — | 保留原 certainty | — |

**v4.6 修正: 全图色调漂移下 color_dist 需 baseline 归一化 (关键)**:

v4.5 case1 (pico_ea85) 实测暴露: 整图有 warm→cool tone shift, 每个 crop
color_dist 都被推高到 0.4-0.8+, **所有 evidence 都被判成"色变"**, 一处
hallucination 都识别不出. 但用户人工验证 mouth/earring/PUMA/URDY 都是幻觉.

**问题**: color_dist 单纯测两个 crop 的 HSV 直方图距离, 无法区分"局部真色变"
vs "全图 tone shift 的一部分".

**修法 — Baseline 控制区归一化**:

Step 1: 选一个**未修改控制区** (指令未提及, 通常是天花板/背景框架/边缘不动物):
```python
# 例: pico_ea85 车顶天花板, 位置 [0, 0, W_src, int(H_src*0.15)]
control_bbox_src = pick_control_region(src_img)
control_bbox_tgt = pick_control_region(tgt_img)  # 同位置或 template match
```

Step 2: 算 control 的 baseline SSIM/color_dist (这就是全图 tone shift 幅度):
```python
baseline_ssim, baseline_color_dist = compute_ssim_color(control_bbox_src, control_bbox_tgt)
# 例: baseline_ssim ~ 0.80, baseline_color_dist ~ 0.40 (全图 tone shift)
```

Step 3: 每个 evidence crop 算 excess:
```python
excess_ssim = crop_ssim - baseline_ssim   # 一般 <= 0 (crop 变得比 control 多)
excess_color = crop_color_dist - baseline_color_dist  # 一般 >= 0
```

Step 4: 用 **excess** 值判定 (阈值放宽, 因为已扣掉全图 baseline):

**v4.6-v4.8 阈值** (默认, 用于**远离 modify target 的背景 crop**):

| excess_ssim | excess_color | 判定 |
|---|---|---|
| >= -0.05 | < 0.10 | **speculative** (crop 变化不超过全图 baseline = 幻觉) |
| >= -0.05 | 0.10-0.25 | plausible (局部有轻微超额色变) |
| >= -0.05 | > 0.25 | certain-color-only (局部真色变超过 baseline) |
| < -0.05 | 任意 | plausible 或 certain (结构显著偏离 baseline) |
| < -0.15 | 任意 | certain (结构真变) |

**v4.9 收紧阈值** (subject-adjacent crops — 靠近 modify target 的 crop):

**触发条件**: crop 位置**距 modify target 中心 < 1/3 图像宽度**或**crop 内含
主体 (人物/主要 object)**. 主体附近的 preserve 违反用户更敏感, 阈值必须更严.

| excess_ssim | excess_color | 判定 (subject-adjacent) |
|---|---|---|
| >= -0.05 | < 0.05 | **speculative** (更严: 5pp 已归幻觉) |
| >= -0.05 | 0.05-0.15 | **plausible** (v4.9 从 0.25 降到 0.15) |
| >= -0.05 | > 0.15 | **certain-color-only** (v4.9 从 0.25 降到 0.15 = 真色差) |
| < -0.05 | 任意 | plausible 或 certain |
| < -0.10 | 任意 | certain (更严: v4.9 从 -0.15 降到 -0.10) |

**判定 subject-adjacent 的方法** (subagent 必须显式记录):
1. Modify_clauses 里提取 target 关键词 (jacket/leaf/hat 等)
2. 用 Haar/ORB tool 找 target 在 tgt 图的 bbox center (cx, cy)
3. 当前 crop 中心 (crop_cx, crop_cy)
4. 距离 dist = sqrt((cx-crop_cx)^2 + (cy-crop_cy)^2)
5. 若 dist < 1/3 图像宽度 → subject-adjacent, 用 v4.9 收紧阈值
6. 记录在 verifications 里: `"proximity": "adjacent"|"far"`

**v4.9 收紧的原因**:
v4.8.2 train96 audit 揭示: 8/18 agent 真错都是**主体附近**的 preserve 变化被
归 hallucination/mid_change (excess_color 落在 0.15-0.25 之间). 用户对主体
附近的变化敏感度远高于背景变化 — SOP 阈值应反映此.

例:
- clothing_edit (gie_e74ff6054b7d9135): 男孩本无小腿, tgt 加上了完整腿 (subject-adjacent).
  v4.8.2 excess_color 可能 0.20, 归 mid_change → 判 border-pass.
  v4.9 subject-adjacent 阈值 0.15, 归 certain-color-only → 真变化, 判 fail.

**远离 modify target 的背景 crop** (dist > 1/3 图像宽度): 沿用 v4.6-v4.8 默认
阈值 (0.10 / 0.25 / -0.15). 因为背景变化通常来自全图 tone shift, baseline
归一化已经吸收, 不需要收紧.

**不适用此工具的场景** (照旧走视觉判断, 或用其他工具):
- 表情微变: 用 facial landmark (v4.6)
- 局部纹理软化 (大区域, 非特定物件): 用 Laplacian variance (v4.6)

**DP11.2 — 打分**

DP11 分依赖两个来源:

(a) 存在性 claim 复验:
- 全部通过 = 10
- 1 处反转 = 6-7
- 2 处 = 4-5
- 3+ 处 = 1-3

(b) 变化 claim certainty 复核 (更重要):
DP11 独立评估每个 evidence_item 的 certainty:
  - 上游标 certain, DP11 复核**同意**: 不动 (evidence 保持全额)
  - 上游标 certain, DP11 复核**降级为 plausible**: 降级 (evidence 半计)
  - 上游标 certain, DP11 复核**判为 speculative**: 忽略 (evidence 不计, **DP11 = 主要幻觉信号**)
  - 上游标 plausible/speculative, 保持

DP11 分 = 10 - min(3, 幻觉反转数 + certain→speculative降级数 * 0.5)

**DP11.3 — 反哺 upstream DP**

DP11 复核后, upstream DP 分数**重新计算**:
- 用降级后的 weighted_deduction 重算 DP4/5/9/10 的分数
- 更新 min_score
- 在 notes 里明确记录 "revised by DP11 hallucination check: <detail>"

例: DP4 subagent 报 4 个 certain 扣分项 (共扣 9), DP4=1。DP11 复核发现:
  - 3 项其实是 speculative (幻觉) → 降级不计
  - 1 项确认 certain (扣 3)
DP4 revised = max(0, 10-3) = 7。min_score 用 7。

---

## DP11.3 — caveat 字段严格化 (v4.8, 治 caveat 逃生舱)

**问题**: v4.7 引入的 evidence_item.caveat 字段被 subagent 滥用. Case 5 (gie_a603)
subagent 用 caveat 写 "natural occlusion from added foreground subject;
not a preserve violation" 把 certain claim 降到 speculative → 0 扣分 → verdict
从 fail severe (v4.6) 翻到 pass border (v4.7). 用户 v4.6 时**明确否决**过这个
理由 ("不应该全部消失, 挡住一些是可以的").

**规则 (v4.8 强制)**: **caveat 字段本身不能独立触发 certainty 降级**.

所有 certainty 降级 (certain → plausible / speculative) **必须**来自以下 4 种
明确机制之一, 且 caveat 必须**引用**具体来源:

1. **DP11.1b 数字复测结果**: 上游数字 vs 独立测量差 → 降级
   合法 caveat 例: `"DP11.1b: 上游 15%, 独立测 4%, tool_disagrees → speculative"`

2. **DP11.2b spatial 像素工具**: ORB/Haar/template matching 结果
   合法 caveat 例: `"DP11.2b: Haar face w_frac 0.205→0.198 (-0.7pp) → tool_disagrees → speculative"`

3. **DP11.2c SSIM+color+baseline 归一化**: excess 值 + crop_verification 分类
   合法 caveat 例: `"DP11.2c: excess_ssim=-0.144 excess_color=-0.049 → hallucination"`

4. **明确的 SOP 规则号**: DP1.4 / DP6.0b / DP4.3 Tier-1/2/3 授权等
   合法 caveat 例: `"DP1.4: 无具体风格词, Lap var 单门限不可用 → plausible"`
   合法 caveat 例: `"DP4.3 Tier-1: 指令 'change bg to deep space' 授权连带反光变化"`
   合法 caveat 例: `"DP6.0b: shift 3.2% < 5% noise band"`

**禁止**: subagent 用自然语言主观解释绕过扣分.

- ✗ `"natural occlusion; not a preserve violation"` (无引用, 主观解释)
- ✗ `"probably from lighting change"` (推测, 无 tool 支撑)
- ✗ `"could be interpreted as authorized by context"` (自 rationalize)

**允许**: 纯注释性 caveat (不改变 certainty), 用来标记特殊状况供人工审时参考.

- ✓ `"zoom越框生成: src face barely visible"` (out_of_frame 标记, 与 certainty 独立)
- ✓ `"shared root_cause with DP4 fur item; kept here for DP9 completeness"` (dedupe 标记)
- ✓ `"partial occlusion by subject; letters kept visible"` (视觉观察, 不改 certainty)

**判定**: DP11 subagent 复核时, 若发现上游 evidence 有 caveat **降级**但**未引用**
上述 1-4 类明确来源, **必须**把该 evidence 的 certainty **恢复到上游原值**, 并
在 dp11_corrections 里记录 `"caveat_unsupported_downgrade"` 修正类型.

---

## DP11.4 — 工具引用必须含实数 (v4.8.1, 治 subagent 偷懒)

**问题**: v4.8 test probe 8 条发现 6/8 subagent 在 dp11_verifications 里只**描述**
"应该走 tool_confirmed" 而**没有真跑 cv2 出实数**. 这样 DP11.3 严格化也无效
(caveat 是空的, tool_unavailable fallback 全给 plausible).

**规则 (v4.8.1)**: DP11.2b / DP11.2c 触发时, dp11_verifications 每个 item 的
tool 字段**必须**含**实际 cv2 输出数值**, 不能只写文字描述.

**必须含实数的字段**:

DP11.2b (spatial):
- `tool_measured_src`: 实际测量数字 (如 `{"face_w_frac": 0.205, "face_x_center": 0.42}`)
- `tool_measured_tgt`: 同上
- `tool_shift`: 差值 (如 `"-0.7pp"`)
- `tool_verification`: 分类基于以上数值

DP11.2c (SSIM+color+baseline):
- `ssim_value`: 浮点数 (如 `0.836`, 不是 `"high"` / `"structure preserved"`)
- `color_dist`: 浮点数 (如 `0.502`)
- `baseline_ssim` / `baseline_color_dist`: baseline 实数
- `excess_ssim`: `crop_ssim - baseline_ssim` 差值
- `excess_color`: `crop_color_dist - baseline_color_dist` 差值
- `crop_verification`: 分类基于以上数值

**禁止**:

- ✗ `"tool_verification": "would confirm hallucination"` (纯描述)
- ✗ `"ssim_value": "high (structure preserved)"` (非数字)
- ✗ `"tool would agree with subagent"` (推测, 未跑)

**允许**:

- ✓ `"tool_verification": "tool_disagrees", "tool_measured_src": {"scale": 0.9997}, "tool_measured_tgt": {"scale": 1.0000}, "tool_shift": "0.03pp"`
- ✓ `"ssim_value": 0.836, "color_dist": 0.502, "excess_ssim": +0.041, "excess_color": +0.014, "crop_verification": "hallucination"`
- ✓ `"tool_verification": "tool_unavailable"` + 明确说明**为什么**没跑 (如 "src 无对应控制区" / "crop 定位失败")

**DP11 复核触发**: 若发现 upstream verification 用文字描述代替实数, 且据此**降级**了 certainty, **恢复原 certainty**, 记录 `"tool_output_not_numeric"` 修正类型.

**Bash 输出模板** (subagent 强制照此格式打印):

```
DP11.2c crop [label]:
  bbox_src=[x,y,w,h], bbox_tgt=[x,y,w,h]
  crop_ssim=X.XXX, crop_color_dist=X.XXX
  excess_ssim=X.XXX, excess_color=X.XXX
  crop_verification=<category>
```

看不到这段 Bash 输出的 verifications 一律视为未跑 tool → tool_unavailable.

---

## Anchor examples

**gie_a094072f9e66e5cd** (wizard hat):
- DP4/DP9 subagent claim: "海报的字被丢掉了"
- DP11 subagent 复验: 海报字**仍在** (只比原图稍清晰但还是模糊)
- 幻觉 1 处 → DP11 = 6
- 反哺: 原 DP9 (海报) 分从被扣的低分调回, 但**保留左右色差扣分** (那是真的)

**gie_587e17043d5dbe0f** (red leaf on chest):
- DP1 subagent claim: "原图和 tgt 图都没有 leaf"
- DP11 复验: 原图**有** dark red leaf (只是不是 "bright red" 如指令所述)
- 幻觉 1 处 → DP11 = 6
- 反哺: 原 DP1 分应该更低 (因为原图有 leaf, tgt 里 leaf 消失了, sub-clause 完全没做)

**pico_ea851cc14578371b** (left woman hat swap, DP11.1b 数字复测触发):
- 上游 DP6 subagent claim (certain): "src 帽顶 17-19% / tgt 帽顶 10-12%; src span 30-32% / tgt span 37-40%; 主体放大 10-15%"
- DP11 独立复测: "src 帽顶 19% / tgt 帽顶 14%; src span 46% / tgt span 50%; 放大 ~10%"
- **span 数字差 30-40%** (上游 30-40% vs 独立 46-50%), 上游 span 报小了 → certainty 降级
- **放大幅度落在阈值边界** (SOP 说 10-15% 判 fail, 独立测量 ~10%) → certainty **certain → plausible**
- weighted_deduction: 5 → ceil(5/2) = 3
- DP6 revised = 10 - 2 (e1) - 3 (e2 revised) = 5 → border case, verdict → border-pass

**pico_ea851cc14578371b v4.6 (DP11.2c baseline 归一化)**:

v4.5 实测: 整图 warm→cool tone shift 让所有 crop color_dist 都到 0.5+,
10 处 evidence 一处 hallucination 都识别不出, DP4=3, verdict fail moderate.

v4.5 数据:
- Mouth SSIM 0.870, color_dist 0.502
- Earring SSIM 0.813, color_dist 0.512
- PUMA SSIM 0.898, color_dist 0.673
- URDY 海报 SSIM 0.899, color_dist 0.625
- 夹克 (v4.4 数据) SSIM 0.843, color_dist ~0.68
- Window SSIM 0.401, color_dist 0.859
- Lights SSIM 0.254, color_dist 0.966

v4.6 加 baseline 后 (假设天花板 baseline_color_dist ~ 0.40):
- Mouth excess_color 0.10 → speculative (幻觉) ✓
- Earring excess_color 0.11 → speculative ✓
- PUMA excess_color 0.27 → plausible (中间) - 用户说是幻觉, 有降级
- URDY excess_color 0.23 → plausible - 幻觉
- 夹克 excess_color 0.28 → certain-color-only 或 plausible - 真色差
- Window excess_color 0.46 → certain ✓
- Lights excess_color 0.57 → certain ✓

预期: DP4 从 3 → 6-7, verdict fail moderate → border-pass.

**gie_a6037d2cc1fdbf20 v4.8 (DP11.3 caveat 严格化触发, 反例)**:

- v4.7 subagent DP4-e1: "mid-ground floor objects (cones/bins visible in src)",
  certainty=certain, deduction=3
- v4.7 subagent 用 caveat 写: "natural occlusion from added foreground subject;
  not a preserve violation" → 自行降 certain → speculative → wt=0
- v4.8 DP11 复核: caveat "natural occlusion" **未引用 DP11.1b/2b/2c/SOP 规则号**,
  属于主观解释绕过扣分
- 触发 DP11.3: 强制恢复 certainty=certain, wt=3
- 反哺: DP4 从 v4.7 的 7 → v4.8 的 4, verdict pass → fail moderate
- 与用户 v4.6 时 rationale 一致 ("挡住一些可以, 全部消失不行")

**大部分 sample**: DP11 subagent 复验通过, DP11 = 10, 无反哺

---

## Subagent prompt template

```
读 src=<path>, tgt=<path>。

前面 subagents 输出的 evidence_items (含存在性 claim + 变化 claim):
<evidence_items list from DP1/3/4/5/9/10>

对每个 evidence_item, 你独立看两图复核:

Step 1: 找 evidence_item 的 location 描述, 看 src 图那个位置
Step 2: 看 tgt 图同一位置
Step 3: 对比 src / tgt 具体特征:
  - src_actual: 你独立看 src 描述这个位置的特征 (1 句)
  - tgt_actual: 你独立看 tgt 描述这个位置的特征 (1 句)

Step 3b (关键, 数字/百分比强制复测):
  如果上游 src/tgt 描述含具体数字或百分比 (如 "17-19%", "10-15%", "距顶 100px"):
    - dp11_measured_src: 你独立看 src 给出的数字/百分比
    - dp11_measured_tgt: 你独立看 tgt 给出的数字/百分比
    - dp11_magnitude: 你算出的变化幅度 (如 "放大 10%", "缩小 5px")
    - 与上游数字对比:
      * 相对差 ≤ 20%: numeric_verification = "match"
      * 相对差 20-50%: numeric_verification = "off_by_moderate" → 降 certainty 一级
      * 相对差 > 50% 或方向反: numeric_verification = "off_by_severe" → 降到 speculative
      * 上游报 "certain" 但实测幅度在 SOP 阈值边界 (如 10-15% 判 fail 阈值, 实测 ~10%): 强制降 certain → plausible

Step 3c (仅 spatial DP: DP6/DP13/DP12, 必须像素工具验证):
  如果上游是 DP6/DP13/DP12 且 evidence 含**位置/尺寸百分比**或**像素坐标**,
  且上游 certainty="certain", 且 shift 幅度在 10-30%:

  必须用 Bash 工具执行像素级测量:
    - sips 得基础几何 (aspect / 分辨率)
    - PIL 加载图像, 报告尺寸
    - 如可能, 手动量测两个 landmark 像素坐标 (需明确指定 landmark)

  记录:
    - tool_measured_src: 工具测得的 src 数字
    - tool_measured_tgt: 工具测得的 tgt 数字
    - tool_shift: 工具测得的变化幅度
    - tool_verification: "tool_confirmed" (差<5pp) / "tool_partial" (差5-15pp) /
      "tool_disagrees" (差>15pp) / "tool_unavailable" (无法工具测)

  certainty 判定:
    - tool_confirmed: 保留 certain
    - tool_partial: 降到 plausible
    - tool_disagrees: 降到 speculative
    - tool_unavailable: 强制降到 plausible

Step 3d (仅 preserve 类 DP4/DP9, 特定物件 claim, v4.6 baseline 归一化):
  如果上游是 DP4/DP9 且 evidence 描述**特定物件形状/身份/文字/纹理**:

  Step 3d.0 (一次性): 选控制区算 baseline
    - 控制区: 指令未提及的稳定背景 (车顶/天花板/天空/画框边缘)
    - 用 sh + PIL/cv2 定位 (推荐: 图像顶部 15% 一条, 或 subagent 手动 pick)
    - 一次性计算 baseline_ssim, baseline_color_dist
    - **同一 sample 所有 evidence 共享同一 baseline**

  Step 3d.1: 对每个 evidence, 定位 crop bbox 并算 crop_ssim + crop_color_dist

  Step 3d.2: 算 excess = crop - baseline

  记录:
    - baseline_ssim, baseline_color_dist (整个 sample 共 1 组)
    - ssim_bbox_src, ssim_bbox_tgt: crop 坐标
    - ssim_value, color_dist
    - excess_ssim, excess_color
    - crop_verification (基于 excess):
      * "hallucination" (excess_ssim>=-0.05 & excess_color<0.10)
      * "color_only_change" (excess_ssim>=-0.05 & excess_color>0.25)
      * "structural_change" (excess_ssim<-0.15)
      * "mid_change" (中间态)
      * "crop_unavailable"

  certainty 修正:
    - hallucination: 强制降到 speculative
    - color_only_change: 保留原 certainty, evidence 描述加"color change only, structure preserved"
    - structural_change: 保留原 certainty
    - mid_change: 强制降到 plausible
    - crop_unavailable: 保留原 certainty

  **不适用此工具** (跳过, 走视觉或后续版本):
    - 表情微变 (facial landmark, v4.7)
    - 大区域纹理软化 (Laplacian variance, v4.7)

Step 4: 判断 (与上游 claim 对比):
  - Confirm certain: 上游 claim 完全一致, 差异明显, 数字匹配
  - Downgrade to plausible: 差异有但需仔细看 / 数字 off_by_moderate / 阈值边界
  - Downgrade to speculative: 差异极小或不存在 / 数字 off_by_severe
  - Reverse (反转 claim): 上游说变了实际没变, 或反之

输出 JSON:
{
  "verifications": [
    {
      "evidence_id": "DP4-e1",
      "upstream_claim": "皮草领缩小",
      "upstream_certainty": "certain",
      "dp11_src_actual": "src 皮草领体积中等, 灰白色",
      "dp11_tgt_actual": "tgt 皮草领体积中等, 灰白色 (无明显缩小)",
      "dp11_measured_src": null,  // 无数字 claim
      "dp11_measured_tgt": null,
      "numeric_verification": "n/a",  // n/a | match | off_by_moderate | off_by_severe | threshold_edge
      "verification": "Reverse",
      "revised_certainty": "speculative",
    },
    {
      "evidence_id": "DP6-e2",
      "upstream_claim": "主体放大 10-15% (src 帽顶 17-19%, tgt 帽顶 10-12%)",
      "upstream_certainty": "certain",
      "dp11_src_actual": "src 帽顶距顶 19%, span 46%",
      "dp11_tgt_actual": "tgt 帽顶距顶 14%, span 50%",
      "dp11_measured_src": {"hat_top": "19%", "span": "46%"},
      "dp11_measured_tgt": {"hat_top": "14%", "span": "50%"},
      "dp11_magnitude": "放大 ~10%",
      "numeric_verification": "threshold_edge",
      "tool_measured_src": {"hat_top": "19.5% (Haar cascade)"},
      "tool_measured_tgt": {"hat_top": "19.2% (Haar cascade)"},
      "tool_shift": "0.3pp",
      "tool_verification": "tool_confirmed",
      "verification": "Downgrade-plausible",
      "revised_certainty": "plausible",
    },
    {
      "evidence_id": "DP4-e1",
      "upstream_claim": "左女笑容: 露齿大笑 → 抿嘴微笑",
      "upstream_certainty": "certain",
      "dp11_src_actual": "露齿笑, 上下齿可见",
      "dp11_tgt_actual": "还是露齿笑",
      "ssim_bbox_src": [340, 380, 120, 60],
      "ssim_bbox_tgt": [285, 390, 120, 60],
      "ssim_value": 0.92,
      "ssim_verification": "ssim_high_no_change",
      "verification": "Downgrade-speculative",
      "revised_certainty": "speculative",
    },
    ...
  ],
  "hallucination_count": <int of Reverse + Downgrade-speculative>,
  "score": <10 - min(3, hallucination_count + downgrade_plausible * 0.5)>,
  "corrections_to_upstream": [
    {
      "target_dp": "DP4", "evidence_id": "DP4-e1",
      "old_certainty": "certain", "new_certainty": "speculative",
      "old_weighted_deduction": 3, "new_weighted_deduction": 0
    }
  ]
}
```
