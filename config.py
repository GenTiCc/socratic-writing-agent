"""苏格拉底式英语写作智能体 - 全局配置

纯代码独立部署：不依赖任何零代码平台。
敏感配置（LLM API Key、LanguageTool 地址）通过环境变量或 .env 文件注入，
不硬编码进代码。
"""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")  # 若存在 .env 则加载，不存在则忽略

KNOWLEDGE_DIR = BASE_DIR / "knowledge"
STORAGE_DIR = BASE_DIR / "storage"
LOG_DIR = BASE_DIR / "logs"
DATA_DIR = BASE_DIR / "data"
MODEL_DIR = DATA_DIR / "models"
TRAIN_DIR = DATA_DIR / "train"

# 数据库
DB_PATH = DATA_DIR / "socratic_agent.db"

# 知识库文件
ERROR_LIB_PATH = KNOWLEDGE_DIR / "error_type_library.json"
SPEECH_LIB_PATH = KNOWLEDGE_DIR / "speech_library.json"
KEYWORD_RULES_PATH = KNOWLEDGE_DIR / "keyword_rules.json"

# 训练数据与模型
BEHAVIOR_TRAIN_PATH = TRAIN_DIR / "behavior_train.json"
VECTORIZER_PATH = MODEL_DIR / "tfidf_vectorizer.pkl"
BEHAVIOR_MODEL_PATH = MODEL_DIR / "behavior_model.pkl"

# 意图识别阈值（符号规则层）
CONFIDENCE_STRONG = 0.90
CONFIDENCE_WEAK = 0.60
CONFIDENCE_HUMAN = 0.60
CONTEXT_WINDOW = 5
WEAK_ESCALATE_COUNT = 2

# 混合模型融合参数
MODEL_BLOCK_PROBA = 0.65
MODEL_ALLOW_PROBA = 0.55
FUSION_RULE_WEIGHT = 0.6

# 行为编码阈值
CLASSIFY_AUTO = 0.80
CLASSIFY_HUMAN = 0.80

# 支架卸载阈值
SCAFFOLD_DOWN_FREQ_DROP = 0.30
SCAFFOLD_DOWN_SELF_CORRECT = 0.60
SCAFFOLD_UP_FREQ_RISE = 0.20
SCAFFOLD_CONSECUTIVE = 2

# 语法检测（LanguageTool 自建服务，可选）
LANGUAGETOOL_URL = os.getenv("LANGUAGETOOL_URL", "").strip()
LANGUAGETOOL_TIMEOUT = int(os.getenv("LANGUAGETOOL_TIMEOUT", "10"))
LANGUAGETOOL_MAX_RETRY = int(os.getenv("LANGUAGETOOL_MAX_RETRY", "2"))

# LLM（可选，配置后启用真实大模型；未配置自动回退 MockLLM 离线推理）
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "mock").strip().lower()
LLM_API_BASE = os.getenv("LLM_API_BASE", "").strip()
LLM_API_KEY = os.getenv("LLM_API_KEY", "").strip()
LLM_MODEL = os.getenv("LLM_MODEL", "").strip()
LLM_TIMEOUT = int(os.getenv("LLM_TIMEOUT", "30"))
LLM_MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "512"))

# Web 服务
WEB_HOST = os.getenv("WEB_HOST", "127.0.0.1")
WEB_PORT = int(os.getenv("WEB_PORT", "8000"))
