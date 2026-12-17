# 苏格拉底式英语写作智能体 · Socratic Writing Agent

一个面向初中生英语写作教学的**混合神经-符号架构**智能体：用可解释的规则强约束保证"不代写、不直接给答案"，用统计学习模型识别学生交互行为，用大模型（可插拔）做苏格拉底式引导，全程自动归集对话日志并支持行为编码与数据导出，服务于"生成式 AI 使用模式对初中生英语写作语法准确性的影响"研究。

> 纯 Python 独立部署，不依赖任何零代码平台。未配置大模型密钥时自动回退离线推理，仍可完整运行。

## 现有内容

当前仓库已是一个**可独立运行、可测试、可复现**的完整原型，包含以下能力：

- **三类交互意图识别**：事务性委托（代写请求）/ 工具取向的脚手架使用 / 苏格拉底式探究。
- **三级语法反馈**：只标"位置 → 位置+类型 → 位置+类型+规则+对比例句"，**从不给出学生本人句子的正确写法**（间接反馈硬约束）。
- **支架自动卸载**：按错误频次与自我修正率，连续两篇自动升降反馈等级。
- **行为编码半自动**：机器初筛 + 低置信度进人工复核队列。
- **对话日志自动归类**：SQLite 持久化 + 脱敏 + CSV 导出，身份数据与研究数据分离。
- **双形态运行**：命令行（demo / interactive / train / evaluate）+ Flask Web 服务（聊天界面 + REST 接口）。
- **可训练学习模型**：TF-IDF + 逻辑回归三分类，含 100 条训练数据与训练/评估脚本。
- **26 项单元测试**：覆盖意图识别、语法检测、三级反馈、支架卸载、行为编码、护栏、LLM 抽象层。

## 快速开始

```powershell
# 1. 进入项目目录
cd socratic-agent

# 2. 创建虚拟环境并安装依赖
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 3. 运行
python main.py --demo          # 端到端演示（意图识别→语法检测→三级反馈→支架卸载→LLM引导→数据导出）
python main.py --interactive   # 交互式对话
python main.py --train         # 训练行为分类模型
python main.py --evaluate      # 评估行为分类模型
python tests/test_agent.py     # 运行 26 项单元测试
python webapp.py               # 启动 Web 服务，浏览器打开 http://127.0.0.1:8000
```

首次运行无需训练：模型文件未生成时，系统自动降级为纯规则引擎，功能完整可用。

## 项目结构

```
socratic-agent/
├── main.py                 # 命令行入口（demo / interactive / train / evaluate）
├── webapp.py               # Flask Web 服务与 REST API
├── config.py               # 全局配置（.env 注入）
├── orchestrator.py         # 消息编排：路由各模块
├── intent_engine.py        # 意图识别（规则 + 模型两级融合）
├── text_classifier.py      # TF-IDF + 逻辑回归行为分类模型
├── grammar_adapter.py      # 语法检测：本地规则 + LanguageTool 适配
├── feedback_engine.py      # 三级间接反馈 + 错误档案 + 支架卸载
├── llm.py                  # LLM 抽象层：Mock / OpenAI 兼容接口
├── guardrails.py           # 护栏：黑名单、模板强制校验
├── memory.py               # 会话记忆与写作阶段状态机
├── storage/
│   ├── db.py               # SQLite 持久化 + 脱敏 + CSV 导出
│   └── classifier.py       # 行为编码融合（规则特征 + 模型概率）
├── knowledge/
│   ├── error_type_library.json   # 15 类初中高频语法错误库
│   ├── speech_library.json       # 话术库（含黑名单）
│   └── keyword_rules.json        # 意图识别关键词规则
├── data/
│   └── train/behavior_train.json # 训练数据（100 条，三类行为）
├── scripts/
│   ├── train.py            # 训练脚本
│   ├── evaluate.py         # 评估脚本
│   └── build_report.py     # 生成 Word 技术报告
└── tests/test_agent.py     # 26 项单元测试
```

## 核心机制

