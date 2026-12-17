"""苏格拉底式英语写作智能体 · Web 服务（纯代码部署）

运行：python webapp.py
然后浏览器打开 http://127.0.0.1:8000

接口：
    POST /api/session          新建会话 {student_id, essay_topic?, stage?} -> {session_id}
    POST /api/chat             对话 {session_id, message} -> {reply, meta}
    GET  /api/review           查看待人工复核队列
    POST /api/export           导出研究数据 CSV -> {files}
"""
import json

from flask import Flask, request, jsonify

from config import WEB_HOST, WEB_PORT
from orchestrator import SocraticAgent

app = Flask(__name__)
agent = SocraticAgent()

LABEL_CN = {
    "transactional_delegation": "事务性委托",
    "scaffolding_use": "工具取向脚手架",
    "socratic_inquiry": "苏格拉底式探究",
    "ambiguous": "待定",
}

HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>苏格拉底式英语写作智能体</title>
<style>
body { font-family: 'Microsoft YaHei', sans-serif; margin: 0; background: #f5f6fa; }
header { background: #2f3b52; color: #fff; padding: 16px 24px; }
header h1 { margin: 0; font-size: 20px; }
.container { max-width: 860px; margin: 20px auto; padding: 0 16px; }
.bar { display: flex; gap: 8px; margin-bottom: 12px; }
.bar input, .bar button { padding: 10px 12px; border-radius: 6px; border: 1px solid #d0d4dd; }
.bar input { flex: 1; }
.bar button { background: #2f3b52; color: #fff; border: none; cursor: pointer; }
#chat { background: #fff; border-radius: 8px; padding: 16px; min-height: 420px; }
.msg { margin-bottom: 12px; max-width: 80%; }
.msg.student { margin-left: auto; text-align: right; }
.msg.student .bubble { background: #dce7ff; }
.msg.agent .bubble { background: #eef1f6; }
.bubble { display: inline-block; padding: 10px 14px; border-radius: 10px; white-space: pre-wrap; text-align: left; }
.meta { font-size: 12px; color: #8a93a6; margin-top: 4px; }
.tag { display: inline-block; background: #e8ecf4; color: #4a5468; padding: 2px 8px; border-radius: 10px; font-size: 12px; margin-right: 6px; }
.inputbox { display: flex; gap: 8px; margin-top: 12px; }
.inputbox textarea { flex: 1; padding: 10px; border-radius: 6px; border: 1px solid #d0d4dd; resize: vertical; min-height: 60px; font-family: inherit; }
.inputbox button { padding: 0 20px; background: #2f3b52; color: #fff; border: none; border-radius: 6px; cursor: pointer; }
</style>
</head>
<body>
<header><h1>苏格拉底式英语写作智能体</h1></header>
<div class="container">
  <div class="bar">
    <input id="sid" placeholder="学生匿名编号，如 S001" value="S001">
    <input id="topic" placeholder="作文题目（可选）" value="My Daily Life">
    <button onclick="newSession()">新建会话</button>
  </div>
  <div id="chat"></div>
  <div class="inputbox">
    <textarea id="msg" placeholder="输入学生消息，如：帮我写一篇作文 / He go to school every day."></textarea>
    <button onclick="send()">发送</button>
  </div>
</div>
<script>
let sessionId = null;
function addMsg(role, text, tags) {
  const c = document.getElementById('chat');
  const d = document.createElement('div');
  d.className = 'msg ' + role;
  const b = document.createElement('div');
  b.className = 'bubble';
  b.textContent = text;
  d.appendChild(b);
  if (tags) {
    const m = document.createElement('div');
    m.className = 'meta';
    m.innerHTML = tags.map(t => '<span class="tag">' + t + '</span>').join('');
    d.appendChild(m);
  }
  c.appendChild(d);
  c.scrollTop = c.scrollHeight;
}
async function newSession() {
  const sid = document.getElementById('sid').value.trim();
  const topic = document.getElementById('topic').value.trim();
  const r = await fetch('/api/session', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({student_id:sid, essay_topic:topic})});
  const j = await r.json();
  sessionId = j.session_id;
  document.getElementById('chat').innerHTML = '';
  addMsg('agent', '会话已创建（' + sessionId + '）。请开始写作，我会引导你自己思考、自己修改。');
}
async function send() {
  if (!sessionId) { alert('请先新建会话'); return; }
  const msg = document.getElementById('msg').value.trim();
  if (!msg) return;
  addMsg('student', msg);
  document.getElementById('msg').value = '';
  const r = await fetch('/api/chat', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({session_id:sessionId, message:msg})});
  const j = await r.json();
  const tags = [];
  if (j.meta && j.meta.behavior && j.meta.behavior.label) tags.push(j.meta.behavior.label);
  if (j.meta && j.meta.action) tags.push(j.meta.action);
  addMsg('agent', j.reply, tags);
}
</script>
</body>
</html>"""


@app.get("/")
def index():
    return HTML


@app.post("/api/session")
def create_session():
    data = request.get_json(force=True, silent=True) or {}
    student_id = data.get("student_id", "S001")
    essay_topic = data.get("essay_topic", "")
    stage = data.get("stage", "构思")
    session_id = agent.start_session(student_id, essay_topic, stage)
    return jsonify({"session_id": session_id, "student_id": student_id})


@app.post("/api/chat")
def chat():
    data = request.get_json(force=True, silent=True) or {}
    session_id = data.get("session_id")
    message = data.get("message", "")
    if not session_id or not message:
        return jsonify({"error": "缺少 session_id 或 message"}), 400
    result = agent.handle_message(session_id, message)
    meta = result.get("meta", {})
    behavior = meta.get("behavior") or {}
    return jsonify({
        "reply": result["reply"],
        "meta": {
            "action": meta.get("action"),
            "intent": meta.get("intent", {}).get("intent"),
            "behavior": LABEL_CN.get(behavior.get("label", ""), behavior.get("label")),
            "behavior_confidence": behavior.get("confidence"),
        },
    })


@app.get("/api/review")
def review():
    return jsonify({"queue": agent.review_queue()})


@app.post("/api/export")
def export():
    files = agent.export()
    return jsonify({"files": files})


if __name__ == "__main__":
    app.run(host=WEB_HOST, port=WEB_PORT, debug=False, use_reloader=False)
