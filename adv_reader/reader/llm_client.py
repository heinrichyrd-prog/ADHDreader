from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class LLMError(RuntimeError):
    pass


@dataclass
class LLMConfig:
    base_url: str
    api_key: str
    model: str
    temperature: float = 0.4
    max_tokens: int = 6000
    timeout: int = 120
    enable_llm: bool = True

    @classmethod
    def load(cls, path: Path) -> "LLMConfig":
        if not path.exists():
            raise LLMError(f"找不到 LLM 配置文件：{path}")
        payload = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            base_url=str(payload.get("base_url", "https://api.openai.com/v1")).rstrip("/"),
            api_key=str(payload.get("api_key", "")),
            model=str(payload.get("model", "")),
            temperature=float(payload.get("temperature", 0.4)),
            max_tokens=int(payload.get("max_tokens", 6000)),
            timeout=int(payload.get("timeout", 120)),
            enable_llm=bool(payload.get("enable_llm", True)),
        )

    def validate_for_generation(self) -> None:
        if not self.enable_llm:
            raise LLMError("LLM 已在配置中关闭。可以预览解析结果，但不能生成完整 ADV 剧本。")
        if not self.api_key:
            raise LLMError("缺少 LLM API Key。请在 config/llm_config.json 中配置 api_key。")
        if not self.model:
            raise LLMError("缺少 LLM model。请在 config/llm_config.json 中配置 model。")


class OpenAICompatibleClient:
    def __init__(self, config: LLMConfig) -> None:
        self.config = config

    def _call_api(self, messages: list[dict[str, str]], response_format: dict | None = None) -> str:
        self.config.validate_for_generation()
        endpoint = f"{self.config.base_url}/chat/completions"
        body_dict: dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
        }
        if response_format:
            body_dict["response_format"] = response_format
        body = json.dumps(body_dict).encode("utf-8")
        request = urllib.request.Request(
            endpoint,
            data=body,
            method="POST",
            headers={
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.config.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise LLMError(f"LLM 请求失败或超时：{exc}") from exc
        except json.JSONDecodeError as exc:
            raise LLMError("LLM 返回内容不是 JSON。") from exc
        try:
            return str(payload["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("LLM 返回内容格式异常。") from exc

    def generate_json(self, messages: list[dict[str, str]]) -> dict[str, Any]:
        content = self._call_api(messages, response_format={"type": "json_object"})
        try:
            return json.loads(content)
        except json.JSONDecodeError as exc:
            raise LLMError("LLM 返回 JSON schema 不符合要求。") from exc

    def chat(self, messages: list[dict[str, str]], max_tokens: int = 512) -> str:
        """Plain-text chat, used for character-voice Q&A."""
        saved = self.config.max_tokens
        self.config.max_tokens = max_tokens
        try:
            return self._call_api(messages)
        finally:
            self.config.max_tokens = saved
