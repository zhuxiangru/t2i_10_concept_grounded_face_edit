# v7 样本盘点报告：两类试点与补充素材

**盘点日期**：2026-09-11  
**来源**：`rubric_learning_v7/data/candidate_groups_all.jsonl`；HumanCentricEdit `metadata.json` 及其 source/target 图片  
**范围**：只读现有 v7 清单、HumanCentricEdit 配对及其图片；未访问 `rubric_learning_v6/snapshots`，未修改代码、配置或数据集。

盘点流程和人工标注阶段见 [样本盘点与第一轮人工标注计划](SAMPLE_INVENTORY_AND_ANNOTATION_PLAN.md)。

## 1. 事实盘点

当前清单包含 **29 个 source + instruction 组、290 张候选图、16 个独立 source**。每组恰有 10 张候选。29 个 source 文件和 290 个候选文件均可读取。

图片尺寸检查结果：所有 source 为 1024×1024；候选中 254 张为 1024×1024，35 张为 1254×1254，1 张为 1287×1222。尺寸差异适合作为后续 DP13 试点信息，但不能在本轮边界审查中当作质量分。

17 组的 `op` 为空，不能把 `op` 当作可靠的任务分类。下面的任务族是根据 instruction 文本和图片可见性做的盘点标签，不是评分标签。

## 2. 全部组的任务族盘点

| 行号 | group_id | source | 候选数 | 任务族 | 盘点备注 |
|---:|---|---|---:|---|---|
| 1 | `pico_sft_229964_v0` | `006236fa3fea76e3.jpg` | 10 | expression / smile | direct; subtle smile, face relatively small；secondary smile pilot; face is small and side-view, use only if visibility is acceptable |
| 2 | `pico_sft_72705_v0` | `0773270a745a3104.jpg` | 10 | face attribute | eyelash edit; useful adjacent attribute |
| 3 | `pico_sft_237014_v0` | `01bf9567cdd5d632.jpg` | 10 | age / identity | multi-attribute transformation |
| 4 | `pico_sft_231245_v0` | `00996dcf97a1813c.jpg` | 10 | expression / smile | direct; more pronounced joyful smile；primary smile pilot |
| 5 | `pico_sft_236537_v0` | `01a47d306ce7a159.jpg` | 10 | expression / mouth | direct adjacent case; relax gaze and mouth；adjacent expression pilot; useful for mouth/property split |
| 6 | `pico_sft_232482_v0` | `00d0eff8404998d3.jpg` | 10 | pose / head | head tilt; protected sunglasses and gaze |
| 7 | `pico_sft_232252_v0` | `00c456a12d2c0d63.jpg` | 10 | age / identity | age and gender transformation |
| 8 | `pico_sft_233472_v0` | `00fc1e18f41d618a.jpg` | 10 | pose / gaze | head raise and upward gaze |
| 9 | `pico_sft_19301_v0` | `00d0eff8404998d3.jpg` | 10 | composition / relocation | person relocation and background extension |
| 10 | `pico_sft_77682_v0` | `083149b70afed7df.jpg` | 10 | multi-person identity | five pedestrians replaced; reflection and composition |
| 11 | `pico_sft_237480_v0` | `01c85baf926b4ec8.jpg` | 10 | stylization / multi-person | three cyclists; visibility-specific face edits |
| 12 | `pico_sft_237277_v0` | `01cf2d6bccd95ef7.jpg` | 10 | pose + expression | head rotation and thoughtful expression |
| 13 | `pico_sft_245385_v0` | `03e3f4263c75ac56.jpg` | 10 | pose / gaze | head tilt, gaze, two-tone lighting |
| 14 | `pico_sft_206205_v0` | `1c8080d7317306b2.jpg` | 10 | face attribute | blemish removal and local blending |
| 15 | `pico_pref_47760_v0` | `006236fa3fea76e3.jpg` | 10 | expression / smile | same source/instruction as group 1; preference variant |
| 16 | `pico_pref_49863_v0` | `01c85baf926b4ec8.jpg` | 10 | stylization / multi-person | three cyclists; visibility-specific caricature |
| 17 | `pico_18873_attemptA_v0_turn0-1` | `00c456a12d2c0d63.jpg` | 10 | age / identity | age edit attempt |
| 18 | `pico_74725_attemptB_v0` | `01a47d306ce7a159.jpg` | 10 | composite expression | expression + crop + colorize + outpaint |
| 19 | `pico_38863_attemptB_v0_turn0-1` | `00015dd91eb8e269.jpg` | 10 | multi-person identity | three-person gender edit |
| 20 | `pico_74725_attemptB_v0_turn0-1` | `01a47d306ce7a159.jpg` | 10 | expression / mouth | direct adjacent case; relax surprised expression；adjacent expression pilot; clear frontal face |
| 21 | `pico_76403_attemptA_v0` | `00996dcf97a1813c.jpg` | 10 | composite smile + hat | smile + crop + film grain + beanie；composite hat/smile stress case; not a clean single-edit hat sample |
| 22 | `pico_18873_attemptA_v0` | `00c456a12d2c0d63.jpg` | 10 | composite age + relation | age edit + dog relocation |
| 23 | `pico_38863_attemptB_v0` | `00015dd91eb8e269.jpg` | 10 | composite identity + scene | gender edit + background replacement |
| 24 | `pico_5376_attemptA_v0_turn0-1` | `00fc1e18f41d618a.jpg` | 10 | pose / gaze | direct upward gaze |
| 25 | `pico_5376_attemptA_v0` | `00fc1e18f41d618a.jpg` | 10 | composite pose + color | upward gaze + sepia |
| 26 | `pico_70304_attemptA_v0` | `00f70ca4a09a0349.jpg` | 10 | composite hat + scene | arm + crop + winter scene + coat + hat；composite hat/scene stress case; not suitable for isolated hat scoring |
| 27 | `pico_30383_attemptB_v0` | `0014c46bd3e2bbfe.jpg` | 10 | accessory + hair | wristbands + mohawk color |
| 28 | `pico_76403_attemptA_v0_turn0-1` | `00996dcf97a1813c.jpg` | 10 | expression / smile | direct; more open joyful smile；primary smile pilot |
| 29 | `pico_70304_attemptA_v0_turn0-1` | `00f70ca4a09a0349.jpg` | 10 | pose / hand | direct arm and hand relaxation |

