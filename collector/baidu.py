"""Baidu hot search collector (via third-party aggregation APIs)."""

from typing import List

import httpx

from collector.base import BaseCollector, HotTopic, normalize_log


class BaiduCollector(BaseCollector):
    source_name = "baidu"

    # Multiple fallback endpoints for resilience
    URLS = [
        "https://api.aa1.cn/api/api-baidu-top.php",
        "https://api.vvhan.com/api/hotlist/baidu",
    ]

    async def fetch(self) -> List[HotTopic]:
        async with httpx.AsyncClient(timeout=10) as client:
            for url in self.URLS:
                try:
                    resp = await client.get(url)
                    if resp.status_code != 200:
                        continue

                    data = resp.json()
                    topics = self._parse(data)
                    if topics:
                        return topics

                except (httpx.TimeoutException, Exception):
                    continue

            print("[WARN] 百度热搜 所有接口均请求失败")
            return []

    def _parse(self, data: dict) -> List[HotTopic]:
        items = []
        if isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            # Try common key names
            items = data.get("data") or data.get("result") or data.get("list") or []

        if not items:
            return []

        # Try to get the max heat value for normalization
        raw_heats = []
        for item in items:
            if not isinstance(item, dict):
                continue
            raw = self._get_heat(item)
            if raw:
                raw_heats.append(raw)

        max_raw = max(raw_heats) if raw_heats else 1

        results = []
        for item in items:
            if not isinstance(item, dict):
                continue
            title = item.get("title") or item.get("word") or item.get("name") or ""
            if not title:
                continue

            url = item.get("url") or item.get("link") or ""
            raw_heat = self._get_heat(item)
            heat_score = int(raw_heat / max_raw * 100) if max_raw > 0 else 50

            results.append(HotTopic(
                title=title,
                url=url,
                heat_score=float(min(100, max(1, heat_score))),
                description=item.get("desc") or item.get("description", ""),
                source="百度热搜",
            ))

        return results[:20]

    @staticmethod
    def _get_heat(item: dict) -> int:
        raw = (
            item.get("heat_score")
            or item.get("heat")
            or item.get("num")
            or item.get("hotScore")
            or item.get("hot")
            or 0
        )
        try:
            return int(str(raw).replace(",", "").replace(" ", ""))
        except (ValueError, TypeError):
            return 0
