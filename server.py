from dotenv import load_dotenv

load_dotenv()
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from agent import Agent
import sqlite3
from pathlib import Path


app = FastAPI()
agent = Agent() # 初始化你的Agent

class ChatRequest(BaseModel):
    message: str

@app.get("/")
def read_root():
    return {"status": "ok"}
    #健康检查

@app.post("/chat")
def chat(request: ChatRequest):
    # 直接返回流式生成器

    return StreamingResponse(agent.reply_stream(request.message), media_type="text/plain")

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
