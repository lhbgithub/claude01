"""Configuration loader with YAML + environment variable support."""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import yaml
from dotenv import load_dotenv

load_dotenv()

DEFAULT_CONFIG = """# ============================================
# 热点文案生成器 (Hotspot Agent) 配置文件
# ============================================
# 首次使用：请填写下方的 API 密钥后重新运行
# 环境变量覆盖：HOTSPOT_LLM_API_KEY, HOTSPOT_FEISHU_APP_ID 等

llm:
  provider: deepseek
  api_key: "your-api-key-here"
  base_url: "https://api.deepseek.com"
  model: "deepseek-chat"
  temperature: 0.7
  max_tokens: 4096

feishu:
  app_id: "your-app-id-here"
  app_secret: "your-app-secret-here"
  folder_token: ""

collector:
  sources:
    - weibo
    - baidu
    - zhihu
  max_topics: 5
  keyword_filters:
    - "社会"
    - "民生"
    - "教育"
    - "家庭"
    - "婚姻"
    - "就业"
    - "房价"
    - "医疗"
    - "养老"
    - "工资"
    - "普通人"
    - "打工人"
    - "外卖"
    - "加班"
    - "裁员"
    - "结婚"
    - "离婚"
    - "孩子"
    - "父母"
    - "外卖员"
    - "快递员"
    - "出租车"
    - "农民工"
"""


@dataclass
class LLMConfig:
    provider: str = "deepseek"
    api_key: str = ""
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-chat"
    temperature: float = 0.7
    max_tokens: int = 4096


@dataclass
class FeishuConfig:
    app_id: str = ""
    app_secret: str = ""
    folder_token: str = ""


@dataclass
class CollectorConfig:
    sources: list = field(default_factory=lambda: ["weibo", "baidu", "zhihu"])
    max_topics: int = 5
    keyword_filters: list = field(default_factory=lambda: [
        "社会", "民生", "教育", "家庭", "婚姻", "就业", "房价", "医疗", "养老",
        "工资", "普通人", "打工人", "外卖", "加班", "裁员", "结婚", "离婚",
        "孩子", "父母", "外卖员", "快递员", "出租车", "农民工",
    ])


@dataclass
class Config:
    llm: LLMConfig = field(default_factory=LLMConfig)
    feishu: FeishuConfig = field(default_factory=FeishuConfig)
    collector: CollectorConfig = field(default_factory=CollectorConfig)

    @classmethod
    def load(cls, path: str = "config.yaml") -> "Config":
        config_path = Path(path)
        if not config_path.exists():
            cls.generate_template(path)
            print(f"[INFO] 配置文件模板已生成: {path}")
            print("[INFO] 请填写 API 密钥后重新运行.")
            raise SystemExit(1)

        with open(config_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}

        llm_data = data.get("llm", {})
        llm = LLMConfig(
            provider=llm_data.get("provider", "deepseek"),
            api_key=_env_or("HOTSPOT_LLM_API_KEY", llm_data.get("api_key", "")),
            base_url=_env_or("HOTSPOT_LLM_BASE_URL", llm_data.get("base_url", "https://api.deepseek.com")),
            model=_env_or("HOTSPOT_LLM_MODEL", llm_data.get("model", "deepseek-chat")),
            temperature=float(llm_data.get("temperature", 0.7)),
            max_tokens=int(llm_data.get("max_tokens", 4096)),
        )

        feishu_data = data.get("feishu", {})
        feishu = FeishuConfig(
            app_id=_env_or("HOTSPOT_FEISHU_APP_ID", feishu_data.get("app_id", "")),
            app_secret=_env_or("HOTSPOT_FEISHU_APP_SECRET", feishu_data.get("app_secret", "")),
            folder_token=feishu_data.get("folder_token", ""),
        )

        collector_data = data.get("collector", {})
        collector = CollectorConfig(
            sources=collector_data.get("sources", ["weibo", "baidu", "zhihu"]),
            max_topics=collector_data.get("max_topics", 5),
            keyword_filters=collector_data.get("keyword_filters", []),
        )

        config = cls(llm=llm, feishu=feishu, collector=collector)
        config._validate()
        return config

    @staticmethod
    def generate_template(path: str = "config.yaml") -> None:
        with open(path, "w", encoding="utf-8") as f:
            f.write(DEFAULT_CONFIG)

    def _validate(self) -> None:
        errors = []
        if not self.llm.api_key or self.llm.api_key == "your-api-key-here":
            errors.append("llm.api_key 未配置，请在 config.yaml 中填写或设置环境变量 HOTSPOT_LLM_API_KEY")
        if not self.feishu.app_id or self.feishu.app_id == "your-app-id-here":
            errors.append("feishu.app_id 未配置，请在 config.yaml 中填写或设置环境变量 HOTSPOT_FEISHU_APP_ID")
        if not self.feishu.app_secret or self.feishu.app_secret == "your-app-secret-here":
            errors.append("feishu.app_secret 未配置，请在 config.yaml 中填写或设置环境变量 HOTSPOT_FEISHU_APP_SECRET")
        if errors:
            for e in errors:
                print(f"[ERROR] {e}")
            raise SystemExit(1)


def _env_or(env_key: str, default: str) -> str:
    val = os.getenv(env_key, "")
    return val if val else default
