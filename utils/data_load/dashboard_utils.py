# utils/data_load/dashboard_utils.py

from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from pathlib import Path

STAGES = [
    "Competition",
    "Season",
    "Teams",
    "Matches",
    "Officials",
    "Players",
    "Innings",
    "Awards"
]


def render_dashboard(context):
    def safe(v):
        return str(v) if v else "-"

    file_path = context.get("current_file")
    file_name = Path(file_path).name if file_path else "-"

    current_stage = context.get("current_stage")
    last_event = context.get("last_event")

    # ---- Progress calculation ----
    if current_stage in STAGES:
        idx = STAGES.index(current_stage) + 1
    else:
        idx = 0

    total = len(STAGES)
    percent = int((idx / total) * 100) if idx else 0
    filled = int(percent / 5)
    bar = f"[green]{'█' * filled}[/green][dim]{'░' * (20 - filled)}[/dim]"

    # ---- Header table ----
    header = Table.grid(expand=True)
    header.add_column(justify="right", width=18, style="bold cyan")   # Labels
    header.add_column(justify="center", width=3)
    header.add_column(justify="left", style="bright_white")           # Values

    header.add_row("File       📄", ":", file_name)
    header.add_row(
        "League     🏏",
        ":",
        f"{safe(context.get('league'))} | Season : {safe(context.get('season'))}"
    )
    header.add_row("Savepoint  🧷", ":", safe(context.get("savepoint")))
    header.add_row("Stage       ▶", ":", f"[yellow]{current_stage or '-'}[/yellow]")
    header.add_row("Progress    ⏱️", ":", f"{bar} {percent}%")

    # ---- Stage list with extra info ----
    stage_table = Table.grid(expand=True)
    stage_table.add_column()

    stage_status = context.get("stage_status", {})

    for i, stage in enumerate(STAGES, start=1):
        value = stage_status.get(stage)
        badge = context.get("stage_badge", {}).get(stage)
    
        label = stage.ljust(13)  # alignment
    
        if i < idx:
            icon = "✔"
            color = "green"
        elif i == idx:
            icon = "▶"
            color = "yellow"
        else:
            icon = "⏳"
            color = "dim"
    
        if value:
            badge_text = f" [{badge}]" if badge else ""
            stage_table.add_row(
                f"[{color}]{icon} {label}[/] : [bold]{value}[/bold]{badge_text}"
            )
        else:
            stage_table.add_row(
                f"[{color}]{icon} {label}[/]"
            )

    # ---- Footer ----
    footer = Text(f"ℹ️ Last event: {safe(last_event)}", style="cyan dim italic")

    # ---- Final layout ----
    main = Table.grid(expand=True)
    main.add_row(header)
    main.add_row(stage_table)
    main.add_row(footer)

    return Panel(
        main,
        title="[bold magenta]🚀 Cricstats Data Loader[/bold magenta]",
        border_style="bright_blue",
        padding=(1, 2),
        expand=True
    )