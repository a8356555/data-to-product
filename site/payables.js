const D=AP,F={rule:"",area:"",vendor:"",month:""},marked=new Set();
const GROUP={"":"全部原因",...D.rules,hold:"先別付（發票到了，貨沒到或金額不同）",diff:"收貨與發票金額不同（全部）",paid:"已經付款，回頭追"};
const inRule=(r,k)=>!k||(k==="hold"?r[12].some(x=>["inv_no_gr","diff_open"].includes(x)):k==="diff"?r[12].some(x=>x.startsWith("diff")):k==="paid"?r[12].some(x=>["paid_no_gr","paid_early","diff_paid"].includes(x)):r[12].includes(k));
const pick=f=>D.rows.filter(r=>inRule(r,f.rule)&&(!f.area||r[2]===f.area)&&(!f.vendor||r[1]===f.vendor)&&(!f.month||(r[3]||"").startsWith(f.month)));
const base=f=>D.base.reduce((s,[a,v,m,n])=>s+((!f.area||a===f.area)&&(!f.vendor||v===f.vendor)&&(!f.month||m===f.month)?n:0),0);
const count=(rows,i)=>{const c={};rows.forEach(r=>[].concat(r[i]).forEach(x=>c[x]=(c[x]||0)+1));return Object.entries(c).sort((a,b)=>b[1]-a[1])};
const scope=()=>[F.month&&F.month.replace("-"," 年 ")+" 月下單",F.area,F.vendor,F.rule&&GROUP[F.rule]].filter(Boolean).join("、")||"全部待查品項";
const id=r=>r[0].replace("_","-"),money=v=>v==null?"—":num(v);let mark=null;
function fact(r){return "訂單 "+money(r[4])+"（"+r[3]+"）\n收貨 "+(r[5]?r[5]+" 次"+(r[6]==null?"":"，"+money(r[6]))+"，最早 "+r[7]:"查無紀錄")+"\n發票 "+(r[8]?r[8]+" 張"+(r[9]==null?"":"，"+money(r[9]))+"，最早 "+r[10]:"查無紀錄")+"\n付款 "+(r[11]||"還沒付")}
function draw(){sync(F);const rows=pick(F);if(shown&&!rows.includes(shown)){shown=null;$("#item").hidden=true}const b=base(F),paid=rows.filter(r=>inRule(r,"paid")).length,open=rows.filter(r=>inRule(r,"hold")).length;
 tiles([["納入核對",num(b),"需要三方核對的採購品項"],["需要查",num(rows.length),"佔 "+(b?(rows.length/b*100).toFixed(2):"0")+"%"],["先別付",num(open),"發票已到，還沒付款"],["已付款，回頭追",num(paid),"查無收貨、早付或金額不同"],["你標記的",marked.size,"只存在這個畫面"]]);
 const w=count(rows,12);bars("#why",w.map(([k,v])=>({k:D.rules[k],v,t:num(v)+" 筆",tip:D.rules[k]+"："+num(v)+" 筆，點一下只看這項"})),k=>{F.rule=Object.keys(D.rules).find(x=>D.rules[x]===k);draw()},210);
 bars("#vendor",count(rows,1).slice(0,8).map(([k,v])=>({k,v,t:num(v)})),k=>{F.vendor=k;draw()});bars("#area",count(rows,2).slice(0,8).map(([k,v])=>({k,v,t:num(v)})),k=>{F.area=k;draw()});
 $("#more").textContent="依訂單金額由大到小"+(rows.length>100?"，顯示前 100 筆，共 "+num(rows.length)+" 筆":"，共 "+rows.length+" 筆");
 $("#rows").replaceChildren(...rows.slice(0,100).map((r,i)=>{const t=el("tr",null,mark===r[0]?"hl":""),k=el("button",marked.has(r[0])?"已標記":"標記");k.onclick=()=>{marked.has(r[0])?marked.delete(r[0]):marked.add(r[0]);draw()};const z=el("td");const y=el("button","為什麼");y.onclick=()=>run({a:"why",n:i+1});z.append(y," ",k);
  t.append(el("td",id(r)),el("td",r[1]),el("td",r[2]),el("td",money(r[4])),el("td",r[5]?(r[6]==null?r[5]+" 次":money(r[6])):"無"),el("td",r[8]?(r[9]==null?r[8]+" 張":money(r[9])):"無"),el("td",r[11]||"未付"),el("td",r[12].map(x=>D.rules[x]).join("；"),"flag"),z);return t}));return rows}
