"""OpenAI-compatible LLM client with retry logic."""

import asyncio
from typing import List

from openai import AsyncOpenAI, APIStatusError, APITimeoutError, RateLimitError

from collector.base import HotTopic
from generator.prompts import TOPIC_SELECTION_PROMPT
from utils.config import LLMConfig


class LLMClient:
    def __init__(self, config: LLMConfig):
        self.config = config
        self.client = AsyncOpenAI(
            api_key=config.api_key,
            base_url=config.base_url,
        )

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        return await self._call_with_retry(messages, self.config.max_tokens)

    async def select_topic(self, topics: List[HotTopic]) -> HotTopic:
        if len(topics) == 1:
            return topics[0]

        lines = []
        for i, t in enumerate(topics, 1):
            lines.append(f"{i}. [{t.source}] {t.title} (热度:{t.heat_score:.0f})")
        prompt = TOPIC_SELECTION_PROMPT.format(topics="\n".join(lines))

        messages = [
            {"role": "user", "content": prompt},
        ]

        try:
            response = await self._call_with_retry(messages, max_tokens=100)
            selected_title = response.strip().strip('"').strip("'").strip("。")
        except Exception:
            print("[WARN] LLM 话题选择失败，使用热度最高的话题")
            return topics[0]

        # Match back to a topic object
        for t in topics:
            if t.title == selected_title:
                return t
            if selected_title in t.title or t.title in selected_title:
                return t

        return topics[0]

    async def _call_with_retry(self, messages: list, max_tokens: int, max_retries: int = 3) -> str:
        last_error = None
        for attempt in range(max_retries):
            try:
                response = await self.client.chat.completions.create(
                    model=self.config.model,
                    messages=messages,
                    temperature=self.config.temperature,
                    max_tokens=max_tokens,
                )
                return response.choices[0].message.content or ""
            except RateLimitError:
                if attempt == max_retries - 1:
                    raise
                wait = 2 ** attempt
                print(f"[LLM] 限流，{wait}秒后重试...")
                await asyncio.sleep(wait)
            except APITimeoutError:
                if attempt == max_retries - 1:
                    raise
                wait = 2 ** attempt
                print(f"[LLM] 超时，{wait}秒后重试...")
                await asyncio.sleep(wait)
            except APIStatusError as e:
                print(f"[LLM] API 错误: {e.status_code} - {e.message}")
                raise
            except Exception as e:
                last_error = e
                if attempt == max_retries - 1:
                    raise
                wait = 2 ** attempt
                print(f"[LLM] 错误: {e}，{wait}秒后重试...")
                await asyncio.sleep(wait)

        raise last_error or RuntimeError("LLM 调用失败")
