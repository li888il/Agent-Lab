import json
import os
from pathlib import Path

import openai
from dotenv import load_dotenv
from openai import OpenAI
from tools import TOOL_SCHEMAS
from tools import TOOLS
MAX_HISTORY = 10
BASE_DIR = Path(__file__).resolve().parent


load_dotenv()  # 自动去读同目录下的 .env 文件，把里面的变量塞进环境


# ================= 1. 本地工具函数 =================

#已搬走至tools.py


# ================= 2. 历史记忆函数 =================
def load_history():
    history_path = BASE_DIR / "history.json"
    if history_path.exists():
        try:
            with open(history_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except json.JSONDecodeError:
            return []
    return []

def save_history(history):
    history_path = BASE_DIR / "history.json"
    with open(history_path, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)

# ================= 3. Agent 核心类 =================
class Agent:
    def __init__(self):
        self.client = OpenAI(
            api_key=os.environ.get('DEEPSEEK_API_KEY'),
            base_url="https://api.deepseek.com"
        )

        self.system_prompt = """你是一个智能助手。你可以查询成绩、记笔记、清空记忆。
        需要时请调用工具；不需要时直接用中文回答。"""
        #更改工具调用格式，不再强制要求json字典，改为官方默认
        # 读历史
        self.history = load_history()

        # 关键修复：无论历史是否为空，都强制把 system 放到第一条
        # 防止旧 history.json 里残留旧 prompt，导致新 prompt 永远不生效
        if not self.history or self.history[0].get("role") != "system":
            self.history.insert(0, {"role": "system", "content": self.system_prompt})
        else:
            self.history[0] = {"role": "system", "content": self.system_prompt}

    def reply_react(self, user_text):
        global args, func
        self.history.append({"role": "user", "content": user_text})

        for step in range(3):

            # ① 调模型（stream=False）
            resp = self.client.chat.completions.create(
                model="deepseek-chat",
                messages=self.history,
                stream=False
            )
            text = resp.choices[0].message.content

            # ② 解析：是不是工具调用
            #    用 json.loads + data.get("tool")，解析失败就当普通回答
            try:
                data = json.loads(text)
                tool_name = data.get("tool")

            # ③ 不是工具 → 写进历史，yield text，return
                if tool_name not in TOOLS:

                    self.history.append({"role": "assistant", "content": text})
                    yield text
                    return
                # ④ 是工具 → 用 TOOLS 白名单执行 → 把结果 append 成
                #    {"role": "user", "content": f"[工具结果] {result}"}
                #    → 继续下一轮

                if tool_name in TOOLS:
                    func = TOOLS[tool_name]
                    args = {k: v for k, v in data.items() if k != "tool"}
                try:
                    result = func(**args)
                except Exception as e:
                    result = f"工具执行失败：{e}"

                    self.history.append({"role": "user", "content":f"[工具结果] {result}"})
                    continue


            except json.JSONDecodeError:
                self.history.append({"role": "assistant", "content": text})
                yield text
                return

            # ⑤ 走完 3 轮还在调工具
            yield "已达到最大步数（3），先基于现有信息回答。"

    def reply_tools(self, user_text):
        self.history.append({"role": "user", "content": user_text})

        for step in range(3):
            resp = self.client.chat.completions.create(
                model="deepseek-chat",
                messages=self.history,
                tools=TOOL_SCHEMAS,
            )
            msg = resp.choices[0].message

            # ① 模型不调工具 → 这就是最终答案，吐出去并结束
            if not msg.tool_calls:
                self.history.append(msg)
                yield msg.content
                return

            # ② 模型要调工具 → 记账 + 执行，然后回到循环开头再问一次
            self.history.append(msg)
            if msg.content:
                yield msg.content
            for tc in msg.tool_calls:
                func = TOOLS.get(tc.function.name)
                if func is None:
                    result = f"工具 {tc.function.name} 不存在"
                else:
                    args = json.loads(tc.function.arguments)
                    result = func(**args)
                self.history.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": str(result),
                })

        # ③ 三轮都在调工具
        yield "已达到最大步数（3）"

    def reply_stream(self, user_text):
        self.history.append({"role": "user", "content": user_text})

        for step in range(3):
            resp = self.client.chat.completions.create(
                model="deepseek-chat",
                messages=self.history,
                tools=TOOL_SCHEMAS,
                stream=True,  # ← 关键
            )

            acc = {}
            collected = ""
            for chunk in resp:
                delta = chunk.choices[0].delta

                if delta.content:
                    collected+= delta.content
                    yield delta.content  # 有字就吐

                if delta.tool_calls:
                    for tc in delta.tool_calls:
                        slot = acc.setdefault(tc.index, {"id": None, "name": None, "arguments": ""})
                        if tc.id:
                            slot["id"] = tc.id
                        if tc.function and tc.function.name:
                            slot["name"] = tc.function.name
                        if tc.function and tc.function.arguments:
                            slot["arguments"] += tc.function.arguments



            if not acc:
                self.history.append({"role": "assistant", "content": collected})  # add
                return

            self.history.append({
                "role": "assistant",
                "content": collected or None,
                "tool_calls": [
                    {
                        "id": s["id"],
                        "type": "function",
                        "function": {"name": s["name"], "arguments": s["arguments"]},
                    }
                    for s in acc.values()
                ],
            })


            for idx, slot in acc.items():
                func = TOOLS.get(slot["name"])
                args = json.loads(slot["arguments"])
                result = func(**args)
                self.history.append({
                    "role": "tool",
                    "tool_call_id": slot["id"],
                    "content": str(result),
                })

    def reply(self, user_text):
        # A. 用户消息入历史
        self.history.append({"role": "user", "content": user_text})

        #  这是今天新加的截断逻辑（5行代码）
        # 只保留最近的 5 轮对话（10条消息），防止历史无限膨胀
        if len(self.history) > MAX_HISTORY + 1:
            system_msg = self.history[0]
            recent_msgs = self.history[-MAX_HISTORY:]
            messages_to_send = [system_msg] + recent_msgs
        else:
            messages_to_send = self.history

        #  截断逻辑结束

        #测试截断，代替了原先展现message_to_send的详细内容
        #由于streamlit这句也就没用了罢
        print(f"[系统]已发送{len(messages_to_send)}")
        # B. 调模型
        try:
            response = self.client.chat.completions.create(
                model="deepseek-chat",
                messages=messages_to_send,
                stream=True
            )
            # 换成流式遍历
            ai_reply = ""
            print("Agent: ", end="", flush=True)
            for chunk in response:
                content = chunk.choices[0].delta.content
                if content:
                    ai_reply += content
                    print(content, end="", flush=True)
                    # 【10.30新增】判断一下：如果不是工具指令（不是以 { 开头），就把字流式发给网页
                    if not ai_reply.strip().startswith("{"):
                        yield content
            print()# 打印完换行


        # 网络断了的错误恢复
        #原先都为except Exception as e,未作划分
        #以下进行精确错位置定位升级
        except openai.AuthenticationError:
            print("[异常]: 鉴权失败，API Key 填错了！")
            self.history.pop()
            print("抱歉，系统配置有误，请联系管理员（Key错误）。")
            yield ("抱歉，系统配置有误，请联系管理员（Key错误）。")
            return
        except openai.RateLimitError:
            print("[异常]: 额度不足或请求频率过高。")
            self.history.pop()
            print("抱歉，AI 大脑今天太累了，请稍后再试（欠费/限流）。")
            yield ("抱歉，AI 大脑今天太累了，请稍后再试（欠费/限流）。")
            return
        except openai.APIConnectionError:
            print("[异常]: 网络断了。")
            self.history.pop()
            print("抱歉，网络连接失败，请检查您的网络。")
            yield ("抱歉，网络连接失败，请检查您的网络。")
            return
        except Exception as e:
            print(f"[未知错误]: {e}")
            self.history.pop()
            print("系统开小差了，请稍后再试。")
            yield ("系统开小差了，请稍后再试。")
            return
        # C. 路由：JSON 工具指令 or 普通聊天
        text = ai_reply.strip()# 去首尾空白，防解析失败
        is_tool_call = False  # 打个标记，默认是普通聊天
        # 注意写在读取json文件的上面，否则在下面tool与对话判断中被跳过
        try:
            data = json.loads(text)

            # 1. 先看大模型要用哪个工具
            tool_name = data.get("tool")

            # 2. 如果这个工具在我们的注册表里
            if tool_name in TOOLS:
                is_tool_call = True  # 确定是调工具，标记翻转
                func = TOOLS[tool_name]
                try:
                    # 剔除 tool 字段，剩下的参数作为 kwargs 解包传入
                    args = {k: v for k, v in data.items() if k != "tool"}
                    result = func(**args)

                    # 特殊处理 clear_history 的内存重置
                    if tool_name == "clear_history":
                        self.history = [{"role": "system", "content": self.system_prompt}]

                    final_answer = f"\n\n[系统提示] {result}"



                except (KeyError, TypeError) as e:
                    # 【核心升级】同时捕获 KeyError (字典缺键) 和 TypeError (参数类型/数量不对)
                    # 【反馈型·不抹】请求已发、user 有效，不 pop；
                    # 只把失败原因留给 D 步写成 assistant，给模型下轮修正的依据
                    print(f"[工具参数异常]: {e}")
                    final_answer = f"工具执行失败：大模型输出的参数不匹配 ({e})"

                except Exception as e:
                    # 兜底其他未知异常（比如网络断了、硬件没开机）
                    print(f"[工具执行异常]: {e}")
                    final_answer = f"工具执行失败：大模型漏掉了必要的参数 {e}"
            # 模型瞎编了个不存在的工具名（幻觉），也是json格式，需要else兜住
            else:
                final_answer = ai_reply

        except json.JSONDecodeError:
            final_answer = ai_reply
        # D. 回复入历史 + 落盘
        self.history.append({"role": "assistant", "content": final_answer})
        save_history(self.history)
        print(final_answer)
        if is_tool_call:
            # 如果是工具，前面没流式吐过，这里把工具执行结果吐给网页
            yield final_answer
        # 如果是普通聊天，前面在 for 循环里已经吐完了，这里什么都不做，防止网页显示两遍！

# ================= 4. 启动 =================
if __name__ == "__main__":
    agent = Agent()
    print("Agent 已启动（输入 exit 退出）。")

    while True:
        user_input = input("你: ")
        if user_input == "exit":
            break
        try:
            reply = agent.reply(user_input)
            print()
        except Exception as e:
            print(f"[报错]: {e}\n")
