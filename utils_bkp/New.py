#!/usr/bin/env python3
import os
import json
import sqlite3
import argparse
import csv
from pathlib import Path
from rich.console import Console
from collections import defaultdict

console = Console()
BASE_DIR = Path.cwd() / 'data'
DB_PATH = './dev.db'

db = sqlite3.connect(DB_PATH, check_same_thread=False)
db.execute('PRAGMA foreign_keys = ON')

# ==========================
# GLOBAL STATE
# ==========================
stage_counter = defaultdict(int)

# ==========================
# UTILITY FUNCTIONS
# ==========================
def make_code(name: str) -> str:
    """Indian Premier League → IPL"""
    return ''.join(word[0].upper() for word in name.split())

def get_year_from_dates(dates):
    """'2024-03-22' → 2024"""
    return dates[0][:4] if dates else None

def has_super_over(innings):
    """Check if ANY innings has super_over = true"""
    return any(inning.get('super_over') == True for inning in innings)

def load_csv(csv_path):
    """Load CSV to list of dicts"""
    if not csv_path.exists():
        return []
    return [dict(row) for row in csv.DictReader(csv_path.open())]

# ==========================
# SAVEPOINT MANAGEMENT
# ==========================
savepoint_counter = 0

def create_savepoint():
    global savepoint_counter
    savepoint_counter += 1
    savepoint_name = f"SP_{savepoint_counter}"
    db.execute(f"SAVEPOINT {savepoint_name}")
    console.print(f"💾 Savepoint created: [italic]{savepoint_name}[/italic]")

def release_savepoint():
    global savepoint_counter
    if savepoint_counter > 0:
        savepoint_name = f"SP_{savepoint_counter}"
        db.execute(f"RELEASE SAVEPOINT {savepoint_name}")
        console.print(f"✅ Savepoint released: [italic]{savepoint_name}[/italic]")
        savepoint_counter -= 1

def rollback_savepoint():
    global savepoint_counter
    if savepoint_counter > 0:
        savepoint_name = f"SP_{savepoint_counter}"
        db.execute(f"ROLLBACK TO SAVEPOINT {savepoint_name}")
        db.execute(f"RELEASE SAVEPOINT {savepoint_name}")
        console.print(f"🔄 Rolled back to savepoint: [italic]{savepoint_name}[/italic]")
        savepoint_counter -= 1

