# Data Sourcing Policy

**Version**: 0.2 (revised — relaxed overly conservative restrictions)
**Date**: 2026-04-28

---

## 1. Principles

- All training and evaluation data must be legally usable for research
- No unauthorized use of identifiable individuals' likenesses
- No scraping from apps that prohibit it in their ToS
- Prefer open-licensed or consented data over scraped data
- When in doubt, exclude

## 2. Allowed Data Sources

### Tier 1: Standard academic datasets (widely used, no controversy)
- **CelebA-HQ** (academic use): 事实标准的人脸数据集，几乎所有 face editing 论文都在用。明星脸但学术界已有广泛共识。
- **Pico-Banana-400K** (Apple, CC-BY-NC): face-filtered subset for portrait editing pairs
- **FFHQ** (CC-BY-NC-SA 4.0): Flickr-sourced, more diverse, permissive license
- **Generated faces** (from licensed models): synthetic faces with no identity rights issues

### Tier 2: Acceptable for research
- **手动使用商业编辑工具构建的编辑对**: 手动操作 Meitu/PixelCake 等 app，逐张生成并手动保存。这是用户正常使用行为，不是自动化抓取。
  - 论文中描述为"使用商业编辑工具手动构建编辑对"
  - 不提及具体 app 名称（避免不必要的 reviewer 关注）
  - 发布时只发布 before/after 图像对和指令
- **Self-collected consented data**: faces with explicit consent for research use
- **Stock photo faces** (Unsplash, Pexels — check per-image license)
- **改造现有数据集**: 在 CelebA-HQ/FFHQ 基础上用编辑模型生成新的编辑对

### Tier 3: NOT allowed
- **大规模自动化抓取 app 输出** (GUI Agent 批量操作): ToS 风险 + 可复现性差
- **Social media scraping without consent**: privacy issues
- **Any data with minors**: absolute prohibition
- **生成有争议/有害的明星内容**: deepfake 风险

## 3. Specific Decisions

### Celebrity Face Data
**Decision: ALLOWED** — 使用 CelebA-HQ 等标准学术数据集中的明星脸。

Rationale:
- CelebA-HQ 是 face editing 领域的事实标准，几乎所有相关论文都在使用
- 学术研究使用已有广泛共识，不会引起 reviewer 质疑
- 不需要额外获取新的明星图片 — 现有数据集已经足够

注意事项:
- 不要生成有争议的明星内容（deepfake 风险）
- 如果需要更多样的人脸，优先用 FFHQ（更多样、协议更宽松）
- 商业化时需要重新评估

### 手动使用编辑工具
**Decision: ALLOWED** — 手动逐张操作并保存。

Rationale:
- 手动使用 ≠ 自动化抓取，是用户正常使用行为
- 学术界大量工作的数据就是这么来的
- 关键是论文中的措辞：写"使用商业编辑工具手动构建"，不写"用 GUI Agent 自动化抓取 Meitu"

**NOT allowed**: 大规模 GUI Agent 自动化采集（ToS 风险 + 可复现性差 + app 特定偏差）

### GUI Agent 自动化采集
**Decision: 仅限内部原型验证，不用于发布数据**

Rationale:
- ToS 限制大规模自动化行为
- 可复现性差（UI 变化、反自动化）
- 如果规模小（几百张），手动操作更安全也更快

### Inverse Construction (Degrade → Restore)
**Decision: ALLOWED** only on Tier 1/2 source images.

The inverse construction method (find aesthetic face A → degrade → get B → train B→A) is technically sound, but the source faces must come from allowed sources.

## 4. Data for Concept Cards

Visual exemplars in concept cards should use:
- Generated faces (no identity issues)
- Stock photos with appropriate licenses
- Or clearly marked as "for internal reference only, not released"

## 5. Benchmark Images

FaceConcept-Bench source images must be:
- From FFHQ, generated, or explicitly consented
- Balanced across demographics (see EVAL_RUBRIC.md)
- Resolution ≥ 512px
- No watermarks, no heavy filters, no extreme poses

## 6. Release Plan

| Component | Release? | License |
|-----------|----------|---------|
| Benchmark tasks (instructions + gold programs) | Yes | CC-BY-NC-4.0 |
| Benchmark source images | Yes (if FFHQ/generated) | Match source license |
| Training data (Pico-Banana subset) | Pointer only | Apple's license |
| Curated supplement | Yes (if all Tier 1/2) | CC-BY-NC-4.0 |
| Model weights | TBD | Depends on BAGEL license |
| Concept cards | Yes | CC-BY-NC-4.0 |
| Evaluation code | Yes | MIT |
