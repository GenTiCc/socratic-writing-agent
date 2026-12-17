"""三级语法反馈引擎 + 个人错误档案 + 支架自动卸载

反馈三级（按提示粒度递增，帮助程度递增）：
- 一级：只标出语法错误的位置；
- 二级：位置 + 错误类型（时态、主谓一致、冠词等）；
- 三级：位置 + 类型 + 语法规则讲解 + 通用对比例句（绝不给出学生句子的正确写法）。

支架卸载逻辑（对应最近发展区理论，Wood 等, 1976）：
- 学生某类错误持续改善 → 提示级别下调（三级→二级→一级，逐步撤除支架）；
- 学生某类错误反弹 → 提示级别上调（一级→二级→三级，重新加固支架）。
"""
import json
from config import (
    ERROR_LIB_PATH, SPEECH_LIB_PATH,
    SCAFFOLD_DOWN_FREQ_DROP, SCAFFOLD_DOWN_SELF_CORRECT,
    SCAFFOLD_UP_FREQ_RISE, SCAFFOLD_CONSECUTIVE,
)

# 外部接口未知错误类型的兜底模板
FALLBACK_ERROR = {
    "error_id": "grammar_other",
    "category": "语法",
    "sub_type": "其他语法问题",
    "grade_level": "通用",
    "typical_wrong": "",
    "contrast_example": "",
    "rule_note": "请对照已学语法规则自查该处表达。",
    "level1_template": "第{sentence_no}句可能有语法问题，请你再读一遍，找找哪里需要修改。",
    "level2_template": "第{sentence_no}句在「{category}」方面可能有问题，请你自己找出错误并改正。",
    "level3_template": "第{sentence_no}句可能涉及语法问题。规则是：{rule_note}。请你自己修改这句，我不直接给你答案。",
}


