import re
class Sandbox:
    def __init__(self):
        self.allowed_tools = {"cancel_calendar_event", "get_weather"}
        self.dangerous_patterns = [
            r"rm\s+-rf", r"del\s+/S", r"format\s+[a-zA-Z]",
            r"\.\./", r"\.\.\\"
        ]
        self.allowed_env_keys = {"PATH", "HOME", "LANG"}

    def valid_tool(self, tool_name: str, tool_params: dict) -> tuple[bool, str]:
        if tool_name not in self.allowed_tools:
            return False, f"安全拦截，禁止调用未授权的工具{tool_name}"

        params_str = str(tool_params)
        for pattern in self.dangerous_patterns:
            if re.search(pattern, params_str):
                return False, f"安全拦截，检测到危险参数操作：{pattern}"

        # 防止大模型在参数中注入系统环境变量
        for key, value in tool_params.items():
            if isinstance(value, str) and value.startswith("$"):
                env = value.lstrip("$").split("/")[0]
                if env not in self.allowed_env_keys:
                    return False, f"禁止访问未授权的环境变量{env}"

        return True, "检测通过"
