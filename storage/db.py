"""实验数据管理：SQLite 结构化存储 + 脱敏 + CSV 导出

核心表：
- sessions       会话主表（会话级整体统计）
- turns          轮次明细表（每轮对话、意图、行为标签、反馈）
- error_profiles 学生个人错误档案表（按学生+错误类型的纵向统计）
- essays         作文成绩表（人工评分 + 语法错误指标）

隐私合规：全程使用匿名学生编号，不存储真实姓名；身份信息与研究数据物理分离；
日志中的邮箱、手机号等个人信息实时脱敏。
"""
import csv
import re
import sqlite3
from pathlib import Path
from config import DB_PATH


def desensitize(text: str, name_set: set = None) -> str:
    """实时脱敏：邮箱、手机号、真实姓名（如提供）替换为占位符。"""
    if not text:
        return text
    text = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[EMAIL]", text)
    text = re.sub(r"(?<!\d)1[3-9]\d{9}(?!\d)", "[PHONE]", text)
    for name in (name_set or set()):
        if name:
            text = text.replace(name, "[NAME]")
    return text


class Database:
    def __init__(self, db_path: str = None):
        self.db_path = str(db_path or DB_PATH)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        # check_same_thread=False：允许 Flask 多线程请求复用同一连接（单进程低并发场景）
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        cur = self.conn.cursor()
        cur.executescript("""
        CREATE TABLE IF NOT EXISTS sessions (
            session_id TEXT PRIMARY KEY,
            student_id TEXT NOT NULL,
            essay_topic TEXT,
            writing_stage TEXT,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS turns (
            turn_id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            turn_no INTEGER NOT NULL,
            role TEXT NOT NULL,
            content TEXT,
            intent TEXT,
            intent_confidence REAL,
            behavior_label TEXT,
            behavior_confidence REAL,
            error_ids TEXT,
            feedback_level TEXT,
            timestamp TEXT
        );
        CREATE TABLE IF NOT EXISTS error_profiles (
            student_id TEXT NOT NULL,
            error_id TEXT NOT NULL,
            error_category TEXT,
            essay_no INTEGER NOT NULL,
            error_count INTEGER,
            total_words INTEGER,
            self_corrected INTEGER,
            level INTEGER,
            updated_at TEXT,
            PRIMARY KEY (student_id, error_id, essay_no)
        );
        CREATE TABLE IF NOT EXISTS essays (
            essay_id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT NOT NULL,
            essay_topic TEXT,
            essay_text TEXT,
            total_words INTEGER,
            error_count INTEGER,
            error_free_t_units REAL,
            score REAL,
            submitted_at TEXT
        );
        """)
        self.conn.commit()

    # ---------------------------------------------------------- 会话
    def create_session(self, session_id: str, student_id: str,
                       essay_topic: str = "", writing_stage: str = "",
                       created_at: str = "") -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO sessions VALUES (?,?,?,?,?)",
            (session_id, student_id, essay_topic, writing_stage, created_at),
        )
        self.conn.commit()

    # ---------------------------------------------------------- 轮次
    def add_turn(self, session_id: str, turn_no: int, role: str, content: str,
                 intent: str = "", intent_confidence: float = None,
                 behavior_label: str = "", behavior_confidence: float = None,
                 error_ids: list = None, feedback_level: str = "",
                 timestamp: str = "") -> int:
        cur = self.conn.execute(
            """INSERT INTO turns
               (session_id, turn_no, role, content, intent, intent_confidence,
                behavior_label, behavior_confidence, error_ids, feedback_level, timestamp)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (session_id, turn_no, role, content, intent, intent_confidence,
             behavior_label, behavior_confidence,
             ",".join(error_ids) if error_ids else "",
             feedback_level, timestamp),
        )
        self.conn.commit()
        return cur.lastrowid

    # ---------------------------------------------------------- 错误档案
    def upsert_error_profile(self, student_id: str, error_id: str,
                             error_category: str, essay_no: int,
                             error_count: int, total_words: int,
                             self_corrected: int, level: int,
                             updated_at: str = "") -> None:
        self.conn.execute(
            """INSERT OR REPLACE INTO error_profiles VALUES (?,?,?,?,?,?,?,?,?)""",
            (student_id, error_id, error_category, essay_no, error_count,
             total_words, self_corrected, level, updated_at),
        )
        self.conn.commit()

    # ---------------------------------------------------------- 作文
    def add_essay(self, student_id: str, essay_topic: str, essay_text: str,
                  total_words: int, error_count: int,
                  error_free_t_units: float = None, score: float = None,
                  submitted_at: str = "") -> int:
        cur = self.conn.execute(
            """INSERT INTO essays
               (student_id, essay_topic, essay_text, total_words, error_count,
                error_free_t_units, score, submitted_at)
               VALUES (?,?,?,?,?,?,?,?)""",
            (student_id, essay_topic, essay_text, total_words, error_count,
             error_free_t_units, score, submitted_at),
        )
        self.conn.commit()
        return cur.lastrowid

    # ---------------------------------------------------------- 导出
    def export_table_csv(self, table: str, out_path: str) -> int:
        cur = self.conn.execute(f"SELECT * FROM {table}")
        rows = cur.fetchall()
        if not rows:
            Path(out_path).write_text("", encoding="utf-8-sig")
            return 0
        columns = [d[0] for d in cur.description]
        with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(columns)
            for row in rows:
                writer.writerow([row[c] for c in columns])
        return len(rows)

    def export_all(self, out_dir: str) -> dict:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        result = {}
        for table in ["sessions", "turns", "error_profiles", "essays"]:
            p = out_dir / f"{table}.csv"
            result[table] = self.export_table_csv(table, str(p))
        return result

    def close(self):
        self.conn.close()
