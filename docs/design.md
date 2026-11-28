# MoodPatient · 设计文档（纯文字版 v1）

面向练习英语问诊的医学生的虚拟患者。本文件记录已确认的设计决策和数据模型。

## 1. 已确认的决策

| # | 主题 | 决策 |
|---|---|---|
| Q1 | 病例 | 3 个有指南依据的典型病例：稳定型心绞痛（ESC 2019）、无先兆偏头痛（ICHD-3 1.1）、新发 2 型糖尿病（ADA 2025），见 `backend/data/cases/` |
| Q2 | 人格 | 与病例解耦的 5 种原型（`backend/data/personas.yaml`）：淡化型、焦虑健谈型、多疑型、尴尬回避型、急躁型。病例只通过 `persona_overrides` 调整等级和措辞 |
| Q3 | LLM | OpenAI。分类器、生成器、校验器各自可配置模型（`.env`）|
| Q4 | 技术栈 | FastAPI + React/Vite/TypeScript，SQLite 存回合树 |
| Q5 | 披露规则 | 分层门槛 L0–L3 + 依赖关系 `requires` + 人格覆盖 `level_overrides` |
| Q6 | 文字版范围 | 引擎 + 双人格 + 回合三层记录 + Fork + 分支对比 + 调试面板 + 结构化病史。评测脚本后做 |
| Q7 | 实际披露 | 生成器结构化输出 `{reply, used_fact_ids}` + 程序子集校验 + 独立校验器（泄露 / 矛盾 / 编造）|
| Q8 | 漏问展示 | 默认只提示类别（“吸烟：已确认吸烟；数量、年数未问”），可手动揭晓 |
| Q9 | 随机运行 | 病例 × 人格 × 初始信任度 / 好感度 每次随机抽取（seed 可复现），学生不做选择 |
| Q10 | 信任度 / 好感度 | 0–100，按分支累计。信任度控制敏感事实和 L3 事实的披露；好感度控制语气和主动透露。信任度低时只收紧披露，患者不会离开 |
| Q11 | 积分 | 病史分（加权覆盖，60）+ 沟通分（40）。学生模式下结束问诊后才显示，开发者模式下实时显示 |
| Q12 | 开发者模式 | 前端设置开关（localStorage）。开启后显示上帝视角，并可手动指定病例、人格和初始值；后端由 `DEV_MODE_ALLOWED` 控制 |

**医学核对状态：** 病例是依据指南拼出的虚构病例，演示前需要 Avelios 医学 mentor 核对。

## 2. 每轮流程

```
学生原话
  │
  ├─► ① 意图分类器 (LLM)   原话 + 当前分支最近 6 轮 → {topics[], signals[], needs_clarification}
  │
  ├─► ①' 关系更新 (Python) signals × 人格权重 → 信任度 / 好感度 delta（可重放、Fork 安全）
  │
  ├─► ② 披露引擎 (Python)  topics + 人格 + 本轮信任度 + 分支状态 → allowed_new / withheld / deferred
  │
  ├─► ③ 回复生成器 (LLM)   人格 + allowed_new + 已说事实 + withheld → {reply, used_fact_ids}
  │
  ├─► ④ 校验 (程序 + LLM)  used ⊆ allowed？ 泄露 / 矛盾 / 编造？ 不通过 → 带反馈重生成 1 次
  │                        仍不通过 → 人设内的安全回复（“Sorry, what was that, doc?”）
  │
  └─► ⑤ 记录回合          问了什么 / 允许说什么 / 实际说了什么 + 各阶段耗时
```

完整病例只在后端：生成器只看到本轮获准的事实和已说过的事实，校验器才看到完整病例。

## 3. 披露规则

话题分两级：**group**（宽泛，例如 `smoking`）和 **subtopic**（具体，例如 `smoking.amount`）。特殊话题：`open`（开放式提问，“What brings you in?” / “Anything else?”）、`smalltalk`、`unlisted`（问到病例外的医学内容）。

| 等级 | 解锁条件 |
|---|---|
| L0 | `open` 提问；或其所在 group 正在被问；或人格 `volunteer_triggers` 里列的 group 被问 |
| L1 | 问到其 group 或 subtopic |
| L2 | 问到其 subtopic |
| L3 | 问到其 subtopic，**且**信任度 ≥ 人格的 `trust_threshold`（含本轮变化）；否则记为 `withheld`，患者按人格回避，但不否认 |

