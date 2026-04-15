"""
relation-budget: 把社交能量像预算一样管理
"""

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich import box

DATA_FILE = Path.home() / ".relation_budget.json"
console = Console()


# ── Data helpers ──────────────────────────────────────────────────────────────

def load_data() -> dict:
    if DATA_FILE.exists():
        with open(DATA_FILE, encoding="utf-8") as f:
            return json.load(f)
    return {"interactions": []}


def save_data(data: dict) -> None:
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def now_iso() -> str:
    return datetime.now().astimezone().isoformat()


# ── Energy display helpers ─────────────────────────────────────────────────────

def energy_bar(value: int, width: int = 10) -> str:
    """Render a ±5-scale bar like +++░░ / ---░░"""
    clamped = max(-5, min(5, value))
    if clamped >= 0:
        filled = clamped
        return "[green]" + "+" * filled + "[/green][dim]" + "░" * (5 - filled) + "[/dim]"
    else:
        filled = abs(clamped)
        return "[red]" + "-" * filled + "[/red][dim]" + "░" * (5 - filled) + "[/dim]"


def energy_color(total: float) -> str:
    if total > 2:
        return "green"
    if total < -2:
        return "red"
    return "yellow"


def fmt_energy(val: float, signed: bool = True) -> str:
    sign = "+" if val > 0 else ""
    return f"{sign}{val:.1f}" if isinstance(val, float) else f"{sign}{int(val)}"


def days_ago(iso_ts: str) -> int:
    dt = datetime.fromisoformat(iso_ts)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    delta = datetime.now().astimezone() - dt
    return delta.days


def week_energy(interactions: list) -> int:
    total = 0
    for ix in interactions:
        if days_ago(ix["timestamp"]) <= 7:
            total += ix["energy"]
    return total


# ── Commands ───────────────────────────────────────────────────────────────────

@click.group()
def cli():
    """relation-budget — 把社交能量像预算一样管理。\n\n用能量值（-5 到 +5）记录每次互动，追踪哪些关系在给你充电，哪些在悄悄漏电。"""
    pass


@cli.command()
def add():
    """添加一条互动记录（交互式输入）。"""
    console.print(Panel("[bold cyan]添加互动记录[/bold cyan]", expand=False))

    person = click.prompt("联系人姓名").strip()
    if not person:
        console.print("[red]姓名不能为空。[/red]")
        sys.exit(1)

    console.print("互动方式：[1] 见面  [2] 电话  [3] 消息")
    method_choice = click.prompt("选择 (1/2/3)", default="1")
    method_map = {"1": "见面", "2": "电话", "3": "消息"}
    method = method_map.get(method_choice, "见面")

    console.print("能量变化值（[green]+5[/green]=极度充电，[red]-5[/red]=极度耗电，0=没感觉）")
    while True:
        try:
            energy = int(click.prompt("能量值 (-5 到 +5)"))
            if -5 <= energy <= 5:
                break
            console.print("[red]请输入 -5 到 +5 之间的整数。[/red]")
        except ValueError:
            console.print("[red]请输入整数。[/red]")

    note = click.prompt("备注（可选，直接回车跳过）", default="").strip()

    record = {
        "person": person,
        "method": method,
        "energy": energy,
        "note": note,
        "timestamp": now_iso(),
    }

    data = load_data()
    data["interactions"].append(record)
    save_data(data)

    bar = energy_bar(energy)
    sign = "+" if energy >= 0 else ""
    console.print(
        f"\n[bold]已记录：[/bold] {person} · {method} · 能量 {sign}{energy} {bar}"
    )


@cli.command()
def report():
    """查看每个联系人的能量收支报告（按累计能量排序）。"""
    data = load_data()
    interactions = data["interactions"]

    if not interactions:
        console.print("[yellow]还没有任何记录。用 [bold]add[/bold] 命令开始添加吧。[/yellow]")
        return

    # Aggregate per person
    persons: dict[str, dict] = {}
    for ix in interactions:
        p = ix["person"]
        if p not in persons:
            persons[p] = {"count": 0, "total": 0, "last_ts": ix["timestamp"]}
        persons[p]["count"] += 1
        persons[p]["total"] += ix["energy"]
        if ix["timestamp"] > persons[p]["last_ts"]:
            persons[p]["last_ts"] = ix["timestamp"]

    # Week summary header
    week_net = week_energy(interactions)
    week_color = energy_color(week_net)
    week_sign = "+" if week_net >= 0 else ""
    console.print(
        Panel(
            f"[bold]你的社交能量本周净值：[{week_color}]{week_sign}{week_net} 点[/{week_color}][/bold]",
            expand=False,
        )
    )

    # Sort by total energy descending
    sorted_persons = sorted(persons.items(), key=lambda x: x[1]["total"], reverse=True)

    table = Table(
        title="[bold]关系能量报告[/bold]",
        box=box.ROUNDED,
        show_lines=True,
        header_style="bold magenta",
    )
    table.add_column("联系人", style="bold", min_width=10)
    table.add_column("互动次数", justify="center")
    table.add_column("累计能量", justify="center", min_width=8)
    table.add_column("平均能量/次", justify="center")
    table.add_column("能量趋势", min_width=12)
    table.add_column("最近互动", justify="center")

    total_overall = 0
    total_count = 0

    for name, stats in sorted_persons:
        color = energy_color(stats["total"])
        avg = stats["total"] / stats["count"]
        last_days = days_ago(stats["last_ts"])
        last_str = "今天" if last_days == 0 else f"{last_days} 天前"

        # Trend bar based on cumulative total (clamped to ±5 for display)
        clamped = max(-5, min(5, stats["total"]))
        bar = energy_bar(clamped)

        table.add_row(
            f"[{color}]{name}[/{color}]",
            str(stats["count"]),
            f"[{color}]{fmt_energy(stats['total'])}[/{color}]",
            fmt_energy(avg),
            Text.from_markup(bar),
            last_str,
        )
        total_overall += stats["total"]
        total_count += stats["count"]

    console.print(table)

    # Footer summary
    overall_color = energy_color(total_overall)
    console.print(
        f"\n[dim]共 {len(persons)} 段关系 · {total_count} 次互动 · "
        f"总能量收支：[{overall_color}]{fmt_energy(total_overall)}[/{overall_color}][/dim]"
    )
    console.print(
        "[dim]颜色说明：[green]绿色[/green]=净充电  [red]红色[/red]=净耗电  [yellow]黄色[/yellow]=接近平衡[/dim]"
    )


