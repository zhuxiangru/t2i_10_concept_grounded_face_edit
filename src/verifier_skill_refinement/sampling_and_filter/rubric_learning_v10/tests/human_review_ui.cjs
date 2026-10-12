/* This fixture replaces browser primitives only. Real page initialization,
 * button handlers, annotation state, export and restore code run unchanged.
 * It intentionally does not claim browser rendering/accessibility coverage. */
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const script=path.resolve(__dirname,"../annotation/human_review.js");
const H=require(script);
const data={version:"human-review-v1",dataset_signature:"fixture",display:{max_frame_css_px:480},groups:[
  {group_id:"g",instruction:"edit",review_split:"calibration",source:{url:"source.png",size:[100,80]},candidates:[
    {candidate_id:"c",target:{url:"target.png",size:[100,80]},tools:[{name:"chroma_change",status:"success",url:"tool.jpg"},{name:"canny_black",status:"error",reason:"fixture tool failure"}]},
    {candidate_id:"d",target:{url:"target2.png",size:[100,80]}}]}]};
const r=H.blankRecord();assert.equal(r.draft.edit,null);assert.throws(()=>H.revealTools(r));
assert.throws(()=>H.saveInitial(r,{}));r.draft.edit="failure";H.saveInitial(r,{source:[100,80]});
assert.equal(r.initial.preserve,null);assert.throws(()=>H.saveInitial(r,{}));
r.review.edit.visibility="careful";H.revealTools(r);r.review.edit.verdict="success";
assert.equal(r.initial.edit,"failure");assert.equal(r.before_tools.review.edit.verdict,"failure");
r.tool_ratings.chroma_change={edit:"helpful",preserve:null};
// Legacy exports omit degree; new ordinal annotations must survive restore,
// while unhelpful tools cannot carry a positive assistance level.
let exported=H.exportData(data,{[H.key("g","c")]:r});
assert.equal(exported.missing_label_means,"not_assessed");
assert.deepEqual(H.validateImport(exported,data)[H.key("g","c")],r);
r.tool_ratings.chroma_change.edit_degree="key";
assert.equal(H.validateImport(H.exportData(data,{[H.key("g","c")]:r}),data)[H.key("g","c")].tool_ratings.chroma_change.edit_degree,"key");
r.tool_ratings.chroma_change.preserve_degree="slight";
assert.throws(()=>H.validateImport(H.exportData(data,{[H.key("g","c")]:r}),data));
delete r.tool_ratings.chroma_change.preserve_degree;
assert.throws(()=>H.validateImport({...exported,dataset_signature:"other"},data));
r.tool_ratings.canny_black={edit:"unhelpful",preserve:null};
assert.throws(()=>H.validateImport(H.exportData(data,{[H.key("g","c")]:r}),data));
delete r.tool_ratings.canny_black;

class Element {
  constructor(tag="div"){this.tag=tag;this.children=[];this.style={};this.textContent="";this.value="";this.parentElement={clientWidth:500};this.attrs={};this.files=[];}
  append(...items){this.children.push(...items);}
  replaceChildren(...items){this.children=items;}
  setAttribute(k,v){this.attrs[k]=v;}
  querySelectorAll(tag){return this.children.flatMap(c=>c instanceof Element?[...(c.tag===tag?[c]:[]),...c.querySelectorAll(tag)]:[]);}
  getBoundingClientRect(){return {left:0,top:0,width:100,height:80};}
  get width(){return parseFloat(this.style.width)||100;}
  get height(){return parseFloat(this.style.height)||80;}
  scrollIntoView(options){this.scrolled=options;}
  click(){if(this.onclick)this.onclick({clientX:25,clientY:40});}
}
const ids=[...fs.readFileSync(path.resolve(__dirname,"../annotation/human_review.html"),"utf8").matchAll(/id="([^"]+)"/g)].map(m=>m[1]);
const elements=Object.fromEntries(ids.map(id=>[id,new Element()]));elements.dataset.textContent=JSON.stringify(data);
const saved=new Map();
const context={document:{getElementById:id=>elements[id],createElement:tag=>new Element(tag),createTextNode:text=>text},
  localStorage:{getItem:k=>saved.get(k),setItem:(k,v)=>saved.set(k,v)},window:{addEventListener:()=>{}},
  innerWidth:1100,innerHeight:900,devicePixelRatio:1,Blob,URL,setTimeout};
