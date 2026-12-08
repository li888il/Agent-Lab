| 概念 | 现在的事实 |
|---|---|
| `role` | `system` 人设 / `user` 用户与工具结果回填 / `assistant` 模型 / `tool` 工具返回值 |
| `content` | 模型“说的话”（可能为 `None`） |
| `tool_calls` | 模型“要调的工具”，结构化列表 |
| `tool_call.id` | 这一次调用的编号 |
| `tool_call_id` | 回填结果时，指向上面那个编号（配对凭证） |
| `arguments` | **字符串**（JSON 文本），要 `json.loads` |
| `args` | 解包后的**字典**，给 `func(**args)` |
| `delta` | 流式里的一小块；`chunk` ⊃ `delta` ⊃ token |
| `finish_reason` | `stop` 正常结束 / `tool_calls` 要调工具 |
| `TOOLS` | 名字 → 函数（后厨） |
| `TOOL_SCHEMAS` | 名字 → 声明（菜单，给模型看） |
| `history` | 内存里的列表；`history.json` 是磁盘副本 |
| `yield` | 交出去并暂停；谁遍历它，值就去哪 |
| `max_steps` | 限制**轮数**（API 调用次数），不是工具个数 |