# ==========================
# JSON EXTRACTION
# ==========================
def extract_match_vars(json_data):
    """Extract ALL variables for INSERT/CHECK"""
    info = json_data.get('info', {})
    innings = json_data.get('innings', [])
    
    # Dynamic target extraction
    targets = {}
    for i, inning in enumerate(innings):
        if inning.get('target'):
            targets[i + 1] = inning['target']
    
    return {
        'competition_name': info.get('event', {}).get('name'),
        'competition_code': make_code(info.get('event', {}).get('name', '')),
        'match_type': info.get('match_type', '').upper(),
        'match_number': info.get('event', {}).get('match_number', 1),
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

# ==========================
# CLI + FILE PARSING
# ==========================
def parse_cli_files(input_arg: str):
    """'IPL//336037.json,1254105.json' or 'IPL/[file1,file2]'"""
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

# ==========================
# DATABASE HELPERS
# ==========================
def db_get(sql, params=()):
    cur = db.cursor()
    cur.execute(sql, params)
    return cur.fetchone()

def db_run(sql, params=()):
    cur = db.cursor()
    cur.execute(sql, params)
    db.commit()
    return cur.lastrowid

def db_get_one(sql, params=()):
    row = db_get(sql, params)
    return row[0] if row else None

# ==========================
# CORE PROCESSING PIPELINE
# ==========================

# 1. COMPETITION → SEASON → TEAMS
def process_competitions(vars_dict, args):
    code = args.code or vars_dict['competition_code']
    name = vars_dict['competition_name']
    format_ = args.format or vars_dict['match_type']
    gender = vars_dict['gender']
    category = vars_dict.get('cli_category') or vars_dict['team_type']
    ballsPerOver = vars_dict['balls_per_over']
    
    row = db_get('SELECT id FROM competition WHERE code = ? AND name = ? AND gender = ?', 
                [code, name, gender])
    if row:
        console.print(f"🔄 Competition exists: {code} - {name} ({gender}) → ID {row[0]}")
        return row[0]
    
    comp_id = db_run('INSERT INTO competition (code, name, format, gender, category, ballsPerOver) VALUES (?, ?, ?, ?, ?, ?)',
                    [code, name, format_, gender, category, ballsPerOver])
    console.print(f"🏆 NEW Competition: {code} - {name} ({gender})")
    return comp_id

def process_seasons(comp_id, season_year, args):
    row = db_get('SELECT id FROM Season WHERE competitionId = ? AND year = ?', [comp_id, season_year])
    if row:
        console.print(f"  📅 Season exists: {season_year} → ID {row[0]}")
        return row[0]
    
    season_id = db_run('INSERT INTO Season (competitionId, year) VALUES (?, ?)', [comp_id, season_year])
    console.print(f"  📅 NEW Season: {season_year} (Comp ID {comp_id}) → ID {season_id}")
    return season_id

def process_teams(vars_dict, season_id, args):
    teams_raw = vars_dict['teams']
    gender = vars_dict['gender']
    team_type = args.team_type or vars_dict['team_type']
    
    team_ids = []
    team_name_map = {}
    
    for i, team_data in enumerate(teams_raw):
        team_name = team_data
        if gender == 'female' and 'women' not in team_name.lower():
            team_name += ' Women'
        short_name = make_code(team_name)
        
        row = db_get('SELECT id FROM Team WHERE name = ?', [team_name])
        if row:
            team_id = row[0]
            console.print(f"    🏏 Team exists: {short_name} → ID {team_id}")
        else:
            team_id = db_run('INSERT INTO Team (name, shortName, teamType) VALUES (?, ?, ?)',
                           [team_name, short_name, team_type])
            console.print(f"    🏏 NEW Team: {short_name} → ID {team_id}")
        
        if not db_get('SELECT id FROM SeasonTeam WHERE seasonId = ? AND teamId = ?', [season_id, team_id]):
            db_run('INSERT INTO SeasonTeam (seasonId, teamId) VALUES (?, ?)', [season_id, team_id])
        
        team_ids.append(team_id)
        team_name_map[team_data.lower()] = team_id
    
    return team_ids, team_name_map

# 2. VENUE → MATCH
def process_venues(vars_dict):
    venue_name = vars_dict['venue']
    if not venue_name:
        return None
    
    row = db_get('SELECT id FROM Venue WHERE name = ?', [venue_name])
    if row:
        console.print(f"    🏟️ Venue exists: {venue_name} → ID {row[0]}")
        return row[0]
    
    venue_id = db_run('INSERT INTO Venue (name, city) VALUES (?, ?)', 
                     [venue_name, vars_dict['city']])
    console.print(f"    🏟️ NEW Venue: {venue_name}, {vars_dict['city']} → ID {venue_id}")
    return venue_id

def process_matches(vars_dict, season_id, season_year, team_ids, venue_id, team_name_map, args):
    code = args.code or vars_dict['competition_code']
    match_number = vars_dict['match_number']
    match_id = f"{code}{season_year}{match_number:03d}"
    
    if db_get('SELECT id FROM Match WHERE matchId = ?', [match_id]):
        row = db_get('SELECT id FROM Match WHERE matchId = ?', [match_id])
        console.print(f"    ⚔️ Match exists: {match_id} → ID {row[0]}")
        return row[0]
    
    match_date = vars_dict['match_date'][:10] if vars_dict['match_date'] else None
    team_name_map = {vars_dict['teams'][i].lower(): team_ids[i] for i in range(len(team_ids))}
    
    toss_winner_id = team_name_map.get(vars_dict['toss_winner'].lower()) if vars_dict.get('toss_winner') else None
    winner_id = team_name_map.get(vars_dict['winner'].lower()) if vars_dict.get('winner') else None
    
    # Status logic
    result = vars_dict.get('result')
    innings = vars_dict['innings']
    if result == 'tie' and has_super_over(innings):
        status, method = 'completed', 'superover'
    elif result == 'no result':
        status = 'rain_abandoned' if vars_dict.get('reason') == 'rain' else 'no_result'
        method = 'normal'
    elif result == 'tie':
        status, method = 'tie', 'normal'
    else:
        status, method = 'completed', vars_dict.get('method', 'normal')
    
    if method == 'D/L':
        method = 'DLS'
    method = method or 'normal'  # NULL/None → 'normal'
    
    match_row_id = db_run('''
        INSERT INTO Match (matchId, seasonId, team1Id, team2Id, venueId, date, status, stage, 
                          tossWinnerId, tossDecision, winnerTeamId, winByRuns, winByWickets, 
                          ballsPerOver, method)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', [match_id, season_id, team_ids[0], team_ids[1], venue_id, match_date, status, 
          vars_dict.get('event_stage'), toss_winner_id, vars_dict['toss_decision'], winner_id,
          vars_dict['win_by_runs'], vars_dict['win_by_wickets'], vars_dict.get('balls_per_over', 6), method])
    
    console.print(f"    ⚔️ NEW Match: {match_id} → ID {match_row_id}")
    return match_row_id

# 3. PLAYERS SYSTEM
def process_players(vars_dict, match_row_id, season_id, team_ids, args):
    players = vars_dict['players']
    registry = vars_dict['registry_people']
    csv_data = {
        'people': load_csv(BASE_DIR / 'players/people.csv'),
        'cricket': load_csv(BASE_DIR / 'players/cricket-players.csv'),
        'names': load_csv(BASE_DIR / 'players/names.csv')
    }
    
    for team_name, player_names in players.items():
        team_id = next((team_ids[vars_dict['teams'].index(raw_team)] 
                       for raw_team in vars_dict['teams'] if raw_team.lower() == team_name.lower()), None)
        
        if not team_id:
            console.print(f"    ⚠️ Team not found: {team_name}")
            continue
            
        for player_name in player_names:
            process_single_player(player_name, match_row_id, team_id, registry, csv_data)

def get_player_by_registry(registry_id):
    if not registry_id:
        return None
    row = db_get('SELECT id FROM Player WHERE registryId = ?', [registry_id])
    return row[0] if row else None

def process_single_player(player_name, match_id, team_id, registry, csv_data):
    identifier = registry.get(player_name)
    
    # Check existing player
    if identifier:
        people_row = next((row for row in csv_data['people'] if row['identifier'] == identifier), None)
        key_cricinfo = people_row['key_cricinfo'] if people_row else None
        
        if key_cricinfo:
            row = db_get('SELECT id FROM Player WHERE keyCricinfo = ? OR registryId = ?', 
                        [key_cricinfo, identifier])
            if row:
                player_id = row[0]
                console.print(f"      🏏 Player exists: {player_name} → ID {player_id}")
                link_match_player(match_id, team_id, player_id)
                return {'id': player_id}
    
    if db_get('SELECT id FROM Player WHERE name = ?', [player_name]):
        player_id = db_get_one('SELECT id FROM Player WHERE name = ?', [player_name])
        console.print(f"      🏏 Player exists (name): {player_name} → ID {player_id}")
        link_match_player(match_id, team_id, player_id)
        return {'id': player_id}
    
    # Create minimal player + enrich from CSV
    player_data = create_minimal_player(player_name, identifier, csv_data)
    if player_data:
        link_match_player(match_id, team_id, player_data['id'])
        process_player_aliases(identifier, player_data['id'], player_data['name'], csv_data['names'])
    return player_data

def create_minimal_player(player_name, identifier, csv_data):
    player_data = {
        'name': player_name, 'keyCricinfo': None, 'registryId': identifier,
        'country': None, 'role': None, 'battingStyle': None, 'bowlingStyle': None,
        'status': 'active', 'dead': False
    }
    
    if identifier:
        people_row = next((row for row in csv_data['people'] if row['identifier'] == identifier), None)
        if people_row:
            player_data['keyCricinfo'] = people_row['key_cricinfo']
            key_cricinfo = people_row['key_cricinfo']
            cricket_row = next((row for row in csv_data['cricket'] if row['ID'] == key_cricinfo), None)
            if cricket_row:
                player_data.update({
                    'name': cricket_row.get('NAME', player_name),
                    'country': cricket_row.get('COUNTRY'),
                    'role': cricket_row.get('Playing role'),
                    'battingStyle': cricket_row.get('Batting style'),
                    'bowlingStyle': cricket_row.get('Bowling style'),
                    'status': 'inactive' if cricket_row.get('Died') else 'active',
                    'dead': bool(cricket_row.get('Died'))
                })
        
        db_run('INSERT OR IGNORE INTO Player (name, country, role, battingStyle, bowlingStyle, keyCricinfo, registryId, status, dead) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
              [player_data['name'], player_data['country'], player_data['role'], player_data['battingStyle'], 
               player_data['bowlingStyle'], player_data['keyCricinfo'], player_data['registryId'], 
               player_data['status'], player_data['dead']])
        
        player_id = db_get_one('SELECT id FROM Player WHERE registryId = ?', [identifier])
        if player_id:
            console.print(f"      🏏 Player created: {player_name} → ID {player_id}")
            player_data['id'] = player_id
            return player_data
    
    console.print(f"      ❌ Player failed: {player_name}")
    return None

def link_match_player(match_id, team_id, player_id):
    db_run('INSERT OR IGNORE INTO MatchPlayer (matchId, teamId, playerId) VALUES (?, ?, ?)',
           [match_id, team_id, player_id])
    console.print(f"        🔗 MatchPlayer: P{player_id}")

def process_player_aliases(identifier, player_id, main_name, names_data):
    for row in names_data:
        if row['identifier'] == identifier and len(row['name']) >= 2:
            if not db_get('SELECT id FROM PlayerAlias WHERE playerId = ? AND alias = ?', 
                         [player_id, row['name']]):
                db_run('INSERT INTO PlayerAlias (playerId, alias) VALUES (?, ?)', [player_id, row['name']])

# 4. DELIVERIES → WICKETS → INNINGS SUMMARY
def process_deliveries(vars_dict, match_row_id, team_ids, team_name_map, registry):
    innings = vars_dict['innings']
    total_deliveries = 0
    
    console.print(f"      🎾 Processing {len(innings)} innings...")
    
    for i, inning in enumerate(innings):
        overs = inning.get('overs', [])
        inning_num = i + 1
        inning_deliveries = 0
        
        for over_obj in overs:
            over_num = int(str(over_obj.get('over', 0)).split('.')[0])
            legal_ball_counter = over_ball_counter = 0
            
            for delivery in over_obj.get('deliveries', []):
                total_deliveries += 1
                inning_deliveries += 1
                over_ball_counter += 1
                
                # Player IDs
                batter_id = get_player_by_registry(registry.get(delivery.get('batter')))
                bowler_id = get_player_by_registry(registry.get(delivery.get('bowler')))
                non_striker_id = get_player_by_registry(registry.get(delivery.get('non_striker')))
                
                # Runs + Extras
                runs_data = delivery.get('runs', {})
                extras_obj = delivery.get('extras', {})
                extras_type_id = get_extras_type_id(extras_obj)
                is_legal_delivery = not is_illegal_extra(extras_obj)
                
                if is_legal_delivery:
                    legal_ball_counter += 1
                
                # Insert delivery
                delivery_db_id = db_run("""
                    INSERT OR IGNORE INTO Delivery (
                        matchId, inning, over, ball, legalBall, batterId, bowlerId, nonStrikerId,
                        runsBatter, runsExtras, extrasTypeId, legalDelivery
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, [match_row_id, inning_num, over_num, over_ball_counter, legal_ball_counter,
                      batter_id, bowler_id, non_striker_id, runs_data.get('batter', 0),
                      runs_data.get('extras', 0), extras_type_id, 1 if is_legal_delivery else 0])
                
                # Wickets
                if delivery.get('wickets') and delivery_db_id:
                    process_wickets(delivery['wickets'], delivery_db_id, match_row_id, registry)
        
        process_innings_summary(match_row_id, inning_num, vars_dict)
        console.print(f"        📊 Inning {inning_num}: {inning_deliveries} deliveries")
    
    console.print(f"        🎾 [bold green]{total_deliveries} total deliveries[/bold green]")

def get_extras_type_id(extras_obj):
    if not extras_obj:
        return None
    for extra_name in extras_obj:
        row = db_get('SELECT id FROM ExtrasType WHERE name = ?', [extra_name.lower()])
        if row:
            return row[0]
    return None

def is_illegal_extra(extras_obj):
    return extras_obj and any(k.lower() in ['wides', 'noballs'] for k in extras_obj)

def process_wickets(wickets, delivery_db_id, match_row_id, registry):
    for wicket in wickets:
        player_out_name = wicket.get('player_out')
        if not player_out_name:
            continue
        
        out_identifier = registry.get(player_out_name)
        player_out_id = get_player_by_registry(out_identifier)
        
        if not player_out_id or not delivery_db_id:
            continue
        
        bowler_id = get_player_by_registry(registry.get(wicket.get('bowler')))
        
        wicket_db_id = db_run("""
            INSERT INTO Wicket (deliveryId, matchId, playerOutId, bowlerId, kind)
            VALUES (?, ?, ?, ?, ?)
        """, [delivery_db_id, match_row_id, player_out_id, bowler_id, wicket.get('kind', '')])
        
        for fielder_name_obj in wicket.get('fielders', []):
            fielder_name = (fielder_name_obj.get('name') if isinstance(fielder_name_obj, dict) 
                          else fielder_name_obj)
            if fielder_name:
                fielder_id = get_player_by_registry(registry.get(fielder_name))
                if fielder_id:
                    db_run('INSERT OR IGNORE INTO WicketFielder (wicketId, fielderId) VALUES (?, ?)',
                          [wicket_db_id, fielder_id])

def process_innings_summary(match_id, inning_num, vars_dict):
    balls_per_over = vars_dict.get('balls_per_over', 6)
    
    cur = db.cursor()
    cur.execute("""
        SELECT COALESCE(SUM(runsBatter + runsExtras), 0),
               COUNT(CASE WHEN w.id IS NOT NULL THEN 1 END),
               COUNT(CASE WHEN legalDelivery=1 THEN 1 END)
        FROM Delivery d LEFT JOIN Wicket w ON d.id = w.deliveryId
        WHERE d.matchId = ? AND d.inning = ?
    """, [match_id, inning_num])
    
    row = cur.fetchone()
    if row and row[0] > 0:
        legal_balls = row[2] or 0
        overs_display = f"{legal_balls // balls_per_over}.{legal_balls % balls_per_over}"
        
        targets = vars_dict.get('targets', {})
        target_runs = targets.get(inning_num, {}).get('runs')
        target_overs = targets.get(inning_num, {}).get('overs')
        
        db_run("""
            INSERT OR REPLACE INTO InningsSummary 
            (matchId, inning, runs, wickets, overs, targetRuns, targetOvers)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, [match_id, inning_num, row[0], row[1] or 0, overs_display, target_runs, target_overs])

# 5. AWARDS + OFFICIALS
def process_awards(vars_dict, match_id, season_id):
    pom_names = vars_dict.get('player_of_match', [])
    if not isinstance(pom_names, list):
        pom_names = [pom_names]
    
    registry = vars_dict['registry_people']
    for player_name in pom_names:
        if player_name:
            identifier = registry.get(player_name)
            if identifier:
                player_id = get_player_by_registry(identifier)
                if player_id:
                    db_run('INSERT OR IGNORE INTO Award (matchId, seasonId, playerId, type) VALUES (?, ?, ?, ?)',
                          [match_id, season_id, player_id, 'player_of_match'])

def process_officials(vars_dict, match_id):
    officials = vars_dict['officials']
    for role, names in officials.items():
        names_list = names if isinstance(names, list) else [names]
        for name in names_list:
            if not name:
                continue
            official_id = db_get_one('SELECT id FROM Official WHERE name = ?', [name])
            if not official_id:
                official_id = db_run('INSERT INTO Official (name) VALUES (?)', [name])
            
            if not db_get('SELECT id FROM MatchOfficial WHERE matchId = ? AND officialId = ? AND role = ?',
                         [match_id, official_id, role]):
                db_run('INSERT INTO MatchOfficial (matchId, officialId, role) VALUES (?, ?, ?)',
                      [match_id, official_id, role])

# ==========================
# MAIN ORCHESTRATOR
# ==========================
def main():
    parser = argparse.ArgumentParser(description="Bulk JSON → SQLite")
    parser.add_argument('input', help="Files: IPL//336037.json,1254105.json")
    parser.add_argument('--code', help="Competition code override")
    parser.add_argument('--format', help="Match format override")
    parser.add_argument('--season', help="Season override")
    parser.add_argument('--category', help="Category override")
    parser.add_argument('--team-type', dest='team_type', help="Team type override")
    args = parser.parse_args()
    
    files = parse_cli_files(args.input)
    console.print(f"📁 Loading {len(files)} files")
    
    for file_path in files:
        console.print(f"🏏 [bold cyan]Processing {file_path.name}[/bold cyan]")
        console.print("=" * 60)
        
        # Create savepoint for this file
        create_savepoint()
        
        try:
            # Load JSON
            with open(file_path) as f:
                json_data = json.load(f)
            vars_dict = extract_match_vars(json_data)
            vars_dict['cli_category'] = args.category
            season_year = args.season or vars_dict['season_year']
            
            # 🔥 COMPLETE PIPELINE
            comp_id = process_competitions(vars_dict, args)
            season_id = process_seasons(comp_id, season_year, args)
            team_ids, team_name_map = process_teams(vars_dict, season_id, args)
            venue_id = process_venues(vars_dict)
            match_id = process_matches(vars_dict, season_id, season_year, team_ids, venue_id, team_name_map, args)
            
            process_players(vars_dict, match_id, season_id, team_ids, args)
            process_awards(vars_dict, match_id, season_id)
            process_officials(vars_dict, match_id)
            process_deliveries(vars_dict, match_id, team_ids, team_name_map, vars_dict['registry_people'])
            
            console.print(f"✅ [bold]{file_path.name}[/bold]: C[{comp_id}]→S[{season_id}]→M[{match_id}]")
            console.print(f"✅ [bold green]Match COMPLETE![/bold green]")
            
            # All good - release savepoint (commit this file)
            release_savepoint()
            
        except Exception as e:
            console.print(f"❌ [bold red]ERROR processing {file_path.name}:[/bold red] {str(e)}")
            console.print("🔄 Rolling back this file only...")
            rollback_savepoint()
            console.print("-" * 60)
            continue
        
        console.print("-" * 60)

if __name__ == '__main__':
    try:
        main()
        # Final commit for any pending transactions
        db.commit()
        console.print("🎉 [bold green]Bulk processing COMPLETE![/bold green]")
    except KeyboardInterrupt:
        console.print("
⚠️ Interrupted - rolling back active savepoints...")
        while savepoint_counter > 0:
            rollback_savepoint()
        db.rollback()
        db.close()
        console.print("👋 Database connection closed")
    finally:
        db.close()