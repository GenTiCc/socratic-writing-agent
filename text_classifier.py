"""文本分类模型层：TF-IDF + 逻辑回归（多分类）

定位：神经（统计学习）组件，与符号规则层构成混合架构。
- 意图识别引擎在规则歧义时调用本模型兜底；
- 行为编码器将本模型概率与规则特征得分融合。

设计要点：
1. 中文短文本用 char_wb 字符 n-gram（1~3）做特征，适配中英混输的学生提问；
2. 模型与向量化器用 joblib 持久化到 data/models/；
3. 未训练时返回 None，由上层优雅降级为纯规则。
"""
import json
from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from config import (
    MODEL_DIR, VECTORIZER_PATH, BEHAVIOR_MODEL_PATH,
)

# 三类交互行为标签（对齐 Liu 等, 2026）
LABELS = ["transactional_delegation", "scaffolding_use", "socratic_inquiry"]

# 行为标签中文名（用于报告与展示）
LABEL_CN = {
    "transactional_delegation": "事务性委托",
    "scaffolding_use": "工具取向的脚手架使用",
    "socratic_inquiry": "苏格拉底式探究",
}


class TextClassifier:
    """TF-IDF + LogisticRegression 三分类器（可训练、可加载、可概率预测）。"""

    def __init__(self, vectorizer_path: str = None, model_path: str = None):
        self.vectorizer_path = str(vectorizer_path or VECTORIZER_PATH)
        self.model_path = str(model_path or BEHAVIOR_MODEL_PATH)
        self.vectorizer: TfidfVectorizer = None
        self.model: LogisticRegression = None
        self.loaded = self.load()

    # ---------------------------------------------------------- 持久化
    def load(self) -> bool:
        try:
            self.vectorizer = joblib.load(self.vectorizer_path)
            self.model = joblib.load(self.model_path)
            return True
        except Exception:
            self.vectorizer = None
            self.model = None
            return False

    def save(self) -> None:
        Path(self.vectorizer_path).parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.vectorizer, self.vectorizer_path)
        joblib.dump(self.model, self.model_path)

    # ---------------------------------------------------------- 训练
    def train(self, data_path: str, save: bool = True) -> dict:
        """data_path: JSON 列表，每项 {"text": str, "label": str}。"""
        with open(data_path, encoding="utf-8") as f:
            data = json.load(f)
        texts = [d["text"] for d in data]
        labels = [d["label"] for d in data]

        self.vectorizer = TfidfVectorizer(
            analyzer="char_wb", ngram_range=(1, 3),
            sublinear_tf=True, max_features=5000,
        )
        X = self.vectorizer.fit_transform(texts)
        # 多分类，L2 正则，class_weight 平衡小样本类别
        self.model = LogisticRegression(
            max_iter=2000, C=2.0, solver="lbfgs",
            class_weight="balanced",
        )
        self.model.fit(X, labels)
        self.loaded = True
        if save:
            self.save()
        return self.evaluate(texts, labels)

    # ---------------------------------------------------------- 评估
    def evaluate(self, texts: list, labels: list) -> dict:
        from sklearn.metrics import (
            accuracy_score, classification_report, confusion_matrix,
        )
        pred = self.model.predict(self.vectorizer.transform(texts))
        return {
            "accuracy": round(accuracy_score(labels, pred), 4),
            "classification_report": classification_report(
                labels, pred, labels=LABELS, zero_division=0),
            "confusion_matrix": confusion_matrix(
                labels, pred, labels=LABELS).tolist(),
        }

    # ---------------------------------------------------------- 推理
    def predict_proba(self, text: str) -> dict:
        """返回 {"label": proba, ...}；未加载模型返回 None。"""
        if not self.loaded or self.model is None:
            return None
        X = self.vectorizer.transform([text])
        proba = self.model.predict_proba(X)[0]
        classes = self.model.classes_
        return {cls: float(p) for cls, p in zip(classes, proba)}

    def predict(self, text: str):
        """返回 (label, confidence)；未加载模型返回 (None, 0)。"""
        proba = self.predict_proba(text)
        if not proba:
            return None, 0.0
        label = max(proba, key=proba.get)
        return label, proba[label]