class FeedbackEngine:
    def __init__(self, error_lib_path: str = None, speech_lib_path: str = None):
        error_lib_path = error_lib_path or str(ERROR_LIB_PATH)
        speech_lib_path = speech_lib_path or str(SPEECH_LIB_PATH)
        with open(error_lib_path, encoding="utf-8") as f:
            self.error_lib = {e["error_id"]: e for e in json.load(f)["errors"]}
        with open(speech_lib_path, encoding="utf-8") as f:
            self.speech_lib = json.load(f)
        # 学生个人错误档案：student_id -> error_id -> {level, history:[...]}
        self.profiles = {}

    # ---------------------------------------------------------- 档案与等级
    def _ensure_profile(self, student_id: str, error_id: str):
        if student_id not in self.profiles:
            self.profiles[student_id] = {}
        if error_id not in self.profiles[student_id]:
            self.profiles[student_id][error_id] = {"level": 3, "history": []}

    def get_level(self, student_id: str, error_id: str) -> int:
        self._ensure_profile(student_id, error_id)
        return self.profiles[student_id][error_id]["level"]

    def _get_error_def(self, error_id: str) -> dict:
        return self.error_lib.get(error_id, FALLBACK_ERROR)

    # ---------------------------------------------------------- 反馈生成
    def build_feedback(self, hit, student_id: str) -> str:
        """根据错误命中与学生当前等级生成一条反馈。"""
        error = self._get_error_def(hit.error_id)
        level = self.get_level(student_id, hit.error_id)
        if level >= 3:
            template = error.get("level3_template", FALLBACK_ERROR["level3_template"])
        elif level == 2:
            template = error.get("level2_template", FALLBACK_ERROR["level2_template"])
        else:
            template = error.get("level1_template", FALLBACK_ERROR["level1_template"])
        rule_note = error.get("rule_note", "").rstrip("。. ")
        contrast_example = error.get("contrast_example", "").rstrip("。. ")
        return template.format(
            sentence_no=hit.sentence_no,
            category=error.get("category", "语法"),
            sub_type=error.get("sub_type", "语法问题"),
            rule_note=rule_note,
            contrast_example=contrast_example,
        )

    def build_feedback_batch(self, hits: list, student_id: str) -> list:
        """批量生成反馈（按句子顺序去重）。"""
        seen = set()
        feedbacks = []
        for hit in hits:
            key = (hit.error_id, hit.sentence_no)
            if key in seen:
                continue
            seen.add(key)
            feedbacks.append({
                "sentence_no": hit.sentence_no,
                "error_id": hit.error_id,
                "level": self.get_level(student_id, hit.error_id),
                "text": self.build_feedback(hit, student_id),
            })
        return feedbacks

    # ---------------------------------------------------------- 支架卸载
    def record_observation(self, student_id: str, error_id: str,
                           essay_no: int, error_count: int,
                           total_words: int, self_corrected: int) -> dict:
        """记录一篇作文中某类错误的观测结果，并触发支架等级自动调整。

        error_count   本次提交中该错误仍剩余的数量
        self_corrected 相对上一次提交，本次已自行修正的该错误数量
        自我修正率 = 已修正数 / (已修正数 + 剩余数)
        """
        self._ensure_profile(student_id, error_id)
        profile = self.profiles[student_id][error_id]
        freq_per100 = round(error_count / total_words * 100, 2) if total_words else 0.0
        total_original = error_count + self_corrected
        self_correct_rate = round(self_corrected / total_original, 2) if total_original else 0.0
        profile["history"].append({
            "essay_no": essay_no,
            "error_count": error_count,
            "total_words": total_words,
            "self_corrected": self_corrected,
            "freq_per100": freq_per100,
            "self_correct_rate": self_correct_rate,
        })
        adjustment = self._maybe_adjust(student_id, error_id)
        return {
            "error_id": error_id,
            "freq_per100": freq_per100,
            "self_correct_rate": self_correct_rate,
            "adjustment": adjustment,
        }

    def _maybe_adjust(self, student_id: str, error_id: str) -> dict:
        """检查最近连续作文记录，决定是否调整支架等级。"""
        profile = self.profiles[student_id][error_id]
        history = profile["history"]
        if len(history) < SCAFFOLD_CONSECUTIVE:
            return {"changed": False, "reason": "观测记录不足"}

        recent = history[-SCAFFOLD_CONSECUTIVE:]
        old = recent[0]
        new = recent[-1]
        drop_ratio = (old["freq_per100"] - new["freq_per100"]) / old["freq_per100"] if old["freq_per100"] else 0.0
        rise_ratio = (new["freq_per100"] - old["freq_per100"]) / old["freq_per100"] if old["freq_per100"] else 0.0

        old_level = profile["level"]
        new_level = old_level

        if drop_ratio >= SCAFFOLD_DOWN_FREQ_DROP and new["self_correct_rate"] >= SCAFFOLD_DOWN_SELF_CORRECT and old_level > 1:
            new_level = old_level - 1  # 卸载支架：减少提示
            reason = f"错误频次下降 {drop_ratio:.0%} 且自我修正率达 {new['self_correct_rate']:.0%}，卸载支架"
        elif rise_ratio >= SCAFFOLD_UP_FREQ_RISE and old_level < 3:
            new_level = old_level + 1  # 加固支架：增加提示
            reason = f"错误频次上升 {rise_ratio:.0%}，加固支架"
        else:
            return {"changed": False, "reason": "未达调整阈值", "level": old_level}

        profile["level"] = new_level
        return {"changed": True, "reason": reason,
                "old_level": old_level, "new_level": new_level}

    # ---------------------------------------------------------- 话术管控
    def is_blacklisted(self, text: str) -> bool:
        """检查输出是否命中禁用话术黑名单。"""
        for item in self.speech_lib.get("blacklist", []):
            if item["text"] in text:
                return True
        return False

    def get_refuse_speech(self, stage: str = "起草") -> str:
        """取拒绝代写引导话术（按写作阶段优先匹配）。"""
        pool = self.speech_lib.get("refuse_ghostwrite", [])
        staged = [s for s in pool if s.get("tags", {}).get("stage") == stage]
        candidates = staged or pool
        return candidates[0]["text"] if candidates else "这篇作文由你主笔，我们不代写。"

    def get_positive_feedback(self, student_revision: str) -> str:
        """取正向反馈话术，并填入学生具体修改内容。"""
        pool = self.speech_lib.get("positive_feedback", [])
        if not pool:
            return ""
        return pool[0]["text"].format(student_revision=student_revision)
