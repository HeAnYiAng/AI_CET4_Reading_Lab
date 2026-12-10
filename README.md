# AI CET-4 Reading Lab

一个本地运行（Local First）的 AI 英语四级阅读理解训练平台：FastAPI + 原生 HTML/CSS/JavaScript + SQLite。

AI 通过你自行配置的 OpenAI 兼容接口，按五档难度原创生成阅读文章与配套五道单项选择题；错题、生词、成绩全部保存在本机。

![CI](https://github.com/HeAnYiAng/AI_CET4_Reading_Lab/actions/workflows/ci.yml/badge.svg)

## 两种使用方式

| 版本 | 位置 | 说明 |
|---|---|---|
| **在线版（免安装）** | [heanyiang.github.io/AI_CET4_Reading_Lab/app](https://heanyiang.github.io/AI_CET4_Reading_Lab/app/) | 纯前端单文件（`docs/app/index.html`），浏览器直连你的 AI 接口，数据存 localStorage |
| **本地完整版** | 本仓库根目录 | FastAPI + SQLite，功能最全，双击 `run.bat` 启动 |

### GitHub Pages 站点

本项目已开启 GitHub Pages（`main` 分支 `/docs` 目录）：

- **官方首页**：`https://heanyiang.github.io/AI_CET4_Reading_Lab/`（项目介绍 + 功能特性 + 双版本指引）
- **在线训练**：`https://heanyiang.github.io/AI_CET4_Reading_Lab/app/`（首页「开始在线训练」按钮直达，应用内可一键返回首页）

Web 版无需后端：**首次进入训练前会弹出配置窗口，填入 API Base URL / Key / 模型并保存后才能开始使用**（之后可在「控制面板」修改；清除密钥后会再次弹出）。密钥只保存在你自己的浏览器中。注意：部分服务商不允许浏览器跨域直连（CORS），建议使用 OpenAI、DeepSeek 等支持浏览器调用的官方接口。

## 功能

- 五档难度：入门 / 基础 / 四级标准 / 进阶 / 挑战，词数与句法复杂度随档位变化
- AI 生成原创文章和恰好五道 A-D 单选题，含中文解析
- 点击文章**单词**弹出中文释义，可加入生词本
- 点击文章**句子**进行 AI 长难句分析（结构 / 主干 / 语法要点 / 翻译）
- 模拟考试模式：可选 5/10/15 分钟倒计时，最后 60 秒红色提醒，时间耗尽自动交卷
- 自动判分、逐题解析、AI 深度解析本篇
- 错题本（支持导出 CSV / JSON）、练习历史（可回看整篇详情）、学习统计（含分档正确率、平均用时）
- 文章 AI 翻译
- 无 API Key 时使用内置演示文章，可体验完整阅读-答题-判分流程
- 深色 / 浅色主题

## 环境要求

Python 3.10 或更高版本。

## 启动

Windows：

1. 下载或解压项目。
2. 双击 `run.bat`。
3. 等待依赖安装完成。
4. 浏览器访问 http://127.0.0.1:8000 。

macOS / Linux：

```bash
chmod +x run.sh
./run.sh
```

也可手动启动：

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

## 配置 AI API

进入网页「控制面板」，填写：

- API Base URL：例如 `https://api.openai.com/v1`
- API Key：服务商提供的密钥
- 模型名称：填写服务商支持的模型名
- Temperature：控制生成随机性

接口需兼容 OpenAI Chat Completions：`POST {Base URL}/chat/completions`。

保存后点击「生成新文章」。**API Key 不会通过配置读取接口（GET /api/config）返回**；配置保存在本机 `data/config.json`，请勿公开该文件。若服务商不支持 JSON response_format，后端会自动降级为普通请求重试。

## 提示词

`prompts/reading_system.txt` 是内置命题系统提示词，可按需编辑。生成要求由后端附加难度、词数、主题和题目结构约束；AI 输出未通过结构校验（题数、选项、答案字段）时后端会自动重试一次。

## 数据

- SQLite 数据库：`data/reading.sqlite3`
- 本地 API 配置：`data/config.json`

删除这两个文件即可清空本地学习记录及配置（请先备份）。错题可在网页一键导出 CSV（Excel 直接打开不乱码）或 JSON。

## API 简表

| 方法 | 路径 | 作用 |
|---|---|---|
| GET | `/api/health` | 服务状态与版本 |
| GET/POST | `/api/config` | 读取/保存非敏感配置（不返回密钥） |
| POST | `/api/config/clear` | 清除密钥 |
| POST | `/api/generate` | AI 生成文章与五题 |
| POST | `/api/submit` | 判分并保存练习 |
| GET | `/api/history` | 练习历史 |
| GET | `/api/history/{id}` | 单次练习完整详情 |
| GET | `/api/stats` | 统计（含平均用时、分档正确率） |
| GET | `/api/wrong` | 错题列表 |
| GET | `/api/wrong/export?format=csv\|json` | 导出错题 |
| DELETE | `/api/wrong/{id}` | 删除错题 |
| GET/POST | `/api/vocabulary` | 生词本 |
| DELETE | `/api/vocabulary/{id}` | 删除生词 |
| POST | `/api/word` | 单词语境释义 |
| POST | `/api/ai/translate` | 文章翻译 |
| POST | `/api/ai/sentence` | 长难句分析 |
| POST | `/api/ai/explain` | 题目深度解析 |

交互式接口文档：启动后访问 http://127.0.0.1:8000/docs 。

## 测试

```bash
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest tests/ -q
```

测试覆盖判分、错题记录、导出、历史详情、统计、生词增删改、配置密钥不泄漏等本地逻辑，全部不依赖外部 AI 服务。GitHub Actions 会在每次推送时自动运行（.github/workflows/ci.yml）。

## 安全与限制

- 单用户本机版本，无账号系统；不要未经身份验证和 HTTPS 直接暴露到公网
- API Key 以明文保存在本机 `data/config.json`（已尝试限制为仅当前用户可读写），本机账户与磁盘安全由用户负责
- AI 生成的文章、翻译、释义、解析可能出错，不等同于官方真题，建议作为学习辅助并定期抽检
- 结构校验只能保证题目格式，不能替代对命题质量与答案唯一性的人工审核

## License

MIT