- **依赖**：事实被解锁时，其 `requires` 一并解锁（问“一天几支”等于确认吸烟）。
- **人格覆盖**：`level_overrides` 改变单条事实的等级。
- **本轮获准** = 解锁集合 − 本分支已披露集合。
- **分支状态**只由“根 → 当前回合”这条路径计算，因此分支天然隔离。

## 4. 回合树与 Fork

- `exchanges` 表：每行是一次“学生提问 + 患者回答”，`parent_id` 指向上一轮。
- `branches` 表：`head_exchange_id` 指向分支末端。
- 一条分支 = 从 head 沿 parent 回溯到根的路径。
- **Fork**：在某个完整播放的回合上新建分支，head = 该回合。新分支的下一轮以它为父节点，原分支保持不变。
- 每轮记录三层：
  - `classification`：问了什么；
  - `disclosure.allowed_new`：允许说什么；
  - `said_fact_ids`：实际说了什么，取生成器自报与校验器确认的交集，保守计数。
- `playback`：文字版固定为 `full`；语音阶段会出现 `partial`。只有 `full` 回合计入已披露，也只有 `full` 回合可以 Fork。

## 5. 分析视图

- **分支对比**：两条路径的公共前缀（Fork 点）、各自独有的事实及首次获得该事实的回合（含学生原话与患者原话）、各自值得继续追问的线索。
- **结构化病史**：按病例 `sections` 生成，只用已确认事实的 `statement`，不经过 LLM，所以不会编造。漏问项按 subtopic 标签提示，并区分“未问”与“问了但患者没说”。揭晓需要显式请求（`?reveal=true`）。

## 6. 目录

```
backend/
  app/case/        病例模型与加载（含校验）
  app/engine/      状态、披露引擎、分类器 / 生成器 / 校验器、流程编排
  app/llm/         OpenAI 客户端与离线 mock 组件
  app/storage/     SQLite 回合树
  app/analysis/    分支对比、结构化病史
  app/api/         FastAPI 路由
  data/cases/      病例 YAML
frontend/          React + Vite + TS
```

## 7. 运行模式

- `LLM_MODE=openai`：真实调用，需要 `OPENAI_API_KEY`，使用 strict `json_schema` 结构化输出。
- `LLM_MODE=deepseek`：临时替代（在拿到 OpenAI key 之前）。同一套 OpenAI SDK，`base_url` 指向 DeepSeek。DeepSeek 的 chat 接口只支持 `json_object`，所以把 schema 写进 system prompt，枚举约束和字段类型由程序在解析时校验。
- `LLM_MODE=mock`：关键词分类 + 模板回复，不调用 API；用于测试、离线开发和演示兜底。
- `uv run python -m app.check_llm`：列出 provider 可用模型并跑一轮，用来确认 key 和模型名是否可用。

## 8. 人格库、信任度与好感度

- **人格原型**（`data/personas.yaml`）包含：风格、回避方式、模糊回答 `vague_reply`、初始信任度 / 好感度区间、`trust_threshold`、`sensitive_groups` + `sensitive_threshold`、`signal_weights`。
- **沟通信号**：introduction、empathy、open_question、summary、explanation、jargon、judgemental、leading、stacked、dismissive 由分类器识别；repeat（重复问已回答的内容）由程序判定。
- **delta** = 人格权重（覆盖默认值 `BASE_SIGNAL_WEIGHTS`）。正面信号在每个分支里有次数上限（`SIGNAL_CAPS`），防止刷分；结果截断到 0–100。
- **敏感话题**：在人格的 `sensitive_groups` 里的 L2 事实，需要信任度 ≥ `sensitive_threshold`。
- **好感度**只影响语气：给生成器的情绪带分为 guarded / neutral / trusting 与 cool / polite / warm。

## 9. 积分（`app/analysis/scoring.py`）

- 病史分 = 60 × 已确认事实权重 / 全部事实权重。每条事实带 `weight` 1–3，关键事实和红旗征象记 3。
- 沟通分 = 11 + Σ 信号分，截断到 0–40。正面信号有次数上限；负面信号每次都扣分。
- 每个得分项都定位到具体回合。"未覆盖的关键领域"只列类别，不剧透内容。

## 10. 随机抽取与开发者模式

