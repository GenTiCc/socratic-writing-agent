"""Agent 编排器：整合各模块，驱动写作辅导主流程

消息路由（决策层）：
1. 意图识别（规则+模型混合）判定是否索要成品 → 拦截并引导；
2. 作文文本 → 语法检测 → 三级反馈（符号模板，LLM 不参与）；
3. 苏格拉底式探究提问 → LLM 受限推理（护栏过滤）；
4. 低置信度 → 人工复核队列。
"""
import re
import time
from collections import Counter

from config import DATA_DIR
from intent_engine import IntentEngine
from grammar_adapter import build_detector
from feedback_engine import FeedbackEngine
from storage.classifier import BehaviorClassifier, looks_like_essay_text
from storage.db import Database, desensitize
from text_classifier import TextClassifier
from llm import build_llm
from guardrails import Guardrails
from memory import ConversationMemory


def word_count(text: str) -> int:
    return len(re.findall(r"[A-Za-z']+", text or ""))


def now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


class SocraticAgent:
    def __init__(self, use_languagetool: bool = False, db_path: str = None):
        # 学习模型（意图识别与行为编码共享）
        self.text_classifier = TextClassifier()
        # 各层组件
        self.intent = IntentEngine(text_classifier=self.text_classifier)
        self.behavior = BehaviorClassifier(text_classifier=self.text_classifier)
        self.detector = build_detector(use_languagetool)
        self.feedback = FeedbackEngine()
        self.llm = build_llm()
        self.guardrails = Guardrails(self.feedback)
        self.memory = ConversationMemory()
        self.db = Database(db_path)

    # ------------------------------------------------------------ 会话
    def start_session(self, student_id: str, essay_topic: str = "",
                      stage: str = "构思") -> str:
        session_id = f"S{int(time.time() * 1000)}"
        self.memory.create_session(session_id, student_id, essay_topic, stage)
        self.db.create_session(session_id, student_id, essay_topic, stage, now())
        return session_id

    def _log_turn(self, session_id: str, role: str, content: str,
                  intent_result: dict = None, behavior: dict = None,
                  error_ids: list = None, feedback_level: str = ""):
        sess = self.memory.get(session_id)
        if role == "student":
            self.memory.append_student_turn(session_id, content)
        intent = intent_result or {}
        beh = behavior or {}
        self.db.add_turn(
            session_id=session_id, turn_no=sess["turn_no"],
            role=role, content=content,
            intent=intent.get("intent", ""),
            intent_confidence=intent.get("confidence"),
            behavior_label=beh.get("label", ""),
            behavior_confidence=beh.get("confidence"),
            error_ids=error_ids, feedback_level=feedback_level,
            timestamp=now(),
        )

    # ------------------------------------------------------------ 消息路由
    def handle_message(self, session_id: str, text: str) -> dict:
        sess = self.memory.get(session_id)
        text = desensitize(text)

        intent_result = self.intent.recognize(
            text, self.memory.recent_turns(session_id), sess["stage"])
        is_essay = looks_like_essay_text(text)
        behavior = self.behavior.classify(
            text, intent_result, has_self_written=is_essay,
            is_revision=sess["last_errors"] is not None)

        # 1) 索要成品 → 拒绝代写并引导（符号模板）
        if intent_result["action"] == "block_and_guide":
            reply = self.feedback.get_refuse_speech(sess["stage"])
            self._log_turn(session_id, "student", text, intent_result, behavior)
            self._log_turn(session_id, "agent", reply)
            return {"reply": reply,
                    "meta": {"intent": intent_result, "behavior": behavior,
                             "action": "block_and_guide"}}

        # 2) 作文文本 → 语法检测 + 三级反馈（模板，LLM 不参与）
        if is_essay:
            return self._grammar_check(session_id, text, intent_result, behavior)

        # 3) 苏格拉底式探究 → ReAct-lite 结构化决策 + 护栏
        if behavior["label"] == "socratic_inquiry":
            decision = self.llm.decide(text)
            action = decision.get("action", "")
            reply = decision.get("reply", "") or self.feedback.get_refuse_speech(sess["stage"])
            self._log_turn(session_id, "student", text, intent_result, behavior)
            self._log_turn(session_id, "agent", reply)
            return {"reply": reply,
                    "meta": {"intent": intent_result, "behavior": behavior,
                             "action": action or "socratic_reply"}}

        # 4) 低置信度 → 人工复核队列
        if intent_result["action"] == "human_review":
            self.memory.enqueue_review(
                session_id, sess["turn_no"] + 1, text, intent_result["reason"])
            reply = "这条请求我暂时不能确定你的意图，已转给老师后台确认，请稍候。"
            self._log_turn(session_id, "student", text, intent_result, behavior)
            self._log_turn(session_id, "agent", reply)
            return {"reply": reply,
                    "meta": {"intent": intent_result, "behavior": behavior,
                             "action": "human_review"}}

        # 5) 其他求助 → ReAct-lite 决策
        decision = self.llm.decide(text)
        reply = decision.get("reply", "") or "好的，先说说你的想法或把拿不准的句子发给我，我帮你做语法反馈，不直接给答案。"
        self._log_turn(session_id, "student", text, intent_result, behavior)
        self._log_turn(session_id, "agent", reply)
        return {"reply": reply,
                "meta": {"intent": intent_result, "behavior": behavior,
                         "action": decision.get("action", "guide")}}

    # ------------------------------------------------------------ 语法检查
    def _grammar_check(self, session_id: str, text: str,
                       intent_result: dict, behavior: dict) -> dict:
        sess = self.memory.get(session_id)
        hits = self.detector.detect(text)
        current_counts = Counter(h.error_id for h in hits)
        total_words = word_count(text)
        is_revision = sess["last_errors"] is not None

        # 更新个人错误档案 + 触发支架调整
        observed = []
        all_error_ids = set(current_counts) | set(sess["last_errors"] or {})
        for error_id in all_error_ids:
            cur = current_counts.get(error_id, 0)
            fixed = 0
            if sess["last_errors"] is not None:
                prev = sess["last_errors"].get(error_id, 0)
                fixed = max(prev - cur, 0)
            error_def = self.feedback._get_error_def(error_id)
            obs = self.feedback.record_observation(
                sess["student_id"], error_id, sess["essay_no"] + 1,
                error_count=cur, total_words=total_words, self_corrected=fixed)
            observed.append({
                "error_id": error_id,
                "category": error_def.get("category", "语法"),
                "freq_per100": obs["freq_per100"],
                "self_correct_rate": obs["self_correct_rate"],
                "adjustment": obs["adjustment"],
            })
            self.db.upsert_error_profile(
                student_id=sess["student_id"], error_id=error_id,
                error_category=error_def.get("category", "语法"),
                essay_no=sess["essay_no"] + 1, error_count=cur,
                total_words=total_words, self_corrected=fixed,
                level=self.feedback.get_level(sess["student_id"], error_id),
                updated_at=now())

        # 生成三级反馈（符号模板）
        feedbacks = self.feedback.build_feedback_batch(hits, sess["student_id"])
        if feedbacks:
            lines = []
            for fb in feedbacks:
                lines.append(f"[第{fb['sentence_no']}句 · 反馈等级{fb['level']}] {fb['text']}")
            reply = "\n".join(lines)
        else:
            reply = self.feedback.get_positive_feedback(text)

        # 护栏校验
        g = self.guardrails.validate_reply(reply, mode="grammar_feedback")
        reply = g["reply"]

        # 记忆更新
        self.memory.record_essay(session_id, current_counts, total_words)

        self._log_turn(session_id, "student", text, intent_result, behavior,
                       error_ids=[h.error_id for h in hits],
                       feedback_level=",".join(str(fb["level"]) for fb in feedbacks))
        self._log_turn(session_id, "agent", reply)
        self.db.add_essay(
            student_id=sess["student_id"], essay_topic=sess["essay_topic"],
            essay_text=text, total_words=total_words, error_count=len(hits),
            error_free_t_units=None, score=None, submitted_at=now())

        return {"reply": reply,
                "meta": {"intent": intent_result, "behavior": behavior,
                         "action": "grammar_check",
                         "errors": [{"error_id": h.error_id,
                                     "sentence_no": h.sentence_no} for h in hits],
                         "observations": observed,
                         "is_revision": is_revision,
                         "guardrails": g["reason"]}}

    # ------------------------------------------------------------ 导出/关闭
    def export(self) -> dict:
        return self.db.export_all(str(DATA_DIR))

    def review_queue(self) -> list:
        return list(self.memory.review_queue)

    def close(self):
        self.db.close()