## 3. 试点可用性结论

### 3.1 轻微微笑

现有数据对表情边界有直接可用样本，但指令程度并不完全一致：

- `pico_sft_231245_v0`：从 pleasant smile 调整为更明显的 joyful smile，面部清晰，适合作为主要试点；
- `pico_76403_attemptA_v0_turn0-1`：直接要求更 open、joyful smile，面部清晰，适合作为主要试点；
- `pico_sft_236537_v0`：放松惊讶表情和嘴部形状，不是微笑，但适合测试“表情方向／嘴部结构”拆分；
- `pico_74725_attemptB_v0_turn0-1`：直接放松惊讶表情，面部清晰，适合作为相邻表情任务；
- `pico_sft_229964_v0` 与 `pico_pref_47760_v0`：是 subtle appreciative smile，但人物在户外全身构图中，面部较小，作为主要微笑程度样本的可见性较弱；
- `pico_76403_attemptA_v0` 和 `pico_74725_attemptB_v0` 的复合指令可用于测试多属性边界，不能直接当作单一微笑任务的纯样本。

建议第一轮微笑边界审查优先使用 4、28 两组，再加入 5 或 20 作为相邻表达任务。1/15 可作为低可见性和同源复用检查。

### 3.2 加帽子

当前清单没有干净的“只加帽子”任务：

- `pico_76403_attemptA_v0` 同时包含微笑、裁切、胶片颗粒和针织帽；帽子和脸都清晰，适合测试复合指令中的检查项拆分；
- `pico_70304_attemptA_v0` 同时包含手臂变化、裁切、海滩到雪景、冬衣和帽子，适合测试范围保护和场景关系，不能单独校准帽子质量；
- `pico_sft_237480_v0`、`pico_pref_49863_v0` 中的 cap 是源图已有物件，不是新增帽子任务。

因此，帽子试点目前只能分为两层：先用 21 和 26 做复合任务的边界审查；若要验证“新增帽子”的独立检查项，最好补充 2–3 个只涉及加帽子的 source + instruction 组。

## 4. 推荐的第一轮选样

第一轮只做语义边界和状态标注，不填 0–10 分：

| 试点 | 推荐组 | 目的 |
|---|---|---|
| 微笑主试点 | `pico_sft_231245_v0`, `pico_76403_attemptA_v0_turn0-1` | 观察表情方向、程度、嘴部结构和保持属性 |
| 微笑相邻试点 | `pico_sft_236537_v0` 或 `pico_74725_attemptB_v0_turn0-1` | 检查“微笑”与一般表情／嘴部变化的边界 |
| 复合微笑／帽子 | `pico_76403_attemptA_v0` | 验证多个编辑要求是否拆成不同检查项 |
| 复合帽子／场景 | `pico_70304_attemptA_v0` | 验证帽子、服装、场景和保护范围是否分开 |

