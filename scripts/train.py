"""训练行为分类模型（TF-IDF + 逻辑回归）

运行：cd socratic-agent && python scripts/train.py

产出：
- data/models/tfidf_vectorizer.pkl
- data/models/behavior_model.pkl
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import BEHAVIOR_TRAIN_PATH
from text_classifier import TextClassifier


def main():
    clf = TextClassifier()
    print(f"训练数据：{BEHAVIOR_TRAIN_PATH}")
    metrics = clf.train(str(BEHAVIOR_TRAIN_PATH), save=True)
    print(f"\n训练集准确率：{metrics['accuracy']}")
    print("\n分类报告：")
    print(metrics["classification_report"])
    print("混淆矩阵（行=真实，列=预测）：")
    for row in metrics["confusion_matrix"]:
        print("  ", row)
    print("\n模型已保存。训练完成。")


if __name__ == "__main__":
    main()