// 為什麼要查、詢問信草稿：文字在 pipeline/case.py，這裡只把核對結果的數字填進去
let shown=null;const C=CASE;
function values(r){return{id:id(r),vendor:r[1],made:r[3],po:money(r[4]),gr_n:String(r[5]),gr:money(r[6]),gr_date:r[7]||"—",inv:money(r[9]),inv_date:r[10]||"—",paid:r[11]||"—",diff:r[6]==null||r[9]==null?"—":num(Math.abs(r[6]-r[9])),last:D.last}}
const fill=(t,v)=>t.replace(/\{(\w+)\}/g,(m,k)=>v[k]??m);
function letter(r){const to=r[12].some(k=>C.info[k].to==="vendor")?"vendor":"buyer",ks=r[12].filter(k=>C.info[k].to===to),li=f=>ks.map((k,i)=>(i+1)+". "+C.info[k][f]).join("\n");return fill(C.letter[to].replace("{facts}",li("why")).replace("{asks}",li("ask")),values(r))}
function showItem(r,draft){shown=r;const v=values(r),box=$("#item"),g=el("div",null,"two"),l=el("div"),R=el("div"),ol=el("ol",null,"time");
 C.events[r[0]].forEach(([d,a,m,n])=>{const bad=d<C.from||d>C.to,li=el("li",null,bad?"flag":"");li.append(el("time",d),el("span",C.acts[a]+(m==null?"":" "+money(m))+(n>1?"（"+n+" 次）":"")+(bad?"，日期不合理，不採用":"")));ol.append(li)});
 [[r[5],"查無收貨紀錄"],[r[8],"查無發票紀錄"],[r[11],"還沒付款"]].forEach(([x,t])=>{if(!x){const li=el("li",null,"flag");li.append(el("time","—"),el("span",t));ol.append(li)}});
 l.append(el("b","時間順序"),ol);
 r[12].forEach(k=>{R.append(el("b",D.rules[k]),el("p",fill(C.info[k].why,v)),el("p","建議："+C.info[k].check,"note"))});
 if(draft){const t=el("textarea"),ok=el("button","確認內容"),cp=el("button","複製"),s=el("p","草稿，還沒寄出。可以直接修改。","note");t.value=letter(r);t.setAttribute("aria-label","詢問信草稿");
  ok.onclick=()=>{s.textContent="✓ 你已確認。這個示範不會寄信，請複製後自己寄。";ok.disabled=true};t.oninput=()=>{ok.disabled=false;s.textContent="內容改過了，請再確認一次。"};
  cp.onclick=async()=>{t.select();try{await navigator.clipboard.writeText(t.value);cp.textContent="已複製"}catch{s.textContent="已選取全文，請按 Ctrl+C 複製。"}};R.replaceChildren(el("b","詢問信草稿"),t,ok," ",cp,s)}
 else{const b=el("button","寫詢問信");b.onclick=()=>showItem(r,true);R.append(b)}
 const x=el("button","關閉");x.style.float="right";x.onclick=()=>{shown=null;box.hidden=true};g.append(l,R);box.replaceChildren(x,el("figcaption",v.id+"，"+r[1]+"，"+r[2]),g);box.hidden=false;return v}
