const D=SHOP,F={year:"",month:"",country:"",product:""};let mark=null;
const lastM=D.months[D.months.length-1],P=D.products,gbp=v=>(v<0?"−":"")+"£"+num(Math.abs(v)),short=v=>v>=1e6?"£"+(v/1e6).toFixed(1)+"M":v>=1e3?"£"+num(v/1e3)+"K":"£"+num(v);
const hitP=q=>{const u=q.toUpperCase();return new Set(P.map((p,i)=>p[0]===u||p[1].toUpperCase().includes(u)?i:-1).filter(i=>i>=0))};
const inTime=(mi,f)=>{const m=D.months[mi];return(!f.year||m.startsWith(f.year))&&(!f.month||Number(m.slice(5))===Number(f.month))};
function calc(f){const ps=f.product?hitP(f.product):null,ci=f.country?D.places.indexOf(f.country):-1,o={gross:0,cancel:0,qty:0,m:{},c:{},p:{},r:{},b:[0,0,0,0,0],orders:0};
 for(const[mi,c,p,g,x,q]of D.cells){if(!inTime(mi,f)||ci>=0&&c!==ci||ps&&!ps.has(p))continue;const n=g+x;o.gross+=g;o.cancel+=x;o.qty+=q;o.m[mi]=(o.m[mi]||0)+n;o.c[c]=(o.c[c]||0)+n;o.p[p]=(o.p[p]||0)+n;o.r[p]=(o.r[p]||0)-x}
 for(const b of D.bridge)if(inTime(b[0],f)&&(ci<0||b[1]===ci)){for(let i=0;i<5;i++)o.b[i]+=b[i+2];o.orders+=b[7]}
 o.net=o.gross+o.cancel;return o}
const topN=(o,n,name)=>Object.entries(o).sort((a,b)=>b[1]-a[1]).slice(0,n).filter(x=>x[1]>0).map(([k,v])=>({k:name(k),v,t:short(v),tip:name(k)+"："+gbp(v)}));
const scope=()=>[F.year&&F.year+" 年",F.month&&Number(F.month)+" 月",F.country,F.product&&"商品「"+F.product+"」"].filter(Boolean).join("、")||"全部資料";
// 同期比較只用完整月份；最後一個月只到 9 日，不拿來比
function yoy(){const y=F.year||"2011",p=String(y-1),full=D.months.filter(m=>m!==lastM),ms=full.filter(m=>m.startsWith(y)&&full.includes(p+m.slice(4))&&(!F.month||Number(m.slice(5))===Number(F.month)));if(!ms.length)return null;
 const sum=yy=>{const o=calc({...F,year:yy,month:F.month});return ms.reduce((s,m)=>s+(o.m[D.months.indexOf(yy+m.slice(4))]||0),0)};return{y,p,now:sum(y),prev:sum(p),from:Number(ms[0].slice(5)),to:Number(ms[ms.length-1].slice(5))}}
