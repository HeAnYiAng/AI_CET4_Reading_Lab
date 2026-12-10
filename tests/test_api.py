"""AI CET-4 Reading Lab 接口与核心逻辑测试。

不依赖任何外部 AI 服务：仅覆盖判分、错题、生词、导出、配置安全等本地逻辑。
运行：python -m pytest tests/ -q
"""
import json

import pytest
from fastapi.testclient import TestClient

import backend.main as bm
from backend.main import SAMPLE, normalize_article, validate_article


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """每个测试使用独立的临时数据库与配置文件，不污染真实 data/ 目录。"""
    monkeypatch.setattr(bm, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(bm, "CONFIG_PATH", tmp_path / "config.json")
    bm.init_db()
    with TestClient(bm.app) as c:
        yield c


def submit_answers(client, article, answers, duration=60):
    return client.post("/api/submit", json={"article": article, "answers": answers, "duration": duration})


def sample_answers(correct_count=5):
    """前 correct_count 题答对，其余故意答错（且确保不撞上正确答案）。"""
    out = {}
    for i in range(5):
        ans = SAMPLE["questions"][i]["answer"]
        out[str(i)] = ans if i < correct_count else ("A" if ans != "A" else "B")
    return out


# ---------- 基础服务 ----------

def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["version"] == "1.1.0"


def test_home_serves_index(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "READING LAB" in r.text


def test_static_assets_served(client):
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/style.css").status_code == 200


# ---------- 配置安全 ----------

def test_config_post_then_get_never_returns_key(client):
    r = client.post("/api/config", json={
        "base_url": "https://api.example.com/v1", "api_key": "sk-secret-1234567890",
        "model": "test-model", "temperature": 0.5})
    assert r.status_code == 200
    g = client.get("/api/config")
    assert g.status_code == 200
    assert g.json()["configured"] is True
    # 任何字段都不应包含原始密钥
    assert "sk-secret-1234567890" not in g.text
    assert g.json()["api_key_masked"].endswith("7890")


def test_config_update_keeps_existing_key_when_blank(client):
    client.post("/api/config", json={"base_url": "https://api.example.com/v1",
                                     "api_key": "sk-keep-me-9999", "model": "m", "temperature": 0.5})
    r = client.post("/api/config", json={"base_url": "https://api.example.com/v1",
                                         "api_key": "", "model": "m2", "temperature": 0.6})
    assert r.json()["config"]["configured"] is True


def test_config_clear(client):
    client.post("/api/config", json={"base_url": "https://api.example.com/v1",
                                     "api_key": "sk-abc-123456", "model": "m", "temperature": 0.5})
    r = client.post("/api/config/clear")
    assert r.json()["config"]["configured"] is False


def test_config_validation_rejects_bad_input(client):
    r = client.post("/api/config", json={"base_url": "short", "model": "", "temperature": 0.5})
    assert r.status_code == 422


# ---------- 演示模式（未配置 Key） ----------

def test_generate_requires_key(client):
    r = client.post("/api/generate", json={"level": "cet4", "topic": "auto"})
    assert r.status_code == 400
    assert "API Key" in r.json()["detail"]


def test_translate_requires_key(client):
    r = client.post("/api/ai/translate", json={"article": SAMPLE})
    assert r.status_code == 400


def test_word_offline_fallback(client):
    r = client.post("/api/word", json={"word": "environment", "sentence": "The environment matters."})
    assert r.status_code == 200
    assert r.json()["meaning"] == "环境；周围状况"


# ---------- 判分与错题 ----------

def test_submit_full_correct(client):
    r = submit_answers(client, SAMPLE, sample_answers(5))
    assert r.status_code == 200
    body = r.json()
    assert body["score"] == 5 and body["percent"] == 100
    assert all(d["is_correct"] for d in body["details"])


def test_submit_partial_records_wrong_answers(client):
    r = submit_answers(client, SAMPLE, sample_answers(3))
    body = r.json()
    assert body["score"] == 3
    wrong = client.get("/api/wrong").json()
    assert len(wrong) == 2
    item = wrong[0]
    assert item["correct"] in ["A", "B", "C", "D"]
    assert set(json.loads(item["options_json"]).keys()) == {"A", "B", "C", "D"}


def test_submit_unanswered_scores_zero(client):
    r = submit_answers(client, SAMPLE, {})
    assert r.json()["score"] == 0
    assert len(client.get("/api/wrong").json()) == 5


def test_submit_rejects_malformed_article(client):
    bad = {"title": "t", "passage": "p", "level": "cet4", "questions": [{"question": "q", "options": {}, "answer": "A"}]}
    r = submit_answers(client, bad, {})
    assert r.status_code == 502


def test_delete_wrong(client):
    submit_answers(client, SAMPLE, sample_answers(0))
    rows = client.get("/api/wrong").json()
    assert len(rows) == 5
    assert client.delete(f"/api/wrong/{rows[0]['id']}").json()["ok"] is True
    assert len(client.get("/api/wrong").json()) == 4


# ---------- 错题导出 ----------

def test_export_wrong_csv(client):
    submit_answers(client, SAMPLE, sample_answers(3))
    r = client.get("/api/wrong/export?format=csv")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    text = r.content.decode("utf-8-sig")  # BOM 应可被忽略
    assert "题目" in text and "正确答案" in text


def test_export_wrong_json(client):
    submit_answers(client, SAMPLE, sample_answers(2))
    r = client.get("/api/wrong/export?format=json")
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 3
    assert {"id", "question", "correct", "user_answer"} <= set(rows[0].keys())


# ---------- 历史与统计 ----------

def test_history_and_detail_roundtrip(client):
    submit_answers(client, SAMPLE, sample_answers(4), duration=125)
    hist = client.get("/api/history").json()
    assert len(hist) == 1 and hist[0]["score"] == 4 and hist[0]["duration"] == 125
    detail = client.get(f"/api/history/{hist[0]['id']}").json()
    assert detail["title"] == SAMPLE["title"]
    assert len(detail["article"]["questions"]) == 5
    assert detail["answers"]["0"] == SAMPLE["questions"][0]["answer"]
    assert client.get("/api/history/999999").status_code == 404


def test_stats(client):
    submit_answers(client, SAMPLE, sample_answers(5), duration=100)
    submit_answers(client, SAMPLE, sample_answers(2), duration=200)
    s = client.get("/api/stats").json()
    assert s["attempts"] == 2
    assert s["correct"] == 7
    assert s["accuracy"] == 70.0
    assert s["avg_duration"] == 150
    assert s["level_stats"][0]["level"] == "cet4"


# ---------- 生词本 ----------

def test_vocabulary_add_update_delete(client):
    r = client.post("/api/vocabulary", json={"word": "Sustainable", "meaning": "可持续的", "example": "a sustainable habit"})
    body = r.json()
    assert body["word"] == "sustainable"  # 统一小写存储
    vid = body["id"]
    # 重复加入时更新释义而非报错
    client.post("/api/vocabulary", json={"word": "sustainable", "meaning": "可持续的；养得起的", "example": ""})
    rows = client.get("/api/vocabulary").json()
    assert len(rows) == 1 and rows[0]["meaning"] == "可持续的；养得起的"
    assert client.delete(f"/api/vocabulary/{vid}").json()["ok"] is True
    assert client.get("/api/vocabulary").json() == []


def test_vocabulary_rejects_invalid_word(client):
    r = client.post("/api/vocabulary", json={"word": " "})
    assert r.status_code == 400


# ---------- 结构校验与格式容错 ----------

def test_validate_article_rejects_wrong_question_count():
    bad = dict(SAMPLE)
    bad["questions"] = SAMPLE["questions"][:4]
    with pytest.raises(Exception):
        validate_article(bad)


def test_validate_article_rejects_invalid_answer():
    bad = json.loads(json.dumps(SAMPLE))
    bad["questions"][0]["answer"] = "E"
    with pytest.raises(Exception):
        validate_article(bad)


def test_normalize_article_fixes_common_drift():
    raw = json.loads(json.dumps(SAMPLE))
    for q in raw["questions"]:
        q["options"] = list(q["options"].values())  # 列表形式
        q["answer"] = q["answer"].lower()           # 小写答案
        q.pop("explanation", None)                  # 缺失解析
    fixed = normalize_article(raw)
    q = fixed["questions"][0]
    assert set(q["options"].keys()) == {"A", "B", "C", "D"}
    assert q["answer"] == "B"
    validate_article(fixed)  # 容错后应通过校验
