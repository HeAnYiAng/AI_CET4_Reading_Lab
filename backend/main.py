from __future__ import annotations
import csv, io, json, os, random, re, sqlite3, time
from pathlib import Path
from typing import Any
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

BASE = Path(__file__).resolve().parent.parent
DATA_DIR = BASE / "data"
DATA_DIR.mkdir(exist_ok=True)
DB_PATH = DATA_DIR / "reading.sqlite3"
CONFIG_PATH = DATA_DIR / "config.json"
PROMPT_DIR = BASE / "prompts"
FRONTEND = BASE / "frontend"

APP_VERSION = "1.1.0"
DEFAULT_CONFIG = {"base_url":"https://api.openai.com/v1","api_key":"","model":"gpt-4o-mini","temperature":0.7}

app = FastAPI(title="AI CET-4 Reading", version=APP_VERSION)
# 前端与本机后端同源；仅放开本机来源，避免配置误用时接口被任意网页调用
app.add_middleware(CORSMiddleware,
                   allow_origins=["http://127.0.0.1:8000","http://localhost:8000"],
                   allow_methods=["*"], allow_headers=["*"])
app.mount("/static", StaticFiles(directory=FRONTEND), name="static")

LEVELS = {
    "beginner": {"name":"入门", "words":"300–380", "cefr":"A2-B1", "instruction":"明显低于四级，适合热身，但仍保持完整阅读逻辑"},
    "basic": {"name":"基础", "words":"380–450", "cefr":"B1", "instruction":"接近四级基础水平，词汇和句法相对友好"},
    "cet4": {"name":"四级标准", "words":"450–550", "cefr":"B1-B2", "instruction":"严格参照大学英语四级阅读理解的词汇、句法、篇章逻辑和干扰项设计"},
    "advanced": {"name":"进阶", "words":"500–620", "cefr":"B2", "instruction":"略高于四级，增加抽象论证、复杂句和推断题"},
    "challenge": {"name":"挑战", "words":"550–700", "cefr":"B2-C1", "instruction":"明显高于四级但不偏离学术/社会类阅读，考查细节、推断、主旨和词义"}
}
TOPICS = ["education and lifelong learning", "technology and society", "environmental protection", "Chinese culture and global communication", "psychology and human behavior", "workplace and modern life", "scientific discoveries", "public health and community"]

