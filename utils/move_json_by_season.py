#!/usr/bin/env python3
import os
import json
import sys
import shutil
from pathlib import Path
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from datetime import datetime

console = Console()
BASE_DIR = Path('data')

def move_file_by_season(file_path: Path, competition: str):
    """Move JSON by extracted season (info.season or dates[0])"""
    try:
        raw = file_path.read_text('utf8')
        data = json.loads(raw)
        
        # Extract season (exact Node.js logic)
        season = data.get('info', {}).get('season')
        
        # Fallback to date (Node.js logic)
        if not season and 'info' in data and 'dates' in data['info'] and data['info']['dates']:
            season = datetime.fromisoformat(data['info']['dates'][0] + 'T00:00:00').year
        
        if not season:
            console.print(f"⚠️ Season not found → skipped: {file_path.name}", style="yellow")
            return {'status': 'skipped', 'file': file_path.name}
        
        season_dir = BASE_DIR / competition / str(season)
        season_dir.mkdir(parents=True, exist_ok=True)
        
        dest_path = season_dir / file_path.name
        shutil.move(str(file_path), str(dest_path))
        
        console.print(f"✅ {file_path.name} → {competition}/{season}/", style="green")
        return {'status': 'moved', 'file': file_path.name, 'season': season}
        
    except Exception as err:
        console.print(f"❌ Failed {file_path.name}: {err}", style="red")
        return {'status': 'error', 'file': file_path.name, 'reason': str(err)}

def main():
    if len(sys.argv) < 2:
        console.print("❌ Usage: python3 utils/move_json_by_season.py <COMPETITION> [file.json]", style="red")
        sys.exit(1)
    
    competition = sys.argv[1]
    input_file = sys.argv[2] if len(sys.argv) > 2 else None
    
    competition_dir = BASE_DIR / competition
    if not competition_dir.exists():
        console.print(f"❌ Competition folder not found: {competition_dir}", style="red")
        sys.exit(1)
    
    # Single file or all
    files = []
    if input_file:
        file_path = competition_dir / input_file
        if not file_path.exists():
            console.print(f"❌ File not found: {file_path}", style="red")
            sys.exit(1)
        files = [file_path]
    else:
        files = list(competition_dir.glob('*.json'))
    
    if not files:
        console.print("⚠️ No JSON files found", style="yellow")
        return
    
    console.print(f"📄 Processing [bold]{len(files)}[/] file(s) in [blue]{competition}[/]")
    
    summary = {'moved': 0, 'skipped': 0, 'error': 0}
    results = []
    
    for file_path in files:
        result = move_file_by_season(file_path, competition)
        results.append(result)
        summary[result['status']] += 1
    
    # Rich summary table (better than Node.js)
    table = Table(title="📊 SUMMARY")
    table.add_column("Status", style="cyan")
    table.add_column("Count", justify="right", style="magenta")
    for status, count in summary.items():
        table.add_row(status.title(), str(count))
    
    console.print(Panel(table, title=f"[bold green]Competition: {competition}[/]", border_style="green"))
    console.print(f"[dim]Processed: {len(results)} files[/]")

if __name__ == '__main__':
    main()