- `POST /api/sessions` 请求体为空时完全随机。传入覆盖参数（病例、人格、初始值、seed）需要 `DEV_MODE_ALLOWED=true`，否则返回 403。
- `GET /api/dev/options`、`GET /api/dev/branches/{id}/god`：返回诊断、人格参数、每轮信任 / 好感变化、全部事实及其状态。
- 学生模式下界面隐藏人格、诊断、调试信息和 "+facts" 标记。注意：session 接口仍然返回 persona_id，这只是 UI 层面的隐藏，不是安全边界。

## 11. 一致性规则（v1 调整）

- **实际说了什么** = 生成器自报 ∩ 本轮获准，再减去校验器明确质疑的（`disputed_fact_ids`）。校验器只是没提到的事实不会被剔除。
- **完整病史假设**：否认病例里没有的疾病不算编造。无临床意义的生活点缀允许出现；新的临床信息仍然禁止。
- **deferred**：只被宽泛问到的话题，患者用 `vague_reply` 含糊带过，既不透露细节也不否认。
- **病例设计约束**：L0 开场事实如果点到了其他事实的内容，就用 `requires` 把那些事实一并解锁（例如糖尿病病例的就诊原因同时提到口渴和视物模糊）。

## 12. 沟通信号的判定分工（v1.1）

| 信号 | 由谁判定 | 规则 |
|---|---|---|
| open_question | 程序（`question_form.py`） | 问题形式分三类：开放 / 聚焦 / 封闭。只有开放式（"Tell me…"、"How would you describe…"、"What's been going on?"）才算；"How long / How many / What is the name…" 属于聚焦式，不算。**且上下文要合适**：开场、寒暄或本病例话题才加分；`unlisted` 不加不扣；带 `inappropriate` / `unprofessional` / `irrelevant` 时不加分 |
| leading | 程序 | 只认反问尾句（"…, don't you?"）和推定句式（"I assume…"） |
| jargon | LLM 给出原词 + 程序核对 | 该词必须真的出现在原话里，且不在日常词白名单内（例如 thrush、migraine、cholesterol 不算术语） |
| repeat | 程序 | 用封闭式问题重复问已回答过的内容；开放式地追问细节不算 |
| inappropriate | LLM | 性相关、侮辱、骚扰，或没有临床目的的侵入性身体问题 → 大幅扣信任度和好感度（因人格而异），积分 −10；患者被冒犯并划清界限 |
| unprofessional | LLM | 越过职业边界、为自己谋利：向病人要钱、让病人付账单/房租、借钱、要礼物或私人好处、推销 → 默认信任度 −10、好感度 −8，积分 −6（不设上限）；患者明确拒绝、开始怀疑对方身份，并要求回到问诊 |
| irrelevant | LLM | 与问诊无关 → 默认关系不变、不扣分，患者表现困惑或反问原因（急躁型例外，小幅扣好感度）。目录里没收录的临床问题不算无关 |
| empathy、introduction、summary、explanation、judgemental、stacked、dismissive | LLM | 见分类器提示词 |

原则：能用语法或证据判定的信号交给程序，结果可复现，也不受模型差异影响；需要理解语义的才交给 LLM。

## 13. Fork 后的分数历史树（v1.2）

- **计算**：每条分支在第 k 轮的分数，就是"第 1 轮 → 第 k 轮"这段路径的分数。Fork 点之前的共享轮次分数相同、固定不变；按回合 ID 缓存，只算一次（`app/analysis/score_tree.py`，接口 `GET /api/sessions/{id}/score-tree`）。
- **正式成绩**：原始分支是第一次尝试，算正式成绩；Fork 出的分支是练习。练习分支的最终分数和原始分支同一轮次的分数比较；如果原始分支更短，就和它的最终分数比较。这样反复 Fork 不能刷高正式成绩。
- **展示**：行是轮次。共享轮次合并成一格、灰底；分叉后第一轮用绿线标出。每格显示累计分和本轮增减，悬停显示本轮的问题、新获得的信息、信号和信任度，点击可跳到对应分支的那一轮。放在 Score 页（成绩卡下方）和 Compare 页（顶部）。
- **可见性**：开发者模式始终可见。学生模式下只显示已 Finish 的分支，未完成的显示"in progress"。原始分支没完成时，也不显示"与正式成绩的差值"，避免反推出正式成绩。
