# 第一张示范标注

打开 [review.html](review.html)。图片与六种辅助图已嵌入，可以下载后直接用浏览器打开。

本次只讨论 `pico_sft_231245_v0 / gen1`，优先核对头发走向、头部局部变化和现有检查项的范围。

- `assistant_annotations.jsonl`：现有 8 项的助手草稿，带 `annotation_origin: assistant_draft` 和 `human_review_status: pending`。
- `review_packet.json`：原始人工记录的快照、助手草稿、观察记录、共同清单补充提案、证据与 ROI 坐标。
- 当前 8 项初判为 6 项符合、2 项待复核；`PROPOSED-HAIR-01` 的失败初判仅是清单补充提案。
- `annotation_complete` 只表示助手已填齐本轮记录字段，不表示人工已确认或定义已经冻结。

先在对话中反馈页面末尾三点。收到人工反馈后，再决定是否修订共同清单并在同组所有候选中补查。
