"""语法检测接口适配层

设计目标：
1. 提供统一检测接口（本地规则引擎 + LanguageTool 在线接口双实现）；
2. 字段白名单过滤：只保留「错误位置、错误类型」，强制丢弃「修正后的正确句子」，
   从机制上落实间接反馈原则；
3. 错误类型映射：将外部接口的错误分类映射到本项目自定义 error_id，统一统计口径。
"""
import json
import re
from dataclasses import dataclass, field
from config import LANGUAGETOOL_URL, LANGUAGETOOL_TIMEOUT, LANGUAGETOOL_MAX_RETRY


@dataclass
class ErrorHit:
    error_id: str
    sentence_no: int
    start: int
    end: int
    matched_text: str
    source: str = "rule_engine"
    external_rule: str = ""
    replacements: list = field(default_factory=list)  # 仅用于记录，绝不对外输出


def split_sentences(text: str) -> list:
    """按句末标点粗切分，保留原句内容。"""
    if not text:
        return []
    parts = re.split(r'(?<=[.!?])\s+', text.strip())
    return [p.strip() for p in parts if p.strip()]


# ---------------------------------------------------------------- 本地规则引擎
# 说明：本规则集为「演示用初中高频错误」样例，覆盖 7 大类语法错误；
# 生产环境应优先使用 LanguageTool 等成熟检测接口，规则引擎作为离线降级兜底。
RULES = [
    {"error_id": "tense_3sg",
     "pattern": r"\b(he|she|it)\s+(go|do|have|like|want|play|eat|watch|run|read|write)\b",
     "note": "第三人称单数主语后动词缺少 -s/-es"},
    {"error_id": "tense_past",
     "pattern": r"\b(yesterday|last\s+\w+|ago|just now)\b[^.!?]*?\b(go|come|eat|see|do|have)\b",
     "note": "过去时间状语下动词未用过去式"},
    {"error_id": "tense_perfect",
     "pattern": r"\bhave\s+(went|saw|ate|did|took|wrote)\b",
     "note": "现在完成时误用不规则动词原形"},
    {"error_id": "agreement_be",
     "pattern": r"\b(they|we|you)\s+is\b|\b(he|she|it)\s+are\b|\bI\s+is\b",
     "note": "be 动词与主语不一致"},
    {"error_id": "agreement_have",
     "pattern": r"\b(he|she|it)\s+have\b",
     "note": "第三人称单数主语用 have 应为 has"},
    {"error_id": "article_missing",
     "pattern": r"\b(I am|He is|She is|It is|You are)\s+(student|teacher|doctor|boy|girl|worker|player)\b",
     "note": "可数名词单数前缺冠词"},
    {"error_id": "article_wrong",
     "pattern": r"\ba\s+(apple|orange|egg|hour|umbrella|elephant|idea|engineer)\b",
     "note": "元音音素开头误用 a"},
    {"error_id": "prep_wrong",
     "pattern": r"\bgo\s+to\s+(home|there|here)\b",
     "note": "home/there/here 作副词前不加 to"},
    {"error_id": "structure_double_verb",
     "pattern": r"\bthere\s+(is|are)\s+[\w']+\s+\w+\s+(is|are)\b",
     "note": "there be 句型出现双谓语"},
    {"error_id": "structure_infinitive",
     "pattern": r"\b(want|decide|hope|plan|try)\s+(go|come|do|see|read|write)\b",
     "note": "动词不定式缺少 to"},
    {"error_id": "structure_gerund",
     "pattern": r"\b(enjoy|finish|mind|practice)\s+(play|do|read|watch|swim)\b",
     "note": "动名词应使用 -ing 形式"},
    {"error_id": "collocation",
     "pattern": r"\blook\s+forward\s+to\s+(see|hear|do)\b",
     "note": "look forward to 后接动名词"},
    {"error_id": "pos_error",
     "pattern": r"\b(runs|walks|speaks|drives|works)\s+very\s+(quick|slow|careful|good|bad)\b",
     "note": "修饰动词应用副词"},
    {"error_id": "noun_plural",
     "pattern": r"\b(two|three|four|five|six|seven|eight|nine|ten|many|several)\s+(book|apple|student|pen|friend|city)\b",
     "note": "可数名词复数缺少 -s/-es"},
]


