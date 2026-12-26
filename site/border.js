const D=window.DATA;
const F={year:"",q:"",origin:"",reason:"",product:""},L={year:"年",q:"季",origin:"產地",reason:"原因",product:"品名"};
const last=D.rows.reduce((m,r)=>r.d>m?r.d:m,""),flags=new Set();
const YEARS=[...new Set(D.rows.map(r=>r.d.slice(0,4)))].sort();
const uniq=k=>{const c={};D.rows.forEach(r=>[].concat(r[k]).forEach(x=>c[x]=(c[x]||0)+1));return Object.entries(c).sort((a,b)=>b[1]-a[1]).map(x=>x[0])};
const qOf=d=>String(Math.ceil(Number(d.slice(5,7))/3));
const pick=f=>D.rows.filter(r=>(!f.year||r.d.startsWith(f.year))&&(!f.q||qOf(r.d)===f.q)&&(!f.origin||r.o===f.origin)&&(!f.reason||r.r.includes(f.reason))&&(!f.product||r.p.includes(f.product))).sort((a,b)=>a.d<b.d?1:a.d>b.d?-1:a.i-b.i);
const med=a=>{if(!a.length)return null;a.sort((x,y)=>x-y);const m=a.length>>1;return a.length%2?a[m]:(a[m-1]+a[m])/2};
const days=r=>(Date.parse(r.d)-Date.parse(r.a))/864e5;
function yoy(f){const y=f.year||last.slice(0,4),p=String(y-1);if(!D.rows.some(r=>r.d.startsWith(p)))return null;
 const cut=y===last.slice(0,4)?last.slice(5):"12-31",n=v=>pick({...f,year:v}).filter(r=>r.d.slice(5)<=cut).length;return{y,p,cut,now:n(y),prev:n(p)}}
const count=(rows,k)=>{const c={};rows.forEach(r=>[].concat(r[k]).forEach(x=>c[x]=(c[x]||0)+1));return Object.entries(c).sort((a,b)=>b[1]-a[1])};
const DEF={count:"件數：食藥署公布的邊境查驗不合格公告，一則算一件，依「發布日期」歸到月份。",yoy:"同期比較：兩年都只算到同一個月日，避免拿整年跟半年比。",days:"天數：從報驗受理到對外公布的天數，取中位數。"};
const REP=D.reports||{},RY=Object.keys(REP).sort(),MIN=100;
// 不合格率只用年報印出來的批數；公告件數不拿來當分子
function official(f){const y=f.year||RY[RY.length-1];if(!REP[y])return null;const r=REP[y],one=f.origin?r.rows.find(x=>x.origin===f.origin):r.total;return{y,r,one,rank:r.rows.filter(x=>x.tested>=MIN&&x.origin!=="其他").sort((a,b)=>b.failed/b.tested-a.failed/a.tested)}}
const rate=x=>(x.failed/x.tested*100).toFixed(1)+"%";
const src=o=>"來源："+o.y+" 年報第 "+o.r.printed+" 頁"+(o.r.method==="ocr"?"（這份 PDF 抽不出文字，數字由文字辨識讀出，已通過加總驗算）":"");
const LIMIT="抽驗是挑著驗的，不是隨機抽樣，所以比率高低不等於哪個國家比較危險。";
const col=(x,y,w,h)=>{const r=Math.min(4,h,w/2);return"M"+x+","+(y+h)+"V"+(y+r)+"Q"+x+","+y+" "+(x+r)+","+y+"H"+(x+w-r)+"Q"+(x+w)+","+y+" "+(x+w)+","+(y+r)+"V"+(y+h)+"Z"};
const row=(x,y,w,h)=>{const r=Math.min(4,w);return"M"+x+","+y+"H"+(x+w-r)+"Q"+(x+w)+","+y+" "+(x+w)+","+(y+r)+"V"+(y+h-r)+"Q"+(x+w)+","+(y+h)+" "+(x+w-r)+","+(y+h)+"H"+x+"Z"};
function months(rows){const box=$("#month"),c={};rows.forEach(r=>{const k=r.d.slice(0,7);c[k]=(c[k]||0)+1});const ks=[];const a=F.year||YEARS[0],b=F.year||last.slice(0,4);
 for(let y=+a;y<=+b;y++)for(let m=1;m<=12;m++){const k=y+"-"+String(m).padStart(2,"0");if(k<=last.slice(0,7)&&(!F.q||Math.ceil(m/3)==F.q))ks.push(k)}
 const W=860,H=190,mx=Math.max(1,...ks.map(k=>c[k]||0)),st=Math.max(1,Math.ceil(mx/3/10)*10),tp=mx<10?mx:Math.ceil(mx/st)*st,s=S("svg",{viewBox:"0 0 "+W+" "+H,role:"img","aria-label":"每月公布件數"}),y=v=>160-v/tp*145,step=(W-40)/ks.length,w=Math.min(24,step-2);
 for(let v=0;v<=tp;v+=mx<10?tp:st){s.append(S("line",{x1:34,x2:W,y1:y(v),y2:y(v),stroke:"#e3e5e9"}),S("text",{x:28,y:y(v)+4,"text-anchor":"end"},v))}
 ks.forEach((k,i)=>{const v=c[k]||0,x=36+i*step,h=S("rect",{x,y:10,width:step,height:150,class:"hit"});tip(h,k+"："+v+" 件");s.append(h);if(v)s.append(S("path",{d:col(x+(step-w)/2,y(v),w,160-y(v)),fill:"var(--c)",class:"bar","pointer-events":"none"}));if(ks.length<=12||k.endsWith("-01")||k.endsWith("-07"))s.append(S("text",{x:x+step/2,y:180,"text-anchor":"middle"},ks.length<=12?+k.slice(5)+"月":k))});box.replaceChildren(s)}