这组选择包含 3 个独立 source，其中 21 和 26 是复合指令。若需要达到计划中的 6–10 组，可再加入 1/15、20 和 18，但要在报告中标记同源复用或复合任务，不能把它们当作独立任务类型的纯样本。

## 5. 人工标注准备

第一轮建议只提供以下字段：

```text
group_id
candidate_id
check_id
applicability
status: pass | fail | unknown | needs_review | not_applicable
reason
evidence_refs
atomic_defect_id
```

当前清单没有人工 preference label。29 组和 290 张候选足以做边界试点，但不能单独证明 0–10 分量表、H 阈值或 RL reward 的可靠性。

下一步应先对推荐组建立 A 轮边界标签；若人工盘点确认帽子直接样本不足，再补充定向样本，而不是用复合任务强行校准单一帽子分数。

## 6. A 轮候选级启动范围

本报告已完成组级盘点和检查项边界审查；尚未把任何候选图写成正式的人工质量标签。下一步 A 轮建议先标下面 4 个组：

| 组 | 候选级检查范围 | 原因 |
|---|---|---|
| `pico_sft_231245_v0` | SMILE-01、SMILE-02、SMILE-03、SMILE-04、SMILE-05 | 清晰的表情主试点 |
| `pico_76403_attemptA_v0_turn0-1` | SMILE-01、SMILE-02、SMILE-03、SMILE-04、SMILE-05 | 独立的 joyful smile 任务 |
| `pico_sft_236537_v0` | 表情方向／程度、嘴部形状、眼睛／凝视保持、黑白色调保持、融合质量 | 相邻表情任务，检验属性拆分 |
| `pico_76403_attemptA_v0` | 表情、帽子外观、帽子与头部关系、裁切／构图、肤色、未授权面部属性、背景关系、融合 | 复合任务边界压力测试 |

若人工成本需要更小，先从每组选择 3 张具有明显差异的 candidate；若目的是检查组内清单是否稳定，则同一组的 10 张 candidate 都应使用相同 `check_id` 清单，但不需要每张都立即填写数值分。

A 轮标签只应描述可观察事实：

```text
status: pass | fail | unknown | needs_review | not_applicable
reason: 观察到的具体变化
evidence_refs: 使用了哪些证据
atomic_defect_id: 同一事实的去重编号
```

标签中不要填写“整体质量差”“更好看”等总体判断，也不要把候选之间的偏好顺序写入 `status`。若出现帽子独立样本缺口，先记录为 `coverage_gap`，不要用复合组的结果假装完成独立帽子校准。


## 7. A 轮边界审查记录（试点组）

本节记录的是检查项设计审查，不是对选中试点候选图赋予质量分。`status` 只在后续逐候选标注时填写；本节的结论是检查项是否保留、拆分或暂缓。

### 7.1 表情主试点：`pico_sft_231245_v0`

指令要求把现有 pleasant smile 调整为更明显的 joyful smile，同时保持肤色、纹理、背景和整体构图。该组面部清晰，适合检查表情程度，但“自然面部肌肉”和“嘴部结构”不能只写成一个总的自然度项。

| 结论 | 检查项边界 | 处理 |
|---|---|---|
| 保留 | 表情方向与程度 | 一个 M 项：是否从 pleasant smile 向更明显的 joyful smile 变化；是否仍在指令程度内 |
| 拆分 | 嘴部／眼周结构 | 与表情程度分开，检查结构是否与目标表情相符；不要把结构失败隐藏在程度分中 |
| 拆分 | 目标人物肤色与皮肤纹理 | 应拆成肤色保持和皮肤纹理保持两个候选 K 项；它们可能出现不同的事实问题，不能因同属皮肤而先合并 |
| 保留 | 未授权的其他面部特征 | K 项，保护眼睛、鼻部和脸型等未被指令要求改变的属性 |
| 拆分 | 背景与整体构图 | 至少拆为背景外观（DP4）和人物／画面关系（DP6）；不能合成一个“其他内容”项 |
| 保留 | 表情编辑融合 | DP9 项，专门检查嘴部和眼周的接缝、重影、光晕或局部模糊 |

### 7.2 表情相邻试点：`pico_sft_236537_v0`、`pico_74725_attemptB_v0_turn0-1`

两组都要求放松惊讶表情或嘴部形状，不是微笑任务。它们用于确认“表情目标”和“局部嘴部约束”可以独立表达：

