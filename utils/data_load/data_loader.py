# utils/data_load/data_loader.py

from db_utils import create_savepoint, release_savepoint, rollback_savepoint, db
from file_utils import parse_loader_args
from json_utils import extract_match_vars
from dashboard_utils import render_dashboard  # DO NOT CHANGE
from match_utils import resolve_match_context, validate_match_context
from stage_loaders import load_competition, load_season, load_teams, load_matches, load_players, load_officials, load_innings, load_awards
from runtime_context import RuntimeContext
from errors import LoaderError, ValidationError, StageLoadError, SkipFileError, format_error


from rich.live import Live
from rich.console import Console
from rich.prompt import Prompt
from rich.panel import Panel
from pathlib import Path

import time
import json
import traceback
from collections import OrderedDict

console = Console()

# ===============================
# Stage → function mapping
# ===============================
STAGE_DISPATCH = OrderedDict([
    ("Competition", load_competition),
    ("Season", load_season),
    ("Teams", load_teams),
    ("Matches", load_matches),
    ("Officials", load_officials),
    ("Players", load_players),
    ("Innings", load_innings),
    ("Awards", load_awards),
])


def failed_file_panel(f):
    p = Path(f['file'])
    content = (
        f"[bold red]📄 {p.name}[/bold red]\n"
        f"[dim]📂 {p.parent}[/dim]\n\n"
        f"🚦 [yellow]Stage[/yellow] : [bold]{f['stage']}[/bold]\n"
        f"💥 [red]Error[/red] : {f['error']}"
    )
    return Panel(
        content,
        title="❌ FAILED FILE",
        title_align="left",
        border_style="red",
        padding=(1, 3),
        width=console.width
    )


def simple_file_panel(title, file_path, color="green", reason=None):
    p = Path(file_path)
    content = f"[bold]📄 {p.name}[/bold]\n[dim]📂 {p.parent}[/dim]"
    if reason:
        content += f"\n\n⚠️ [yellow]Reason[/yellow] : {reason}"

    return Panel(
        content,
        title=title,
        title_align="left",
        border_style=color,
        padding=(1, 3),
        width=console.width
    )


def prompt_post_run_action():
    console.print("\n[bold yellow]What next?[/bold yellow]")
    console.print("  [cyan][S][/cyan] View summary")
    console.print("  [cyan][D][/cyan] Done (exit silently)")
    console.print("  [red][A][/red] Abort (rollback & exit)")
    return Prompt.ask(">", choices=["S", "D", "A"], default="S").lower()


def handle_error_prompt():
    console.print("\n[bold yellow]What next?[/bold yellow]")
    console.print("  [cyan][C][/cyan] Continue")
    console.print("  [red][A][/red] Abort (rollback & exit)")
    console.print("  [blue][D][/blue] Done / Exit")
    return Prompt.ask(">", choices=["C", "A", "D"], default="C").lower()


def show_summary(loader_context, files):
    console.clear()
    summary = (
        f"📂 [bold]Total files[/bold] : {len(files)}\n"
        f"✅ [green]Success[/green] : {len(loader_context['success_files'])}\n"
        f"❌ [red]Failed[/red] : {len(loader_context['failed_files'])}\n"
        f"⚠️ [magenta]Skipped[/magenta] : {len(loader_context['skipped_files'])}"
    )

    console.print(Panel(
        summary,
        title="🏁 LOAD COMPLETE — SUMMARY",
        title_align="left",
        border_style="bright_green",
        padding=(1, 3),
        width=console.width
    ))

    while True:
        console.print("\n[bold yellow]Select summary view:[/bold yellow]")
        console.print("  [S] Success  [F] Failed  [K] Skipped  [A] All  [D] Done")
        choice = Prompt.ask(">", choices=["S", "F", "K", "A", "D"], default="D").lower()

        if choice == "d":
            break

        console.clear()
        if choice in ("s", "a"):
            for f in loader_context['success_files']:
                console.print(simple_file_panel("✔ SUCCESS", f))
        if choice in ("f", "a"):
            for f in loader_context['failed_files']:
                console.print(failed_file_panel(f))
        if choice in ("k", "a"):
            for f, reason in loader_context['skipped_files']:
                console.print(simple_file_panel("⚠️ SKIPPED", f, "magenta", reason))


