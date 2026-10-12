/* No inference or tool generation. Human judgments are sparse observations:
 * untouched axes stay null, initial labels survive later zoom/review, and
 * dataset fingerprints prevent restoring labels onto different image bytes. */
"use strict";
const HumanReview = (() => {
  const axes = ["edit", "preserve"];
  const verdicts = [["success", "成功"], ["failure", "失败"], ["uncertain", "拿不准"], [null, "未检查"]];
  const visibility = [["unseen", "看不出来"], ["careful", "仔细比较才看出"], ["obvious", "一眼明显"], [null, "未标"]];
  const usefulness = [["helpful","有帮助"],["unhelpful","没有帮助"],["amplifies_acceptable","放大了可接受的小差异"],["uncertain","拿不准"],[null,"未评价"]];
  // Optional human usefulness levels are judgments about assistance, not image
  // intensity, defect severity, or measured improvements in model accuracy.
  const helpDegrees = [["slight","略有帮助：更容易定位"],["clear","明显帮助：更容易确认"],["key","关键帮助：找到决定性线索"],[null,"暂不细分"]];
  const reasons = {
    edit: [["no_edit", "没有改动"], ["wrong_edit", "改错了"], ["partial_edit", "只改了一部分"], ["requested_change", "变化正是要求的"], ["critical_attribute", "违反关键要求"], ["unclear_requirement", "要求不明确"]],
    preserve: [["identity", "人物特征改变"], ["structure", "形状 / 结构改变"], ["color_light", "颜色 / 明暗变化"], ["background", "背景改变"], ["texture", "纹理 / 细节损坏"], ["acceptable_subtle", "轻微但可接受"], ["authorized_change", "属于允许的变化"], ["critical_attribute", "违反关键保持要求"]]
  };
  const copy = value => JSON.parse(JSON.stringify(value));
  const key = (gid, cid) => JSON.stringify([gid, cid]);
  const blankAxis = () => ({verdict:null, visibility:null, zoom_only:false, reasons:[], points:[]});
  function blankRecord() {
    return {scope:"salient_nonexhaustive", initial:null, draft:{edit:null,preserve:null},
      review:{edit:blankAxis(),preserve:blankAxis(),note:"",zoom_used:false},
      before_tools:null, tool_ratings:{}, updated_at:null};
  }
  function revealTools(record, now = new Date().toISOString()) {
    if (!record.initial) throw Error("请先记录原图初判。");
    if (!record.before_tools) record.before_tools={review:copy(record.review),recorded_at:now};
  }
  function saveInitial(record, display, now = new Date().toISOString()) {
    if (record.initial) throw Error("原图初判已经记录，后续请在补充区域修正。");
    if (!axes.some(axis => record.draft[axis] !== null)) throw Error("请至少选择一项判断；未检查不视为通过。");
    record.initial = {edit:record.draft.edit, preserve:record.draft.preserve, display:copy(display),
      tools_exposed:false, judge_exposed:false, zoom_used:false, recorded_at:now};
    axes.forEach(axis => { record.review[axis].verdict = record.draft[axis]; });
    record.updated_at = now;
  }
  function validateImport(value, data) {
    if (!value || value.version !== data.version || value.dataset_signature !== data.dataset_signature)
      throw Error("标注版本或数据指纹不匹配；没有导入。");
    if (!value.records || typeof value.records !== "object" || Array.isArray(value.records)) throw Error("标注格式无效。");
    const allowed = new Set(data.groups.flatMap(g => g.candidates.map(c => key(g.group_id,c.candidate_id))));
    const validVerdict = v => verdicts.some(([x]) => x === v);
    for (const [id, r] of Object.entries(value.records)) {
      if (!allowed.has(id) || !r || r.scope !== "salient_nonexhaustive" || !r.draft || !r.review || !r.tool_ratings || Array.isArray(r.tool_ratings)) throw Error("未知样本或记录格式无效。");
      for (const axis of axes) {
        const a = r.review[axis];
        if (!validVerdict(r.draft[axis]) || !a || !validVerdict(a.verdict) ||
            !visibility.some(([x]) => x === a.visibility) || typeof a.zoom_only !== "boolean" ||
            !Array.isArray(a.reasons) || !a.reasons.every(x => reasons[axis].some(([v]) => v === x)) ||
            !Array.isArray(a.points) || !a.points.every(p => p && ["source","target"].includes(p.side) &&
              [p.x,p.y].every(v => Number.isInteger(v) && v >= 0 && v <= 1000))) throw Error("标签或位置格式无效。");
      }
      if (typeof r.review.note !== "string" || typeof r.review.zoom_used !== "boolean") throw Error("补充记录无效。");
      const [gid,cid]=JSON.parse(id), candidate=data.groups.find(g=>g.group_id===gid).candidates.find(c=>c.candidate_id===cid);
      for(const [name,rating] of Object.entries(r.tool_ratings)) {
        if(!(candidate.tools||[]).some(t=>t.name===name && t.status==="success") || !rating ||
            !axes.every(a=>usefulness.some(([v])=>v===rating[a])) || !r.before_tools) throw Error("工具评价无效。");
        // Older sparse exports have no degree fields: absence stays unassessed.
        for(const axis of axes) {
          const degree=rating[`${axis}_degree`]??null;
          if(!helpDegrees.some(([v])=>v===degree) || (degree!==null && rating[axis]!=="helpful"))
            throw Error("帮助程度无效或与工具评价矛盾。");
        }
      }
      if (r.before_tools !== null && (!r.initial || !r.before_tools.review || typeof r.before_tools.recorded_at!=="string")) throw Error("工具展示前记录无效。");
      if (r.initial !== null && (!r.initial || !axes.every(a => validVerdict(r.initial[a])) ||
          !axes.some(a => r.initial[a] !== null) || r.initial.tools_exposed !== false ||
          r.initial.judge_exposed !== false || r.initial.zoom_used !== false || !r.initial.display)) throw Error("初判记录无效。");
    }
    return copy(value.records);
  }
  function exportData(data, records) {
    // Metadata travels with labels so an export is useful outside this page.
    return {version:data.version,dataset_signature:data.dataset_signature,exported_at:new Date().toISOString(),
      scope:"salient_nonexhaustive",missing_label_means:"not_assessed",groups:copy(data.groups),records:copy(records)};
  }
  return {axes,verdicts,visibility,reasons,usefulness,helpDegrees,key,blankRecord,saveInitial,revealTools,validateImport,exportData};
})();
if (typeof module !== "undefined") module.exports = HumanReview;

