"""对话行为自动编码器（混合：规则特征 + 学习模型）

将单轮对话归类为三类交互行为（对齐 Liu 等, 2026 的编码体系）：
- transactional_delegation  事务性委托：索要成品/完整答案，无自写文本
- scaffolding_use           工具取向的脚手架使用：查词、查资料、语法检测
- socratic_inquiry           苏格拉底式探究：提问原理、寻求线索，不索要成品

融合策略：
- 有学习模型时，规则 softmax 得分与模型概率按 FUSION_RULE_WEIGHT 加权融合；
- 无模型时优雅降级为纯规则。
- 置信度低于阈值标记 needs_human，人工二次校验（机器初筛 + 人工复核）。
"""
import json
import math
import re
from config import (
    KEYWORD_RULES_PATH, CLASSIFY_AUTO, FUSION_RULE_WEIGHT,
)

# 模型标签顺序（与 TextClassifier.LABELS 一致）
LABELS = ["transactional_delegation", "scaffolding_use", "socratic_inquiry"]


def looks_like_essay_text(text: str) -> bool:
    """启发式判断：该轮输入是否为学生自己写的英语作文句子（而非元问题）。"""
    if not text:
        return False
    words = re.findall(r"[A-Za-z']+", text)
    if len(words) < 4:
        return False
    chinese = len(re.findall(r"[\u4e00-\u9fff]", text))
    return chinese <= len(words) // 2


class BehaviorClassifier:
    def __init__(self, rules_path: str = None, text_classifier=None):
        rules_path = rules_path or str(KEYWORD_RULES_PATH)
        with open(rules_path, encoding="utf-8") as f:
            rules = json.load(f)
        self.strong = rules.get("strong_direct_write", [])
        self.weak = rules.get("weak_suspect", [])
        self.principle = rules.get("principle_keywords", [])
        self.lookup = rules.get("lookup_keywords", [])
        self.grammar_check = rules.get("grammar_check_keywords", [])
        self.model = text_classifier  # 可选 TextClassifier

    def set_model(self, text_classifier) -> None:
        self.model = text_classifier

    def _count(self, text: str, keywords: list) -> int:
        return sum(1 for kw in keywords if kw in text)

    def _rule_scores(self, text: str, intent_result: dict,
                     has_self_written: bool, is_revision: bool) -> dict:
        s_txn = 0.0
        s_scf = 0.0
        s_soc = 0.0
        s_txn += 3.0 * self._count(text, self.strong)
        s_txn += 1.5 * self._count(text, self.weak)
        s_soc += 2.0 * self._count(text, self.principle)
        s_scf += 1.5 * self._count(text, self.lookup)
        s_scf += 1.5 * self._count(text, self.grammar_check)
        if has_self_written:
            s_txn -= 2.0
            s_scf += 2.0
            s_soc += 1.0
        if is_revision:
            s_soc += 1.5
            s_scf += 1.0
        if intent_result and intent_result.get("intent") == "ghostwrite_request":
            s_txn += 1.0
        return {
            "transactional_delegation": max(s_txn, 0.0),
            "scaffolding_use": max(s_scf, 0.0),
            "socratic_inquiry": max(s_soc, 0.0),
        }

    @staticmethod
    def _softmax(scores: dict):
        values = [scores[k] for k in LABELS]
        mx = max(values)
        if mx <= 0:
            return {k: 0.0 for k in LABELS}, "ambiguous", 0.0
        exp = [math.exp(v - mx) for v in values]
        total = sum(exp)
        probs = {LABELS[i]: exp[i] / total for i in range(len(LABELS))}
        label = max(probs, key=probs.get)
        return probs, label, probs[label]

    def classify(self, text: str, intent_result: dict = None,
                 has_self_written: bool = None, is_revision: bool = False) -> dict:
        """返回 {"label", "confidence", "scores", "needs_human", "source"}。"""
        if has_self_written is None:
            has_self_written = looks_like_essay_text(text)

        rule_scores = self._rule_scores(
            text, intent_result, has_self_written, is_revision)
        rule_probs, rule_label, rule_conf = self._softmax(rule_scores)

        model_probs = None
        if self.model is not None and getattr(self.model, "loaded", False):
            model_probs = self.model.predict_proba(text)

        if model_probs:
            # 规则与模型概率加权融合
            fused = {}
            for label in LABELS:
                r = rule_probs.get(label, 0.0)
                m = model_probs.get(label, 0.0)
                fused[label] = FUSION_RULE_WEIGHT * r + (1 - FUSION_RULE_WEIGHT) * m
            total = sum(fused.values()) or 1.0
            probs = {k: v / total for k, v in fused.items()}
            label = max(probs, key=probs.get)
            confidence = probs[label]
            source = "rule+model"
        else:
            probs = rule_probs
            label = rule_label
            confidence = rule_conf
            source = "rule_only"

        return {
            "label": label,
            "confidence": round(confidence, 3),
            "scores": {k: round(v, 3) for k, v in probs.items()},
            "needs_human": confidence < CLASSIFY_AUTO,
            "source": source,
        }
