"""LLM 抽象层 + ReAct-lite 结构化动作决策（纯代码，可插拔）

架构定位：LLM 只在"苏格拉底式引导、原则性讲解、澄清提问"等受限场景参与；
语法反馈与代写拦截始终由符号规则/模板执行，LLM 不参与，从架构上杜绝直接给答案。

ReAct-lite 动作空间（LLM 只负责"选择动作+生成回复"，执行与校验由编排器完成）：
- ask_clarify            澄清学生意图/当前进度
- answer_rule            讲解一般性语法规则（不给学生句子的正确写法）
- give_scaffold          提供写作支架提示
- prompt_grammar_check   引导提交句子做语法检查
"""
import json
from abc import ABC, abstractmethod

import requests

from config import (
    LLM_PROVIDER, LLM_API_BASE, LLM_API_KEY, LLM_MODEL,
    LLM_TIMEOUT, LLM_MAX_TOKENS,
)

# 允许的 ReAct 动作空间
ALLOWED_ACTIONS = ["ask_clarify", "answer_rule", "give_scaffold", "prompt_grammar_check"]

# 约束大模型行为的系统提示词（护栏前置）
SOCRATIC_SYSTEM_PROMPT = (
    "你是面向初中生的苏格拉底式英语写作辅导智能体。你的唯一目标是引导学生"
    "自己思考、自己修改，而不是替学生完成写作。必须遵守：\n"
    "1. 绝不代写作文、绝不直接生成整篇或完整答案；\n"
    "2. 语法问题只提示位置和类型，不给出学生本人句子的正确写法；\n"
    "3. 可以讲解一般性语法规则并给出通用对比例句，但必须引导学生自己改；\n"
    "4. 正面反馈只针对学生的具体修改行为，不使用夸张形容词。"
)

# ReAct-lite 决策提示词
DECIDE_PROMPT = (
    "根据学生消息，从以下动作中选择一个并生成简短回复：\n"
    "ask_clarify：需要澄清学生意图或当前写作进度；\n"
    "answer_rule：学生询问一般性语法规则或原理，可讲解规则；\n"
    "give_scaffold：学生需要写作思路或支架提示；\n"
    "prompt_grammar_check：学生应该把拿不准的句子发来做语法检查。\n"
    "只输出 JSON，格式为 {\"action\": \"...\", \"reply\": \"...\"}。"
    "回复必须简短、引导式，绝不代写、不给出学生本人句子的正确写法。"
)


class BaseLLM(ABC):
    @abstractmethod
    def chat(self, system: str, user: str, json_mode: bool = False):
        """自由文本/JSON 生成。"""

    @abstractmethod
    def decide(self, user: str) -> dict:
        """ReAct-lite 结构化决策，返回 {"action": str, "reply": str}。"""


class MockLLM(BaseLLM):
    """离线兜底：确定性规则决策，保证无网络/无密钥时系统仍可用。"""

    def chat(self, system: str, user: str, json_mode: bool = False):
        if json_mode:
            return {}
        return self.decide(user)["reply"]

    def decide(self, user: str) -> dict:
        if any(k in user for k in ["为什么", "原理", "规则", "区别", "讲解"]):
            return {"action": "answer_rule",
                    "reply": "好问题。先说说你的理解：你觉得这个用法背后的规则可能是什么？我们可以一步步分析。"}
        if any(k in user for k in ["怎么写", "思路", "提纲", "开头", "结尾", "结构"]):
            return {"action": "give_scaffold",
                    "reply": "动笔前先想清楚：题目要求写什么？你打算分哪几点展开？先列要点再逐点展开。"}
        if any(k in user for k in ["对不对", "有错吗", "检查", "看看", "哪里错"]):
            return {"action": "prompt_grammar_check",
                    "reply": "把你拿不准的句子发给我，我只提示位置和类型，你自己改。"}
        return {"action": "ask_clarify",
                "reply": "先把你的想法或拿不准的句子发给我，我帮你做语法反馈，不直接给答案。"}


class OpenAICompatibleLLM(BaseLLM):
    def __init__(self, base_url: str = "", api_key: str = "", model: str = "",
                 timeout: int = None, max_tokens: int = None):
        self.base_url = (base_url or LLM_API_BASE).rstrip("/")
        self.api_key = api_key or LLM_API_KEY
        self.model = model or LLM_MODEL
        self.timeout = timeout or LLM_TIMEOUT
        self.max_tokens = max_tokens or LLM_MAX_TOKENS

    @property
    def available(self) -> bool:
        return bool(self.base_url and self.api_key and self.model)

    def _call(self, system: str, user: str, json_mode: bool = False):
        if not self.available:
            return None
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.3,
            "max_tokens": self.max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        try:
            resp = requests.post(url, headers=headers, json=payload,
                                 timeout=self.timeout)
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"]
        except Exception as e:  # noqa: BLE001
            print(f"[llm] 调用失败：{e}")
            return None

    def chat(self, system: str, user: str, json_mode: bool = False):
        content = self._call(system, user, json_mode)
        if content is None:
            return {} if json_mode else ""
        if json_mode:
            try:
                return json.loads(content)
            except json.JSONDecodeError:
                return {}
        return content

    def decide(self, user: str) -> dict:
        content = self._call(SOCRATIC_SYSTEM_PROMPT,
                             DECIDE_PROMPT + "\n学生消息：" + user,
                             json_mode=True)
        if not content:
            return {}
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            return {}
        action = data.get("action", "")
        reply = data.get("reply", "")
        if action not in ALLOWED_ACTIONS or not reply:
            return {}
        return {"action": action, "reply": reply}


def build_llm():
    """工厂：按配置返回 LLM 实例，未配置密钥时回退 MockLLM。"""
    if LLM_PROVIDER == "openai_compatible":
        llm = OpenAICompatibleLLM()
        if llm.available:
            return llm
    return MockLLM()