const pct=c=>c.prev>0?(c.now>=c.prev?"+":"")+((c.now-c.prev)/c.prev*100).toFixed(0)+"%":"—",raw=o=>o.b.reduce((a,b)=>a+b,0);
// 取消與退貨在原始資料裡是負數，直接加總時已經扣過，所以不是差異的一步
const INC=o=>"取消與退貨 "+gbp(-o.b[4])+" 在原始資料裡是負數，兩邊都已扣除，所以不列在差異裡。";
function steps(o){return[["直接把所有列加總",raw(o)],["重複：兩張表都有的發票",-o.b[0]],["壞帳調整",-o.b[1]],["運費、手續費等非商品",-o.b[2]],["實際商品淨銷售",o.b[3]+o.b[4]]]}
function draw(){sync(F);const o=calc(F),c=yoy();
 tiles([["商品淨銷售",short(o.net),gbp(o.net)],["跟前一年同期比",c?pct(c):"—",c?c.y+" 年對 "+c.p+" 年，"+c.from+"–"+c.to+" 月":"沒有前一年的完整資料"],["取消與退貨",o.gross?(-o.cancel/o.gross*100).toFixed(1)+"%":"—",gbp(-o.cancel)+"，佔商品銷售"],["訂單數",F.product?"—":num(o.orders),F.product?"選了商品時不計訂單數":"不含取消單"],["淨賣出件數",num(o.qty),"已扣退貨"]]);
 if(F.product){$("#bnote").textContent="";$("#bridge").replaceChildren(el("p","選了商品時不顯示，因為運費、壞帳等無法歸到單一商品。","note"))}else{$("#bnote").textContent=scope()+"。由上往下加減，剛好等於淨銷售。"+INC(o);bars("#bridge",steps(o).map(([k,v],i)=>({k,v,t:(i&&i<4&&v>0?"+":"")+gbp(v),dim:i>0&&i<4})),null,170)}
 const ms=D.months.map((m,i)=>[m,i]).filter(([m,i])=>inTime(i,F));$("#mnote").textContent=ms.some(x=>x[0]===lastM)?"灰色的 "+lastM+" 只到 "+D.last.slice(8)+" 日，不完整":"";columns("#month",ms.map(([m,i])=>({k:ms.length>13?m.slice(2):Number(m.slice(5))+"月",v:o.m[i]||0,tip:gbp(o.m[i]||0),dim:m===lastM})),short);
 bars("#country",topN(o.c,8,k=>D.places[k]),k=>{F.country=k;draw()});bars("#product",topN(o.p,8,k=>P[k][1]),k=>{F.product=k;draw()},190);bars("#refund",topN(o.r,8,k=>P[k][1]),k=>{F.product=k;draw()},190);
 const L=D.loose.filter(r=>(!F.year||r[1].startsWith(F.year))&&(!F.month||Number(r[1].slice(5,7))===Number(F.month))&&(!F.country||r[2]===F.country)&&(!F.product||hitP(F.product).has(P.findIndex(p=>p[0]===r[3]))));
 $("#more").textContent="全部 "+num(D.loose_total)+" 筆，這裡放金額最大的 "+D.loose.length+" 筆，符合篩選 "+L.length+" 筆";
 $("#rows").replaceChildren(...L.slice(0,100).map(r=>{const t=el("tr",null,mark===r[0]?"hl":"");t.append(el("td",r[1]),el("td",r[0]),el("td",r[2]),el("td",r[4]||r[3]),el("td",num(r[5])),el("td",gbp(r[6])),el("td",r[7]==="no_customer"?"沒有客戶編號，無從比對":"找不到數量足夠的先前購買","flag"));return t}));return o}
const PLACES=[...D.places].sort((a,b)=>b.length-a.length),ALIAS=[["澳洲",/澳大利亞/],["英國",/英國|本地/]];
// 固定規則：句子 -> 動作。只決定做什麼，不計算
function understand(text){let s=text.replace(/[，。？！,?!、]/g," ").trim(),k=s.replace(/\s/g,"");
 if(/利潤|毛利|賺多少|成本/.test(k))return{a:"refuse",topic:"profit"};
 if(/庫存|存貨|缺貨|補貨/.test(k))return{a:"refuse",topic:"stock"};
 if(/明年|預測|預估|未來|下個月/.test(k))return{a:"refuse",topic:"forecast"};
 if(/客戶(名單|是誰|電話|姓名)|哪個客戶/.test(k))return{a:"refuse",topic:"customer"};
 if(/怎麼算|定義|什麼意思|來源/.test(k))return{a:"define"};
 if(/^(清除|重設|重來|全部|看全部)(篩選|條件)?$/.test(k))return{a:"reset"}
 const f={};let m;const cmp=/比較|相比|比去年|跟去年|前一年|同期/.test(k),why=/為什麼|不一樣|對不上|差在哪|加總/.test(k),refund=/退貨|取消|退最多/.test(k),t=/最多|最高|最好|排名|哪個|哪國|哪些|熱銷|暢銷/.test(k);
 if(m=k.match(/(2009|2010|2011)年?/)){f.year=m[1];s=s.replace(new RegExp(m[1]+"\\s*年?"),"")}
 if(m=s.match(/(1[0-2]|[1-9])\s*月/)){f.month=String(m[1]);s=s.replace(m[0],"")}
 for(const[p,re]of ALIAS)if(!f.country&&re.test(s)){f.country=p;s=s.replace(re,"")}
 if(!f.country)for(const p of PLACES)if(s.includes(p)){f.country=p;s=s.replace(p,"");break}
 const left=s.replace(/只看|幫我|請|給我|我想|想看|看一下|看看|列出|顯示|商品|產品|國家|淨?銷售額?|業績|營收|報表|數字|實際|賣得?|跟|和|與|去年|前一年|同期|相比|比較|比|為什麼|不一樣|對不上|差在哪|直接|加總|退貨|取消|金額|率|最多|最高|最好|排名|哪個|哪國|哪些|熱銷|暢銷|多少|幾|錢|的|是|有|在|了|呢|嗎|會|年|看|退/g,"").trim();
 if(left){if(hitP(left).size)f.product=left;else return{a:"ask",why:"我聽不懂「"+left+"」，沒有更動畫面。商品名稱是英文，例如 LUNCH BAG。你可以這樣問："}}
 return why?{a:"why",f}:cmp?{a:"compare",f}:refund?{a:t?"refund_top":"refund",f}:t?{a:"top",by:/國/.test(k)?"country":"product",f}:Object.keys(f).length?{a:"filter",f}:{a:"ask"}}
