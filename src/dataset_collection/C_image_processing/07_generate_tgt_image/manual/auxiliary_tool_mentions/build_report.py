import csv,json
from pathlib import Path
root=Path(__file__).resolve().parent
payload=json.loads((root/'statistics.json').read_text());stats=payload['stats'];manifest=payload['manifest']
names={'chroma_change':'色度变化图','overlay_brightness':'亮度变化图','canny_overlay':'边缘叠加图','overlay_color':'源图/目标图混合图','diff_heatmap':'差异热图','canny_black':'黑底边缘图'}
order=sorted(names,key=lambda k:stats['candidate_answer']['tools'][k],reverse=True)
with (root/'frequencies.csv').open('w') as f:
 w=csv.writer(f);w.writerow(['group','tool','denominator','mentions','percent','exact_identifier_mentions','exact_identifier_percent'])
 for group,b in stats.items():
  for tool in order:w.writerow([group,tool,b['units'],b['tools'][tool],100*b['tools'][tool]/b['units'],b['exact'][tool],100*b['exact'][tool]/b['units']])
lines=['# 07/03、07/04 辅助工具提及统计','',
 f'扫描 {len(manifest)} 个执行结果文件，读取文件大小合计 {sum(x["bytes"] for x in manifest)/1e9:.2f} GB（十进制）。包含正式 JSONL、候选 checkpoint、resume、历史备份与临时输出；排除 pending 工作队列。逐行读取，不改写执行结果。',
 '', '只统计模型输出，不统计提示词、文件路径、工具清单或出题文本。按样本 UID、目标图路径、输出内容去重；跨 03/04 的完全相同输出只算一次。历史评分不同版本保留，所以分母是去重后的评估版本，不是唯一图片数量。逐题统计还包含题目序号。',
 '', '“候选评分版本”取候选 results 中最终保存的 visual_observation、reasoning 等字段；“审查回复”取 review_answers 的模型回复。工具名称与明确别名均匹配。同一单位提及多次只计一次；一个单位可提及多种工具。泛称 heatmap、auxiliary views 等无法唯一归属的名称不强行分配。',
 '', '文件逐个按开始读取时的大小扫描；若有任务正在写文件，此报告是扫描期间的快照，并非所有进程的共同冻结时点。解析失败的行单独记录，通常为中断或正在写入的尾行。',
 '', f'去重后：{stats["candidate_answer"]["units"]:,} 个候选评分版本，{stats["atomic_answer"]["units"]:,} 条逐题评分，{stats["call_review_answers"]["units"]:,} 条审查回复。',
 '', '| 工具 | 候选评分提及率 | 逐题评分提及率 | 审查回复提及率 |','|---|---:|---:|---:|']
for k in order:
 cells=[f'{stats[g]["tools"][k]:,}/{stats[g]["units"]:,} ({100*stats[g]["tools"][k]/stats[g]["units"]:.2f}%)' for g in ['candidate_answer','atomic_answer','call_review_answers']]
 lines.append('| '+names[k]+' `'+k+'` | '+' | '.join(cells)+' |')
lines += ['', '## 如何解释“有用”','',
 '这是模型引用证据的频率，不是工具带来的准确率提升。现有提示词针对肤色、颜色、亮度、光照明确要求检查 chroma_change 与 overlay_brightness；这会显著抬高它们的提及率。没有关闭工具的对照实验，不能由此认定哪种工具提高准确率最多，也不能仅因低频就删除工具。',
 '', '记录中的代表性反馈（以下是具体案例，不是对所有使用情形的自动有效性标注）：',
 '', '- 色度/亮度图：用于定位颜色、明暗变化；也有记录指出，身体移动导致背景大面积差异，无法据此隔离皮肤变化。',
 '- 边缘叠加图：用红/青轮廓位移确认头部转动、手部移动及轮廓是否保留。',
 '- 混合图：可辅助对齐比较，但审查明确纠正过把混合产生的双影当作目标图重影的错误。',
 '- 差异热图：帮助定位变化区域；审查指出差异热图本身不足以证明边缘光晕或光照缺陷。',
 '- 黑底边缘图：可辅助确认轮廓位移或细小饰物边缘；红/青分离不等于目标图存在双边缘。',
 '', '提示词影响的实际证据：在 `img_action_upzQQF_5sB8_segment_0_frame_0_v0` 的答案审查中，模型明确指出："The answer discusses overlay_brightness and the original images, but it omits the required chroma_change assessment ..."。这说明高提及率不只是模型自由选择的结果，还包括审查对必检项的要求。',
 '', '## 具体记录摘录','']
examples=json.loads((root/'examples.json').read_text())
for tool in order:
 entries=examples.get('atomic_answer/'+tool+'/comment',[])
 lines.append('### '+names[tool]);lines.append('')
 for e in entries[:3]:
  lines.extend([f'- UID：`{e["uid"]}`；题目：{e.get("question")}；分数：{e.get("score")}。',f'  > {e["text"]}',f'  文件：`{e["file"]}`',''])
lines+=['## 仅按精确工具标识符匹配（敏感性检查）','','| 工具 | 候选评分提及率 | 逐题评分提及率 | 审查回复提及率 |','|---|---:|---:|---:|']
for k in order:
 vals=[f'{100*stats[g]["exact"][k]/stats[g]["units"]:.2f}%' for g in ['candidate_answer','atomic_answer','call_review_answers']]
 lines.append('| '+k+' | '+' | '.join(vals)+' |')
lines+=['','## 03/04 所在文件分组','','同一输出可能同时存于 03 和 04，所以以下两组不是互斥的“新增调用”，不能相加。','','| 工具 | 03 候选评分 | 04 候选评分 |','|---|---:|---:|']
for k in order:
 vals=[]
 for stage in ['03','04']:
  b=stats.get('candidate_answer/'+stage,{'units':0,'tools':dict.fromkeys(names,0)})
  vals.append(f'{b["tools"][k]:,}/{b["units"]:,} ({100*b["tools"][k]/max(b["units"],1):.2f}%)')
 lines.append('| '+k+' | '+' | '.join(vals)+' |')
lines+=['','完整分组计数见 frequencies.csv；文件清单、跳过的坏行数和别名字典见 statistics.json；更多原文见 examples.json。',f'无效 JSON 行合计：{sum(x["invalid_lines"] for x in manifest)}。']
(root/'report.md').write_text('\n'.join(lines)+'\n')
print('\n'.join(lines[:18]))
