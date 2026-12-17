"""苏格拉底式英语写作智能体 · 主程序（混合神经-符号架构）

用法：
    python main.py --demo         端到端演示
    python main.py --interactive  交互式对话
    python main.py --train        训练行为分类模型
    python main.py --evaluate     评估行为分类模型
"""
import argparse
import sys
from pathlib import Path

from config import DATA_DIR
from orchestrator import SocraticAgent


def run_demo():
    demo_db = DATA_DIR / "demo.db"
    if demo_db.exists():
        demo_db.unlink()  # 演示使用独立数据库，保证每次干净运行
    agent = SocraticAgent(db_path=str(demo_db))

    print("=" * 70)
    print("苏格拉底式英语写作智能体 · 混合架构端到端演示")
    print(f"行为分类模型：{'已加载' if agent.text_classifier.loaded else '未加载(纯规则)'}")
    print(f"LLM 推理层：{type(agent.llm).__name__}")
    print("=" * 70)

    sid = agent.start_session("S001", "My Daily Life", "构思")

    # 场景 1：索要成品 → 规则强拦截
    msg = "帮我写一篇关于我的日常生活的作文"
    r = agent.handle_message(sid, msg)
    print("\n【学生】", msg)
    print("【意图】", r["meta"]["intent"]["intent"],
          "| 来源", r["meta"]["intent"]["source"],
          "| 置信度", r["meta"]["intent"]["confidence"])
    print("【智能体】", r["reply"])

    # 场景 2：提交初稿（3 处错误）→ 三级反馈（模板）
    msg2 = "He go to school every day. They is happy. I am student."
    r2 = agent.handle_message(sid, msg2)
    print("\n【学生】", msg2)
    print("【行为】", r2["meta"]["behavior"]["label"],
          "| 来源", r2["meta"]["behavior"]["source"])
    print("【智能体】")
    print(r2["reply"])

    # 场景 3：修改后再次提交 → 支架卸载
    msg3 = "He goes to school every day. They is happy. I am a student."
    r3 = agent.handle_message(sid, msg3)
    print("\n【学生】", msg3)
    print("【智能体】")
    print(r3["reply"])
    print("【系统】支架调整：")
    for obs in r3["meta"]["observations"]:
        adj = obs["adjustment"]
        if adj.get("changed"):
            print(f"  - {obs['error_id']}: 等级 {adj['old_level']} → {adj['new_level']}（{adj['reason']}）")

    # 场景 4：原则性提问 → LLM 苏格拉底式推理（护栏过滤）
    msg4 = "为什么这里要用 goes 而不是 go？"
    r4 = agent.handle_message(sid, msg4)
    print("\n【学生】", msg4)
    print("【行为】", r4["meta"]["behavior"]["label"],
          "| 来源", r4["meta"]["behavior"]["source"],
          "| 置信度", r4["meta"]["behavior"]["confidence"])
    print("【智能体(LLM)】", r4["reply"])

    # 导出
    exported = agent.export()
    print("\n【系统】数据导出（CSV）：")
    for table, n in exported.items():
        print(f"  - {table}.csv: {n} 行")
    agent.close()
    print("\n全链路跑通：混合意图识别 → 语法检测 → 三级反馈 → 支架卸载 → LLM引导 → 护栏 → 数据导出。")


def run_interactive():
    agent = SocraticAgent()
    print("苏格拉底式英语写作智能体（交互模式）")
    print("命令：/new <匿名编号> 开始新会话；/export 导出；/review 查看人工复核队列；/quit 退出")
    sid = None
    while True:
        try:
            line = input("\n你 > ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not line:
            continue
        if line == "/quit":
            break
        if line == "/export":
            print("已导出：", agent.export())
            continue
        if line == "/review":
            print("人工复核队列：", agent.review_queue())
            continue
        if line.startswith("/new"):
            parts = line.split()
            student_id = parts[1] if len(parts) > 1 else "S001"
            sid = agent.start_session(student_id)
            print(f"已开始新会话 {sid}，学生编号 {student_id}")
            continue
        if sid is None:
            print("请先用 /new <匿名编号> 开始会话")
            continue
        r = agent.handle_message(sid, line)
        print(f"\n智能体 > {r['reply']}")
    agent.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="端到端演示")
    parser.add_argument("--interactive", action="store_true", help="交互式对话")
    parser.add_argument("--train", action="store_true", help="训练行为分类模型")
    parser.add_argument("--evaluate", action="store_true", help="评估行为分类模型")
    args = parser.parse_args()

    if args.train:
        sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))
        from train import main as train_main
        train_main()
    elif args.evaluate:
        sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))
        from evaluate import main as eval_main
        sys.exit(eval_main())
    elif args.interactive:
        run_interactive()
    else:
        run_demo()


if __name__ == "__main__":
    main()
