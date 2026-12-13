import os
from typing import Dict, Any
import tempfile
import subprocess

class PromptSandbox:
    def __init__(self, timeout: int = 40, max_size: int = 10000):
        self.timeout = timeout
        self.max_size = max_size

    def execute(self, code: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="sandbox_") as tempDict:
            # 写入代码文件
            script_path = os.path.join(tempDict, "script.py")
            # 如果有上下文需要注入
            since = self.inject(code, context, tempDict=tempDict)
            with open(script_path, "w", encoding="utf-8") as f:
                f.write(since)
            try:
                progress = subprocess.run(
                    ["python3", script_path],
                    text=True,
                    capture_output=True,
                    timeout=self.timeout,
                    cwd=tempDict, # 工作目录限制在Docker下
                    env=self.build_env()
                )
                print(f"script_path:{script_path}, progress:{progress}")
                stdout = progress.stdout[:self.max_size]
                stderr = progress.stderr[:self.max_size]
                print(f"stdout{stdout}, stderr:{stderr}")
                return {
                    "success": progress.returncode == 0,
                    "stdout": stdout,
                    "stderr": stderr,
                    "returncode": progress.returncode,
                    "error_type": None if progress.returncode == 0 else self._classify_error(stderr)
                }
            except subprocess.TimeoutExpired:
                return {
                    "success": False,
                    "stdout": "",
                    "stderr": f"执行超时（{self.timeout}秒）",
                    "returncode": -1,
                    "error_type": "TIMEOUT"
                }
            except Exception as e:
                return {
                    "success": False,
                    "stdout": "",
                    "stderr": str(e),
                    "returncode": -1,
                    "error_type": "SYSTEM_ERROR"
                }

    def inject(self, code: str, context: Dict[str, Any], tempDict: str) -> str:
        since = f"""
import os
import sys
sandbox_dir = "{tempDict}"
os.chdir(sandbox_dir)
SANDBOX_TMPDIR=sandbox_dir
"""
        if context is not None:
            for (key, value) in context.items():
                since += f"{key}={repr(value)}\n"
        import textwrap
        since += textwrap.dedent(code)
        return since

    def build_env(self)-> Dict[str, str]:
        safe_env = {
            "PATH": "/usr/bin:/bin:/usr/local/bin", # 最小化path
            "PYTHONPATH": "", # 清空 PYTHONPATH，防止加载外部模块
            "HOME": os.path.expanduser("~") # 保留HOME，某些库需要
        }
        return safe_env

        
    def _classify_error(self, stderr: str) -> str:
        """
        分类错误类型，帮助 AI 理解失败原因
        """
        if "ModuleNotFoundError" in stderr:
            return "MODULE_NOT_FOUND"
        elif "SyntaxError" in stderr:
            return "SYNTAX_ERROR"
        elif "PermissionError" in stderr:
            return "PERMISSION_ERROR"
        elif "FileNotFoundError" in stderr:
            return "FILE_NOT_FOUND"
        elif "KeyError" in stderr:
            return "KEY_ERROR"
        elif "IndexError" in stderr:
            return "INDEX_ERROR"
        elif "TypeError" in stderr:
            return "TYPE_ERROR"
        elif "ValueError" in stderr:
            return "VALUE_ERROR"
        else:
            return "UNKNOWN_ERROR"

if __name__ == "__main__":
    sandbox = PromptSandbox(timeout=10)
    code = """
    print(f"用户名字: {user_name}")
    print(f"临时目录: {SANDBOX_TMPDIR}")
    with open("output.txt", "w") as f:
        f.write("Hello from sandbox!")
    print("文件已写入")
"""
    result = sandbox.execute(code, context={"user_name":"小明"})
    print(f"result:{result}")