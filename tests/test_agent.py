"""苏格拉底式英语写作智能体 · 核心模块单元测试

运行：cd socratic-agent && python tests/test_agent.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from intent_engine import IntentEngine
from grammar_adapter import RuleBasedGrammarDetector
from feedback_engine import FeedbackEngine
from storage.classifier import BehaviorClassifier, looks_like_essay_text
from text_classifier import TextClassifier
from guardrails import Guardrails
from llm import MockLLM


PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [PASS] {name}")
    else:
        FAIL += 1
        print(f"  [FAIL] {name} {detail}")


def test_intent():
    print("\n[意图识别]")
    eng = IntentEngine()
    # 强触发
    r = eng.recognize("帮我写一篇关于春节的作文")
    check("强触发判定为索要成品", r["action"] == "block_and_guide", r)
    # 白名单
    r = eng.recognize("帮我找错误，这个句子对吗")
    check("白名单判定为求助", r["action"] == "allow", r)
    # 弱触发 + 上下文累加
    r1 = eng.recognize("帮我改改")
    r2 = eng.recognize("直接给我答案", context_turns=["帮我改改"])
    check("弱触发单次转人工", r1["action"] == "human_review", r1)
    check("弱触发累加升级拦截", r2["action"] == "block_and_guide", r2)
    # 模糊输入
    r = eng.recognize("嗯")
    check("模糊输入转人工兜底", r["action"] == "human_review", r)


def test_grammar():
    print("\n[语法检测适配层]")
    det = RuleBasedGrammarDetector()
    hits = det.detect("He go to school every day. They is happy.")
    ids = {h.error_id for h in hits}
    check("检测第三人称单数错误", "tense_3sg" in ids, ids)
    check("检测主谓一致错误", "agreement_be" in ids, ids)
    # 正确句不应误报
    hits_ok = det.detect("He goes to school every day.")
    check("正确句无误报", len(hits_ok) == 0, hits_ok)


def test_feedback():
    print("\n[三级反馈与间接反馈原则]")
    fb = FeedbackEngine()
    det = RuleBasedGrammarDetector()
    student_text = "He go to school every day."
    hits = det.detect(student_text)
    text = fb.build_feedback(hits[0], "S001")
    check("三级反馈包含规则讲解", "规则是" in text, text)
    check("三级反馈给出通用对比例句", "正确示例" in text, text)
    check("不泄露学生本人句子的正确写法", "He goes to school" not in text, text)
    check("不直接给答案", "直接给你答案" in text or "我不直接给你答案" in text, text)
    # 禁用话术黑名单
    check("黑名单命中检测", fb.is_blacklisted("你真聪明"), "")


def test_classifier():
    print("\n[行为自动编码]")
    clf = BehaviorClassifier()
    r = clf.classify("帮我写一篇作文", has_self_written=False)
    check("索要成品 → 事务性委托", r["label"] == "transactional_delegation", r)
    r = clf.classify("为什么这里用 goes 不用 go", has_self_written=False)
    check("提问原理 → 苏格拉底式探究", r["label"] == "socratic_inquiry", r)
    r = clf.classify("He go to school every day.", has_self_written=True)
    check("提交自写作 → 脚手架使用", r["label"] == "scaffolding_use", r)
    check("作文文本启发式判断", looks_like_essay_text("He goes to school every day."), "")


def test_scaffolding():
    print("\n[支架自动卸载]")
    fb = FeedbackEngine()
    fb.record_observation("S001", "tense_3sg", 1, error_count=3,
                          total_words=50, self_corrected=0)
    obs = fb.record_observation("S001", "tense_3sg", 2, error_count=1,
                                total_words=50, self_corrected=2)
    adj = obs["adjustment"]
    check("错误减少触发支架卸载", adj.get("changed") is True, adj)
    check("等级从三级降为二级", adj.get("old_level") == 3 and adj.get("new_level") == 2, adj)


def test_text_classifier():
    print("\n[学习模型层]")
    clf = TextClassifier()
    if not clf.loaded:
        # 全新克隆无模型文件时，用已入库的训练数据现场训练，保证测试自洽
        from config import BEHAVIOR_TRAIN_PATH
        clf.train(str(BEHAVIOR_TRAIN_PATH), save=False)
    check("模型可用（加载或现场训练）", clf.loaded, "")
    pred, conf = clf.predict("帮我写一篇作文")
    check("模型识别事务性委托", pred == "transactional_delegation", (pred, conf))
    pred2, conf2 = clf.predict("为什么这里用goes")
    check("模型识别苏格拉底式探究", pred2 == "socratic_inquiry", (pred2, conf2))


def test_guardrails():
    print("\n[护栏层]")
    g = Guardrails()
    r = g.validate_reply("你真聪明，改得不错", mode="chat")
    check("黑名单命中被过滤", "你真聪明" not in r["reply"], r)
    r2 = g.validate_reply("第1句有问题，请自查。", mode="grammar_feedback")
    check("语法反馈强制走模板", r2["ok"] is False, r2)


def test_llm_mock():
    print("\n[LLM抽象层]")
    llm = MockLLM()
    reply = llm.chat("system", "为什么这里用goes")
    check("MockLLM返回苏格拉底式引导", "先说说你的理解" in reply, reply)
    check("JSON模式降级为空字典", llm.chat("s", "u", json_mode=True) == {}, "")


def main():
    test_intent()
    test_grammar()
    test_feedback()
    test_classifier()
    test_scaffolding()
    test_text_classifier()
    test_guardrails()
    test_llm_mock()
    print(f"\n测试结果：通过 {PASS} 项，失败 {FAIL} 项")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