const areas=[...new Set(D.base.map(b=>b[0]))].sort((a,b)=>b.length-a.length),months=[...new Set(D.base.map(b=>b[2]))].filter(m=>m>="2018-01").sort(),CN={"一":1,"二":2,"三":3,"四":4,"五":5};
// 固定規則：句子 -> 動作。只決定做什麼，不計算
function understand(text){let s=text.replace(/[\s，。？！,.?!、]/g,"");
 if(/幫我付|付掉|放行|核准|退款給|刪除|改成|改金額/.test(s))return{a:"refuse",topic:"money"};
 if(/誰的錯|誰搞|舞弊|詐|貪/.test(s))return{a:"refuse",topic:"blame"};
 if(/明年|預測|預估|未來/.test(s))return{a:"refuse",topic:"forecast"};
 if(/怎麼算|定義|什麼意思|幣別|來源/.test(s))return{a:"define"};
 if(/^(清除|重設|重來|全部|看全部)(篩選|條件)?$/.test(s))return{a:"reset"}
 let m;const nth=(m=s.match(/第([一二三四五1-9])筆/))?Number(CN[m[1]]||m[1]):0;const kind=/為什麼|為何|原因/.test(s)?"why":/信|草稿|草擬/.test(s)?"draft":null;if(nth)return{a:/標記/.test(s)?"flag":kind||"open",n:nth};if(/^(這筆|它)?(為什麼|為何)(要查|被標出來)?$/.test(s))return{a:"why"};if(/(寫|草擬|起草|擬).*(信|草稿)|詢問信/.test(s))return{a:"draft"};
 const f={};const eat=(re,k,v)=>{if(re.test(s)){f[k]=v;s=s.replace(re,"");return true}};
 if(m=s.match(/(20\d\d)年(1[0-2]|[1-9])月/)){f.month=m[1]+"-"+m[2].padStart(2,"0");s=s.replace(m[0],"")}
 if(m=s.match(/vendor_?(\d{1,4})/i)){f.vendor="vendor_"+m[1].padStart(4,"0");s=s.replace(m[0],"")}
 for(const a of areas)if(s.includes(a)){f.area=a;s=s.replace(a,"");break}
 const top=/最多|排名|哪個|哪家|哪些/.test(s)?(/類別|分類/.test(s)?"area":/供應商|廠商|哪家/.test(s)?"vendor":/原因|問題/.test(s)?"rule":"?"):null;
 if(top!=="?"){eat(/(已經?)?付款?(了)?(但|可是|卻)?(查無|沒有?|沒)(收到?貨|收貨)(紀錄)?/,"rule","paid_no_gr")||eat(/(付款|付得?)(太)?早(於收貨)?|先付款/,"rule","paid_early")||eat(/(發票到了?|有發票)?(但|還)?(沒有?|沒|未)(收到貨|收貨|到貨)|貨沒到/,"rule","inv_no_gr")||eat(/先別付|不要付|別付/,"rule","hold")||eat(/(已)?(收貨|有收貨|收到貨)?(了)?(但|卻)?(沒有?|沒|還沒|未)(收到)?(發票|請款)/,"rule","gr_no_inv")||eat(/(收貨|發票|跟|與|和)*金額(不同|不符|不一樣|對不上|不一致)|對不上/,"rule","diff")||eat(/日期(不合理|怪|錯誤?|異常)/,"rule","date")||eat(/已經?付款?(了)?/,"rule","paid")}
 if(top==="?")return{a:"ask",why:"你想比的是供應商、類別，還是原因？",opts:["哪家供應商最多","哪個類別最多","哪個原因最多"]};
 const left=s.replace(/只看|幫我|請|給我|我想|想看|看一下|看看|列出|顯示|找出|有幾筆|有多少筆?|幾筆|多少筆?|筆數|待查|需要查|要查|品項|發票|供應商|廠商|類別|原因|問題|哪個|哪家|哪些|最多|排名|的|是|有|在|了|呢|嗎|但|年|看|查/g,"");
 if(left)return{a:"ask",why:"我聽不懂「"+left+"」，沒有更動畫面。你可以這樣問："};
 if(top)return{a:"top",by:top,f};return Object.keys(f).length?{a:"filter",f}:{a:"ask"}}
