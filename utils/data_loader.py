# utils/data_load/data_loader.py

from db_utils import create_savepoint, release_savepoint, rollback_savepoint, db, savepoint_counter
from file_utils import parse_loader_args
from json_utils import extract_match_vars
from dashboard_utils import render_dashboard  # NEW (do not change dashboard file)
from match_utils import resolve_match_context, validate_match_context
from stage_loaders import (
    load_competition, load_season, load_teams, load_players, load_matches,
    load_deliveries, load_wickets, load_innings, load_awards
)
from runtime_context import RuntimeContext
from utils.errors import (
    LoaderError,
    ValidationError,
    StageLoadError,
    SkipFileError,
    format_error
)

from rich.live import Live
from rich.console import Console
from rich.text import Text  
from rich.style import Style 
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
    ("Players", load_players),
    ("Matches", load_matches),
    ("Deliveries", load_deliveries),
    ("Wickets", load_wickets),
    ("Innings", load_innings),
    ("Awards", load_awards),
])




def failed_file_panel(f):
    p = Path(f['file'])

    content = (
        f"[bold red]📄 {p.name}[/bold red]\n"
        f"[dim]📂 {p.parent}[/dim]\n\n"
        f"🚦 [yellow]Stage[/yellow]      : [bold]{f['stage']}[/bold]\n"
        f"💥 [red]Error[/red]      : {f['error']}"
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

    content = (
        f"[bold]📄 {p.name}[/bold]\n"
        f"[dim]📂 {p.parent}[/dim]"
    )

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

    while True:
        choice = Prompt.ask("> ", choices=["S", "D", "A"], default="S").lower()
        return choice

def handle_error_prompt():
    console.print("\n[bold yellow]What next?[/bold yellow]")
    console.print("  [cyan][C][/cyan] Continue")
    console.print("  [red][A][/red] Abort (rollback & exit)")
    console.print("  [blue][D][/blue] Done / Exit")
    
    while True:
        choice = Prompt.ask("> ", choices=["C", "A", "D"], default="C").lower()
        return choice

def show_summary(loader_context, files):
    console.clear()

    summary = (
        f"📂 [bold]Total files[/bold]   : {len(files)}\n"
        f"✅ [green]Success[/green]       : {len(loader_context['success_files'])}\n"
        f"❌ [red]Failed[/red]        : {len(loader_context['failed_files'])}\n"
        f"⚠️  [magenta]Skipped[/magenta]       : {len(loader_context['skipped_files'])}"
    )

    console.print(
        Panel(
            summary,
            title="🏁 LOAD COMPLETE — SUMMARY",
            title_align="left",
            border_style="bright_green",
            padding=(1, 3),
            width=console.width
        )
    )

    while True:
        console.print("\n[bold yellow]Select summary view:[/bold yellow]")
        console.print("  [green][S][/green]  Success files")
        console.print("  [red][F][/red]  Failed files")
        console.print("  [magenta][K][/magenta]  Skipped files")
        console.print("  [cyan][A][/cyan]  All files")
        console.print("  [blue][D][/blue]  Done / Exit")

        choice = Prompt.ask(">", choices=["S", "F", "K", "A", "D"], default="D").lower()

        if choice == "s":
            console.clear()
            if loader_context['success_files']:
                for f in loader_context['success_files']:
                    console.print(simple_file_panel("✔ SUCCESS", f, "green"))
            else:
                console.print("[green]No successful files[/green]")

        elif choice == "f":
            console.clear()
            if loader_context['failed_files']:
                for f in loader_context['failed_files']:
                    console.print(failed_file_panel(f))
            else:
                console.print("[red]No failed files[/red]")

        elif choice == "k":
            console.clear()
            if loader_context['skipped_files']:
                for f, reason in loader_context['skipped_files']:
                    console.print(simple_file_panel("⚠️ SKIPPED", f, "magenta", reason))
            else:
                console.print("[magenta]No skipped files[/magenta]")

        elif choice == "a":
            console.clear()
            for f in loader_context['success_files']:
                console.print(simple_file_panel("✔ SUCCESS", f, "green"))

            for f in loader_context['failed_files']:
                console.print(failed_file_panel(f))

            for f, reason in loader_context['skipped_files']:
                console.print(simple_file_panel("⚠️ SKIPPED", f, "magenta", reason))

        elif choice == "d":
            console.print(
                Panel(
                    "👋 Summary closed",
                    border_style="blue",
                    width=console.width
                )
            )
            break
        
def handle_failure(loader_context, file_display, stage, e, live=None):
    trace = traceback.format_exc()
    loader_context['failed_files'].append({
        "file": file_display,
        "stage": stage,
        "error": format_error(e)
        "traceback": trace
    })
    loader_context['current_stage'] = "ERROR"
    loader_context['last_event'] = format_error(e)
    if live:
        live.update(render_dashboard(loader_context))
        live.stop()


def main():
    loader_data = parse_loader_args()
    files = loader_data['valid_files']
    args = loader_data['args']

    loader_context = {
        "current_file": None,
        "current_stage": None,
        "last_event": None,
        "savepoint": None,
        "league": args.code or "IPL",
        "season": args.season,
        "success_files": [],
        "failed_files": [],
        "skipped_files": loader_data['skipped_files']
    }

    console.clear()

    with Live(render_dashboard(loader_context), refresh_per_second=6, screen=False) as live:
        for file_info in files:
            # Initialize per-file context
            loader_context['current_file'] = file_info['display']
            loader_context['current_stage'] = "Starting"
            loader_context['last_event'] = ""
            
            # NEW per-file object
            runtime = RuntimeContext()
    
            savepoint_name = create_savepoint()
            loader_context['savepoint'] = savepoint_name
            live.update(render_dashboard(loader_context))
    
            try:
                #update_dashboard(loader_context)
    
                with open(file_info['path'], "r", encoding="utf-8") as f:
                    json_data = json.load(f)
            
                # Extract & validate match-level variables
                vars_dict = extract_match_vars(json_data)  # validated extraction
                vars_dict = resolve_match_context(vars_dict, args)
                validate_match_context(vars_dict)
                
                # Update context with season/league info
                season_year = args.season or vars_dict['season_year']
                loader_context['league'] = args.code or vars_dict['competition_code']
                loader_context['season'] = season_year
    
    
                file_failed = False
    
                for stage, stage_func in STAGE_DISPATCH.items():
                    loader_context['current_stage'] = stage
                    loader_context['last_event'] = f"Processing {stage}..."
                    live.update(render_dashboard(loader_context))
                
                    try:
                        # 🔹 ALL stage-specific logic lives in its function
                        stage_func(
                            json_data=json_data,
                            vars_dict=vars_dict,
                            db=db,
                            context=loader_context,
                            runtime=runtime
                        )
                    except SkipFileError as e:
                        # ⏭️ Valid file, intentionally skipped
                        loader_context['skipped_files'].append(
                            (file_info['display'], str(e))
                        )
                        release_savepoint(savepoint_name)
                        file_failed = True
                        break

                    except LoaderError as e:
                        rollback_savepoint(savepoint_name)
                        handle_failure(
                            loader_context,
                            file_info['display'],
                            e.stage or stage,
                            e,
                            live
                        )
                        file_failed = True
                        break

                    except Exception as e:
                        # Stage failed → rollback & mark file as failed
                        rollback_savepoint(savepoint_name)
                        handle_failure(
                            loader_context,
                            file_info['display'],
                            stage,
                            e,
                            live
                        )
                    
                        choice = handle_error_prompt().lower()
                        
                        if choice == "c":
                            live.start()
                            continue
                        elif choice == "a":
                            console.print("[red]❌ Aborted by user[/red]")
                            db.rollback()
                            return
                        elif choice == "d":
                            break
                        
                        file_failed = True
                        break   # ⛔ STOP STAGES FOR THIS FILE
    
                # File success → release savepoint
                if not file_failed:
                    release_savepoint(savepoint_name)
                    loader_context['success_files'].append(file_info['display'])
                
                
    
            except Exception as e:
                console.clear()
                
                rollback_savepoint(savepoint_name)
                handle_failure(
                    loader_context,
                    file_info['display'],
                    loader_context.get('current_stage', 'UNKNOWN'),
                    e,
                    live
                )
                
                
                choice = handle_error_prompt().lower()
                
                if choice == "c":
                    live.start()
                    continue
                elif choice == "a":
                    console.print("[red]❌ Aborted by user[/red]")
                    db.rollback()
                    return
                elif choice == "d":
                    break

    # -----------------------------
    # Post-run decision
    # -----------------------------
    action = prompt_post_run_action()
    action = action.lower()

    if action == "s":
        show_summary(loader_context, files)

    elif action == "a":
        console.print("[red]⚠️ Aborting — rolling back database[/red]")
        db.rollback()
        return

    # action == "d" → silent exit

if __name__ == '__main__':
    try:
        main()
        # If main finishes normally, commit any remaining changes
        # db.commit()
    except KeyboardInterrupt:
        console.print("\n[red]⚠️ Interrupted by user! Rolling back active savepoints...[/red]")
        while savepoint_counter > 0:
            rollback_savepoint(savepoint_name)
        db.rollback()
    except Exception as e:
        console.print(f"\n[red]❌ Unexpected error: {e}[/red]")
        while savepoint_counter > 0:
            rollback_savepoint(savepoint_name)
        db.rollback()
    finally:
        db.close()
        console.print("[green]✅ Database connection closed[/green]")