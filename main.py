"""
热点文案生成器 - Hotspot Agent
Usage: python main.py [--dry-run]
One command = one article.
"""

import argparse
import asyncio
import sys
from pathlib import Path

# Fix Unicode encoding for Chinese Windows (GBK)
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# Ensure the project root is on sys.path
sys.path.insert(0, str(Path(__file__).parent))

from rich.console import Console
from rich.table import Table

from collector.base import CollectorManager
from generator.llm import LLMClient
from generator.prompts import SYSTEM_PROMPT, build_user_prompt
from publisher.feishu import FeishuPublisher
from utils.config import Config

console = Console(force_terminal=True)


async def run(dry_run: bool = False) -> None:
    console.print("[bold cyan]━━━ 热点文案生成器 ━━━[/bold cyan]\n")

    # 1. Load config
    try:
        config = Config.load()
    except SystemExit:
        return

    # 2. Collect hot topics
    console.print("[cyan]正在抓取全网热点...[/cyan]")
    manager = CollectorManager(config.collector)
    topics = await manager.collect()
    console.print("[green]热点抓取完成！[/green]")

    if not topics:
        console.print("[red]未找到合适的社会/民生热点，请稍后再试。[/red]")
        return

    # Show candidates
    table = Table(title="热点候选话题", border_style="dim")
    table.add_column("#", style="cyan", width=4)
    table.add_column("标题", style="white", max_width=50)
    table.add_column("热度", style="magenta", width=8)
    table.add_column("来源", style="green", width=10)
    for i, t in enumerate(topics, 1):
        table.add_row(str(i), t.title[:48], f"{t.heat_score:.0f}", t.source)
    console.print(table)
    console.print()

    # 3. LLM selects best topic
    console.print("[cyan]AI 正在筛选最适合写作的话题...[/cyan]")
    llm = LLMClient(config.llm)
    topic = await llm.select_topic(topics)
    console.print(f"[green]选中话题:[/green] {topic.title}\n")

    # 4. Generate article
    console.print("[cyan]正在生成文章...[/cyan]")
    user_prompt = build_user_prompt(topic)
    article = await llm.generate(SYSTEM_PROMPT, user_prompt)

    if not article or len(article) < 300:
        console.print("[red]文章生成失败或内容过短，请重试。[/red]")
        return

    console.print(f"[green]文章生成完成！共 {len(article)} 字[/green]\n")

    # Preview
    console.print("[dim]━━━ 文章预览（前300字）━━━[/dim]")
    console.print(article[:300] + "...\n", style="dim italic")

    # 5. Publish or save locally
    if dry_run:
        output_path = Path("output_article.md")
        output_path.write_text(article, encoding="utf-8")
        console.print(f"[yellow]Dry-run 模式，文章已保存至: {output_path.resolve()}[/yellow]")
    else:
        try:
            console.print("[cyan]正在发布到飞书...[/cyan]")
            publisher = FeishuPublisher(config.feishu)
            doc_url = await publisher.publish(topic.title, article)
            console.print(f"\n[bold green]发布成功！[/bold green]")
            console.print(f"[bold]飞书文档链接:[/bold] [underline blue]{doc_url}[/underline blue]")
        except Exception as e:
            console.print(f"[red]飞书发布失败: {e}[/red]")
            output_path = Path("output_article.md")
            output_path.write_text(article, encoding="utf-8")
            console.print(f"[yellow]文章已保存至本地: {output_path.resolve()}[/yellow]")

    console.print("\n[bold cyan]━━━ 完成 ━━━[/bold cyan]")


def main():
    parser = argparse.ArgumentParser(description="热点文案生成器 - 根据社会热点生成自我成长类文章")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="仅生成文章并保存到本地，不发布到飞书",
    )
    args = parser.parse_args()

    try:
        asyncio.run(run(dry_run=args.dry_run))
    except KeyboardInterrupt:
        console.print("\n[yellow]已取消[/yellow]")
    except Exception as e:
        console.print(f"\n[red]运行出错: {e}[/red]")
        raise


if __name__ == "__main__":
    main()
