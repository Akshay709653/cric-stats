from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.progress import Progress, BarColumn, TextColumn, TimeElapsedColumn
from rich.live import Live
import time

console = Console()

# Example stages
STAGES = [
    "Competition",
    "Season",
    "Teams",
    "Players",
    "Matches",
    "Deliveries",
    "Wickets",
    "Innings",
    "Awards",
]

# Dummy data for demo
file_name = "IPL/2019/336037.json"
index = 12
total_files = 482
league = "IPL"
season = 2019
savepoint_name = "file_12"
elapsed_time = "00:00:18"
last_event = "Ball 16.2 — WIDE"
footer_msg = "Player Kohli inserted, Ball 16.2 processed"
deliveries_done = 1024
deliveries_total = 1634
teams_count = 8
players_count = 22
matches_count = 1

# Create a Rich Progress for deliveries (or any stage)
progress = Progress(
    TextColumn("[cyan]{task.fields[stage]}[/]"),
    BarColumn(bar_width=None),
    TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
)

# Add task for deliveries
task = progress.add_task(
    "[green]Deliveries[/green]", total=deliveries_total, completed=deliveries_done, stage="Deliveries"
)

def render_dashboard():
    # Top info panel
    top_panel = Panel(
        f"[bold]📄 File      :[/bold] {file_name}\n"
        f"[bold]📦 Index     :[/bold] {index} / {total_files}\n"
        f"[bold]🏏 League    :[/bold] {league} | Season : {season}\n"
        f"[bold]🧷 Savepoint :[/bold] {savepoint_name} (ACTIVE)\n"
        f"[bold]⏱️  Elapsed  :[/bold] {elapsed_time}",
        title="🚀 Cricket Loader — LIVE STATUS",
        border_style="bright_blue"
    )

    # Stage table
    stage_table = Table.grid(expand=True)
    stage_table.add_column("Stage", justify="left", ratio=2)
    stage_table.add_column("Status / Progress", justify="right")

    # Fill table with stages
    for stage in STAGES:
        if stage == "Deliveries":
            status = f"[yellow]▶ {deliveries_done} / {deliveries_total}[/yellow]"
        elif stage in ["Competition", "Season"]:
            status = "[green]✔[/green]"
        elif stage in ["Teams", "Players", "Matches"]:
            status = "[green]✔[/green]"
        else:
            status = "[blue]⏳[/blue]"
        stage_table.add_row(stage, status)

    # Footer panel
    footer_panel = Panel(
        f"[bold]ℹ️ Last event:[/bold] {last_event}\n"
        f"[bold]💬 Footer:[/bold] {footer_msg}\n"
        f"[bold]🧷 Savepoint status:[/bold] {savepoint_name} (ACTIVE — rollback on failure)",
        border_style="bright_magenta"
    )

    # Combine everything in a vertical layout
    console.clear()
    console.print(top_panel)
    console.print(stage_table)
    console.print(progress)  # shows deliveries progress bar
    console.print(footer_panel)

# -----------------------------
# Simulate live update
# -----------------------------
with Live(render_dashboard(), refresh_per_second=2, console=console) as live:
    for i in range(deliveries_done, deliveries_total + 1, 50):
        # Update progress
        progress.update(task, completed=i)
        # Update last event dynamically
        last_event = f"Ball {i//6}.{i%6} — Normal"
        footer_msg = f"Processed {i} deliveries"
        render_dashboard()
        time.sleep(0.2)