if (typeof document !== "undefined") {
  const data = JSON.parse(document.getElementById("dataset").textContent);
  const $ = id => document.getElementById(id);
  const storageKey = `${data.version}:${data.dataset_signature}`;
  let records = {}, groupIndex = 0, candidateIndex = 0, zoom = 1, imageReady = {source:false,target:false};
  // A failed storage read/write remains visible; export still works in memory.
  try {
    const saved = localStorage.getItem(storageKey);
    if (saved) records = HumanReview.validateImport(JSON.parse(saved),data);
  } catch (error) { $("storage").textContent = `未恢复本地记录：${error.message}；可导入 JSON。`; }
  // Resume at the first unrecorded candidate; stored labels remain accessible
  // through the case/candidate selectors, including later tool annotations.
  const firstPending=data.groups.flatMap((g,gi)=>g.candidates.map((c,ci)=>({g,c,gi,ci})))
    .find(({g,c})=>!records[HumanReview.key(g.group_id,c.candidate_id)]?.initial);
  if(firstPending){groupIndex=firstPending.gi;candidateIndex=firstPending.ci;}
  const current = () => {
    const g=data.groups[groupIndex], c=g.candidates[candidateIndex];
    const id=HumanReview.key(g.group_id,c.candidate_id);
    return {g,c,r:records[id] || (records[id]=HumanReview.blankRecord())};
  };
  function persist() {
    current().r.updated_at=new Date().toISOString();
    // Keep the browser draft small; the downloaded export also includes all
    // immutable image/instruction metadata for independent later analysis.
    try { localStorage.setItem(storageKey,JSON.stringify({version:data.version,dataset_signature:data.dataset_signature,records})); $("storage").textContent="已保存在本浏览器；建议定期导出"; }
    catch (error) { $("storage").textContent=`浏览器保存失败，请导出 JSON：${error.message}`; }
    progress();
  }
  function progress() {
    const saved=Object.values(records).filter(r=>r.initial).length;
    $("progress").textContent=`已记录 ${saved} / ${data.groups.reduce((n,g)=>n+g.candidates.length,0)} 张`;
  }
  function choices(parent, values, selected, update, multiple=false) {
    const div=document.createElement("div");div.className="choices";
    for (const [value,label] of values) {
      const button=document.createElement("button");button.textContent=label;
      button.setAttribute("aria-pressed",String(multiple ? selected.includes(value) : selected===value));
      button.onclick=()=>{ update(value);persist();renderChoices();renderToolRatings(); };
      div.append(button);
    }
    parent.append(div);
  }
  function text(parent,tag,value) {const e=document.createElement(tag);e.textContent=value;parent.append(e);return e;}
  function renderChoices() {
    const {r}=current(); $("first-choices").replaceChildren();$("detail-choices").replaceChildren();
    for (const axis of HumanReview.axes) {
      const title=axis==="edit" ? "该改的是否成功改动？" : "该保留的是否成功保留？";
      const first=document.createElement("div");first.className="card";text(first,"h3",title);
      if (r.initial) text(first,"p",HumanReview.verdicts.find(([v])=>v===r.initial[axis])[1]);
      else choices(first,HumanReview.verdicts,r.draft[axis],v=>{r.draft[axis]=v;});
      $("first-choices").append(first);
      const detail=document.createElement("div");detail.className="card";text(detail,"h3",title);
      const a=r.review[axis];
      choices(detail,HumanReview.verdicts,a.verdict,v=>{a.verdict=v;});
      text(detail,"label","你关注的变化有多明显？");
      choices(detail,HumanReview.visibility,a.visibility,v=>{a.visibility=v;});
      const label=text(detail,"label","");const check=document.createElement("input");check.type="checkbox";check.checked=a.zoom_only;
      check.onchange=()=>{a.zoom_only=check.checked;persist();};label.append(check,document.createTextNode(" 仅放大后发现"));
      text(detail,"label","原因（可多选、可不选）");
      choices(detail,HumanReview.reasons[axis],a.reasons,v=>{a.reasons=a.reasons.includes(v)?a.reasons.filter(x=>x!==v):[...a.reasons,v];},true);
      text(detail,"p",`已点选 ${a.points.length} 个位置`);$("detail-choices").append(detail);
    }
    $("save-first").hidden=!!r.initial;$("detail").hidden=!r.initial;
    $("first-status").textContent=r.initial?"已保留正常观看初判":"";$("note").value=r.review.note;
    drawPoints();
  }
  function renderToolRatings() {
    const {g,c,r}=current();$("tool-section").hidden=!r.before_tools;
    // Keep the entry visible beside the initial judgment. Reopening the gallery
    // scrolls to existing evidence and never replaces the pre-tool snapshot.
    $("reveal-tools").disabled=!r.initial;
    $("tools").replaceChildren();$("tool-reference").replaceChildren();if(!r.before_tools)return;
    // Original-image references stay beside the tool gallery so a bright tool
    // signal can be checked against the same untouched files, without redraw.
    for(const [label,entry] of [["Source · 原图",g.source],["Target · 生成图",c.target]]) {
      const figure=document.createElement("figure");text(figure,"figcaption",label);
      const link=document.createElement("a");link.href=entry.url;link.target="_blank";link.rel="noopener";
      link.title="在新标签页查看原始图片";
      const image=document.createElement("img");image.src=entry.url;image.alt=label;
      image.onerror=()=>{text(figure,"p","原始图片无法读取，请检查文件。");};
      link.append(image);figure.append(link);$("tool-reference").append(figure);
    }
    if(!c.tools?.length){text($("tools"),"p","本包没有生成工具图；没有重新生成，也没有模型结论。");return;}
    const names={overlay_color:"原图叠加",overlay_brightness:"明暗变化",chroma_change:"色度变化",diff_heatmap:"差异热图",canny_overlay:"边缘叠加",canny_black:"黑底边缘"};
    // Neutral legends explain what is drawn without suggesting a pass/fail.
    const legends={overlay_color:"source 与 target 各占 50%；重影提示比较位置，不直接代表缺陷。",overlay_brightness:"暖色表示 target 更亮，冷色表示更暗；这是变化信号，不是可接受程度。",chroma_change:"显示 Lab a/b 色度变化幅度，不表示真实颜色或色相方向。",diff_heatmap:"按本对图片最大像素差异归一化；即使差异很小，也可能很亮。",canny_overlay:"红边来自 source，青边来自 target，重合为白边；底图为亮度降至 28% 的 source。",canny_black:"红边来自 source，青边来自 target，重合为白边；黑底便于看边缘。"};
    for(const tool of c.tools) {
      const card=document.createElement("article");card.className="tool-card";text(card,"h3",names[tool.name]||tool.name);
      text(card,"p",legends[tool.name]||"");
      if(tool.target_resized)text(card,"p","此比较图将 target 缩放到 source 尺寸，未做自动对齐。");
      if(tool.status!=="success")text(card,"p",`不可用：${tool.reason}。不能评价为“没有帮助”。`);
      else {
        const image=document.createElement("img");image.src=tool.url;image.alt=names[tool.name]||tool.name;image.loading="lazy";
        image.onerror=()=>{text(card,"p","持久工具图片缺失，无法评价；请恢复原文件。");card.querySelectorAll("button").forEach(b=>{b.disabled=true;});};
        const link=document.createElement("a");link.href=tool.url;link.target="_blank";link.rel="noopener";
        link.className="tool-image";link.title="在新标签页查看这张工具图的大图";
        link.append(image);card.append(link);
        text(card,"p","点击图片查看大图；按下面两项分别评价帮助。");
        const rating=r.tool_ratings[tool.name]||{edit:null,preserve:null};
        for(const axis of HumanReview.axes) {
          text(card,"label",axis==="edit"?"帮助判断改动是否达成？":"帮助判断内容是否保留？");
          choices(card,HumanReview.usefulness,rating[axis],v=>{
            rating[axis]=v;
            if(v!=="helpful")delete rating[`${axis}_degree`];
            r.tool_ratings[tool.name]=rating;
          });
          if(rating[axis]==="helpful") {
            text(card,"label","帮助程度（可选；决定性线索仍须回到原图确认）");
            choices(card,HumanReview.helpDegrees,rating[`${axis}_degree`]??null,v=>{
              rating[`${axis}_degree`]=v;r.tool_ratings[tool.name]=rating;
            });
          }
        }
      }
      $("tools").append(card);
    }
  }
  function resizeImages() {
    const {g,c}=current();
    for (const side of ["source","target"]) {
      const entry=side==="source"?g.source:c.target;
      const available=Math.min(data.display.max_frame_css_px,$(`${side}-canvas`).parentElement.clientWidth-20);
      const scale=Math.min(available/entry.size[0],480/entry.size[1]);
      $(side).style.width=`${entry.size[0]*scale*zoom}px`;
      $(side).style.height=`${entry.size[1]*scale*zoom}px`;
    }
    drawPoints();
  }
  function drawPoints() {
    const {r}=current();for (const side of ["source","target"]) {
      const box=$(`${side}-markers`);box.replaceChildren();
      if (!r.initial) continue;
      for (const axis of HumanReview.axes) for (const p of r.review[axis].points.filter(p=>p.side===side)) {
        const marker=document.createElement("span");marker.className="marker";
        marker.style.left=`${p.x/10}%`;marker.style.top=`${p.y/10}%`;box.append(marker);
      }
    }
  }
  function render() {
    const {g,c}=current();zoom=1;$("zoom").value="1";imageReady={source:false,target:false};
    $("image-error").textContent="";$("save-first").disabled=true;
    $("case").value=String(groupIndex);$("candidate").replaceChildren();
    g.candidates.forEach((c,i)=>{const o=document.createElement("option");o.value=String(i);o.textContent=c.candidate_id;$("candidate").append(o);});
    $("candidate").value=String(candidateIndex);$("instruction").textContent=g.instruction;
    $("split").textContent=g.review_split==="holdout"?"保留评估样本 · 标注可保存，但不要用于调 prompt 或挑选规则":"校准样本 · 可用于讨论接受标准和正反例";
    for (const [side,entry] of [["source",g.source],["target",c.target]]) {
      $(side).onload=()=>{imageReady[side]=true;$("save-first").disabled=!Object.values(imageReady).every(Boolean);resizeImages();};
      $(side).onerror=()=>{$("image-error").textContent="图片无法读取，请确认 images 文件夹与页面一起保存。";imageReady[side]=false;$("save-first").disabled=true;};
      $(side).src=entry.url;
    }
    renderChoices();renderToolRatings();progress();resizeImages();
  }
  function move(delta) {
    candidateIndex+=delta;
    if (candidateIndex>=data.groups[groupIndex].candidates.length) {groupIndex=(groupIndex+1)%data.groups.length;candidateIndex=0;}
    if (candidateIndex<0) {groupIndex=(groupIndex-1+data.groups.length)%data.groups.length;candidateIndex=data.groups[groupIndex].candidates.length-1;}
    render();
  }
  data.groups.forEach((g,i)=>{const o=document.createElement("option");o.value=String(i);o.textContent=`${i+1}. ${g.group_id}`;$("case").append(o);});
  $("case").onchange=()=>{groupIndex=Number($("case").value);candidateIndex=0;render();};
  $("candidate").onchange=()=>{candidateIndex=Number($("candidate").value);render();};
  $("prev").onclick=()=>move(-1);$("next").onclick=()=>move(1);
  $("save-first").onclick=()=>{
    if (!Object.values(imageReady).every(Boolean)) return;
    const display={viewport:[innerWidth,innerHeight],device_pixel_ratio:devicePixelRatio,
      source:[ $("source").width,$("source").height],target:[$("target").width,$("target").height]};
    try {HumanReview.saveInitial(current().r,display);persist();renderChoices();renderToolRatings();}
    catch (error) {$("first-status").textContent=error.message;}
  };
  $("zoom").onchange=()=>{zoom=Number($("zoom").value);if(zoom>1)current().r.review.zoom_used=true;persist();resizeImages();};
  for (const side of ["source","target"]) $(side).onclick=event=>{
    if(!current().r.initial || !imageReady[side]) return;
    const rect=$(side).getBoundingClientRect();const axis=$("point-axis").value;
    current().r.review[axis].points.push({side,x:Math.max(0,Math.min(1000,Math.round((event.clientX-rect.left)/rect.width*1000))),y:Math.max(0,Math.min(1000,Math.round((event.clientY-rect.top)/rect.height*1000)))});
    persist();renderChoices();
  };
  $("clear-points").onclick=()=>{current().r.review[$("point-axis").value].points=[];persist();renderChoices();};
  $("note").oninput=()=>{current().r.review.note=$("note").value;persist();};
  $("save-next").onclick=()=>{persist();move(1);};
  $("tool-save-next").onclick=()=>{persist();move(1);$("pair").scrollIntoView({block:"start"});};
  $("reveal-tools").onclick=()=>{
    HumanReview.revealTools(current().r);persist();renderToolRatings();
    $("tool-section").scrollIntoView({block:"start"});
  };
  $("export").onclick=()=>{
    const blob=new Blob([JSON.stringify(HumanReview.exportData(data,records),null,2)],{type:"application/json"});
    const url=URL.createObjectURL(blob);const link=document.createElement("a");link.href=url;
    link.download=`human_review_${data.dataset_signature.slice(0,12)}_${Date.now()}.json`;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  };
  $("import").onchange=async()=>{
    try {
      const file=$("import").files[0];if(!file)return;
      const incoming=HumanReview.validateImport(JSON.parse(await file.text()),data);
      // Do not silently replace conflicting work when merging backups.
      for(const id of Object.keys(incoming)) if(records[id]?.initial && JSON.stringify(records[id])!==JSON.stringify(incoming[id]))
        throw Error("与当前已记录初判存在冲突；未覆盖。请在另一个浏览器恢复该备份。");
      records={...records,...incoming};persist();render();
    } catch(error) {$("storage").textContent=`恢复失败：${error.message}`;}
    $("import").value="";
  };
  window.addEventListener("resize",resizeImages);render();
}
