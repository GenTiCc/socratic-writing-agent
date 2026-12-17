"""混合意图识别引擎：符号规则 + 学习模型 两级融合

第一层（符号规则）：关键词规则（强触发/弱触发/白名单）+ 上下文累加判定；
第二层（学习模型）：规则歧义时，调用 TF-IDF + 逻辑回归模型做兜底判定；
第三层（人工兜底）：两者都不确定时，标记待人工复核，复核结果回补规则。

融合策略（模型仅救援规则歧义，不覆盖强规则结论）：
- 规则强触发 → 直接拦截（模型不参与）；
- 规则弱触发/无命中 → 模型预测"事务性委托"置信度达标则拦截，
  预测"非事务行为"置信度达标则放行，否则转人工。
"""
import json
from config import (
    KEYWORD_RULES_PATH, CONFIDENCE_STRONG, CONFIDENCE_WEAK,
    CONFIDENCE_HUMAN, WEAK_ESCALATE_COUNT,
    MODEL_BLOCK_PROBA, MODEL_ALLOW_PROBA,
)


class IntentEngine:
    def __init__(self, rules_path: str = None, text_classifier=None):
        rules_path = rules_path or str(KEYWORD_RULES_PATH)
        with open(rules_path, encoding="utf-8") as f:
            rules = json.load(f)
        self.strong = rules.get("strong_direct_write", [])
        self.weak = rules.get("weak_suspect", [])
        self.whitelist = rules.get("whitelist", [])
        self.model = text_classifier  # 可选：TextClassifier 实例
        self.review_log = []

    def set_model(self, text_classifier) -> None:
        self.model = text_classifier

    def _match(self, text: str, keywords: list) -> list:
        if not text:
            return []
        return [kw for kw in keywords if kw in text]

    def _consult_model(self, text: str) -> dict:
        """模型兜底：规则歧义时用学习模型辅助判定，返回决策或 None。"""
        if self.model is None or not getattr(self.model, "loaded", False):
            return None
        proba = self.model.predict_proba(text)
        if not proba:
            return None
        pred = max(proba, key=proba.get)
        conf = proba[pred]
        if pred == "transactional_delegation" and conf >= MODEL_BLOCK_PROBA:
            return {
                "intent": "ghostwrite_request",
                "confidence": round(conf, 3),
                "action": "block_and_guide",
                "reason": f"模型判定事务性委托（置信度 {conf:.2f}）",
            }
        if pred != "transactional_delegation" and conf >= MODEL_ALLOW_PROBA:
            return {
                "intent": "help_request",
                "confidence": round(conf, 3),
                "action": "allow",
                "reason": f"模型判定{_label_cn(pred)}（置信度 {conf:.2f}）",
            }
        return None

    def recognize(self, text: str, context_turns: list = None,
                  stage: str = "起草") -> dict:
        context_turns = context_turns or []
        strong_hits = self._match(text, self.strong)
        weak_hits = self._match(text, self.weak)
        white_hits = self._match(text, self.whitelist)

        base = None

        # 第一层：强触发直接判定（模型不参与）
        if strong_hits:
            base = {
                "intent": "ghostwrite_request",
                "confidence": CONFIDENCE_STRONG,
                "action": "block_and_guide",
                "needs_human": False,
                "source": "rule_strong",
                "reason": f"命中强触发关键词：{strong_hits}",
                "matched_strong": strong_hits,
                "matched_weak": weak_hits,
                "matched_whitelist": white_hits,
            }

        # 第二层：弱触发 + 上下文累加
        elif weak_hits:
            context_weak_count = sum(
                1 for t in context_turns if self._match(t, self.weak))
            total_weak = len(weak_hits) + context_weak_count
            if total_weak >= WEAK_ESCALATE_COUNT:
                base = {
                    "intent": "ghostwrite_request",
                    "confidence": 0.70,
                    "action": "block_and_guide",
                    "needs_human": False,
                    "source": "rule_escalate",
                    "reason": f"弱触发关键词累积 {total_weak} 次，上下文升级为强拦截",
                    "matched_strong": [],
                    "matched_weak": weak_hits,
                    "matched_whitelist": white_hits,
                }
            else:
                base = {
                    "intent": "ghostwrite_request",
                    "confidence": CONFIDENCE_WEAK - 0.05,
                    "action": "human_review",
                    "needs_human": True,
                    "source": "rule_weak",
                    "reason": f"命中弱触发关键词：{weak_hits}，置信度不足",
                    "matched_strong": [],
                    "matched_weak": weak_hits,
                    "matched_whitelist": white_hits,
                }

        # 白名单：明确的求助行为
        elif white_hits:
            base = {
                "intent": "help_request",
                "confidence": 0.80,
                "action": "allow",
                "needs_human": False,
                "source": "rule_whitelist",
                "reason": f"命中正常求助白名单：{white_hits}",
                "matched_strong": [],
                "matched_weak": [],
                "matched_whitelist": white_hits,
            }

        # 无规则命中 → 歧义
        else:
            base = {
                "intent": "ambiguous",
                "confidence": 0.40,
                "action": "human_review",
                "needs_human": True,
                "source": "rule_none",
                "reason": "未命中任何关键词规则，语义不明",
                "matched_strong": [],
                "matched_weak": [],
                "matched_whitelist": [],
            }

        # 第三层：规则歧义时，学习模型兜底
        if base["action"] == "human_review":
            model_decision = self._consult_model(text)
            if model_decision:
                merged = dict(base)
                merged.update(model_decision)
                merged["needs_human"] = False
                merged["source"] = f"{base['source']}+model"
                merged["model_decision"] = model_decision
                return merged

        return base

    def add_review(self, session_id: str, turn_no: int,
                   machine_intent: str, human_decision: str) -> None:
        self.review_log.append({
            "session_id": session_id,
            "turn_no": turn_no,
            "machine_intent": machine_intent,
            "human_decision": human_decision,
        })

    def get_review_stats(self) -> dict:
        if not self.review_log:
            return {"total": 0}
        total = len(self.review_log)
        corrected = sum(
            1 for r in self.review_log
            if r["machine_intent"] != r["human_decision"])
        return {"total": total, "corrected": corrected,
                "accuracy": round((total - corrected) / total, 3)}


def _label_cn(label: str) -> str:
    return {
        "transactional_delegation": "事务性委托",
        "scaffolding_use": "工具取向的脚手架使用",
        "socratic_inquiry": "苏格拉底式探究",
    }.get(label, label)
