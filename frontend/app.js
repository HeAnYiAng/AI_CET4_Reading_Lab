const $ = id => document.getElementById(id);
let article = null, startedAt = null, timerHandle = null, selectedWord = "", currentSentence = "";
let examActive = false, examEndsAt = 0, submitting = false, lastLookup = null;
const LEVEL_LABELS = {beginner:"BEGINNER",basic:"BASIC",cet4:"CET-4 STANDARD",advanced:"ADVANCED",challenge:"CHALLENGE"};
const sample = {
 title:"Why Small Changes Can Make a Big Difference", topic:"Psychology and daily life", level:"cet4",
 passage:`People often believe that meaningful improvement requires dramatic action. A student may decide to study for five hours every evening, while an office worker may promise to exercise every day. Such plans sound impressive, but they are often difficult to maintain. In many cases, small and regular changes are more effective than ambitious plans that quickly disappear.

One reason is that habits reduce the amount of effort needed to make decisions. When a behavior becomes part of a daily routine, people do not have to persuade themselves to begin it every time. Reading two pages before breakfast, for example, may seem unimportant. Yet this simple action can gradually develop into a strong reading habit. The key is not the size of the action but the frequency with which it is repeated.

Small changes can also help people build confidence. A large goal may appear so distant that individuals feel discouraged before they start. By contrast, a modest target provides an immediate opportunity to experience success. Each completed step offers evidence that progress is possible. This sense of achievement can encourage people to continue and, eventually, attempt more difficult tasks.

Of course, small actions do not guarantee success. They need to be connected to a clear purpose, and people must be willing to adjust their plans when circumstances change. Someone who wants to improve their English, for instance, should not only memorize a few words each day but also use them in reading, writing, or conversation. In this way, separate actions become part of a larger learning process.

The value of small changes lies in their ability to make progress sustainable. Instead of waiting for a perfect moment or depending on temporary enthusiasm, people can begin with what they are able to do today. Over time, repeated actions may produce results that once seemed impossible.`,
 questions:[
 {question:"What is the main idea of the passage?",options:{A:"Large goals are always harmful to personal development.",B:"Small and consistent actions can lead to lasting improvement.",C:"People should avoid changing their daily routines.",D:"Success mainly depends on natural ability."},answer:"B",explanation:"全文围绕微小且持续的行动展开，说明它们如何帮助形成习惯、建立信心并实现长期进步。"},
 {question:"According to paragraph 2, why are habits helpful?",options:{A:"They make people complete every task perfectly.",B:"They remove the need to learn new skills.",C:"They reduce the effort involved in making decisions.",D:"They allow people to achieve goals without practice."},answer:"C",explanation:"第二段指出，习惯能减少每次开始行动前所需的决策和心理努力。"},
 {question:"What can be inferred from paragraph 3?",options:{A:"Achievable targets may strengthen a person's belief in their ability.",B:"People should only choose goals that require no effort.",C:"Confidence is unrelated to personal experience.",D:"Distant goals are more motivating than short-term goals."},answer:"A",explanation:"完成适度目标会带来成就感，让人看到进步的可能，因此增强自信。"},
 {question:"What does the author suggest people learning English should do?",options:{A:"Memorize as many words as possible in one day.",B:"Wait until they have enough free time to study.",C:"Focus exclusively on grammar exercises.",D:"Apply newly learned words in different language activities."},answer:"D",explanation:"第四段建议将单词用于阅读、写作或交流，而不是孤立背诵。"},
 {question:"Which of the following best describes the author's attitude toward small changes?",options:{A:"Doubtful",B:"Supportive but realistic",C:"Uninterested",D:"Strongly critical"},answer:"B",explanation:"作者肯定小改变的长期价值，同时提醒它们需要明确目标并根据情况调整。"}
 ]};