- **间接反馈硬约束**：语法检测只保留"位置 + 类型"，丢弃"正确改写"；对比例句统一使用**不同主语 / 语境**的通用示例，杜绝泄露学生句子的答案（例如学生写 `He go`，对比例句只给 `She reads books every night`）。
- **支架自动卸载**：按"每百词错误频次 + 自我修正率"连续两篇自动升降反馈等级。
- **行为编码半自动**：规则 softmax 得分与模型概率按 0.6:0.4 融合，低于阈值进人工复核队列。
- **隐私合规**：匿名编号、实时脱敏、身份数据与研究数据物理分离。

## 架构

三层各司其职的混合架构：

| 层 | 组件 | 职责 |
| :--- | :--- | :--- |
| 符号规则 | `intent_engine`、`feedback_engine`、`guardrails` | 可解释强约束，保证不代写、不泄答案 |
| 统计学习 | `text_classifier`、`storage/classifier` | TF-IDF + 逻辑回归，意图 / 行为分类与置信度 |
| 大模型 | `llm`、`orchestrator` | 可插拔推理，苏格拉底式引导（ReAct-lite 动作决策） |

意图判定流程：规则强命中直接拦截 → 规则歧义时调用学习模型兜底 → 仍不确定转入人工复核。

## 配置（.env）

复制 `.env.example` 为 `.env` 并按需填写，真实密钥不入库：

```ini
# LLM 推理（可选，留空则使用离线 MockLLM）
LLM_PROVIDER=openai_compatible
LLM_API_BASE=https://ark.cn-beijing.volces.com/api/v3
LLM_API_KEY=your_api_key_here
LLM_MODEL=doubao-pro-32k

# LanguageTool 自建服务（可选，留空则使用本地规则引擎）
LANGUAGETOOL_URL=http://localhost:8010

# Web 服务
WEB_HOST=127.0.0.1
WEB_PORT=8000
```

## 模型训练

```powershell
python scripts/train.py      # 训练并保存 TF-IDF + 逻辑回归模型
python scripts/evaluate.py   # 留出样例评估
```

训练数据 `data/train/behavior_train.json`（100 条，三类行为），模型保存到 `data/models/`（该目录已被 `.gitignore` 忽略，克隆后需重新训练或直接使用纯规则降级）。

## Web 服务

```powershell
python webapp.py
```

- 聊天界面：`http://127.0.0.1:8000`
- REST 接口：`POST /api/session`（创建会话）、`POST /api/chat`（对话）、`GET /api/review`（人工复核队列）、`POST /api/export`（数据导出）

## 测试

```powershell
python tests/test_agent.py
```

覆盖意图识别、语法检测、三级反馈、支架卸载、行为编码、护栏、LLM 抽象层等，共 26 项。

## 接下来优化方向

### 短期 · 工程完善

- **接入真实 LanguageTool**：部署自建服务，扩充 LanguageTool 规则 → 项目 `error_id` 的映射表，用成熟检测替代本地规则为默认首选。
- **接入真实 LLM**：配置豆包等兼容接口，实测 ReAct-lite 动作决策质量与护栏拦截效果。
- **CI 自动化**：加 GitHub Actions，推送即自动安装依赖并跑 26 项单元测试。
- **一键部署**：提供 Dockerfile，简化环境搭建与团队协作。

### 中期 · 研究能力

- **扩充训练集**：用个案追踪积累的真实对话日志持续标注，引入留出集与 K 折交叉验证，替代当前 100% 种子数据拟合。
- **行为编码信度**：引入双人标注一致性检验（Cohen's Kappa），为研究编码可信度提供证据。
- **教师后台界面**：把人工复核队列做成可视化后台，支持一键确认并回补关键词规则，形成"机器初筛 → 人工复核 → 规则迭代"闭环。
- **支架效果追踪**：对支架自动卸载策略做 A/B 测试，记录提示等级升降轨迹并关联语法准确率变化。

### 长期 · 效果与规模

- **知识库扩容**：扩充语法错误类型库与话术库，覆盖更多语法点、学段与写作阶段。
- **数据可视化看板**：错误类型分布、支架升降轨迹、三类行为占比等指标的可视化统计。
- **多校规模化**：支持多校扩大样本后的批量编码与统计分析脚本，衔接 SPSS / R。
- **隐私加固**：完善未成年人数据的分级权限、到期自动删除与审计日志。