- 表情方向／程度：检查是否从宽眼、圆嘴等源状态向指令目标变化；
- 嘴部形状与可见牙齿／舌头：检查指令明确提到的局部结构；
- 眼睛或凝视保持：只有在指令把它列为保持项时建立 K 项；不能因同属面部就自动并入嘴部项；
- 黑白色调、光照和构图保持：作为相应的 DP4／DP6 保持项；不写进表情项。

这两组有正面、清晰面部，适合边界审查。包含裁切、上色或扩图的 `pico_74725_attemptB_v0` 只能作为复合任务，不能拿来校准单一表情项。

### 7.3 复合微笑／帽子试点：`pico_76403_attemptA_v0`

该组同时要求 joyful smile、放大裁切、胶片颗粒和针织帽。候选图显示帽子与面部都可见，但复合指令带来多个独立事实：

| 检查项 | 主责 | 要求类型 | 边界结论 |
|---|---|---|---|
| 表情方向与程度 | DP5 | modify | 与帽子存在分开 |
| 帽子存在与外观 | DP4 | modify | 颜色、形状、完整性单独判断；不是 DP5 的头部属性 |
| 帽子与头部的接触／位置 | DP6 | modify | 不能并入帽子外观 |
| 裁切与人物相对画面尺度 | DP6 | modify | 指令明确要求放大时检查构图；不要把尺寸变化当作 DP13 违规 |
| 胶片颗粒的全图一致性 | DP9 或任务指定成像项 | modify | 先确认任务是否把颗粒作为授权风格变化；不能并入帽子项 |
| 目标人物肤色和未授权面部特征 | DP5 | keep | 与表情项分开 |
| 原背景与画面关系 | DP4／DP6 | keep | 因裁切造成的合理可见范围变化需写入 applicability |

### 7.4 复合帽子／场景试点：`pico_70304_attemptA_v0`

该组同时要求降低手臂、放松手部、放大裁切、海滩变雪景、换冬衣和加帽子。它适合检查“多个指令如何拆项”，不适合作为独立帽子分数的校准集。

建议至少分出：

- 手臂位置（DP5）；
- 手部姿态和手指结构（DP5）；
- 冬衣与帽子的自身外观（DP4，可分别建立）；
- 帽子与头部的空间关系（DP6）；
- 海滩到雪景的场景变化（DP4／DP6，依据是实体外观还是关系）；
- 裁切、人物相对画面尺度和构图（DP6）；
- 原指令未授权的面部、身份和其他人物属性保持（DP5）；
- 编辑边缘和成像融合（DP9）。

### 7.5 当前边界决定

1. 表情方向／程度、局部结构、语义外观保持和融合瑕疵必须分开；它们对应不同事实。
2. “脸部整体变化”“其他内容保持”“自然度”不能作为额外加权项；应由具体子项覆盖。
3. 复合任务的多个授权变化不能合并成一个 M 项，否则无法知道是哪一条要求失败。
4. 现有 29 组中没有独立新增帽子任务；帽子项可以做边界审查，但不能据此完成帽子分数校准。
5. 当前没有填入任何候选的 `score`、`severity`、`confidence` 或最终 H/E/P 结果。

## 8. HumanCentricEdit 补充素材盘点

### 8.1 数据结构和完整性

补充素材来自：

- 元数据：`/home/featurize/work/HumanCentricEdit/HumanCentricEdit_files/output/metadata.json`
- source：`/home/featurize/work/HumanCentricEdit/HumanCentricEdit_files/output/source_images/`
- target：`/home/featurize/work/HumanCentricEdit/HumanCentricEdit_files/output/target_images/`

元数据是一个包含 **4500 条记录**的数组，`id` 从 `000000` 连续到 `004499`。每条记录只有一张 source 和一张 target；source、target 引用各自唯一，文件 basename 与记录 id 一致。4500 个 source 和 4500 个 target 均存在且可读取，抽查和批量读取没有发现缺失或无法解码的文件。

这批素材不是 v7 的候选组结构：它没有同一 source 的多个候选，也没有候选偏好或人工质量标签。因此盘点单位应记为 **一个 source + instruction + target 的配对**，不能把它当成 4500 张可相互排序的候选图。

类别分布如下：

| `category` | 记录数 |
|---|---:|
| `face` | 3300 |
| `body` | 900 |
| `accessory` | 300 |

共覆盖 41 个 `task`／`task_label`。图片尺寸具有真实异质性：source 有 185 种尺寸，target 有 184 种尺寸；最常见的是 `1024×1024`（2645 对）和 `512×1024`（1085 对）。有 **15 对** source-target 尺寸不同，主要是宽度或高度从 1080/1619 等值变为 1072/1616 等值。尺寸变化应作为 DP13 的规格事实单独记录，不能混入局部编辑质量。