function toast(msg){$("toast").textContent=msg;$("toast").classList.remove("hidden");setTimeout(()=>$("toast").classList.add("hidden"),2600)}
async function api(path,opts={}){const r=await fetch(path,{headers:{"Content-Type":"application/json"},...opts});const data=await r.json().catch(()=>({}));if(!r.ok){let d=data.detail||data.message||(`请求失败（HTTP ${r.status}）`);if(Array.isArray(d))d=d.map(x=>x.msg||x.loc?.join(".")||JSON.stringify(x)).join("；");throw new Error(typeof d==="string"?d:JSON.stringify(d))}return data}
function escapeHtml(s){return String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
function fmt(sec){return `${String(Math.floor(sec/60)).padStart(2,"0")}:${String(sec%60).padStart(2,"0")}`}

/* ---------- 计时与考试模式 ---------- */
function examEnabled(){return $("examMode").checked}
function tickTimer(){
  if(examActive){
    const remain=Math.max(0,Math.floor((examEndsAt-Date.now())/1000));
    $("timer").textContent=fmt(remain);
    $("timerCard").classList.toggle("danger",remain<=60);
    if(remain<=0){deactivateExam();toast("时间到，已自动交卷");submit(true)}
    return;
  }
  if(startedAt)$("timer").textContent=fmt(Math.floor((Date.now()-startedAt)/1000));
}
function startTimer(){
  if(examEnabled()&&!examActive&&!startedAt){
    examActive=true;startedAt=Date.now();
    examEndsAt=Date.now()+Number($("examMinutes").value)*60000;
    $("timerLabel").textContent="考试剩余时间";$("timerHint").textContent="时间耗尽自动交卷";
    $("translateBtn").disabled=true;$("translateBtn").title="考试模式下不可使用翻译";
  }
  if(!startedAt)startedAt=Date.now();
  if(timerHandle)return;
  timerHandle=setInterval(tickTimer,1000);tickTimer();
}
function deactivateExam(){
  examActive=false;$("timerCard").classList.remove("danger");
  $("timerLabel").textContent="本次阅读用时";$("timerHint").textContent="提交后自动记录";
  $("translateBtn").disabled=false;$("translateBtn").title="";
}
$("examMode").onchange=()=>{if(!examEnabled()&&examActive){ // 考试进行中取消勾选 → 还原为正计时
    clearInterval(timerHandle);timerHandle=null;deactivateExam();toast("已退出考试模式，恢复正常计时")}
};

/* ---------- 文章渲染 ---------- */
function inlineWords(s){
  return s.split(/(\b[A-Za-z][A-Za-z'-]*\b)/g).map(t=>/^[A-Za-z][A-Za-z'-]*$/.test(t)?`<span class="word" data-word="${escapeHtml(t)}">${escapeHtml(t)}</span>`:escapeHtml(t)).join("");
}
function renderPassage(text){
  // 段内按句切分并包上 .sentence，为长难句分析提供点击单元
  return text.split(/\n\s*\n/).map(p=>
    `<p>${p.split(/(?<=[.!?])["')\]]?\s+(?=["'(]?[A-Z])/).map(s=>`<span class="sentence">${inlineWords(s)}</span>`).join(" ")}</p>`
  ).join("");
}
function renderArticle(a){
  article=a;$("articleTitle").textContent=a.title;$("articleTopic").textContent=(a.topic||"PRACTICE ARTICLE").toUpperCase();$("articleLevel").textContent=LEVEL_LABELS[a.level]||"PRACTICE";
  $("passage").innerHTML=renderPassage(a.passage||"");
  $("translation").classList.add("hidden");$("translation").textContent="";$("resultPanel").classList.add("hidden");
  $("timer").textContent="00:00";startedAt=null;clearInterval(timerHandle);timerHandle=null;deactivateExam();
  $("questionList").innerHTML=a.questions.map((q,i)=>`<div class="question-card"><div class="question-top"><span class="q-number">Q${String(i+1).padStart(2,"0")}</span><div style="flex:1"><div class="question-text">${escapeHtml(q.question)}</div>${["A","B","C","D"].map(k=>`<label class="option"><input type="radio" name="q${i}" value="${k}"><b>${k}.</b> ${escapeHtml(q.options[k]||"")}</label>`).join("")}</div></div></div>`).join("");
  document.querySelectorAll('.option input').forEach(x=>x.addEventListener("change",()=>{x.closest(".question-card").querySelectorAll(".option").forEach(o=>o.classList.remove("selected"));x.closest(".option").classList.add("selected");updateProgress();startTimer()}));
  updateProgress();
}

/* ---------- 单词释义 & 长难句分析（同一个点击处理器） ---------- */
$("passage").addEventListener("click",e=>{
  const w=e.target.closest(".word");
  if(w){openWordPopup(w,e);return}
  const s=e.target.closest(".sentence");
  if(s){openSentenceAnalysis(s.innerText)}
});
function openWordPopup(el,e){
  const word=el.dataset.word;selectedWord=word;lastLookup=null;
  const popup=$("wordPopup");const pw=280,ph=210;
  popup.style.left=Math.max(8,Math.min(e.clientX,innerWidth-pw-8))+"px";
  popup.style.top=Math.max(8,Math.min(e.clientY+14,innerHeight-ph-8))+"px";
  $("popupWord").textContent=word;$("popupMeaning").textContent="正在查询释义…";
  popup.classList.remove("hidden");
  currentSentence=el.closest(".sentence")?.innerText||el.parentElement.innerText||"";
  startTimer();
  api("/api/word",{method:"POST",body:JSON.stringify({word,sentence:currentSentence})}).then(d=>{lastLookup=d;$("popupMeaning").textContent=[d.phonetic,d.pos,d.meaning,d.example].filter(Boolean).join(" · ")}).catch(err=>{$("popupMeaning").textContent=err.message.includes("API Key")?err.message:"释义查询失败，请检查 API 配置。"});
}

/* ---------- 通用弹窗 ---------- */
function openModal(title,html){$("modalTitle").textContent=title;$("modalBody").innerHTML=html;$("modal").classList.remove("hidden")}
$("modalClose").onclick=()=>$("modal").classList.add("hidden");
$("modal").addEventListener("click",e=>{if(e.target.id==="modal")$("modal").classList.add("hidden")});

async function openSentenceAnalysis(text){
  const t=(text||"").trim();
  if(!t)return;
  openModal("长难句分析",`<blockquote class="modal-sentence">${escapeHtml(t)}</blockquote><div id="sentenceResult" class="modal-body">AI 正在分析句子结构…</div>`);
  try{
    const s=await api("/api/ai/sentence",{method:"POST",body:JSON.stringify({article,sentence:t})});
    const gp=Array.isArray(s.grammar_points)?s.grammar_points: splitPoints(s.grammar_points);
    $("sentenceResult").innerHTML=`
      ${s.structure?`<h4>整体结构</h4><p>${escapeHtml(s.structure)}</p>`:""}
      ${s.main_clause?`<h4>句子主干</h4><p>${escapeHtml(s.main_clause)}</p>`:""}
      ${gp.length?`<h4>语法要点</h4><ul>${gp.map(x=>`<li>${escapeHtml(String(x))}</li>`).join("")}</ul>`:""}
      ${s.translation?`<h4>参考翻译</h4><p>${escapeHtml(s.translation)}</p>`:""}
      ${(!s.structure&&!s.main_clause&&!s.translation&&!gp.length)?`<pre>${escapeHtml(JSON.stringify(s,null,2))}</pre>`:""}`;
  }catch(e){$("sentenceResult").textContent=e.message}
}
function splitPoints(v){return (v||"").split(/[；;\n]+/).map(x=>x.trim()).filter(Boolean)}

/* ---------- 答题与提交 ---------- */
function updateProgress(){const n=document.querySelectorAll('input[type=radio]:checked').length;$("answeredCount").textContent=`已完成 ${n} / 5 题`;$("progressBar").style.width=(n*20)+"%"}
async function generate(){
  const btn=$("generateBtn");btn.disabled=true;$("genStatus").textContent="AI 正在构思文章与题目…";
  try{
    const a=await api("/api/generate",{method:"POST",body:JSON.stringify({level:$("level").value,topic:$("topic").value,length:"adaptive"})});
    renderArticle(a);startTimer(); // 生成即开始计时（考试模式下同时启动倒计时）
    $("genStatus").textContent=examActive?"生成成功，考试倒计时开始":"生成成功";toast("新文章已生成");
  }catch(e){$("genStatus").textContent=e.message;toast(e.message)}finally{btn.disabled=false}
}
async function submit(force=false){
  if(!article||submitting)return;
  const answers={};for(let i=0;i<article.questions.length;i++){const v=document.querySelector(`input[name="q${i}"]:checked`);if(v)answers[i]=v.value}
  if(!force&&Object.keys(answers).length<article.questions.length&&!confirm("还有题目未作答，确定提交吗？"))return;
  submitting=true;$("submitBtn").disabled=true;
  const duration=startedAt?Math.floor((Date.now()-startedAt)/1000):0;
  try{
    const result=await api("/api/submit",{method:"POST",body:JSON.stringify({article,answers,duration})});
    if(examActive)deactivateExam();
    clearInterval(timerHandle);timerHandle=null;$("timer").textContent=fmt(duration); // 成绩落库后冻结计时
    const panel=$("resultPanel");panel.classList.remove("hidden");
    panel.innerHTML=`<div class="eyebrow">YOUR RESULT</div><div class="result-score">${result.score} / ${result.total} <span style="font-size:14px">· ${result.percent}%</span></div><p class="muted">本次用时 ${fmt(duration)}。${result.score===result.total?"表现出色！":result.score>=3?"继续保持，针对错题复习。":"建议回到文章定位证据，逐题复盘。"}</p>${result.details.map((d,i)=>`<div class="explanation ${d.is_correct?"":"miss"}"><b>Q${i+1} · ${d.is_correct?"回答正确":"回答错误"}</b><br>你的答案：${d.user_answer||"未作答"}　正确答案：${d.correct}<br>${escapeHtml(d.explanation)}</div>`).join("")}<div style="margin-top:18px"><button class="secondary" id="aiExplainBtn">AI 深度解析本篇</button></div><div id="deepExplain"></div>`;
    $("aiExplainBtn").onclick=async()=>{
      const box=$("deepExplain");box.innerHTML=`<div class="explanation">AI 正在逐题深度解析…</div>`;
      try{const out=await api("/api/ai/explain",{method:"POST",body:JSON.stringify({article,question:"请对整篇文章的五道题逐题进行深度解析。"})});box.innerHTML=renderExplain(out)}
      catch(e){box.innerHTML=`<div class="explanation">${escapeHtml(e.message)}</div>`}
    };
    panel.scrollIntoView({behavior:"smooth"});toast("成绩已保存");
  }catch(e){toast(e.message)}finally{submitting=false;$("submitBtn").disabled=false}
}
function renderExplain(out){
  if(typeof out==="string")return `<div class="explanation">${escapeHtml(out)}</div>`;
  if(out&&(out.answer_reason||out.option_analysis||out.evidence||out.strategy)){
    const oa=out.option_analysis||{};
    const cell=k=>{const v=oa[k];const t=typeof v==="string"?v:v?JSON.stringify(v):"";return t?`<p><b>选项 ${k}</b>：${escapeHtml(t)}</p>`:""};
    return `<div class="explanation"><p><b>正确答案的理由</b><br>${escapeHtml(out.answer_reason||"")}</p>${["A","B","C","D"].map(cell).join("")}<p><b>文本依据</b><br>${escapeHtml(out.evidence||"")}</p><p><b>解题策略</b><br>${escapeHtml(out.strategy||"")}</p></div>`;
  }
  return `<div class="explanation"><pre>${escapeHtml(JSON.stringify(out,null,2))}</pre></div>`;
}

/* ---------- 错题本 / 生词本 / 统计 ---------- */
async function loadWrong(){
  const rows=await api("/api/wrong");
  $("wrongList").innerHTML=rows.length?rows.map(r=>{let opts={};try{opts=JSON.parse(r.options_json||"{}")}catch(e){}
    return `<div class="data-card"><h3>${escapeHtml(r.question)}</h3><p>文章：${escapeHtml(r.article_title)} · 你的答案：${r.user_answer||"未作答"} · 正确答案：${r.correct}</p><p>${["A","B","C","D"].map(k=>opts[k]?`<b>${k}.</b> ${escapeHtml(opts[k])}　`:"").join("")}</p><p>${escapeHtml(r.explanation)}</p><button class="secondary" onclick="removeWrong(${r.id})">移除</button></div>`}).join("")
  :'<div class="data-card">目前还没有错题，继续练习吧。</div>'}
async function removeWrong(id){await api("/api/wrong/"+id,{method:"DELETE"});loadWrong()}
async function loadVocab(){
  const rows=await api("/api/vocabulary");
  $("vocabList").innerHTML=rows.length?rows.map(r=>`<div class="data-card"><h3>${escapeHtml(r.word)}</h3><p>${escapeHtml(r.meaning)}</p>${r.example?`<p class="vocab-example">${escapeHtml(r.example)}</p>`:""}<p class="muted">加入于 ${r.created_at}</p><button class="secondary" onclick="removeVocab(${r.id})">删除</button></div>`).join("")
  :'<div class="data-card">点击文章中的单词，即可查询并加入生词本。</div>'}
async function removeVocab(id){await api("/api/vocabulary/"+id,{method:"DELETE"});loadVocab()}
async function loadStats(){
  const [s,h]=await Promise.all([api("/api/stats"),api("/api/history")]);
  const mm=s.avg_duration?fmt(s.avg_duration):"--";
  $("statsGrid").innerHTML=[["练习次数",s.attempts],["累计答对",s.correct],["总体正确率",s.accuracy+"%"],["平均用时",mm],["待复习错题",s.wrong_count]].map(x=>`<div class="stat-card"><span>${x[0]}</span><b>${x[1]}</b></div>`).join("");
  const levelHtml=(s.level_stats||[]).map(l=>`<div class="data-card"><h3>${LEVEL_LABELS[l.level]||l.level}</h3><p>练习 ${l.attempts} 次 · 正确率 ${l.accuracy==null?"--":l.accuracy+"%"}</p></div>`).join("");
  $("historyList").innerHTML=h.length?h.map(x=>`<div class="data-card"><h3>${escapeHtml(x.title)}</h3><p>${x.created_at} · ${x.level} · 得分 ${x.score}/${x.total} · 用时 ${fmt(x.duration)}</p><button class="secondary" onclick="openHistoryDetail(${x.id})">查看详情</button></div>`).join("")+(levelHtml?'<h2 class="subheading">分档正确率</h2><div class="data-list">'+levelHtml+"</div>":"")
  :'<div class="data-card">完成练习后，这里会显示你的历史记录。</div>';
}
async function openHistoryDetail(id){
  openModal("练习详情",'<div class="explanation">加载中…</div>');
  try{
    const d=await api("/api/history/"+id);
    const a=d.article||{};
    const answers=d.answers||{};
    const qs=(a.questions||[]).map((q,i)=>{
      const ua=answers[String(i)]||"";
      const mark=k=>k===q.answer?" ✔ 正确答案":(k===ua?" ✘ 你的答案":"");
      return `<div class="explanation"><b>Q${i+1}</b> ${escapeHtml(q.question)}<br>${["A","B","C","D"].map(k=>`<span class="${k===q.answer?"ans-right":(k===ua?"ans-wrong":"")}">${k}. ${escapeHtml(q.options[k]||"")}${mark(k)}</span><br>`).join("")}<small>${escapeHtml(q.explanation||"")}</small></div>`;
    }).join("");
    openModal("练习详情",`<p class="muted">${escapeHtml(d.created_at)} · ${LEVEL_LABELS[d.level]||d.level} · 得分 <b>${d.score}/${d.total}</b> · 用时 ${fmt(d.duration)}</p><h3 style="margin:10px 0">${escapeHtml(d.title)}</h3><div class="detail-passage">${escapeHtml(a.passage||"")}</div>${qs}`);
  }catch(e){openModal("练习详情",`<div class="explanation">${escapeHtml(e.message)}</div>`)}
}

/* ---------- 配置 ---------- */
async function loadConfig(){
  const c=await api("/api/config");
  $("baseUrl").value=c.base_url;$("modelName").value=c.model;$("temperature").value=c.temperature;$("tempValue").textContent=c.temperature;
  $("apiStatus").textContent=c.configured?"AI 已配置":"演示模式";
  $("apiKey").placeholder=c.configured?`当前密钥：${c.api_key_masked}（留空保留）`:"输入 API Key";
}
async function saveConfig(){
  try{
    const d=await api("/api/config",{method:"POST",body:JSON.stringify({base_url:$("baseUrl").value,api_key:$("apiKey").value,model:$("modelName").value,temperature:Number($("temperature").value)})});
    $("apiKey").value="";$("configMessage").textContent="配置已保存。密钥不会再次显示。";
    $("apiStatus").textContent=d.config.configured?"AI 已配置":"演示模式";toast("配置已保存");
  }catch(e){$("configMessage").textContent=e.message}
}

/* ---------- 全局事件 ---------- */
function showPage(name){
  document.querySelectorAll(".page").forEach(p=>p.classList.toggle("active",p.id==="page-"+name));
  document.querySelectorAll(".nav").forEach(n=>n.classList.toggle("active",n.dataset.page===name));
  if(name==="wrong")loadWrong().catch(e=>toast(e.message));
  if(name==="vocab")loadVocab().catch(e=>toast(e.message));
  if(name==="stats")loadStats().catch(e=>toast(e.message));
}
document.querySelectorAll(".nav").forEach(n=>n.onclick=()=>showPage(n.dataset.page));
$("generateBtn").onclick=generate;$("submitBtn").onclick=()=>submit(false);
$("saveConfig").onclick=saveConfig;$("temperature").oninput=()=>$("tempValue").textContent=$("temperature").value;
$("clearConfig").onclick=async()=>{await api("/api/config/clear",{method:"POST"});loadConfig();toast("已清除 API 密钥")};
$("testConfig").onclick=async()=>{try{const h=await api("/api/health");$("configMessage").textContent=h.ai_configured?`服务正常（v${h.version}）。已配置密钥，可尝试生成文章验证模型连通性。`:`服务正常（v${h.version}）。当前为演示模式，尚未配置 API Key。`}catch(e){$("configMessage").textContent=e.message}};
$("translateBtn").onclick=async()=>{
  try{
    if(!$("translation").textContent){$("translation").textContent="翻译生成中…";const d=await api("/api/ai/translate",{method:"POST",body:JSON.stringify({article})});$("translation").textContent=d.text||JSON.stringify(d)}
    $("translation").classList.remove("hidden");
  }catch(e){$("translation").textContent=e.message;$("translation").classList.remove("hidden")}
};
$("showTranslationBtn").onclick=()=>$("translation").classList.add("hidden");
$("closePopup").onclick=()=>$("wordPopup").classList.add("hidden");
$("saveWord").onclick=async()=>{
  try{
    const d=lastLookup||await api("/api/word",{method:"POST",body:JSON.stringify({word:selectedWord,sentence:currentSentence})});
    await api("/api/vocabulary",{method:"POST",body:JSON.stringify({word:selectedWord,meaning:d.meaning||"",example:d.example||currentSentence})});
    toast("已加入生词本");
  }catch(e){toast(e.message)}
};
$("themeBtn").onclick=()=>{const next=document.documentElement.dataset.theme==="dark"?"light":"dark";document.documentElement.dataset.theme=next;localStorage.setItem("reading-theme",next)};
document.documentElement.dataset.theme=localStorage.getItem("reading-theme")|| (matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light");
renderArticle(sample);loadConfig().catch(()=>{});
