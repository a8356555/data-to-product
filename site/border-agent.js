// 固定規則：句子 -> 已登記的動作。這裡只決定「做什麼」，不計算任何數字。連上 AI 模型時由模型代替 understand()。
const Agent=(()=>{
 const D=window.DATA, origins=[...new Set(D.rows.map(r=>r.o))].sort((a,b)=>b.length-a.length);
 const reasons=[["農藥殘留",/農藥(殘留)?/],["重金屬",/重金屬/],["容器溶出",/溶出|容器/],["防腐劑",/防腐劑?/],["甜味劑",/甜味劑?/],["漂白劑",/漂白劑?/],["非法定著色劑",/著色劑?|色素/],["動物用藥",/動物用藥/],["真菌毒素",/真菌毒素|黴菌毒素/],["微生物",/微生物|細菌/],["污染物質及毒素",/污染物質?/],["抗氧化劑",/抗氧化劑?/],["放射能",/放射能?|輻射/]];
 const alias=[["中國大陸",/中國大陸|中國|大陸/],["澳大利亞",/澳洲/],["韓國",/南韓/],["紐西蘭",/新西蘭/]];
 const latest=Number(D.rows.reduce((m,r)=>r.d>m?r.d:m,"").slice(0,4)), n={"一":1,"二":2,"三":3,"四":4};
 function understand(text){
  let s=text.replace(/[\s，。？！,.?!、]/g,"").replace(/臺/g,"台");
  if(/明年|預測|預估|未來|會不會/.test(s))return{a:"refuse",topic:"forecast"};
  if(/機率|風險最高|最危險|安全嗎/.test(s))return{a:"refuse",topic:"danger"};
  const wantRate=/不合格率|合格率|比率/.test(s); s=s.replace(/檢驗|不合格率|合格率|比率/g,"");
  if(/進口商|哪家|哪間|公司|廠商/.test(s))return{a:"refuse",topic:"company"};
  if(/怎麼算|定義|什麼意思|來源/.test(s))return{a:"define",by:/天/.test(s)?"days":/同期|去年/.test(s)?"yoy":"count"};
  if(/^(清除|重設|重來|全部|看全部|清掉)(篩選|條件|資料)?$/.test(s))return{a:"reset"};
  const f={}; let m;
  const cmp=/比較|相比|比去年|跟去年|和去年|與去年|同期/.test(s); if(cmp)s=s.replace(/(跟|和|與|比)?去年(同期)?(相比|比較|比)?|比較|相比|同期/g,"");
  if(m=s.match(/20\d\d(?=年|$|\D)/)){f.year=m[0];s=s.replace(/20\d\d年?/,"")}
  else if(/今年/.test(s)){f.year=String(latest);s=s.replace("今年","")}
  else if(/去年/.test(s)){f.year=String(latest-1);s=s.replace("去年","")}
  if(m=s.match(/第?([一二三四1-4])季/)){f.q=String(n[m[1]]||m[1]);s=s.replace(m[0],"")}
  for(const[k,re]of alias)if(!f.origin&&re.test(s)){f.origin=k;s=s.replace(re,"")}
  if(!f.origin)for(const o of origins)if(s.includes(o)){f.origin=o;s=s.replace(o,"");break}
  for(const[k,re]of reasons)if(re.test(s)){f.reason=k;s=s.replace(re,"");break}
  if(/照片|圖片|原始/.test(s)){m=s.match(/第([一二三四1-9])/);return{a:"photo",n:m?Number(n[m[1]]||m[1]):1,f}}
  if(/標記|複查/.test(s)){m=s.match(/第([一二三四1-9])/);return{a:"flag",n:m?Number(n[m[1]]||m[1]):1,f}}
  if(wantRate){const t=/最高|最多|排名|哪個|哪國|哪些/.test(s),l=s.replace(/最高|最多|排名|哪個|哪國|哪些|國家|產地|只看|請|給我|我想|想看|看|是|多少|幾|的|呢|嗎|年|進口|怎樣|如何/g,"");if(l){if(D.rows.some(r=>r.p.includes(l)))f.product=l;else return{a:"ask",why:"我聽不懂「"+l+"」，沒有更動畫面。你可以這樣問：",opts:["2025年哪個國家不合格率最高","2024年日本不合格率"]}}return{a:t?"rate_top":"rate",f}}
  let top=null; if(/最多|排名|前幾|哪個|哪國|哪些/.test(s)){top=/原因|為什麼|問題/.test(s)?"reason":/產地|國|地方/.test(s)?"origin":null;if(!top)return{a:"ask",why:"你想比的是「產地」還是「原因」？",opts:["哪個產地最多","哪個原因最多"]}}
  const left=s.replace(/只看|幫我|請|給我|我想|想看|看一下|看看|列出|顯示|篩選|有幾件|有多少件?|幾件|多少件?|件數|不合格|檢出|殘留|含量|超標|資料|產地|原因|國家|哪個|哪國|哪些|最多|排名|前幾名?|為什麼|問題|地方|公布|進口|的|是|有|在|從|來自|呢|嗎|了|年|看/g,"");
  if(left&&!top){const hit=D.rows.some(r=>r.p.includes(left));if(hit)f.product=left;else return{a:"ask",why:"我聽不懂「"+left+"」，沒有更動畫面。你可以這樣問：",opts:["只看今年日本的農藥殘留","跟去年同期比","哪個原因最多"]}}
  if(top)return{a:"top",by:top,f}; if(cmp)return{a:"compare",f}; if(Object.keys(f).length)return{a:"filter",f};
  return{a:"ask",why:"你可以這樣問：",opts:["只看今年日本的農藥殘留","跟去年同期比","哪個原因最多"]};
 }
 return{understand,latest};
})();