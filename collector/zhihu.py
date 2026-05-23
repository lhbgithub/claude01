"""Zhihu hot list collector."""

import re
from typing import List

import httpx

from collector.base import BaseCollector, HotTopic, normalize_log


class ZhihuCollector(BaseCollector):
    source_name = "zhihu"
    URL = "https://api.zhihu.com/topstory/hot-list"

    async def fetch(self) -> List[HotTopic]:
        async with httpx.AsyncClient(timeout=10) as client:
            try:
                resp = await client.get(
                    self.URL,
                    headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
                    },
                )
                if resp.status_code != 200:
                    print(f"[WARN] 知乎热榜 请求失败: HTTP {resp.status_code}")
                    return []

                data = resp.json()
                items = data.get("data", [])
                if not items:
                    print("[WARN] 知乎热榜 返回空数据")
                    return []

                return [self._parse(item) for item in items[:20]]

            except httpx.TimeoutException:
                print("[WARN] 知乎热榜 请求超时")
                return []
            except Exception as e:
                print(f"[WARN] 知乎热榜 解析失败: {e}")
                return []

    def _parse(self, item: dict) -> HotTopic:
        target = item.get("target", {})
        title = target.get("title", "")
        url = target.get("url", "")
        if url:
            url = f"https://www.zhihu.com/question/{target.get('id', '')}"
        detail_text = target.get("detail_text", item.get("detail_text", ""))
        raw_heat = self._parse_heat(detail_text)
        heat_score = normalize_log(raw_heat, 10_000_000)
        excerpt = target.get("excerpt", "")
        return HotTopic(
            title=title,
            url=url,
            heat_score=round(heat_score, 1),
            description=excerpt,
            source="知乎热榜",
        )

    @staticmethod
    def _parse_heat(detail_text: str) -> float:
        if not detail_text:
            return 50_000
        match = re.search(r"([\d.]+)\s*(亿|万)?", detail_text)
        if not match:
            return 50_000
        num = float(match.group(1))
        unit = match.group(2)
        if unit == "亿":
            num *= 100_000_000
        elif unit == "万":
            num *= 10_000
        return num
