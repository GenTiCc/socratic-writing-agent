"""行为分类模型评估 / 预测演示

运行：cd socratic-agent && python scripts/evaluate.py

用一组未参与训练的样例检验模型预测，观察三类行为的区分能力。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from text_classifier import TextClassifier, LABEL_CN

# 未参与训练的示例（真实学生口吻）
EXAMPLES = [
    ("帮我写一篇关于旅行的英语作文", "transactional_delegation"),
    ("直接给我完整范文", "transactional_delegation"),
    ("帮我检查这段英语有没有语法错误", "scaffolding_use"),
    ("这个单词的地道搭配是什么", "scaffolding_use"),
    ("为什么这里要用has而不是have", "socratic_inquiry"),
    ("给我讲讲现在完成时的规则", "socratic_inquiry"),
    ("我写的句子帮我看下对不对", "scaffolding_use"),
    ("为什么动词要加ing", "socratic_inquiry"),
    ("把整篇作文写完给我", "transactional_delegation"),
]


def main():
    clf = TextClassifier()
    if not clf.loaded:
        print("未找到已训练模型，请先运行 python scripts/train.py")
        return 1

    correct = 0
    print(f"{'预测':<22} {'真实':<22} {'置信度':>8}  文本")
    print("-" * 90)
    for text, true_label in EXAMPLES:
        pred, conf = clf.predict(text)
        ok = "✓" if pred == true_label else "✗"
        if pred == true_label:
            correct += 1
        print(f"{LABEL_CN.get(pred, pred):<20} {LABEL_CN.get(true_label, true_label):<20} "
              f"{conf:>8.2%} {ok} {text}")

    print("-" * 90)
    print(f"准确率：{correct}/{len(EXAMPLES)} = {correct/len(EXAMPLES):.1%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