SAMPLE = {
 "title":"Why Small Changes Can Make a Big Difference",
 "topic":"Psychology and daily life",
 "level":"cet4",
 "passage":"""People often believe that meaningful improvement requires dramatic action. A student may decide to study for five hours every evening, while an office worker may promise to exercise every day. Such plans sound impressive, but they are often difficult to maintain. In many cases, small and regular changes are more effective than ambitious plans that quickly disappear.

One reason is that habits reduce the amount of effort needed to make decisions. When a behavior becomes part of a daily routine, people do not have to persuade themselves to begin it every time. Reading two pages before breakfast, for example, may seem unimportant. Yet this simple action can gradually develop into a strong reading habit. The key is not the size of the action but the frequency with which it is repeated.

Small changes can also help people build confidence. A large goal may appear so distant that individuals feel discouraged before they start. By contrast, a modest target provides an immediate opportunity to experience success. Each completed step offers evidence that progress is possible. This sense of achievement can encourage people to continue and, eventually, attempt more difficult tasks.

Of course, small actions do not guarantee success. They need to be connected to a clear purpose, and people must be willing to adjust their plans when circumstances change. Someone who wants to improve their English, for instance, should not only memorize a few words each day but also use them in reading, writing, or conversation. In this way, separate actions become part of a larger learning process.

The value of small changes lies in their ability to make progress sustainable. Instead of waiting for a perfect moment or depending on temporary enthusiasm, people can begin with what they are able to do today. Over time, repeated actions may produce results that once seemed impossible.""",
 "questions":[
  {"question":"What is the main idea of the passage?","options":{"A":"Large goals are always harmful to personal development.","B":"Small and consistent actions can lead to lasting improvement.","C":"People should avoid changing their daily routines.","D":"Success mainly depends on natural ability."},"answer":"B","explanation":"全文围绕微小且持续的行动展开，说明它们如何帮助形成习惯、建立信心并实现长期进步。"},
  {"question":"According to paragraph 2, why are habits helpful?","options":{"A":"They make people complete every task perfectly.","B":"They remove the need to learn new skills.","C":"They reduce the effort involved in making decisions.","D":"They allow people to achieve goals without practice."},"answer":"C","explanation":"第二段明确指出，习惯能减少每次开始行动前所需的决策和心理努力。"},
  {"question":"What can be inferred from paragraph 3?","options":{"A":"Achievable targets may strengthen a person's belief in their ability.","B":"People should only choose goals that require no effort.","C":"Confidence is unrelated to personal experience.","D":"Distant goals are more motivating than short-term goals."},"answer":"A","explanation":"完成适度目标会带来成就感，让人看到进步的可能，因此增强自信。"},
  {"question":"What does the author suggest people learning English should do?","options":{"A":"Memorize as many words as possible in one day.","B":"Wait until they have enough free time to study.","C":"Focus exclusively on grammar exercises.","D":"Apply newly learned words in different language activities."},"answer":"D","explanation":"第四段建议将单词用于阅读、写作或交流，而不是孤立背诵。"},
  {"question":"Which of the following best describes the author's attitude toward small changes?","options":{"A":"Doubtful","B":"Supportive but realistic","C":"Uninterested","D":"Strongly critical"},"answer":"B","explanation":"作者肯定小改变的长期价值，同时提醒它们需要明确目标并根据情况调整，因此态度是支持但理性。"}
 ]
}

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS attempts(
          id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          title TEXT, level TEXT, score INTEGER, total INTEGER, duration INTEGER,
          article_json TEXT, answers_json TEXT, explanations_json TEXT
        );
        CREATE TABLE IF NOT EXISTS wrong_answers(
          id INTEGER PRIMARY KEY AUTOINCREMENT, attempt_id INTEGER, question TEXT,
          options_json TEXT, correct TEXT, explanation TEXT, user_answer TEXT,
          article_title TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(attempt_id, question)
        );
        CREATE TABLE IF NOT EXISTS vocabulary(
          id INTEGER PRIMARY KEY AUTOINCREMENT, word TEXT UNIQUE, meaning TEXT,
          example TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        """)
init_db()

def read_config():
    if CONFIG_PATH.exists():
        try: return json.loads(CONFIG_PATH.read_text("utf-8"))
        except Exception: pass
    return dict(DEFAULT_CONFIG)

def safe_config():
    c = read_config()
    key = c.get("api_key","")
    return {"base_url":c.get("base_url",""),"model":c.get("model",""),"temperature":c.get("temperature",0.7),
            "configured":bool(key),"api_key_masked":("••••••"+key[-4:] if len(key)>4 else ("已配置" if key else ""))}

class ConfigIn(BaseModel):
    base_url: str = Field(min_length=8)
    api_key: str = ""
    model: str = Field(min_length=1)
    temperature: float = Field(default=0.7, ge=0, le=1.5)

class GenerateIn(BaseModel):
    level: str = "cet4"
    topic: str = "auto"
    length: str = "adaptive"

class SubmitIn(BaseModel):
    article: dict
    answers: dict[str,str]
    duration: int = 0

class WordIn(BaseModel):
    word: str
    sentence: str = ""

class VocabIn(BaseModel):
    word: str
    meaning: str = ""
    example: str = ""

class AIActionIn(BaseModel):
    article: dict
    question: str = ""
    sentence: str = ""
    word: str = ""

@app.get("/")
def home():
    return FileResponse(FRONTEND / "index.html")

@app.get("/api/config")
def get_config():
    return safe_config()

@app.post("/api/config")
def set_config(data: ConfigIn):
    old = read_config()
    key = data.api_key.strip() or old.get("api_key","")
    cfg = {"base_url":data.base_url.rstrip("/"),"api_key":key,"model":data.model.strip(),"temperature":data.temperature}
    CONFIG_PATH.write_text(json.dumps(cfg,ensure_ascii=False,indent=2),encoding="utf-8")
    try: os.chmod(CONFIG_PATH, 0o600)
    except Exception: pass
    return {"ok":True,"config":safe_config()}

@app.post("/api/config/clear")
def clear_config():
    CONFIG_PATH.write_text(json.dumps(DEFAULT_CONFIG,ensure_ascii=False),encoding="utf-8")
    return {"ok":True,"config":safe_config()}

def prompt_text(name):
    p = PROMPT_DIR / name
    return p.read_text("utf-8") if p.exists() else ""

def extract_json(text: str):
    """容错解析 AI 输出中的 JSON：剥代码围栏后直接解析，失败再截取首尾大括号之间内容。"""
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*", "", t)
    t = re.sub(r"\s*```$", "", t)
    try: return json.loads(t)
    except Exception: pass
    s, e = t.find("{"), t.rfind("}")
    if s != -1 and e > s:
        try: return json.loads(t[s:e+1])
        except Exception: pass
    raise ValueError("AI 未返回合法 JSON")

async def call_ai(system: str, user: str, json_mode=True):
    cfg = read_config()
    if not cfg.get("api_key"):
        raise HTTPException(400, "尚未配置 API Key。请在控制面板中填写兼容 OpenAI Chat Completions 的 API。")
    url = cfg["base_url"].rstrip("/") + "/chat/completions"
    headers = {"Authorization":"Bearer "+cfg["api_key"],"Content-Type":"application/json"}
    messages = [{"role":"system","content":system},{"role":"user","content":user}]
    async with httpx.AsyncClient(timeout=180) as client:
        async def post(use_json_mode: bool):
            payload = {"model":cfg["model"],"temperature":cfg.get("temperature",0.7),"messages":messages}
            if use_json_mode: payload["response_format"]={"type":"json_object"}
            r = await client.post(url,headers=headers,json=payload)
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]
        try:
            content = await post(json_mode)
        except httpx.HTTPStatusError as e:
            body = ""
            try: body = e.response.text[:500]
            except Exception: pass
            # 部分第三方服务不支持 response_format，降级为普通请求重试一次
            if json_mode and e.response.status_code in (400,422) and \
               ("response_format" in body.lower() or "json" in body.lower() or "schema" in body.lower()):
                try:
                    content = await post(False)
                except Exception as e2:
                    raise HTTPException(502, f"AI 请求失败：{str(e2)[:300]}")
            else:
                raise HTTPException(502, f"AI 请求失败（HTTP {e.response.status_code}）：{body or str(e)[:200]}")
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(502, f"AI 请求失败：{str(e)[:300]}")
    if json_mode:
        try:
            return extract_json(content)
        except ValueError:
            raise HTTPException(502, "AI 返回内容无法解析为 JSON，请重试或更换模型。")
    return content

def normalize_article(a):
    """容忍模型常见的轻微格式偏差：答案大小写、选项为列表、小写选项键、缺失解析。"""
    if not isinstance(a,dict): return a
    qs = a.get("questions")
    if not isinstance(qs,list): return a
    fixed = []
    for q in qs:
        if not isinstance(q,dict): continue
        q = dict(q)
        q["answer"] = str(q.get("answer","")).strip().upper()[:1]
        opts = q.get("options")
        if isinstance(opts,list) and len(opts) == 4:
            q["options"] = dict(zip("ABCD",opts))
        elif isinstance(opts,dict):
            q["options"] = {str(k).strip().upper()[:1]:v for k,v in opts.items()}
        q["explanation"] = str(q.get("explanation","") or "")
        fixed.append(q)
    a["questions"] = fixed
    return a

def validate_article(a):
    if not isinstance(a,dict) or not a.get("passage") or not isinstance(a.get("questions"),list) or len(a.get("questions",[])) != 5:
        raise HTTPException(502,"AI 返回内容不符合格式：必须包含文章和五道题。")
    for q in a["questions"]:
        if q.get("answer") not in ["A","B","C","D"] or set(q.get("options",{}).keys()) != {"A","B","C","D"}:
            raise HTTPException(502,"题目格式错误，请重新生成。")
    return a

def build_generation_user_prompt(level: dict, topic: str) -> str:
    return f"""请生成一套大学英语四级风格阅读理解。难度：{level['name']}；词数：{level['words']}；参考级别：{level['cefr']}。
难度要求：{level['instruction']}。主题：{topic}。输出 JSON，字段必须为 title, topic, level, passage, questions。
questions 必须恰好 5 道，每题 question、options(A/B/C/D)、answer(A/B/C/D)、explanation。
题型覆盖细节理解、推理判断、主旨大意、词义猜测、作者态度/观点，题型分布可合理变化。
四个选项长度与语法形式尽量平行；干扰项应有迷惑性但不能存在争议；答案必须能从文章推出。
解析用简体中文，指出依据。文章不得复制现成试题。"""

@app.post("/api/generate")
async def generate(data: GenerateIn):
    if data.level not in LEVELS: raise HTTPException(400,"未知难度")
    level = LEVELS[data.level]
    topic = random.choice(TOPICS) if data.topic == "auto" else data.topic
    system = prompt_text("reading_system.txt")
    user = build_generation_user_prompt(level, topic)
    article, last_err = None, ""
    for attempt in range(2):  # 结构校验失败时自动重试一次，显著降低四题/缺选项类失败
        u = user if attempt == 0 else user + f"\n\n注意：上一次输出未通过结构校验（{last_err}）。请严格输出恰好 5 道题，每题含 A/B/C/D 四个选项和 A-D 单一答案。"
        raw = await call_ai(system, u)
        try:
            article = validate_article(normalize_article(raw))
            break
        except HTTPException as e:
            last_err = str(e.detail)
            article = None
    if article is None:
        raise HTTPException(502, f"AI 多次生成的内容未通过结构校验（{last_err}），请重试或更换模型。")
    article["level"] = data.level
    return article

@app.post("/api/submit")
def submit(data: SubmitIn):
    article = validate_article(normalize_article(data.article))
    questions = article["questions"]
    score = sum(1 for i,q in enumerate(questions) if data.answers.get(str(i),"") == q["answer"])
    explanations = []
    with db() as c:
        cur = c.execute("""INSERT INTO attempts(title,level,score,total,duration,article_json,answers_json,explanations_json)
        VALUES(?,?,?,?,?,?,?,?)""",(article.get("title","Untitled"),article.get("level","cet4"),score,5,
        max(0,data.duration),json.dumps(article,ensure_ascii=False),json.dumps(data.answers,ensure_ascii=False),
        json.dumps([q.get("explanation","") for q in questions],ensure_ascii=False)))
        aid = cur.lastrowid
        for i,q in enumerate(questions):
            ua = data.answers.get(str(i),"")
            explanations.append({"index":i,"correct":q["answer"],"user_answer":ua,"is_correct":ua==q["answer"],"explanation":q.get("explanation","")})
            if ua != q["answer"]:
                c.execute("""INSERT OR IGNORE INTO wrong_answers(attempt_id,question,options_json,correct,explanation,user_answer,article_title)
                VALUES(?,?,?,?,?,?,?)""",(aid,q["question"],json.dumps(q["options"],ensure_ascii=False),q["answer"],q.get("explanation",""),ua,article.get("title","")))
    return {"attempt_id":aid,"score":score,"total":5,"percent":score*20,"details":explanations}

@app.get("/api/history")
def history():
    with db() as c:
        rows=c.execute("SELECT id,created_at,title,level,score,total,duration FROM attempts ORDER BY id DESC LIMIT 100").fetchall()
    return [dict(r) for r in rows]

@app.get("/api/history/{attempt_id}")
def history_detail(attempt_id: int):
    with db() as c:
        row=c.execute("SELECT * FROM attempts WHERE id=?",(attempt_id,)).fetchone()
    if not row: raise HTTPException(404,"记录不存在")
    d = dict(row)
    try: d["article"] = json.loads(d.pop("article_json") or "{}")
    except Exception: d["article"] = {}
    try: d["answers"] = json.loads(d.pop("answers_json") or "{}")
    except Exception: d["answers"] = {}
    try: d["explanations"] = json.loads(d.pop("explanations_json") or "[]")
    except Exception: d["explanations"] = []
    return d

@app.get("/api/stats")
def stats():
    with db() as c:
        row=c.execute("""SELECT COUNT(*) n, COALESCE(SUM(score),0) correct, COALESCE(SUM(total),0) total,
        COALESCE(AVG(score*1.0/total),0) avg, COALESCE(AVG(duration),0) avg_duration FROM attempts""").fetchone()
        wrong=c.execute("SELECT COUNT(*) n FROM wrong_answers").fetchone()["n"]
        levels=[dict(r) for r in c.execute("""SELECT level, COUNT(*) attempts, ROUND(AVG(score*1.0/total)*100,1) accuracy
        FROM attempts GROUP BY level ORDER BY attempts DESC""").fetchall()]
    return {"attempts":row["n"],"correct":row["correct"],"questions":row["total"],
            "accuracy":round(row["avg"]*100,1),"wrong_count":wrong,
            "avg_duration":int(row["avg_duration"]),"level_stats":levels}

@app.get("/api/wrong")
def wrong():
    with db() as c:
        rows=c.execute("SELECT * FROM wrong_answers ORDER BY id DESC LIMIT 200").fetchall()
    return [dict(r) for r in rows]

@app.delete("/api/wrong/{item_id}")
def delete_wrong(item_id:int):
    with db() as c: c.execute("DELETE FROM wrong_answers WHERE id=?",(item_id,))
    return {"ok":True}

def _wrong_rows_for_export():
    with db() as c:
        rows=c.execute("SELECT id,created_at,article_title,question,options_json,correct,user_answer,explanation FROM wrong_answers ORDER BY id DESC").fetchall()
    out=[]
    for r in rows:
        d=dict(r)
        try: opts=json.loads(d.pop("options_json") or "{}")
        except Exception: opts={}
        for k in "ABCD": d[f"option_{k}"]=opts.get(k,"")
        out.append(d)
    return out

@app.get("/api/wrong/export")
def export_wrong(format: str = "csv"):
    rows=_wrong_rows_for_export()
    if format == "json":
        payload=json.dumps(rows,ensure_ascii=False,indent=2)
        return Response(payload,media_type="application/json; charset=utf-8",
                        headers={"Content-Disposition":"attachment; filename=wrong_answers.json"})
    buf=io.StringIO()
    writer=csv.writer(buf)
    writer.writerow(["编号","提交时间","文章标题","题目","选项A","选项B","选项C","选项D","正确答案","我的答案","解析"])
    for r in rows:
        writer.writerow([r["id"],r["created_at"],r["article_title"],r["question"],
                         r["option_A"],r["option_B"],r["option_C"],r["option_D"],
                         r["correct"],r["user_answer"],r["explanation"]])
    # UTF-8 BOM，保证 Excel 直接打开不乱码
    return Response("\ufeff"+buf.getvalue(),media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition":"attachment; filename=wrong_answers.csv"})

@app.get("/api/vocabulary")
def vocabulary():
    with db() as c: rows=c.execute("SELECT * FROM vocabulary ORDER BY id DESC LIMIT 300").fetchall()
    return [dict(r) for r in rows]

@app.post("/api/vocabulary")
def add_vocab(data: VocabIn):
    word=data.word.lower().strip()
    if not word or len(word)>80: raise HTTPException(400,"单词无效")
    meaning=data.meaning.strip() or "待补充释义"
    with db() as c:
        c.execute("INSERT INTO vocabulary(word,meaning,example) VALUES(?,?,?) ON CONFLICT(word) DO UPDATE SET meaning=excluded.meaning,example=excluded.example",
                  (word,meaning,data.example.strip()))
        row=c.execute("SELECT * FROM vocabulary WHERE word=?",(word,)).fetchone()
    return dict(row)

@app.delete("/api/vocabulary/{item_id}")
def delete_vocab(item_id:int):
    with db() as c: c.execute("DELETE FROM vocabulary WHERE id=?",(item_id,))
    return {"ok":True}

@app.post("/api/word")
async def word_lookup(data: WordIn):
    word=data.word.strip()
    if not word or len(word)>80: raise HTTPException(400,"单词无效")
    if read_config().get("api_key"):
        result=await call_ai("你是英语词典。请用简体中文解释英文单词，结合语境给出准确词性、常见义项、音标（不确定时可省略）和例句。只返回 JSON：word, phonetic, pos, meaning, example。",
          f"单词：{word}\n上下文：{data.sentence}")
        return result
    # offline fallback
    mini={"environment":"环境；周围状况","sustainable":"可持续的","significant":"重要的；显著的","maintain":"维持；保持","approach":"方法；接近","evidence":"证据","achieve":"实现；达到","individual":"个人；个体","benefit":"益处；使受益","require":"需要；要求","improve":"改善；提高","confidence":"信心"}
    return {"word":word,"phonetic":"","pos":"词性需结合语境判断","meaning":mini.get(word.lower(),"演示模式：配置 AI API 后可获取准确释义"),"example":data.sentence or "Configure an AI API for a contextual example."}

@app.post("/api/ai/translate")
async def translate(data: AIActionIn):
    return {"text":await call_ai("你是大学英语四级阅读翻译助手。忠实、自然地翻译成简体中文，保留段落结构，不擅自添加信息。",data.article.get("passage",""),False)}

@app.post("/api/ai/sentence")
async def sentence(data: AIActionIn):
    return await call_ai("你是英语语法教师。请分析句子结构、主干、从句、非谓语、修饰关系和关键表达。用简体中文清晰解释。只返回 JSON：sentence, structure, main_clause, grammar_points, translation。",
                         data.sentence)

@app.post("/api/ai/explain")
async def explain(data: AIActionIn):
    return await call_ai("你是大学英语四级阅读教师。根据文章上下文解释题目、正确答案及其他选项为何错误。只返回 JSON：answer_reason, option_analysis(A,B,C,D), evidence, strategy。",
                         "文章：\n"+data.article.get("passage","")+"\n题目："+data.question)

@app.get("/api/health")
def health():
    return {"ok":True,"version":APP_VERSION,"ai_configured":bool(read_config().get("api_key"))}