def handle_failure(loader_context, file_display, stage, e, live=None):
    loader_context['failed_files'].append({
        "file": file_display,
        "stage": stage,
        "error": format_error(e),
        "traceback": traceback.format_exc()
    })
    loader_context['current_stage'] = "ERROR"
    loader_context['last_event'] = format_error(e)

    if live:
        live.update(render_dashboard(loader_context))
        live.stop()


def reset_dashboard_for_next_file(loader_context):
    loader_context['current_file'] = None
    loader_context['current_stage'] = "Idle"
    loader_context['last_event'] = "Waiting for next file"
    loader_context['savepoint'] = None
    loader_context['stage_status'].clear()
    loader_context['stage_badge'].clear()


def main():
    loader_data = parse_loader_args()
    files = loader_data['valid_files']
    args = loader_data['args']

    loader_context = {
        "current_file": None,
        "current_stage": None,
        "last_event": None,
        "savepoint": None,
        "league": args.code or "-",
        "season": args.season,
        "success_files": [],
        "failed_files": [],
        "skipped_files": loader_data['skipped_files'],
        "stage_status": {},
        "stage_badge": {},
    }

    
    console.clear()
    with Live(render_dashboard(loader_context), refresh_per_second=6, screen=False) as live:
        for file_info in files:
            
            
            loader_context['current_file'] = file_info['display']
            loader_context['current_stage'] = "Starting"
            loader_context['last_event'] = ""

            runtime = RuntimeContext()
            savepoint_name = create_savepoint()
            loader_context['savepoint'] = savepoint_name
            live.update(render_dashboard(loader_context))

            try:
                with open(file_info['path'], "r", encoding="utf-8") as f:
                    json_data = json.load(f)

                vars_dict = extract_match_vars(json_data)
                vars_dict = resolve_match_context(vars_dict, args)
                validate_match_context(vars_dict)

                loader_context['league'] = vars_dict['competition_name']
                loader_context['season'] = args.season or vars_dict['season_year']

                file_failed = False

                for stage, stage_func in STAGE_DISPATCH.items():
                    loader_context['current_stage'] = stage
                    loader_context['last_event'] = f"Processing {stage}..."
                    live.update(render_dashboard(loader_context))
                    
                    # ---------- Skip logic ----------
                    if runtime.skip and stage in ["Officials", "Players", "Innings", "Awards"]:
                        loader_context['stage_status'][stage] = f"Skipped {stage}"
                        loader_context['stage_badge'][stage] = "⏭️"

                        continue

                    try:
                        stage_func(
                            json_data=json_data,
                            vars_dict=vars_dict,
                            args=args,
                            db=db,
                            runtime=runtime,
                            context=loader_context,
                            live=live
                        )
                        
                    

                    except SkipFileError as e:
                        rollback_savepoint(savepoint_name)
                        loader_context['skipped_files'].append(
                            (file_info['display'], str(e))
                        )
                        file_failed = True
                        break

                    except LoaderError as e:
                        rollback_savepoint(savepoint_name)
                        handle_failure(loader_context, file_info['display'], e.stage or stage, e, live)
                        file_failed = True
                        break

                    except Exception as e:
                        rollback_savepoint(savepoint_name)
                        handle_failure(loader_context, file_info['display'], stage, e, live)

                        choice = handle_error_prompt()
                        if choice == "a":
                            db.rollback()
                            return
                        if choice == "d":
                            return

                        file_failed = True
                        break
                    
                    loader_context['last_event'] = "Match processed ✔"
                    live.update(render_dashboard(loader_context))

                if not file_failed:
                    release_savepoint(savepoint_name)
                    loader_context['success_files'].append(file_info['display'])
                    
                    # 🔄 reset dashboard
                    reset_dashboard_for_next_file(loader_context)
                    live.update(render_dashboard(loader_context))
                    time.sleep(0.1)

            except Exception as e:
                rollback_savepoint(savepoint_name)
                handle_failure(
                    loader_context,
                    file_info['display'],
                    loader_context.get("current_stage", "UNKNOWN"),
                    e,
                    live
                )

                choice = handle_error_prompt()
                if choice == "a":
                    db.rollback()
                    return
                if choice == "d":
                    return

    action = prompt_post_run_action()
    if action == "s":
        show_summary(loader_context, files)
    elif action == "a":
        db.rollback()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        console.print("\n[red]⚠️ Interrupted by user — rolling back[/red]")
        db.rollback()
    except Exception as e:
        console.print(f"[red]❌ Unexpected error: {e}[/red]")
        db.rollback()
    finally:
        db.close()
        console.print("[green]✅ Database connection closed[/green]")