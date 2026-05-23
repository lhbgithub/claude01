"""HotTopic dataclass, BaseCollector ABC, and CollectorManager for parallel fetching."""

import asyncio
import difflib
import math
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List

from utils.config import CollectorConfig


@dataclass
class HotTopic:
    title: str
    url: str
    heat_score: float  # 0-100 normalized
    description: str = ""
    source: str = ""


class BaseCollector(ABC):
    source_name: str = ""

    @abstractmethod
    async def fetch(self) -> List[HotTopic]:
        """Fetch hot topics. Returns empty list on failure (never raises)."""
        ...


class CollectorManager:
    def __init__(self, config: CollectorConfig):
        self.config = config

    async def collect(self) -> List[HotTopic]:
        import importlib

        collectors: List[BaseCollector] = []
        for source in self.config.sources:
            try:
                mod = importlib.import_module(f"collector.{source}")
                cls = getattr(mod, f"{source.capitalize()}Collector")
                collectors.append(cls())
            except (ImportError, AttributeError):
                print(f"[WARN] 收集源 '{source}' 不可用，已跳过")

        if not collectors:
            print("[ERROR] 没有可用的数据源")
            return []

        results: List[HotTopic] = []
        gathered = await asyncio.gather(
            *[c.fetch() for c in collectors], return_exceptions=True
        )
        for i, result in enumerate(gathered):
            if isinstance(result, Exception):
                print(f"[WARN] {collectors[i].source_name} 抓取失败: {result}")
                continue
            if result:
                results.extend(result)

        if not results:
            return []

        results = self._deduplicate(results)
        results = self._rank(results)
        results = self._filter_by_keywords(results)
        return results[: self.config.max_topics]

    def _deduplicate(self, topics: List[HotTopic]) -> List[HotTopic]:
        kept: List[HotTopic] = []
        for topic in topics:
            is_dup = False
            for existing in kept:
                ratio = difflib.SequenceMatcher(None, topic.title, existing.title).ratio()
                if ratio > 0.7:
                    is_dup = True
                    if topic.heat_score > existing.heat_score:
                        kept.remove(existing)
                        kept.append(topic)
                    break
            if not is_dup:
                kept.append(topic)
        return kept

    def _rank(self, topics: List[HotTopic]) -> List[HotTopic]:
        return sorted(topics, key=lambda t: t.heat_score, reverse=True)

    def _filter_by_keywords(self, topics: List[HotTopic]) -> List[HotTopic]:
        if not self.config.keyword_filters:
            return topics

        matched = []
        for t in topics:
            text = t.title + t.description
            if any(kw in text for kw in self.config.keyword_filters):
                matched.append(t)

        if len(matched) < 3:
            return topics[: self.config.max_topics]
        return matched


def normalize_log(raw: float, max_expected: float = 100_000_000) -> float:
    """Normalize a raw heat number to 0-100 using log10 compression."""
    if raw <= 0:
        return 0.0
    return min(100.0, (math.log10(raw + 1) / math.log10(max_expected + 1)) * 100)