### 8.2 与当前试点有关的覆盖

| 任务 | 覆盖事实 | 盘点用途 |
|---|---|---|
| `t04` 头部配饰添加（100） | 27 个 baseball cap、27 个 fur-trimmed hood、24 个 hairband、22 个 headscarf | 直接补充“新增头部实体外观”和“实体与头部关系”的边界；baseball cap 可作为新增帽子的主样本，其他三类是相邻配饰 |
| `t11` 面部表情编辑（100） | 52 个 warm broad smile、48 个 surprised | 补充表情方向、嘴部结构、眼周／面颊联动的拆分；主要是明显表情，不替代 v7 的轻微微笑程度样本 |
| `t41` 面部肤质改善（100） | 指令覆盖亮白／均匀肤色、色斑或痘印、细纹／鱼尾纹、黑眼圈、毛孔、泛红、紧致和整体焕肤等 | 证明“肤质改善”必须按请求属性拆项，不能使用一个笼统的皮肤质量项 |
| `t29` 腰部轮廓塑形（100） | A 型、hourglass、angular、double-C、straight／column 等轮廓目标 | 验证同一身体区域的不同形状期望应作为参数化 expectation 或不同检查项，不能只写“腰部变细” |
| `t13`／`t40` 鼻子放大／缩小（146／170） | 完整鼻部尺寸的方向性改变，并反复要求桥、尖、鼻翼协调 | 适合测试“整体属性改变”与鼻部局部结构、自然融合的拆分 |
| `t22` 手臂瘦身（100） | 双臂轮廓和局部范围保护 | 补充身体轮廓改变与手、肩、衣物保护范围的边界 |

任务编号不能单独当作可靠语义标签。一个明显例子是 `t26` 胡须编辑：100 条记录中约 74 条要求添加或改变胡须，约 26 条 instruction 实际要求改发型。后续建立 expectation 时必须以 instruction 和可见 source 为准，并把这种标签冲突记为数据质量观察，不自动合并为一个检查项。

### 8.3 视觉抽查结论

对头部配饰、表情、肤质、腰部和鼻部各抽查 4 个 source-target 对，共 20 对。抽查得到的边界事实是：

1. baseball cap、hairband、headscarf 都可能覆盖或改变额头／发际线可见范围；“配饰存在与外观”和“配饰相对头部的位置、接触、遮挡关系”必须分开。
2. warm broad smile 同时表现为嘴角、嘴唇开合和面颊变化；这些是表情目标的可观察组成，但眼睛、鼻子和身份保持仍应有独立保护项。surprised 任务说明了表情方向不同不能共用“微笑” expectation。
3. 肤质 target 中的亮度、色斑、细纹或毛孔改善属于授权变化；肤色漂移、塑料感、过度平滑和局部边界则是另一个保持／融合事实。不能用一次全脸差异把它们合成一个分数。
4. 腰部轮廓改变会经过衣物纹理和身体边界；轮廓是否达到目标形状、非目标部位是否被拉扯、背景线条是否弯曲分别对应语义、保护和 DP9／DP6 事实。
5. 鼻子大小变化需要完整鼻部的协调变化；鼻梁、鼻尖、鼻翼或邻近嘴唇单独异常时，应作为局部结构或融合缺陷，不把所有问题压回“鼻子大小”一项。

### 8.4 在 v7 方案中的作用

HumanCentricEdit 现在足够支持：

- 为原子检查项补充对象、属性、范围和 expectation 的正面实例；
- 为 VQA 问题生成提供多种自然语言指令和同一任务的程度／形状变体；
- 检查“目标属性”和“保护属性”是否需要拆分；
- 发现任务标签与 instruction 不一致时，验证语义绑定必须优先于类别字段；
- 单独检查 DP13 的尺寸和配对完整性边界。

它现在还不能支持：

- 同一 source 下候选之间的 E/P 排序或近优选择；
- 用成对偏好校准 H 门槛、E/P 汇总或候选选择准确率；
- 仅凭 target 图确定失败、未知、调用错误或待复核的分数锚点；
- 在没有人工判断的情况下把 target 当作“满分答案”。

因此，本批数据不需要再补充才能完成当前的样本盘点，也不要求用户现在提供额外的“只加帽子”样本。下一步若验证“轻微”程度，需要继续使用 v7 的 subtle／joyful 微笑候选组；若进入分数校准，则需要对选定的 v7 候选和少量 HCE 配对进行 A／B 轮人工标签，而不是扩大素材数量。