const NO={money:"我不能付款、放行或改帳，只能找出要查的品項。要不要付由你決定。",blame:"資料只看得出紀錄對不上，看不出原因或是誰的責任。常見原因包括補登延遲、分批交貨。",forecast:"這份資料只有過去的紀錄，我沒有核准的預測算法。",other:"這一頁做不到這件事，沒有更動畫面。"},COL={vendor:1,area:2,rule:12};
// 執行已登記的動作。所有數字都在這裡算
function run(u){const was=shown;mark=null;const f=u.f||{};
 if(u.a==="refuse")return say(NO[u.topic]||NO.other,"沒有更動畫面");
 if(u.a==="ask")return say(u.why||"我不確定你要看什麼，沒有更動畫面。你可以這樣問：","需要你再說清楚",(u.opts||["已付款但沒收貨的有幾筆","包裝材料金額不同的","哪家供應商最多"]).map(o=>[o,()=>go(o,true)]));
 if(u.a==="define")return say("只比對收貨與發票各一筆、都沒取消過的品項；差 1 以內視為捨入。\n金額在公開前經過等比例換算，沒有幣別，只能互相比較。\n來源：BPI Challenge 2019，紀錄到 "+D.last+"。","說明算法");
 if(f.vendor&&!D.base.some(b=>b[1]===f.vendor))return say("資料裡沒有 "+f.vendor+"。","沒有更動畫面");
 if(u.a==="reset"){for(const k in F)F[k]="";return say("已回到全部，共 "+num(draw().length)+" 筆待查。","清除篩選")}
 (u.clear||[]).forEach(k=>F[k]="");Object.assign(F,f);const rows=draw();
 if(u.a==="open"||u.a==="flag"){const n=u.n||1,r=rows[n-1];if(!r)return say("沒有第 "+n+" 筆。","沒有更動畫面");mark=r[0];draw();
  if(u.a==="flag")return say("要標記第 "+n+" 筆「"+id(r)+"」嗎？","等你確認",[["確認標記",()=>{marked.add(r[0]);draw();say("已標記，只存在這個畫面。","完成")}]]);
  return say("第 "+n+" 筆 "+id(r)+"，"+r[1]+"\n"+fact(r)+"\n要查："+r[12].map(x=>D.rules[x]).join("；"),"打開明細")}
 if(u.a==="why"||u.a==="draft"){const r=u.n?rows[u.n-1]:was;if(!r)return u.n?say("沒有第 "+u.n+" 筆。","沒有更動畫面"):say("你要看哪一筆？例如「第一筆"+(u.a==="why"?"為什麼要查":"寫詢問信")+"」。","需要你再說清楚");mark=r[0];draw();const v=showItem(r,u.a==="draft");
  if(u.a==="draft")return say(v.id+" 的詢問信草稿在左邊。\n數字都取自核對結果，你可以修改。我不會寄出。","寫好草稿，等你確認");
  return say(v.id+"\n"+r[12].map(k=>fill(C.info[k].why,v)+"\n建議："+C.info[k].check).join("\n"),"追查原因",[["寫詢問信",()=>run({a:"draft"})]])}
 if(u.a==="top"){const i=COL[u.by]||1;return say(count(rows,i).slice(0,3).map(([k,v],j)=>(j+1)+". "+(i===12?D.rules[k]:k)+"："+num(v)+" 筆").join("\n")+"\n這是待查筆數，往來越多的通常也越多。","排名："+scope())}
 return say(scope()+"，共 "+num(rows.length)+" 筆。","改變篩選")}
{const s=D.stats,o=D.ocr;card("筆數對得起來","讀進 "+num(D.events)+" 筆事件、"+num(D.items)+" 個採購品項，與資料官方說明的數字相同。每個品項都有去處，沒有丟掉任何一筆。",[["採購品項","數量","處理"],["需要訂單、收貨、發票三方核對",num(s.three),"核對"],["寄售",num(s["cat Consignment"]),"不經發票付款，不核對"],["不需收貨的兩方核對",num(s["cat 2-way match"]),"這版還沒核對"]]);
 card("三方核對結果","只在收貨與發票各一筆、都沒取消時自動比金額。分批交貨的品項，資料說明不足以確定每次金額是單次還是累計，所以不硬比。",[["情況","品項數"],["可以自動比金額",num(s.comparable)],["　其中收貨與發票金額一致",num(s.match)],["　其中金額不同",num(s.comparable-s.match)],["分批或有取消，無法自動比",num(s.multi)],["還缺收貨或發票",num(s.incomplete)]]);
 card("規則標出的品項","標出來代表需要查，不代表帳一定錯；有些可能是紀錄期間被截斷。同一品項可能觸發多條規則。",[["規則","品項數"],...Object.entries(D.count).map(([k,v])=>[D.rules[k],num(v)])]);
 card("日期有多亂","供應商自填的發票日期，有 "+num(s.vendor_bad_date)+" 個品項落在 2018-01-01 到 "+D.last+" 之外，最早寫成 1948 年。所以判斷先後時，只用公司內部的登錄日期。");
 if(o){const w=el("div",null,"two");o.show.forEach(r=>{const f=el("figure"),i=el("img");i.src="img/sim-"+String(r.no).padStart(4,"0")+".jpg";i.alt="模擬發票";i.style.width="100%";f.append(i,el("figcaption",(r.verdict==="ok"?"✓ 發票 "+num(r.total)+"，與帳上一致":"⚠ 發票 "+num(r.total)+"，帳上是 "+num(r.ledger)+"，先別付")));w.append(f)});
  card("發票圖檔：讀出來，跟帳上核對（模擬資料）","這份資料沒有發票圖檔，所以用真實紀錄畫了 "+o.count+" 張模擬發票，加上歪斜、模糊和陰影，其中 "+o.changed+" 張故意改了金額。讀對單號 "+o.po_right+" 張、金額 "+o.total_right+" 張；改過的抓到 "+o.caught+" 張，誤報 "+o.false+" 張。這些版面是自己做的，比真實發票簡單，不能當作真實發票的正確率。",null,w)}
 card("這份資料不能回答什麼","看不出對不上的原因和責任，也看不出真實金額：公開前已等比例換算，且沒有幣別。")}
