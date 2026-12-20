"""
LLM API 客户端
支持标准 OpenAI 兼容接口（DeepSeek / 通义千问 / 硅基流动 / Gemini 等）
"""

import json
import re
import time
import os
import requests
from typing import Optional


class LLMClient:
    """LLM API 客户端 - 支持环境变量自定义地址与模型"""

    # 默认使用 DeepSeek 官方接口，可通过 Secrets 中的 LLM_API_URL 和 LLM_MODEL 自由切换
    DEFAULT_API_URL = "https://api.deepseek.com/v1/chat/completions"
    DEFAULT_MODELS = ["deepseek-chat"]

    # 重试配置
    MAX_RETRIES = 3
    RETRY_DELAY = 5  # 秒

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_url: Optional[str] = None,
        models: Optional[list[str]] = None,
        max_retries: int = MAX_RETRIES,
        retry_delay: int = RETRY_DELAY
    ):
        self.api_key = (api_key or os.environ.get("LLM_API_KEY") or "").strip()
        self.api_url = (api_url or os.environ.get("LLM_API_URL") or self.DEFAULT_API_URL).strip()

        if models:
            self.models = models
        else:
            env_model = (os.environ.get("LLM_MODEL") or "").strip()
            if env_model:
                # 支持逗号分隔多个备选模型
                self.models = [m.strip() for m in env_model.split(",") if m.strip()]
            else:
                self.models = self.DEFAULT_MODELS

        self.max_retries = max_retries
        self.retry_delay = retry_delay

        if not self.api_key:
            raise ValueError("LLM_API_KEY 未设置")

    def chat(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.4,
        max_tokens: int = 4096,
        verbose: bool = False
    ) -> str:
        """发送聊天请求（带重试）"""
        if verbose:
            print("\n" + "=" * 70)
            print("🧠 发送给 LLM 的 Prompt")
            print("=" * 70)
            if system_prompt:
                print(f"[System Prompt]\n{system_prompt}\n")
            print(f"[User Prompt]\n{prompt}")
            print("=" * 70 + "\n")

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        total_attempts = 0
        model_index = 0

        while total_attempts < self.max_retries:
            current_model = self.models[model_index % len(self.models)]
            total_attempts += 1

            print(f"  🤖 尝试 {total_attempts}/{self.max_retries}: {current_model} ({self.api_url})")

            try:
                response = requests.post(
                    self.api_url,
                    headers=headers,
                    json={
                        "model": current_model,
                        "messages": messages,
                        "temperature": temperature,
                        "max_tokens": max_tokens
                    },
                    timeout=120
                )

                if response.status_code == 200:
                    result = response.json()
                    content = result.get("choices", [{}])[0].get("message", {}).get("content", "")
                    if content:
                        print(f"  ✅ {current_model} 成功")
                        return content

                error_msg = f"HTTP {response.status_code}"
                try:
                    error_data = response.json()
                    error_msg = error_data.get("error", {}).get("message", error_msg)
                except Exception:
                    pass

                print(f"  ⚠️ {current_model} 失败: {error_msg}")

            except requests.exceptions.Timeout:
                print(f"  ⚠️ {current_model} 超时")
            except requests.exceptions.RequestException as e:
                print(f"  ⚠️ {current_model} 网络错误: {e}")
            except Exception as e:
                print(f"  ⚠️ {current_model} 异常: {e}")

            model_index += 1

            if total_attempts < self.max_retries:
                print(f"  ⏳ 等待 {self.retry_delay} 秒后重试...")
                time.sleep(self.retry_delay)

        raise Exception(f"所有模型均失败，共尝试 {total_attempts} 次")

    def chat_json(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.4
    ) -> dict:
        """发送聊天请求并解析 JSON 响应"""
        response = self.chat(prompt, system_prompt, temperature)

        try:
            return json.loads(response)
        except json.JSONDecodeError:
            pass

        json_match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', response)
        if json_match:
            try:
                return json.loads(json_match.group(1))
            except json.JSONDecodeError:
                pass

        json_match = re.search(r'\{[\s\S]*\}', response)
        if json_match:
            try:
                return json.loads(json_match.group(0))
            except json.JSONDecodeError:
                pass

        raise ValueError(f"无法解析 JSON 响应: {response[:500]}")


if __name__ == "__main__":
    client = LLMClient()
    response = client.chat("你好，请简短回复")
    print(f"响应: {response}")