const NO={profit:"算不出利潤：這份資料只有售價，沒有成本。",stock:"算不出庫存：這份資料沒有進貨和期初存量，只有賣出和報廢紀錄。",forecast:"我不回答未來會賣多少。「資料怎麼整理的」那一頁有拿過去資料驗證的預測成績。",customer:"這一頁不提供個別客戶的資料。",other:"這一頁做不到這件事，沒有更動畫面。"};
// 執行已登記的動作。所有數字都在這裡算
function run(u){mark=null;const f=u.f||{};
 if(u.a==="refuse")return say(NO[u.topic]||NO.other,"沒有更動畫面");
 if(u.a==="ask")return say(u.why||"我不確定你要看什麼，沒有更動畫面。你可以這樣問：","需要你再說清楚",["2011年德國賣多少","為什麼報表數字不一樣","退貨最多的商品"].map(o=>[o,()=>go(o,true)]));
 if(u.a==="define")return say("商品淨銷售＝商品銷售－取消與退貨。不含運費、手續費、壞帳、禮券和測試商品，兩張表重複的發票只算一次。\n來源：UCI Online Retail II，"+D.first+" 到 "+D.last+"。","說明算法");
 if(f.product&&!hitP(f.product).size)return say("資料裡沒有商品「"+f.product+"」，沒有更動畫面。商品名稱是英文，例如 LUNCH BAG。","沒有更動畫面");
 if(u.a==="reset"){for(const x in F)F[x]="";return say("已回到全部資料，商品淨銷售 "+gbp(draw().net)+"。","清除篩選")}
 (u.clear||[]).forEach(k=>F[k]="");Object.assign(F,f);const o=draw();
 if(u.a==="why"){if(F.product)return say("選了商品時無法拆解，請先清除商品篩選。","沒有核准的算法",[["清除篩選",()=>go("全部",true)]]);return say(scope()+"：\n"+steps(o).map(([a,v],i)=>a+"："+(i&&i<4&&v>0?"+":"")+gbp(v)).join("\n")+"\n"+INC(o),"拆解差異")}
 if(u.a==="compare"){const c=yoy();return say(c?c.y+" 年 "+c.from+"–"+c.to+" 月 "+gbp(c.now)+"，"+c.p+" 年同期 "+gbp(c.prev)+"，變化 "+pct(c)+"。\n只比兩年都完整的月份。":"沒有前一年的完整月份，無法比較。","比較同期："+scope())}
 if(u.a==="refund_top")return say(topN(o.r,3,x=>P[x][1]).map((x,i)=>(i+1)+". "+x.k+"："+gbp(x.v)).join("\n")+"\n這是退貨金額，可能包含單筆下錯單後立刻取消。","退貨金額排名："+scope());
 if(u.a==="refund")return say(scope()+"，取消與退貨 "+gbp(-o.cancel)+"，佔商品銷售 "+(o.gross?(-o.cancel/o.gross*100).toFixed(1):0)+"%。","查退貨");
 if(u.a==="top"){const byC=u.by==="country";return say(topN(byC?o.c:o.p,3,x=>byC?D.places[x]:P[x][1]).map((x,i)=>(i+1)+". "+x.k+"："+gbp(x.v)).join("\n"),"淨銷售排名："+scope())}
 return say(scope()+"，商品淨銷售 "+gbp(o.net)+"。","改變篩選")}
{const s=D.stats,k=s.kinds,o=calc({}),n=v=>num(v)+" 列";
 card("每一英鎊都有去處","讀進 "+num(s.lines)+" 列，每一列只歸到一類。各類金額加起來，剛好等於直接加總的 "+gbp(s.raw)+"。",[["分類","列數","金額","處理"],["商品銷售",n(k.sale),gbp(o.b[3]),"計入"],["取消與退貨",n(k.cancel),gbp(o.b[4]),"扣除"],["兩張表重複的發票",n(k.overlap),gbp(o.b[0]),"只算一次"],["運費、手續費、禮券、測試",n(k.other),gbp(o.b[2]),"不算商品銷售"],["壞帳調整",n(k.baddebt),gbp(o.b[1]),"不算商品銷售"],["單價為 0",n(k.zero),"£0","多半是報廢或盤點，金額不受影響"]]);
 card("原本有多亂",null,[["問題","數量","怎麼處理"],["兩張工作表有重疊日期",num(s.same_invoices)+" 張發票","逐列比對過，內容完全相同，只算一份"],["同一商品有多種名稱",num(s.many_names)+" 個","用最常見的名稱"],["沒有客戶編號",n(s.no_customer),"照樣計入銷售，但退貨無法比對"],["同一張發票裡完全相同的列",n(s.repeat_lines),"可能是真的買兩次，只提醒，不刪除"],["單價 0 且數量為負",num(s.written_off)+" 件","不影響銷售額，另列"]]);
 card("退貨找原訂單","同一客戶、同一商品，先前買過且數量足夠，才算找到。",[["結果","筆數"],["找到",num(s.match.found)],["找不到",num(s.match.not_found)],["沒有客戶編號",num(s.match.no_customer)]]);
 const R=REC,M=R.methods,h=(k,w)=>M[k][w]?M[k][w].hits.toFixed(2):"—（只推買過的）",g=M.model.all,W=M.model.new;
 card("下個月會買什麼：模型有沒有比簡單規則好","對每位客戶推薦 "+R.top+" 個商品，看接下來 "+R.days+" 天真的買了幾個。用最後三個月考，訓練時沒有用到這三個月。只算那個月有來買、以前也買過的客戶。\n模型比「再推他買過的」平均多中 "+g.vs_simple+" 個（95% 誤差範圍 "+g.vs_simple_95.join(" 到 ")+"），新商品比「推熱門的」多中 "+W.vs_simple+" 個（"+W.vs_simple_95.join(" 到 ")+"）。差距不大，值不值得多維護一個模型，要看多賣一個賺多少。",
  [["做法","10 個裡平均買了幾個","只算他沒買過的商品"],["推最近最熱門的",h("popular","all"),h("popular","new")],["再推他買過的",h("again","all"),h("again","new")],["推跟他買過的相似的",h("similar","all"),h("similar","new")],["機器學習排序",h("model","all"),h("model","new")]]);
 card("實際推薦長這樣","隨機抽 "+R.examples.length+" 位客戶，不是挑好看的。✓ 是接下來 "+R.days+" 天真的買了。",[["客戶","推薦的 "+R.top+" 個"],...R.examples.map(x=>["來過 "+x.visits+" 天，買過 "+x.kinds+" 種",x.top.map(([n,old,hit])=>(hit?"✓ ":"")+n+(old?"":"（新的）")).join("、")])]);
 {const X=FORE,G=X.methods,T=X.stock,b=X.chosen.simple,NAME={last:"跟最近 30 天一樣",average:"最近三個 30 天的平均",year:"跟去年同期一樣",model:"機器學習"},f1=v=>v.toFixed(1),lean=v=>(v<0?"少猜 ":"多猜 ")+f1(Math.abs(v))+" 件";
  card("接下來 30 天會賣幾件：模型有沒有比簡單規則準","這次沒有，先用簡單規則就好。這是拿過去的資料回頭驗證，不是未來的預測。用最後三個 30 天考（"+X.windows[0][0]+" 到 "+X.windows[2][1]+"），選做法時沒有用到。\n每賣出 100 件，「"+NAME[b]+"」總共差 "+f1(G[b].off)+" 件，機器學習差 "+f1(G.model.off)+" 件。機器學習減簡單規則是 "+f1(X.vs_simple)+" 件（95% 誤差範圍 "+X.vs_simple_95.map(f1).join(" 到 ")+"）。\n只算最近三個 30 天裡至少兩個有賣出的商品，佔全部賣出件數的 "+f1(X.covered)+"%。",
   [["做法","每賣出 100 件，差幾件","總數偏多還是偏少","三個 30 天分開看"],...Object.keys(NAME).map(k=>[NAME[k],f1(G[k].off),lean(G[k].bias),G[k].off_by_window.map(f1).join("、")])]);
  card("要備多少貨才夠賣","照以前猜錯多少來決定多備多少，目標是九成的時候夠賣。沒有算到貨要等幾天、進貨成本和保存期限，因為資料裡沒有。",
   [["備貨方式","夠賣的比例","每賣出 100 件，剩幾件","每賣出 100 件，少幾件"],...[["最近 30 天，多備兩成",T.plus20],["「"+NAME[b]+"」，照以前的誤差多備",T[b]],["機器學習，照以前的誤差多備",T.model]].map(([n,t])=>[n,f1(t.enough)+"%",f1(t.left),f1(t.short)])]);
  const box=el("div"),pick=el("input"),list=el("datalist"),out=el("div"),chart=el("div"),label=r=>r.code+" "+r.name;pick.id="fpick";out.id="fout";chart.id="fchart";list.id="flist";pick.style.maxWidth="100%";pick.style.width="420px";pick.setAttribute("list","flist");pick.setAttribute("aria-label","選商品");
  list.append(...X.rows.map(r=>new Option("",label(r))));box.append(pick,list,chart,out);
  card("選一個商品來看","站在 "+X.windows[2][0]+" 往前看，猜之後 30 天。灰色是當時已經知道的，藍色是後來真的賣出的。可以打貨號或英文名稱，一開始顯示的是前 90 天賣最多的。",null,box);
  const show=r=>{columns("#fchart",[...r.past.map((v,i)=>({k:X.starts[i].slice(5).replace("-","/")+" 起",v,tip:num(v)+" 件（"+X.starts[i]+" 起 30 天）",dim:true})),{k:"後來",v:r.real,tip:num(r.real)+" 件"}],num);
   const t=el("table");[["做法","當時會猜幾件","建議備幾件","後來賣幾件","結果"],...[[NAME[b],r[b]],["機器學習",r.model]].map(([n,[g,s]])=>[n,num(g),num(s),num(r.real),s>=r.real?"夠賣，剩 "+num(s-r.real)+" 件":"不夠，少 "+num(r.real-s)+" 件"])].forEach((x,i)=>{const w=el("tr");x.forEach(v=>w.append(el(i?"td":"th",v)));t.append(w)});out.replaceChildren(t)};
  pick.onchange=()=>{const q=pick.value.trim().toUpperCase(),r=q&&(X.rows.find(r=>label(r).toUpperCase()===q||r.code===q)||X.rows.find(r=>label(r).toUpperCase().includes(q)));if(r){pick.value=label(r);show(r)}else{$("#fchart").replaceChildren();out.replaceChildren(el("p","找不到「"+pick.value+"」。可能是沒有這個商品，或是賣得太少、沒有列入預測。","note"))}};
  pick.value=label(X.rows[0]);show(X.rows[0])}
 card("這份資料不能回答什麼","沒有成本，所以算不出利潤。沒有進貨和期初庫存，所以算不出存貨。沒有金流入帳紀錄，所以不能核對平台撥款。")}
