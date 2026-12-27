// 應付帳款與網店銷售兩頁共用：畫圖、表格、對話框。不含任何場景的規則。
const $=s=>document.querySelector(s),el=(t,x,c)=>{const e=document.createElement(t);if(x!=null)e.textContent=x;if(c)e.className=c;return e};
const S=(t,a,x)=>{const e=document.createElementNS("http://www.w3.org/2000/svg",t);for(const k in a)e.setAttribute(k,a[k]);if(x!=null)e.textContent=x;return e};
const num=v=>Math.round(v).toLocaleString();
function tip(e,t){e.addEventListener("pointermove",v=>{const p=$("#tip");p.hidden=false;p.textContent=t;p.style.left=Math.min(v.clientX+12,innerWidth-230)+"px";p.style.top=v.clientY+14+"px"});e.addEventListener("pointerleave",()=>$("#tip").hidden=true)}
// data: [{k:名稱, v:數值, t:標籤, tip:提示, dim:灰色}]
function bars(sel,data,click,lw=150){const W=440,mx=Math.max(1,...data.map(d=>Math.abs(d.v))),s=S("svg",{viewBox:"0 0 "+W+" "+Math.max(27,data.length*27),role:"img"});
 data.forEach((d,i)=>{const y=i*27,w=Math.max(2,Math.abs(d.v)/mx*(W-lw-100)),r=Math.min(4,w),x=lw+8,g=S("g",click?{style:"cursor:pointer"}:{});const n=d.k.length>22?d.k.slice(0,21)+"…":d.k;
  g.append(S("rect",{x:0,y,width:W,height:27,class:"hit"}),S("text",{x:lw,y:y+18,"text-anchor":"end",class:"v"},n),S("path",{d:"M"+x+","+(y+5)+"h"+(w-r)+"q"+r+",0 "+r+","+r+"v"+(17-2*r)+"q0,"+r+" "+-r+","+r+"h"+-(w-r)+"z",fill:d.dim?"#9aa1ab":"var(--c)",class:"bar"}),S("text",{x:x+w+6,y:y+18,class:"v"},d.t));
  tip(g,d.tip||d.k+"："+d.t);if(click)g.addEventListener("click",()=>click(d.k));s.append(g)});$(sel).replaceChildren(data.length?s:el("p","沒有資料","note"))}
function columns(sel,data,fmt){const W=860,H=190,mx=Math.max(1,...data.map(d=>d.v)),p=10**Math.floor(Math.log10(mx)),st=[.2,.25,.5,1,2,2.5].map(x=>x*p).find(x=>mx/x<=5),tp=Math.ceil(mx/st)*st,y=v=>160-v/tp*145,step=(W-70)/data.length,w=Math.min(24,step-2),s=S("svg",{viewBox:"0 0 "+W+" "+H,role:"img"});
 for(let v=0;v<=tp+1e-9;v+=st)s.append(S("line",{x1:62,x2:W,y1:y(v),y2:y(v),stroke:"#e3e5e9"}),S("text",{x:56,y:y(v)+4,"text-anchor":"end"},fmt(v)));
 data.forEach((d,i)=>{const x=66+i*step,h=S("rect",{x,y:10,width:step,height:150,class:"hit"}),v=Math.max(0,d.v),hh=160-y(v),r=Math.min(4,hh,w/2),a=x+(step-w)/2;tip(h,d.k+"："+(d.tip||fmt(d.v)));s.append(h);
  if(v)s.append(S("path",{d:"M"+a+",160V"+(y(v)+r)+"q0,"+-r+" "+r+","+-r+"h"+(w-2*r)+"q"+r+",0 "+r+","+r+"V160Z",fill:d.dim?"#9aa1ab":"var(--c)",class:"bar","pointer-events":"none"}));
  if(data.length<=13||i%3===0)s.append(S("text",{x:x+step/2,y:180,"text-anchor":"middle"},d.k))});$(sel).replaceChildren(s)}
