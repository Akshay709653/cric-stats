#!/usr/bin/env python3
import json
from pathlib import Path
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from collections import defaultdict

console = Console()
BASE_DIR = Path.cwd() / 'data'

def make_code(name: str) -> str:
    return ''.join(word[0].upper() for word in name.split())

def get_year_from_dates(dates):
    return dates[0][:4] if dates else None

def has_super_over(innings):
    return any(inning.get('super_over') == True for inning in innings)

def parse_cli_files(input_arg: str):
    files = []
    if '//' in input_arg:
        folder, file_list = input_arg.split('//')
        files = [BASE_DIR / folder / f.strip() for f in file_list.split(',')]
    elif '/[' in input_arg:
        folder, file_list = input_arg.split('/[')
        files = [BASE_DIR / folder / f.strip() + '.json' for f in file_list.rstrip(']').split(',')]
    elif input_arg.endswith('.json'):
        files = [BASE_DIR / input_arg]
    else:
        files = list((BASE_DIR / input_arg).rglob('*.json'))
    return [f for f in files if f.exists()]

def extract_match_vars(json_data):
    """Extract ALL variables for INSERT/CHECK - SAME as bulk_loader"""
    info = json_data.get('info', {})
    innings = json_data.get('innings', [])
    targets = {}
    for i, inning in enumerate(innings):
        if inning.get('target'):
            targets[i + 1] = inning['target']
    
    return {
        'competition_name': info.get('event', {}).get('name'),
        'competition_code': make_code(info.get('event', {}).get('name', '')),
        'match_type': info.get('match_type', '').upper(),
        'match_number': info.get('event', {}).get('match_number'),
        'season_year': info.get('season') or get_year_from_dates(info.get('dates', [])),
        'match_date': info.get('dates', [None])[0],
        'teams': info.get('teams', []),
        'team_type': info.get('team_type'),
        'gender': info.get('gender', 'male').lower(),
        'toss_winner': info.get('toss', {}).get('winner'),
        'toss_decision': info.get('toss', {}).get('decision'),
        'outcome': info.get('outcome', {}),
        'winner': info.get('outcome', {}).get('winner'),
        'win_by_runs': info.get('outcome', {}).get('by', {}).get('runs'),
        'win_by_wickets': info.get('outcome', {}).get('by', {}).get('wickets'),
        'method': info.get('outcome', {}).get('method'),
        'result': info.get('outcome', {}).get('result'),
        'reason': info.get('outcome', {}).get('reason'),
        'venue': info.get('venue'),
        'city': info.get('city'),
        'player_of_match': info.get('player_of_match', []),
        'officials': info.get('officials', {}),
        'balls_per_over': info.get('balls_per_over', 6),
        'overs': info.get('overs'),
        'event_stage': info.get('event', {}).get('stage'),
        'players': info.get('players', {}),
        'registry_people': info.get('registry', {}).get('people', {}),
        'innings': innings,
        'targets': targets,
    }

def debug_pipeline(vars_dict, file_path):
    """DEBUG ALL pipeline steps without DB writes"""
    console.print(f"[bold cyan]🔍 DEBUGGING: {file_path.name}[/bold cyan]")
    
    # 1. COMPETITION DEBUG
    code = vars_dict['competition_code']
    comp_data = {
        'code': code,
        'name': vars_dict['competition_name'],
        'format': vars_dict['match_type'],
        'gender': vars_dict['gender'],
        'category': vars_dict.get('cli_category') or vars_dict['team_type'],
        'ballsPerOver': vars_dict['balls_per_over']
    }
    console.print(f"[yellow]🏆 Competition → NEW? {comp_data}[/yellow]")
    
    # 2. SEASON DEBUG
    season_year = vars_dict['season_year']
    console.print(f"[blue]📅 Season → Year: {season_year}[/blue]")
    
    # 3. TEAMS DEBUG
    teams_debug = []
    for i, team in enumerate(vars_dict['teams']):
        team_name = team
        if vars_dict['gender'] == 'female' and 'women' not in team.lower():
            team_name += ' Women'
        teams_debug.append({'raw': team, 'final': team_name, 'short': make_code(team_name)})
    console.print("[green]🏏 Teams:[/green]", teams_debug)
    
    # 4. MATCH DEBUG
    match_id = f"{code}{season_year}{vars_dict['match_number']:03d}"
    status = 'completed'
    if vars_dict.get('result') == 'tie' and has_super_over(vars_dict['innings']):
        status = 'superover'
    console.print(f"[red]⚽ Match ID: {match_id} | Status: {status}[/red]")
    
    # 5. VENUE DEBUG
    venue_debug = {'name': vars_dict['venue'], 'city': vars_dict['city']}
    console.print(f"[purple]📍 Venue: {venue_debug}[/purple]")
    
    # 6. PLAYERS DEBUG (First 3 per team)
    players_debug = {}
    for team, player_list in vars_dict['players'].items():
        players_debug[team] = player_list[:3]  # First 3 players
    console.print("[cyan]👥 Players sample:[/cyan]", players_debug)
    
    # 7. DELIVERIES DEBUG (Summary)
    total_deliveries = sum(len(over.get('deliveries', [])) for inning in vars_dict['innings'] 
                          for over in inning.get('overs', []))
    console.print(f"[orange]🏏 Deliveries: {total_deliveries:,} | Innings: {len(vars_dict['innings'])}[/orange]")
    
    # 8. WICKETS DEBUG (Problem area!)
    wicket_cases = []
    for inning in vars_dict['innings']:
        for over in inning.get('overs', []):
            for delivery in over.get('deliveries', []):
                wickets = delivery.get('wickets', [])
                if len(wickets) > 1:  # MULTIPLE WICKETS = PROBLEM!
                    wicket_cases.append({
                        'over': over.get('over'),
                        'delivery_index': len(over.get('deliveries', [])),
                        'wickets': len(wickets),
                        'players_out': [w.get('player_out') for w in wickets]
                    })
    if wicket_cases:
        console.print("[bold red]🚨 MULTIPLE WICKETS FOUND![/bold red]", wicket_cases)
    else:
        console.print("[green]✅ Single wickets only[/green]")

def main():
    import argparse
    parser = argparse.ArgumentParser(description="DEBUG JSON → Schema (NO DB WRITES)")
    parser.add_argument('input', help="Files: IPL//336037.json")
    args = parser.parse_args()
    
    files = parse_cli_files(args.input)
    console.print(f"[bold green]🔍 DEBUG MODE: {len(files)} files (NO DB CHANGES)[/bold green]")
    
    for i, file_path in enumerate(files, 1):
        console.print(f"[bold yellow]=== FILE {i}/{len(files)} ===[/bold yellow]")
        console.print(f"[bold cyan]{file_path}[/bold cyan]")
        
        try:
            with open(file_path) as f:
                json_data = json.load(f)
            
            vars_dict = extract_match_vars(json_data)
            vars_dict['cli_category'] = args.category if hasattr(args, 'category') else None
            
            debug_pipeline(vars_dict, file_path)
            
        except Exception as e:
            console.print(f"[red]❌ Parse error: {str(e)}[/red]")
    
    console.print("[bold green]🎉 DEBUG COMPLETE - No database changes made![/bold green]")

if __name__ == '__main__':
    main()