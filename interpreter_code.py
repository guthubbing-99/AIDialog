import os
import sys
from prompt_sandbox import PromptSandbox
from openai import OpenAI
import json

client = OpenAI(
    api_key=os.environ.get('TOKEN_PLAN_API_KEY'),
    base_url="https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
)

interpreter_tool = {
    "type": "function",
    "function": {
        "name": "execute_python_code",
        "description": """
执行AI生成的python代码。
适用场景：
- 任何需要动态执行代码的场景；
注意：
- 代码在沙箱中执行，有30s超时限制；
- 可以访问标准库和常用的第三方库（比如requests, pandas 等）；
- 临时目录路径通过 SANDBOX_TMPDIR 变量提供
""",
        "parameters": {
            "type": "object",
            "properties": {
                "code": {
                    "type": "string",
                    "description": "要执行的 Python 代码"
                }
            }
        }
    }
}

tools = [interpreter_tool]

SYSTEM_PROMPT = """
你是一个强大的AI Agent，具备Code Interpreter能力。
当用户提出需要计算，数据操作，文件处理等任务时，你可以：
1.编写python代码来完成任务；
2.执行execute_python_code具体的代码；
3.根据执行结果继续推理或者返回最终答案。

重要规则：
- 你必须输出完整的可执行的代码
- 如果需要输出结果，使用 print() 函数
- 如果需要写文件，使用 SANDBOX_TMPDIR 变量获取临时目录路径
- 代码执行后，根据 stdout/stderr 判断是否成功
- 如果执行失败，分析错误原因并修正代码重试

"""

class InterpreterCode:
    def __init__(self):
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        self.sandbox = PromptSandbox(timeout=30)

    def execute(self, message: str) -> str:
        self.messages.append({"role": "user", "content": message})
        max_round = 5
        for round in range(max_round):
            response = client.chat.completions.create(
                model="qwen3.6-flash",
                messages=self.messages,
                tools=tools,
                tool_choice="auto",
                stream=False
            )
            aiassistant_message = response.choices[0].message
            print(f"aiassistant_message{aiassistant_message}")
            if not aiassistant_message.tool_calls:
                self.messages.append({"role": "assistant", "content": aiassistant_message.content})
                return aiassistant_message.content
            for tool in aiassistant_message.tool_calls:
                tool_message = {
                    "role": "assistant",
                    "content": aiassistant_message.content,
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments
                            }
                        }
                        for tc in aiassistant_message.tool_calls
                    ]
                }
                self.messages.append(tool_message)
                if tool.function.name == "execute_python_code":
                    try:
                        print(f"toolFunction{tool.function}")
                        args = json.loads(tool.function.arguments)
                        code = args.get("code", "")
                    except json.JSONDecodeError:
                        code = tool.function.arguments
                    result = self.sandbox.execute(code)
                    if result["success"]:
                        tool_output = f"执行成功\n\n输出：\n{result['stdout']}"
                    else:
                        tool_output = f"执行失败\n\n错误类型：{result['error_type']}\n错误信息：\n{result['stderr']}"
                    print(f"\n工具返回：{tool_output[:200]}...")
                    self.messages.append({
                        "role": "tool",
                        "tool_call_id": tool.id,
                        "content": tool_output
                    })

        return "达到最大推理轮数，任务未完成"


if __name__ == "__main__":
    agent = InterpreterCode()

    while True:
        try:
            user_input = input("\n你：").strip()
            if user_input.lower() in ["exit","quit"]:
                print("再见")
                break
            if not user_input:
                continue
            response = agent.execute(message=user_input)
            print(f"response:{response}")
        except KeyboardInterrupt:
            print("\n\n再见！")
            break
        except Exception as e:
            print(f"\n发生错误：{e}")