function tiles(a){$("#tiles").replaceChildren(...a.map(([h,b,s])=>{const d=el("div",null,"tile");d.append(el("span",h),el("b",b),el("small",s));return d}))}
function card(h,p,t,extra){const c=el("div",null,"card");c.append(el("h2",h));if(p)c.append(el("p",p));if(t){const b=el("table");t.forEach((r,i)=>{const w=el("tr");r.forEach(x=>w.append(el(i?"td":"th",x)));b.append(w)});c.append(b)}if(extra)c.append(extra);$("#clean").append(c)}
function say(t,did,btn){const b=el("div",null,"bot");if(did)b.append(el("i",did));b.append(el("span",t));(btn||[]).forEach(([x,fn])=>{const k=el("button",x);k.style.margin="6px 6px 0 0";k.onclick=fn;b.append(document.createElement("br"),k)});$("#log").append(b);$("#log").scrollTop=1e9;return t}
function select(k,list,all,F,draw,show=x=>x){const s=el("select");s.dataset.k=k;s.setAttribute("aria-label",all);s.append(new Option(all,""));list.forEach(x=>s.append(new Option(show(x),x)));s.onchange=()=>{F[k]=s.value;draw()};$("#filters").append(s)}
const sync=F=>document.querySelectorAll("#filters [data-k]").forEach(e=>{if(e.value!==F[e.dataset.k])e.value=F[e.dataset.k]});
// 句子怎麼變成畫面：
//   understand(句子)（固定規則）或 AI 模型 -> 已登記的動作 {a,f,clear,by,n,topic} -> valid() 檢查 -> run(動作) 執行並計算。
// 模型寫的文字不會顯示在畫面上，也碰不到數字。
let AI=null,busy=false;
function valid(u,actions,lists){if(!u||!actions.includes(u.a))return false;const f=u.f||{};
 return Object.keys(f).every(k=>k in lists&&typeof f[k]==="string"&&f[k].length<=40&&(!lists[k]||lists[k].includes(f[k])))&&(u.clear||[]).every(k=>k in lists)&&(u.n==null||Number.isInteger(u.n)&&u.n>=1)}
async function askAI(scene,text,F){const r=await fetch("ask",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({scene,text,filters:F})});const j=await r.json();if(!r.ok||!j.action)throw Error(j.error||r.status);return j.action}
// 錄音（再按一次或 15 秒後停止）-> 本機伺服器轉成文字
let recorder=null;
async function listen(done){const m=$("#mic");if(recorder)return recorder.stop();
 let mic;try{mic=await navigator.mediaDevices.getUserMedia({audio:true})}catch(e){return say("沒辦法使用麥克風，請用打字的。（"+e.name+"）")}
 const parts=[],r=recorder=new MediaRecorder(mic),stop=setTimeout(()=>r.stop(),15000);m.textContent="⏹ 說完了";
 r.ondataavailable=e=>parts.push(e.data);
 r.onstop=async()=>{clearTimeout(stop);recorder=null;mic.getTracks().forEach(t=>t.stop());m.textContent="轉成文字…";m.disabled=true;
  try{const a=await fetch("hear",{method:"POST",headers:{"Content-Type":r.mimeType||"audio/webm"},body:new Blob(parts)}),j=await a.json();if(!a.ok)throw Error(j.error);if(j.text)done(j.text);else say("沒聽到，請再試一次或用打字的。")}
  catch(e){say("這次沒有轉成文字，請再試一次或用打字的。（"+e.message+"）")}m.disabled=false;m.textContent="🎤 說話"};
 r.start()}