function hbars(sel,data,key,fmt,say2){const W=420,s=S("svg",{viewBox:"0 0 "+W+" "+(data.length*27||27),role:"img"}),mx=Math.max(1,...data.map(d=>d[1]));
 data.forEach(([k,v],i)=>{const y=i*27,w=Math.max(2,v/mx*240),g=S("g",{style:"cursor:pointer"});g.append(S("rect",{x:0,y,width:W,height:27,class:"hit"}),S("text",{x:112,y:y+18,"text-anchor":"end",class:"v"},k),S("path",{d:row(120,y+5,w,17),fill:"var(--c)",class:"bar"}),S("text",{x:126+w,y:y+18,class:"v"},fmt?fmt(v):v));tip(g,say2?say2(k):k+"："+v+" 件，點一下只看這項");g.addEventListener("click",()=>{F[key]=k;draw()});s.append(g)});$(sel).replaceChildren(s)}
function tile(a,b,c){const d=el("div",null,"tile");d.append(el("span",a),el("b",b),el("small",c));return d}
const pct=c=>c.prev?((c.now-c.prev)/c.prev*100).toFixed(0).replace(/^(?=\d)/,"+")+"%":"—";
function openPhoto(r){if(/^https:\/\/www\.fda\.gov\.tw\//.test(r.u))window.open(r.u,"_blank","noopener")}
function officialTile(){const o=official(F),n="官方檢驗不合格率";if(!o)return tile(n,"—","年報只到 "+RY[RY.length-1]+" 年");if(F.q||F.reason||F.product)return tile(n,"—","年報只有按年、按國家的數字");if(!o.one)return tile(n,"—",o.y+" 年報沒有單獨列出"+F.origin);return tile(n,rate(o.one),o.y+" 年"+(F.origin||"全部")+"："+o.one.failed+" ÷ "+o.one.tested.toLocaleString()+" 批")}
function rates(){const o=official(F);$("#rate").replaceChildren();$("#ratecap").textContent=o?o.y+" 年，只列檢驗滿 "+MIN+" 批的國家":"";if(!o)return $("#rate").append(el("p","還沒有 "+F.year+" 年的年報。","note"));
 const by=Object.fromEntries(o.rank.map(x=>[x.origin,x]));hbars("#rate",o.rank.slice(0,8).map(x=>[x.origin,x.failed/x.tested*100]),"origin",v=>v.toFixed(1)+"%",k=>k+"："+by[k].failed+" ÷ "+by[k].tested.toLocaleString()+" 批");
 const p=el("p",src(o)+"。"+LIMIT+" ","note"),a=el("a","打開年報");a.href=o.r.url;a.target="_blank";a.rel="noopener";p.append(a);$("#rate").append(p)}
let mark=null;
function draw(){const rows=pick(F),c=yoy(F);document.querySelectorAll("#filters [data-k]").forEach(e=>{if(e.value!==F[e.dataset.k])e.value=F[e.dataset.k]});
 const m=med(rows.map(days)),fl=rows.filter(r=>r.f.length||flags.has(r.i)).length;
 $("#tiles").replaceChildren(tile("不合格件數",rows.length.toLocaleString(),"符合目前篩選"),tile("跟前一年同期比",c?pct(c):"—",c?c.y+" 年 "+c.now+" 件，"+c.p+" 年 "+c.prev+" 件（算到 "+c.cut+"）":"沒有前一年的資料"),tile("受理到公布",m==null?"—":m+" 天","中位數"),officialTile(),tile("待人工複查",fl,"規則標記，加上你標記的"));
 months(rows);hbars("#origin",count(rows,"o").slice(0,8),"origin");hbars("#reason",count(rows,"r").slice(0,8),"reason");rates();
 $("#more").textContent=rows.length>100?"顯示最新 100 筆，共 "+rows.length+" 筆":"共 "+rows.length+" 筆";
 $("#rows").replaceChildren(...rows.slice(0,100).map(r=>{const t=el("tr",null,mark===r.i?"hl":"");const why=r.f.map(k=>D.labels[k]).concat(flags.has(r.i)?["你標記要複查"]:[]);const d=el("td",r.t.length>90?r.t.slice(0,90)+"…":r.t);d.title=r.t;if(why.length)d.append(el("div","⚠ "+why.join("、"),"flag"));
  const b=el("button","照片");b.onclick=()=>openPhoto(r);const z=el("td");z.append(b);if(r.l)z.append(el("div","標籤 "+r.l.case,"note"),r.l.year_ok&&r.l.name_ok?el("div","✓ 與表格一致","note"):el("div","⚠ 與表格"+(r.l.year_ok?"品名":"年份")+"不一致，請看照片","flag"));t.append(el("td",r.d),el("td",r.o),el("td",r.p),d,el("td",r.m.slice(0,3).map(m=>m[0]+" "+m[1]+m[2]+" "+m[3]).join("\n")+(r.m.length>3?"\n…共 "+r.m.length+" 項":"")||"沒有數值"),z);t.children[4].style.whiteSpace="pre-line";return t}))}
const scope=()=>Object.keys(F).filter(k=>F[k]).map(k=>k==="q"?"第 "+F.q+" 季":k==="year"?F.year+" 年":L[k]+"「"+F[k]+"」").join("、")||"全部資料";
const NO={forecast:"這份資料只有過去的公告，我沒有核准的預測算法。",danger:"我不判斷哪個國家比較危險：抽驗是挑著驗的，不是隨機抽樣。你可以問「2025年哪個國家不合格率最高」，我會附上官方年報的批數。",company:"這個展示不顯示公司名稱，避免點名個別業者。",other:"這一頁做不到這件事，沒有更動畫面。"};
// 執行已登記的動作。所有數字都在這裡算
function run(u){mark=null;const f=u.f||{};
 if(u.a==="refuse")return say(NO[u.topic]||NO.other,"沒有更動畫面");
 if(f.product&&!D.rows.some(r=>r.p.includes(f.product)))return say("資料裡沒有品名包含「"+f.product+"」的公告，沒有更動畫面。","沒有更動畫面");
 (u.clear||[]).forEach(k=>F[k]="");Object.assign(F,f);
 if(u.a==="rate"||u.a==="rate_top"){draw();const o=official(F);if(F.q||F.reason||F.product)return say("年報只有按年、按國家的檢驗批數，算不出這個條件的比率。目前篩選："+scope()+"。","沒有核准的算法",[["清除篩選",()=>go("全部",true)]]);
  if(!o)return say("還沒有 "+F.year+" 年的年報，算不出比率。目前有 "+RY.join("、")+" 年。","缺少總檢驗數",[["看 "+RY[RY.length-1]+" 年",()=>go(RY[RY.length-1]+"年不合格率",true)]]);
  if(u.a==="rate_top")return say(o.y+" 年檢驗不合格率最高（只比檢驗滿 "+MIN+" 批的國家）：\n"+o.rank.slice(0,3).map((x,i)=>(i+1)+". "+x.origin+"："+rate(x)+"（"+x.failed+" ÷ "+x.tested.toLocaleString()+" 批）").join("\n")+"\n"+LIMIT+"\n"+src(o),"查官方年報");
  if(!o.one)return say(o.y+" 年報沒有單獨列出"+F.origin+"，它併在「其他」裡。","查官方年報");
  return say(o.y+" 年"+(F.origin||"全部")+"的檢驗不合格率是 "+rate(o.one)+"（"+o.one.failed+" ÷ "+o.one.tested.toLocaleString()+" 批）。\n"+LIMIT+"\n"+src(o),"查官方年報")}
 if(u.a==="ask")return say(u.why||"我不確定你要看什麼，沒有更動畫面。你可以這樣問：","需要你再說清楚",(u.opts||["只看今年日本的農藥殘留","跟去年同期比","哪個原因最多"]).map(o=>[o,()=>go(o,true)]));
 if(u.a==="define")return say((DEF[u.by]||DEF.count)+"\n來源：食藥署開放資料，抓取日 "+D.fetched+"。","說明算法");
 if(u.a==="reset"){for(const k in F)F[k]="";draw();return say("已回到全部資料，共 "+pick(F).length+" 件。","清除篩選")}
 const rows=pick(F);draw();
 if(u.a==="filter")return say(scope()+"，共 "+rows.length+" 件。","改變篩選");
 if(u.a==="compare"){const c=yoy(F);return say(c?c.y+" 年 "+c.now+" 件，"+c.p+" 年同期 "+c.prev+" 件，變化 "+pct(c)+"。\n兩年都算到 "+c.cut+"。":"沒有前一年的資料，無法比較。","比較同期："+scope())}
 if(u.a==="top"){const t=count(rows,u.by==="origin"?"o":"r").slice(0,3);return say(t.map((x,i)=>(i+1)+". "+x[0]+"："+x[1]+" 件").join("\n")+"\n這是件數，不代表比率高低。","排名："+scope())}
 u.n=u.n||1;const r=rows[u.n-1];if(!r)return say("沒有第 "+u.n+" 筆。","沒有更動畫面");mark=r.i;draw();
 if(u.a==="photo")return say("第 "+u.n+" 筆："+r.d+" "+r.o+" "+r.p,"找到原始照片",[["打開原始照片",()=>openPhoto(r)]]);
 return say("要把第 "+u.n+" 筆「"+r.p+"」標成待複查嗎？","等你確認",[["確認標記",()=>{flags.add(r.i);draw();say("已標記，只存在這個畫面。","完成")}]])}
function cleanView(){const s=D.stats,T=D.trial,m=$("#clean"),card=(h,p,t)=>{const c=el("div",null,"card");c.append(el("h2",h));if(p)c.append(el("p",p));if(t){const b=el("table");t.forEach((r,i)=>{const w=el("tr");r.forEach(x=>w.append(el(i?"td":"th",x)));b.append(w)});c.append(b)}m.append(c)};
 card("筆數對得起來","進來 "+s.raw+" 筆，出去 "+s.clean+" 筆，沒有丟掉任何一筆。有問題的 "+s.flagged+" 筆照樣保留，標成待複查。");
 card("原本有多亂",null,[["問題","數量","怎麼處理"],["統一編號塞在公司名稱裡",s.tax_in_name+" 筆","拆成兩個欄位"],["同一家公司有多種寫法",s.name_variants+" 家","去掉統編與空白後合併"],["不合格原因的寫法",s.reason_spellings+" 種","歸成 "+s.reasons+" 類，一筆可有多個原因"],["檢出值混在一段文字裡",s.measures+" 個數值","拆成物質、數值、單位，能換算的濃度統一成 ppm"]]);
 card("規則標出的問題","規則只標記，不自動改資料。",[["規則","筆數"],...Object.entries(D.issues).map(([k,v])=>[D.labels[k],v])]);
 if(T)card("故意埋錯，看抓到幾個","在副本裡埋 "+T.planted+" 個模擬錯誤：抓到 "+T.caught+"，漏掉 "+(T.planted-T.caught)+"，誤報 "+T.false_alarms+"。",[["錯誤種類（模擬）","埋入","抓到"],...T.by_kind.map(x=>[x.kind,x.planted,x.caught])]);
 const chk=Object.values(REP).map(r=>r.ocr_check).filter(Boolean),cells=chk.reduce((a,c)=>a+c.cells,0),right=chk.reduce((a,c)=>a+c.right,0);
 if(RY.length)card("PDF 年報：有文字的、抽不出文字的，都讀成同一種表","把有文字的年報也當成圖片辨識一次，再跟原文字逐格比對："+cells+" 格中對了 "+right+" 格。辨識設定是看著這幾頁調的，換別的版面要重新量。",[["年度","PDF 種類","讀法","國家列數","加總驗算"],...RY.map(y=>[y,REP[y].method==="text"?"有文字":"抽不出文字",REP[y].method==="text"?"直接取字":"文字辨識",REP[y].rows.length,REP[y].problems.length?"⚠ "+REP[y].problems.join("；"):"✓ 通過"])]);
 const rc=Object.entries(D.reconcile||{});if(rc.length)card("兩個來源對帳","年報附表列出當年每一則公告，跟開放資料逐筆比對產地與品名。",[["年度","年報 PDF","開放資料","一致","只在一邊出現"],...rc.map(([y,c])=>[y,c.pdf+" 筆",c.data+" 筆",c.same+" 筆",c.only_pdf.length+c.only_data.length+" 筆"])]);
 const ph=D.photos;if(ph&&ph.tried)card("照片：讀出檢驗標籤，跟表格核對","隨機抽 "+ph.tried+" 張，成功下載 "+ph.read+" 張，其中 "+ph.labels+" 張拍到檢驗標籤。案號年份和品名都跟表格一致的有 "+ph.agree+" 張，其餘標出來請人看原圖。沒有標籤的照片不猜。",[["案號","表格品名","結果"],...D.rows.filter(r=>r.l&&!(r.l.year_ok&&r.l.name_ok)).map(r=>[r.l.case,r.p,[r.l.year_ok?"":"年份不一致",r.l.name_ok?"":"標籤上沒讀到相同品名"].filter(Boolean).join("、")])]);
 if(D.undated.length)card("沒有公布日期","這 "+D.undated.length+" 筆的日期讀不出來，沒有算進上面的件數："+D.undated.join("、"));
 card("這份資料不能回答什麼",LIMIT+" 年報只有按年、按國家的總檢驗批數，所以按月、按品名或按原因的不合格率一樣算不出來。")}
[["year",YEARS,"全部年份"],["q",["1","2","3","4"],"全部季"],["origin",uniq("o"),"全部產地"],["reason",uniq("r"),"全部原因"]].forEach(([k,o,all])=>{const s=el("select");s.dataset.k=k;s.setAttribute("aria-label",L[k]);s.append(new Option(all,""));o.forEach(x=>s.append(new Option(k==="q"?"第 "+x+" 季":x,x)));s.onchange=()=>{F[k]=s.value;draw()};$("#filters").append(s)});
{const p=el("input");p.dataset.k="product";p.placeholder="品名包含…";p.oninput=()=>{F.product=p.value.trim();draw()};const c=el("button","清除");c.onclick=()=>{for(const k in F)F[k]="";draw()};$("#filters").append(p,c)}
$("#asof").textContent="資料到 "+last+"，抓取日 "+D.fetched+"。";cleanView();draw();
start({scene:"border",understand:Agent.understand,run,F,actions:["filter","top","compare","rate","rate_top","photo","flag","define","reset","refuse","ask"],lists:{year:YEARS,q:["1","2","3","4"],origin:uniq("o"),reason:uniq("r"),product:null},
 examples:["只看今年日本的農藥殘留","跟去年同期比","打開第一筆的照片","2025年哪個國家不合格率最高"],
 tests:["只看今年日本的農藥殘留","跟去年同期比","草莓有幾件","全部","2024年第三季越南","哪個原因最多","哪個國家不合格率最高","明年會怎樣","件數怎麼算","打開第一筆的照片","最多的是哪個","全部","去年中國的重金屬","全部","2024年日本不合格率","2026年不合格率","全部","日本草莓的不合格率","哪國最危險","標記第2筆","全部","火星來的隕石"],
 demo:["只看今年日本的農藥殘留","跟去年同期比","全部","2025年哪個國家不合格率最高"]});