vm.runInNewContext(fs.readFileSync(script,"utf8"),context);
assert.equal(elements["tool-section"].hidden,true);assert.equal(elements.detail.hidden,true);
assert.equal(elements["reveal-tools"].disabled,true);
assert.equal(elements["tool-reference"].children.length,0);
elements.source.onload();elements.target.onload();assert.equal(elements["save-first"].disabled,false);
// First card edit=fail; preserve remains deliberately unassessed.
elements["first-choices"].children[0].querySelectorAll("button")[1].click();
elements["save-first"].click();assert.equal(elements.detail.hidden,false);
assert.equal(elements["reveal-tools"].disabled,false);
assert.equal(elements["tool-section"].hidden,true);
elements["point-axis"].value="edit";elements.target.click();
elements["reveal-tools"].click();assert.equal(elements["tool-section"].hidden,false);
assert.equal(elements["tool-section"].scrolled.block,"start");
assert.equal(elements["tool-reference"].querySelectorAll("img").length,2);
assert.equal(elements.tools.children.length,2); // Includes an explicitly unavailable view from the fixture.
const imageLink=elements.tools.children[0].querySelectorAll("a")[0];
assert.equal(imageLink.href,"tool.jpg");assert.equal(imageLink.target,"_blank");
assert.equal(imageLink.querySelectorAll("img")[0].src,"tool.jpg");
elements.tools.children[0].querySelectorAll("button")[0].click();
// Choosing helpful reveals optional degree buttons on that axis only.
const degreeButton=elements.tools.children[0].querySelectorAll("button").find(b=>b.textContent.startsWith("明显帮助"));
assert.ok(degreeButton);degreeButton.click();
const stored=JSON.parse([...saved.values()][0]);const row=stored.records[H.key("g","c")];
assert.equal(row.initial.edit,"failure");assert.equal(row.initial.preserve,null);
assert.equal(row.tool_ratings.chroma_change.edit,"helpful");assert.equal(row.tool_ratings.chroma_change.preserve,null);
assert.equal(row.tool_ratings.chroma_change.edit_degree,"clear");
assert.deepEqual(row.before_tools.review.edit.points,[{side:"target",x:250,y:500}]);
assert.deepEqual(H.validateImport(stored,data)[H.key("g","c")],row);
// Changing the usefulness removes its positive degree, not the raw snapshot.
elements.tools.children[0].querySelectorAll("button").find(b=>b.textContent==="没有帮助").click();
const changed=JSON.parse([...saved.values()][0]).records[H.key("g","c")];
assert.equal(changed.tool_ratings.chroma_change.edit,"unhelpful");
assert.equal(changed.tool_ratings.chroma_change.edit_degree,undefined);
assert.deepEqual(changed.initial,row.initial);assert.deepEqual(changed.before_tools,row.before_tools);
elements["reveal-tools"].click();
assert.deepEqual(JSON.parse([...saved.values()][0]).records[H.key("g","c")].before_tools,row.before_tools);
elements.next.click();assert.equal(elements["tool-section"].hidden,true);assert.equal(elements.detail.hidden,true);
elements.prev.click();assert.equal(elements["tool-section"].hidden,false);
assert.equal(JSON.parse([...saved.values()][0]).records[H.key("g","c")].initial.edit,"failure");
elements["tool-save-next"].click();
assert.equal(elements["tool-section"].hidden,true);assert.equal(elements.pair.scrolled.block,"start");
console.log("human review state and click handlers passed");
