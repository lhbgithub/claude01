"""Weibo hot search collector."""

from typing import List

import httpx

from collector.base import BaseCollector, HotTopic

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "X-Requested-With": "XMLHttpRequest",
    "Referer": "https://weibo.com/",
}


class WeiboCollector(BaseCollector):
    source_name = "weibo"
    URL = "https://weibo.com/ajax/side/hotSearch"

    async def fetch(self) -> List[HotTopic]:
        async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
            try:
                resp = await client.get(self.URL, headers=HEADERS)
                if resp.status_code != 200:
                    print(f"[WARN] 微博热搜 请求失败: HTTP {resp.status_code}")
                    return []

                data = resp.json()
                realtime = data.get("data", {}).get("realtime", [])
                if not realtime:
                    print("[WARN] 微博热搜 返回空数据")
                    return []

                top_items = [item for item in realtime if "word" in item][:20]
                return [self._parse(item, i, len(top_items)) for i, item in enumerate(top_items)]

            except httpx.TimeoutException:
                print("[WARN] 微博热搜 请求超时")
                return []
            except Exception as e:
                print(f"[WARN] 微博热搜 解析失败: {e}")
                return []

    def _parse(self, item: dict, index: int, total: int) -> HotTopic:
        title = item.get("word", "")
        raw_url = item.get("url", "")
        url = f"https://s.weibo.com{raw_url}" if raw_url else ""
        heat_score = ((total - index) / total) * 100
        return HotTopic(
            title=title,
            url=url,
            heat_score=round(heat_score, 1),
            source="微博热搜",
        )
