# 接续卡
## 当前主线
v2.1 收尾：测试对齐 + 拆前端直连 grades.db
## 常用命令
uvicorn server:app --reload --port 8000
streamlit run app.py
张三数学多少分
## 上次做到哪
流式中文已跑通；正在把 decode_utf8_chunks 拆成独立文件并自己重写
11/26：闭卷重写成功（5分钟）；pytest 2 passed；对照实验已验证会变红
下一步：11/28 对齐 test_app.py
 app.py 里没有 status_code 检查（只有一处用到 res）。从来没检查过“这水管接出来的是不是错误信息”。
11/27：test_app.py 假通过已解决；mock requests.post 覆盖聊天链路；对照实验确认会红
11/30：/stats 打通（前端直连 sqlite3 已移除）；踩坑：conn.cursor 少括号 → 'builtin_function_or_method' object has no attribute 'execute'
提问 → 模型决策 → 要不要调工具？
   ├ 要 → 执行 → 结果塞回 → 回到决策
   └ 不要 → 输出答案
12/02 设计完成：ReAct = 模型决策 → 工具 → 结果(role=user) → 回决策
退出：解析不出 tool_name；保险丝：for step in range(3)
坑：工具执行要 try/except，白名单 in TOOLS 要保留
12/03：reply_react() 跑通（非流式）。张三数学 → 模型看到 95 后自己组织答案；闲聊不误触发。
踩坑：先执行后判断 → 工具跑两次 + 闲聊被吞；except 抓不住 JSONDecodeError
下一步：① server.py 改调 reply_react ② 流式接回来（这轮牺牲了 stream）
12/06：reply_tools 跑通（官方 tools 协议，多轮循环，role=tool 回传）
坑：①忘 append user ②无循环导致空输出 ③tc/result 泄漏到 for 外
下一步：write_note 的 schema + 多工具串联测试（"记完笔记再查成绩"）
12/06：v2.2 Layer2 完成。官方 tools 协议，多工具串联跑通，网页已接入
下一步：Layer3 —— 流式 + 循环共存（stream=True 时 tool_calls 是分片的）
12/07：reply_stream 命令行跑通（流式+循环共存，67 分正常输出）。
卡点：网页端 ChunkedEncodingError: Response ended prematurely
      → 下一步：看 uvicorn 终端 traceback，八成是 tool 剧本或 json.loads("")
下一步：修网页端 + try/except 包住生成器
12/08：v2.2.0 完成。流式 + ReAct 循环 + 官方 tools，网页连测三次稳定。
坑：if not acc 缺 return → 写出 tool_calls:[] → 下次请求 400（空列表≠没这个字段）
12/09：删掉 reply/reply_react/reply_tools，只留 reply_stream；MODEL/MAX_STEPS 进 .env
坑：①load_dotenv 必须在读 os.environ 之前 ②for 不能遍历 int，要 range(MAX_STEPS)
下一步：会话隔离（agent 全局单例 + history.json 单文件 → 按 session 分文件）
12/10 wip：会话隔离
已完成：Agent(session_id) + history_{sid}.json + server 按 id 取 Agent
卡点：history 没落盘（怀疑 reply_stream 里没调 save_history）；app.py 还没传 session_id
下次三件事：
  1) Select-String -Path agent.py -Pattern "save_history"   ← 有没有调用点
  2) reply_stream 两个出口都补 save_history(self.history, self.history_path)
  3) app.py: st.session_state.sid = uuid4().hex[:8]，塞进 payload
