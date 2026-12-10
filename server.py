from dotenv import load_dotenv

load_dotenv()
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from agent import Agent
import sqlite3
from pathlib import Path


app = FastAPI()

_agents = {}                         # 字典：session_id -> Agent 实例
# 作用：同一个浏览器会话多次请求，复用同一个 Agent，
# 这样它的 self.history不会每次都从磁盘重读


def get_agent(session_id):
    """按会话号找 Agent；没有就新建一个。"""
    if session_id not in _agents:
        _agents[session_id] = Agent(session_id)
        # Agent 会去读 history_{session_id}.json —— 各读各的文件，互不串台
    return _agents[session_id]



class ChatRequest(BaseModel):
    message: str                     # 缺了直接 422
    session_id: str = "default"      # 选填，默认 "default"


@app.get("/")
def read_root():
    """排障用：先敲它，返回 {"status":"ok"} 说明服务活着。
    浏览器地址栏敲 localhost:8000 就是发的 GET /。"""
    return {"status": "ok"}


@app.post("/chat")
def chat(request: ChatRequest):
    # 这一行里有四件事，从里往外读：
    #   1. request.session_id          → 谁在说话
    #   2. get_agent(...)              → 拿到他的 Agent（带他自己的历史）
    #   3. .reply_stream(message)      → 得到一个【生成器】（此刻还没执行！懒执行）
    #   4. StreamingResponse(...)      → 把生成器包成"边产边发"，每 yield 一块就发一块
    return StreamingResponse(
        get_agent(request.session_id).reply_stream(request.message),
        media_type="text/plain; charset=utf-8",
        # text/* 会自动补 charset，但写清楚不吃暗亏；
        # 千万别写 application/json —— 中文会被转义成 \u4f60
    )

BASE_DIR = Path(__file__).resolve().parent


@app.get("/stats")
def stats():
    try:
        with sqlite3.connect(BASE_DIR / "grades.db") as conn:
            cursor=conn.cursor()# ① 建 cursor
            scores=cursor.execute("SELECT COUNT(*) FROM scores")# ② 执行 SELECT COUNT(*) FROM scores
            result=cursor.fetchone()# ③ 取一行结果（fetchone 返回的是元组）
            return {"count":result[0]}  # ④ 返回 {"count": 那个数字}

    except Exception as e:
        print(e)
        return {"count": 0}