// s: {scene, understand, run, actions, lists, F, examples, tests, demo}
function start(s){const{F}=s,me=t=>$("#log").append(el("div",t,"me")),rule=t=>s.run(s.understand(t));
 // 按鈕上的句子是固定的，直接用規則；只有使用者自己打或說的句子才送給模型
 const go=(t,fixed)=>{me(t);if(!AI||fixed)return rule(t);return(async()=>{busy=true;const w=el("div","想一下…","bot");$("#log").append(w);$("#log").scrollTop=1e9;let u=null;
   try{u=await askAI(s.scene,t,F)}catch(e){console.warn(e)}w.remove();busy=false;
   if(!valid(u,s.actions,s.lists)){say("AI 模型這次沒有給出可用的結果，這句改用固定規則。","改用規則");return rule(t)}return s.run(u)})()};window.go=go;
 // 線上版＝連不到本機伺服器（例如放在 GitHub Pages）。沒有 AI 模型也沒有本機語音；語音按鈕要藏起來，因為瀏覽器內建語音會把聲音送到瀏覽器廠商。
 // 網址用相對路徑，放在子路徑底下也找得到；在問到本機伺服器以前，先當成線上版
 let SPEECH=null,ONLINE=location.protocol.startsWith("http")&&location.hash!=="#test";const hint=el("small","聽得懂的講法，點一下就會問：");$("#ex").before(hint);
 const mode=()=>{$("#mic").hidden=ONLINE;hint.hidden=!ONLINE;$("aside h2").textContent=ONLINE?"打字或點例句操作":"用說的或打字操作";
  if(ONLINE)return $("#mode").textContent="這是線上示範，沒有連到 AI 模型，也不能用說的。目前只聽得懂固定的講法，換個說法可能聽不懂；上面的例句都可以直接點。只能做已登記的動作，數字一律由程式計算。";
  $("#mode").textContent=(AI?"目前由 AI 模型（"+AI+"）理解句子。只送出你的句子、目前的篩選和選項清單，不送明細資料。":"目前用固定規則理解句子，沒有連到 AI 模型。")+"只能做已登記的動作，數字一律由程式計算。"+(SPEECH?"按「說話」時，聲音在這台電腦上轉成文字，不會傳出去，也不會存檔。":"按「說話」時用瀏覽器內建的語音，聲音會送到瀏覽器廠商。");$("#mic").title=SPEECH?"在這台電腦上辨識":"使用瀏覽器內建語音辨識，聲音會送到瀏覽器廠商"};mode();
 if(ONLINE)window.ready=fetch("status").then(r=>{if(!r.ok)throw Error(r.status);return r.json()}).then(j=>{ONLINE=false;AI=j.model||null;SPEECH=j.speech||null;window.SPEECH_READY=()=>SPEECH;if(SPEECH){$("#mic").disabled=false;$("#mic").onclick=()=>listen(heard)}mode()}).catch(()=>{});
 $("#ask").onsubmit=e=>{e.preventDefault();const v=$("#q").value.trim();if(v&&!busy){$("#q").value="";go(v)}};
 s.examples.forEach(x=>{const b=el("button",x);b.onclick=()=>go(x,true);$("#ex").append(b)});
 document.querySelectorAll("nav button").forEach(b=>b.onclick=()=>{document.querySelectorAll("nav button").forEach(x=>x.classList.toggle("on",x===b));$("#dash").hidden=b.dataset.v!=="dash";$("#clean").hidden=b.dataset.v==="dash"});
 // 聽到的字只放進輸入框，由使用者看過再送出
 const heard=t=>{$("#q").value=t;$("#q").focus()};
 const R=window.SpeechRecognition||window.webkitSpeechRecognition,m=$("#mic");if(!R){m.disabled=true;m.title="這個瀏覽器不支援語音"}else m.onclick=()=>{const r=new R();r.lang="zh-TW";r.onresult=e=>heard(e.results[0][0].transcript);r.onerror=e=>say("沒聽到，請再試一次或用打字的。("+e.error+")");r.onend=()=>m.textContent="🎤 說話";m.textContent="聽你說…";r.start()};
 say("可以直接問我。我會改變這一頁的圖表和清單，並說明做了什麼。");
 window.evalRules=list=>list.map(x=>{for(const k in F)F[k]=(x.filters||{})[k]||"";return s.understand(x.text)});
 if(location.hash==="#test"){const e=el("pre",JSON.stringify(s.tests.map(t=>({t,a:s.understand(t).a,say:go(t,true),F:{...F}}))));e.id="out";document.body.append(e)}
 if(location.hash==="#demo")s.demo.forEach(x=>go(x,true));if(location.hash==="#how")document.querySelector('[data-v=clean]').click()}