@cli.command()
def insight():
    """自动分析关系质量，给出三类行动建议。"""
    data = load_data()
    interactions = data["interactions"]

    if not interactions:
        console.print("[yellow]还没有任何记录。用 [bold]add[/bold] 命令开始添加吧。[/yellow]")
        return

    # Aggregate
    persons: dict[str, dict] = {}
    for ix in interactions:
        p = ix["person"]
        if p not in persons:
            persons[p] = {"count": 0, "total": 0, "last_ts": ix["timestamp"]}
        persons[p]["count"] += 1
        persons[p]["total"] += ix["energy"]
        if ix["timestamp"] > persons[p]["last_ts"]:
            persons[p]["last_ts"] = ix["timestamp"]

    sorted_by_energy = sorted(persons.items(), key=lambda x: x[1]["total"], reverse=True)

    console.print(Panel("[bold cyan]关系洞察[/bold cyan]", expand=False))

    # 1. Top 3 high-return
    top3 = [item for item in sorted_by_energy if item[1]["total"] > 0][:3]
    lines = []
    if top3:
        for name, stats in top3:
            lines.append(f"  [bold green]{name}[/bold green]  累计 [green]{fmt_energy(stats['total'])}[/green] 点  ({stats['count']} 次互动)")
    else:
        lines.append("  [dim]暂无净充电关系[/dim]")
    console.print(Panel("\n".join(lines), title="[green]💚 值得投资（高回报关系）[/green]", border_style="green"))

    # 2. Biggest drain
    drains = [item for item in sorted_by_energy if item[1]["total"] < 0]
    if drains:
        worst_name, worst_stats = drains[-1]
        loss = abs(worst_stats["total"])
        drain_text = (
            f"  [bold red]{worst_name}[/bold red] 已从你这里消耗了 [red]{loss} 点[/red]能量\n"
            f"  共 {worst_stats['count']} 次互动，平均每次 {fmt_energy(worst_stats['total'] / worst_stats['count'])} 点"
        )
    else:
        drain_text = "  [dim]没有明显的漏电关系，不错！[/dim]"
    console.print(Panel(drain_text, title="[red]🔴 悄悄漏电（高消耗关系）[/red]", border_style="red"))

    # 3. Long-inactive (>14 days)
    inactive = [(name, stats) for name, stats in persons.items() if days_ago(stats["last_ts"]) > 14]
    inactive.sort(key=lambda x: days_ago(x[1]["last_ts"]), reverse=True)
    if inactive:
        lines = []
        for name, stats in inactive:
            d = days_ago(stats["last_ts"])
            color = energy_color(stats["total"])
            lines.append(f"  [{color}]{name}[/{color}]  {d} 天未联系  (累计 {fmt_energy(stats['total'])} 点)")
        inactive_text = "\n".join(lines)
    else:
        inactive_text = "  [dim]所有联系人最近 14 天内均有互动，保持得很好！[/dim]"
    console.print(Panel(inactive_text, title="[yellow]⚠️  久未联系（超过 14 天）[/yellow]", border_style="yellow"))


@cli.command()
@click.argument("name")
def show(name: str):
    """查看某人的完整互动时间线。\n\n示例：python main.py show 张三"""
    data = load_data()
    records = [ix for ix in data["interactions"] if ix["person"] == name]

    if not records:
        console.print(f"[yellow]没有找到「{name}」的互动记录。[/yellow]")
        sys.exit(1)

    records.sort(key=lambda x: x["timestamp"])

    total = sum(r["energy"] for r in records)
    color = energy_color(total)

    console.print(
        Panel(
            f"[bold]{name}[/bold]  ·  共 {len(records)} 次互动  ·  累计能量：[{color}]{fmt_energy(total)}[/{color}]",
            title=f"[bold cyan]{name} 的互动时间线[/bold cyan]",
            expand=False,
        )
    )

    for r in records:
        e = r["energy"]
        bar = energy_bar(e)
        sign = "+" if e >= 0 else ""
        e_color = "green" if e > 0 else ("red" if e < 0 else "dim")
        ts = datetime.fromisoformat(r["timestamp"]).strftime("%Y-%m-%d %H:%M")
        note_str = f"  [dim italic]{r['note']}[/dim italic]" if r.get("note") else ""

        line = (
            f"[dim]{ts}[/dim]  [{e_color}]{sign}{e:+d}[/{e_color}]  "
            f"{Text.from_markup(bar)}  [bold]{r['method']}[/bold]{note_str}"
        )
        console.print(line)

    console.print()
    console.print(
        f"[dim]累计能量：[{color}]{fmt_energy(total)}[/{color}]  "
        f"平均：{fmt_energy(total / len(records))} / 次[/dim]"
    )


if __name__ == "__main__":
    cli()
