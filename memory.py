"""会话记忆：写作阶段状态机、上下文窗口、作文跟踪、人工复核队列

写作阶段状态机：构思 → 起草 → 修改（循环），每个阶段对应不同的支架话术。
"""
from config import CONTEXT_WINDOW


class ConversationMemory:
    def __init__(self):
        self.sessions = {}  # session_id -> dict
        self.review_queue = []  # 待人工复核的会话轮次

    def create_session(self, session_id: str, student_id: str,
                       essay_topic: str = "", stage: str = "构思") -> None:
        self.sessions[session_id] = {
            "session_id": session_id,
            "student_id": student_id,
            "essay_topic": essay_topic,
            "stage": stage,
            "turn_no": 0,
            "recent_student_turns": [],
            "last_errors": None,      # {error_id: count}
            "last_text": "",
            "last_word_count": 0,
            "essay_no": 0,
            "feedback_round": 0,      # 已完成的反馈轮次
        }

    def get(self, session_id: str) -> dict:
        return self.sessions[session_id]

    def append_student_turn(self, session_id: str, text: str) -> None:
        sess = self.sessions[session_id]
        sess["turn_no"] += 1
        sess["recent_student_turns"].append(text)
        sess["recent_student_turns"] = sess["recent_student_turns"][-CONTEXT_WINDOW:]

    def recent_turns(self, session_id: str, n: int = None) -> list:
        turns = self.sessions[session_id]["recent_student_turns"]
        n = n or CONTEXT_WINDOW
        return turns[-n:]

    def advance_stage(self, session_id: str, new_stage: str) -> str:
        """推进写作阶段状态机，返回新阶段。"""
        order = {"构思": 0, "起草": 1, "修改": 2}
        cur = self.sessions[session_id]["stage"]
        # 只允许顺序前进或循环回到修改
        if order.get(new_stage, 0) >= order.get(cur, 0):
            self.sessions[session_id]["stage"] = new_stage
        return self.sessions[session_id]["stage"]

    def record_essay(self, session_id: str, error_counts: dict,
                     word_count: int) -> None:
        sess = self.sessions[session_id]
        sess["essay_no"] += 1
        sess["last_errors"] = dict(error_counts)
        sess["last_word_count"] = word_count
        sess["feedback_round"] += 1
        if sess["essay_no"] == 1:
            sess["stage"] = "起草"
        else:
            sess["stage"] = "修改"

    def enqueue_review(self, session_id: str, turn_no: int, text: str,
                       reason: str) -> None:
        self.review_queue.append({
            "session_id": session_id, "turn_no": turn_no,
            "text": text, "reason": reason,
        })

    def pop_review(self) -> dict:
        return self.review_queue.pop(0) if self.review_queue else None