select("rule",Object.keys(GROUP).filter(Boolean),"全部原因",F,draw,k=>GROUP[k]);select("area",areas,"全部類別",F,draw);select("month",months,"全部下單月份",F,draw);
{const p=el("input");p.dataset.k="vendor";p.placeholder="供應商，例如 vendor_0124";p.onchange=()=>{F.vendor=p.value.trim();draw()};const c=el("button","清除");c.onclick=()=>{for(const k in F)F[k]="";draw()};$("#filters").append(p,c)}
$("#asof").textContent="紀錄到 "+D.last+"。";draw();
start({scene:"payables",understand,run,F,actions:["filter","top","open","why","draft","flag","define","reset","refuse","ask"],lists:{rule:Object.keys(GROUP),area:areas,month:months,vendor:null},
 examples:["先別付的有幾筆","第一筆為什麼要查","第一筆寫詢問信","哪家供應商最多","幫我付款給第一家"],
 tests:["已付款但沒收貨的有幾筆","哪家供應商最多","全部","金額不同的","包裝材料","全部","發票到了還沒收到貨","打開第一筆","標記第2筆","全部","收貨了但沒有發票","2018年3月","全部","vendor_0124","全部","哪個最多","哪個原因最多","幫我付款給第一家","這是誰的錯","金額怎麼算","火星供應商","先付款的","已付款","全部","先別付的有幾筆","第一筆為什麼要查","寫詢問信","全部","第3筆寫詢問信","為什麼"],
 demo:["已付款但沒收貨的有幾筆","哪家供應商最多","打開第一筆","幫我付款給第一家"]});