class RuleBasedGrammarDetector:
    """本地规则引擎（离线降级兜底，不依赖外部服务）。"""

    def __init__(self):
        self.rules = RULES

    def detect(self, text: str) -> list:
        hits = []
        sentences = split_sentences(text)
        for idx, sentence in enumerate(sentences, start=1):
            for rule in self.rules:
                for m in re.finditer(rule["pattern"], sentence, flags=re.IGNORECASE):
                    hits.append(ErrorHit(
                        error_id=rule["error_id"],
                        sentence_no=idx,
                        start=m.start(),
                        end=m.end(),
                        matched_text=m.group(0),
                        source="rule_engine",
                        external_rule=rule["note"],
                    ))
        return hits


# ---------------------------------------------------------------- LanguageTool 适配
# LanguageTool 常见规则 -> 本项目自定义 error_id 的映射表（可按需扩充）
LT_RULE_MAP = {
    "HE_VERB_AGR": "tense_3sg",
    "HE_VERB_AGR_1": "tense_3sg",
    "SVA": "agreement_be",
    "SENT_START": "structure_double_verb",
    "A_UNCOUNTABLE": "article_wrong",
    "ARTICLE_MISSING": "article_missing",
    "PREPOSITION": "prep_wrong",
    "EN_A_VS_AN": "article_wrong",
    "MISSING_TO": "structure_infinitive",
    "VERB_ENJOY": "structure_gerund",
}


class LanguageToolAdapter:
    """LanguageTool 在线接口适配器。

    仅保留「位置 + 错误类型」，强制丢弃 replacements 字段对应的直接改正结果，
    是间接反馈原则在技术层面的关键落点。
    """

    def __init__(self, url: str = None, timeout: int = None,
                 max_retry: int = None):
        self.url = (url or LANGUAGETOOL_URL or "").rstrip("/")
        self.timeout = timeout or LANGUAGETOOL_TIMEOUT
        self.max_retry = max_retry or LANGUAGETOOL_MAX_RETRY
        self._last_text = ""

    @property
    def available(self) -> bool:
        return bool(self.url)

    def _map_error_id(self, rule_id: str, category: str) -> str:
        return LT_RULE_MAP.get(rule_id, "grammar_other")

    def detect(self, text: str) -> list:
        if not self.available:
            return []
        import urllib.request

        self._last_text = text
        payload = json.dumps({
            "text": text,
            "language": "en-US",
        }).encode("utf-8")
        last_err = None
        for attempt in range(self.max_retry + 1):
            try:
                req = urllib.request.Request(
                    self.url + "/v2/check",
                    data=payload,
                    headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                return self._parse(data)
            except Exception as e:  # noqa: BLE001
                last_err = e
        # 重试耗尽：返回空，由上层转入人工复核
        print(f"[grammar_adapter] LanguageTool 调用失败：{last_err}")
        return []

    def _sentence_no_at(self, offset: int) -> int:
        """按全文 offset 计算句号（句末标点 + 空格切分）。"""
        prefix = self._last_text[:offset]
        return prefix.count(".") + prefix.count("!") + prefix.count("?") + 1

    def _parse(self, data: dict) -> list:
        hits = []
        context = data.get("context", {})
        context_text = context.get("text", "")
        for m in data.get("matches", []):
            offset = m.get("offset", 0)
            length = m.get("length", 0)
            rule = m.get("rule", {})
            rule_id = rule.get("id", "")
            category = rule.get("category", {}).get("name", "")
            matched = context_text[m.get("context", {}).get("offset", 0):
                                   m.get("context", {}).get("offset", 0) + length]
            # 字段白名单：仅保留位置 + 类型；replacements 只记录、不对外输出
            hits.append(ErrorHit(
                error_id=self._map_error_id(rule_id, category),
                sentence_no=self._sentence_no_at(offset),
                start=offset,
                end=offset + length,
                matched_text=matched if matched else self._last_text[offset:offset + length],
                source="languagetool",
                external_rule=rule_id,
                replacements=[r.get("value", "") for r in m.get("replacements", [])],
            ))
        return hits


def build_detector(use_languagetool: bool = False):
    """工厂函数：优先 LanguageTool，否则回退本地规则引擎。"""
    if use_languagetool:
        adapter = LanguageToolAdapter()
        if adapter.available:
            return adapter
    return RuleBasedGrammarDetector()