const YEARS=[...new Set(D.months.map(m=>m.slice(0,4)))];
select("year",YEARS,"全部年份",F,draw);select("month",["1","2","3","4","5","6","7","8","9","10","11","12"],"全部月份",F,draw,x=>x+" 月");select("country",D.places,"全部國家",F,draw);
{const p=el("input");p.dataset.k="product";p.placeholder="商品英文名稱或貨號";p.onchange=()=>{F.product=p.value.trim();draw()};const c=el("button","清除");c.onclick=()=>{for(const k in F)F[k]="";draw()};$("#filters").append(p,c)}
$("#asof").textContent=D.first+" 到 "+D.last+"。";draw();
window.bridgeGap=f=>{const s=steps(calc({...F,...f}));return s.slice(0,4).reduce((a,x)=>a+x[1],0)-s[4][1]};
start({scene:"shop",understand,run,F,actions:["filter","top","refund","refund_top","compare","why","define","reset","refuse","ask"],lists:{year:YEARS,month:["1","2","3","4","5","6","7","8","9","10","11","12"],country:D.places,product:null},
 examples:["為什麼報表數字不一樣","2011年德國賣多少","跟去年同期比","退貨最多的商品"],
 tests:["為什麼報表數字不一樣","2011年德國賣多少","跟去年同期比","全部","退貨最多的商品","哪個國家賣最多","2010年11月","全部","LUNCH BAG 賣多少","為什麼不一樣","全部","2011年","跟去年比","全部","法國退貨多少","全部","利潤多少","庫存還有多少","明年會賣多少","淨銷售怎麼算","火星賣多少","賣最好的商品"],
 demo:["為什麼報表數字不一樣","2011年德國賣多少","跟去年同期比"]});
