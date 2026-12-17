"""护栏层：显式约束，保证教育原则与安全

三条硬约束：
1. 禁用话术黑名单过滤（表扬天赋、夸张表扬等，运行时强制过滤）；
2. 语法反馈强制走符号模板，LLM 不参与，杜绝直接给出正确答案；
3. LLM 输出结构校验（JSON 模式解析失败时由上层降级）。
"""
import json


class Guardrails:
    def __init__(self, feedback_engine=None):
        self.feedback_engine = feedback_engine
        # 禁用话术（与 knowledge/speech_library.json 的黑名单保持一致）
        self.blacklist = [
            "你真聪明", "你太棒了", "你是最优秀的", "简直完美",
            "你天生就是学英语的料",
        ]

    def filter_blacklist(self, text: str) -> str:
        """把命中黑名单的话术替换为中性提示（不输出禁止内容）。"""
        for phrase in self.blacklist:
            if phrase in text:
                text = text.replace(phrase, "")
        return text.strip()

    def validate_reply(self, reply: str, mode: str, context: dict = None) -> dict:
        """校验一条即将输出的回复。返回 {"ok": bool, "reason": str, "reply": str}。"""
        context = context or {}
        # 1. 空回复
        if not reply or not reply.strip():
            return {"ok": False, "reason": "空回复",
                    "reply": "我暂时无法回答，请稍后再试。"}
        # 2. 禁用话术过滤
        filtered = self.filter_blacklist(reply)
        if filtered != reply:
            return {"ok": True, "reason": "命中黑名单已过滤", "reply": filtered}
        # 3. 语法反馈模式：必须来自模板（架构层面由调用方保证，这里只做兜底标记）
        if mode == "grammar_feedback" and "我不直接给你答案" not in reply:
            # 模板反馈均含该声明；若缺失说明可能绕过模板，强制转人工
            return {"ok": False, "reason": "反馈未走模板",
                    "reply": "这条反馈我需要老师后台确认后回复。"}
        return {"ok": True, "reason": "", "reply": reply}

    @staticmethod
    def parse_json_or_empty(content: str) -> dict:
        """LLM JSON 输出解析，失败返回空 dict。"""
        try:
            return json.loads(content)
        except (json.JSONDecodeError, TypeError):
            return {}
