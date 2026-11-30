
import subprocess
import sys
import json
from openai import OpenAI
import os
from mcp_skills import SKILL_TRAVEL_PROMPT
from sandbox import Sandbox
import re

client = OpenAI(
    api_key=os.environ.get('TOKEN_PLAN_API_KEY'),
    base_url="https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
)

class SimpleMCPClient:
    def __init__(self, server_cmd):
        self.progress = subprocess.Popen(
            server_cmd,
            stdout=subprocess.PIPE,
            stdin=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )
        self.req_id = 0
        self.sandbox = Sandbox()

    def route_task(self, content: str) -> str:
        travel_words = ["取消行程", "行程取消","去旅游"]
        if any(keyword in content for keyword in travel_words):
            print("识别到复杂任务，触发mcp_skills")
            return "SKILL_TRAVLE"
        else:
            print("简单任务，直接用ReAct")
            return "REACT_DEFAULT"

    def get_tool_call(self, aiassistant_message: str, tools_schema: list) -> dict:
        prompt = f"""
        你是一个强大的AI Agent，根据用户的输入提取出tool工具调用的方法和参数。
        你必须先输出一个JSON格式：
        {{
            "tool_name": "get_weather",
            "arguments": {{"location": "杭州"}},
        }},
        用户的输入：
        {aiassistant_message}
        输出的tool_name必须等于下方 name 字段，禁止修改字符：
        {tools_schema}
        """
        messages = []
        messages.append({"role": "user", "content": prompt})
        response = client.chat.completions.create(
            model="qwen3.6-flash",
            messages=messages,
            stream=False
        )
        response_message = response.choices[0].message.content.strip()
        if response_message.startswith("```"):
            response_message = re.sub(
            r"^```(json)?|```$", "", response_message, flags=re.MULTILINE
            ).strip()
        try:
            json_response = json.loads(response_message)
            if isinstance(json_response, dict):
                print(f"json_response:{json_response}")
                return json_response
            else:
                print(f"JSON转换失败：{json_response}")
                return {}
        except Exception as e:
                print(f"JSON解析失败：{e}")
                return {}


    # def parse_tool_call(self, aiassistant_message: str):
    #     action = None
    #     if "" in aiassistant_message:
    #         match = re.search(r"(.*?)", aiassistant_message, re.DOTALL)
    #         if match:
    #             json_str = match.group(1).strip()
    #             try:
    #                 action = json.loads(json_str)
    #             except json.JSONDecodeError:
    #                 pass
    #     print(f"action{action}");
    #     if action is None and aiassistant_message.startswith("{"):
    #         try:
    #             action = json.loads(aiassistant_message)
    #         except json.JSONDecodeError:
    #             pass
    #     if action is None:
    #         m = re.search(r"```json\s*(.*?)\s*```", aiassistant_message, re.DOTALL)
    #         print(f"m{m}")
    #         if m:
    #             try:
    #                 action = json.loads(m.group(1))
    #             except json.JSONDecodeError:
    #                 pass
    #     if action:
    #         name = action.get("name") or action.get("tool_name") or action.get("tool")
    #         tool_args = action.get("arguments") or action.get("parameters") or {}
    #         print(f"name,{name}, tool_args,{tool_args}")
    #         if name == "get_weather" and "city" in tool_args and "location" not in tool_args:
    #             tool_args["location"] = tool_args.pop("city")
                
    #         return name, tool_args
    #     return None, None

    def send_request(self, method, params=None):
        # 发送 JSON-RPC 请求并获取响应
        self.req_id += 1
        request = {"jsonrpc": "2.0", "id": self.req_id, "method": method, "params": params or {}}
        # 写入Server的stdin
        self.progress.stdin.write(json.dumps(request) + "\n")
        self.progress.stdin.flush()
        # 从Server的stdout中读结果
        response_result = self.progress.stdout.readline()
        return json.loads(response_result)

    def send_notifications(self, method, params=None):
        request = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        self.progress.stdin.write(json.dumps(request) + "\n")
        self.progress.stdin.flush()

    def run(self, content: str):
        if not hasattr(self, "tools_schema"):
            initialize = self.send_request("initialize")
            print(f"初始化结果：{initialize}")

            self.send_notifications("notifications/initialized")

            tools_list = self.send_request("tools/list")
            print(f"工具列表：{tools_list}")
            tools_schema = tools_list["result"]["tools"]

        route_task = self.route_task(content)
        if route_task == "REACT_DEFAULT":
            prompt = """你是一个超级 AI Agent，采用 ReAct 模式解决问题。
            需要调用工具时，只输出 JSON：{"tool_name": "工具名", "arguments": {"参数名": "参数值"}}
            任务完成时，直接输出最终的自然语言回复。"""
        else:
            prompt = SKILL_TRAVEL_PROMPT
        messages = []
        messages.append({"role":"system", "content": prompt})
        messages.append({"role": "user", "content": content})
        max_rounds = 10
        for round_num in range(max_rounds):
            response = client.chat.completions.create(
                model="qwen3.6-flash",
                messages=messages,
                stream=False
            )
            aiassistant_message = response.choices[0].message.content.strip()
            print(f"aiassistant_message{aiassistant_message}")
            tools_schema = tools_list["result"]["tools"]
            tool_result = self.get_tool_call(aiassistant_message, tools_schema)
            tool_name = tool_result.get("tool_name")
            tool_params = tool_result.get("arguments")
            if tool_name is None:
                print(f"\n✅ 任务完成，最终回复: {aiassistant_message}")
                return aiassistant_message
            isContinue, tips = self.sandbox.valid_tool(tool_name, tool_params)
            if not isContinue:
                messages.append({"role":"assistant", "content": aiassistant_message})
                messages.append({"role":"user", "content": f"系统提示:{tips}，请调整你的操作"})
                continue
            tools_call = self.send_request("tools/call", {
                "name": tool_name,
                "arguments": tool_params
            })
            print(f"工具结果：{tools_call}")
            if "result" in tools_call:
                text = tools_call["result"]["content"][0]["text"]
            else:
                text = tools_call["error"].get('message')
            messages.append({"role":"assistant", "content": aiassistant_message})
            messages.append({"role":"user", "content": text})
        return "达到最大循环次数，任务未能完成。"

if __name__ == "__main__":
    cli = SimpleMCPClient([sys.executable, "fast_mcp_server.py"])
    try:
        while True:
            user_input = input("\n你")
            if user_input.lower() in ['exit', 'quit']:
                break
            else:
                cli.run(user_input)
    finally:
        cli.progress.terminate()