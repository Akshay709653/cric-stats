# utils/data_load/stage_loaders.py

#context["stage_status"]["Teams"] = f"{len(teams)} Teams"
#context["stage_status"]["Matches"] = f"{num_matches} Match"

import csv
import sqlite3
from db_utils import db
from dashboard_utils import render_dashboard 
from errors import ValidationError, StageLoadError, StageDataError
from pathlib import Path

BASE_DIR = Path.cwd() / 'data'


def load_csv(csv_path):
    """Load CSV to list of dicts"""
    if not csv_path.exists():
        return []
    return [dict(row) for row in csv.DictReader(csv_path.open())]
 
   
def db_get(sql, params=()):
    cur = db.cursor()
    cur.execute(sql, params)
    return cur.fetchone()


def db_get_one(sql, params=()):
    row = db_get(sql, params)
    return row[0] if row else None

    
def db_execute(sql, params=()):  
    """Execute WITHOUT commit - for INSERT/UPDATE/DELETE"""
    cur = db.cursor()
    cur.execute(sql, params)
    return cur.lastrowid


def make_code(name: str) -> str:
    """Indian Premier League → IPL"""
    return ''.join(word[0].upper() for word in name.split())


def safe_lower(value):
    return value.lower() if isinstance(value, str) else ""


def safe_upper(value):
    return value.upper() if isinstance(value, str) else ""
    

def has_super_over(innings):
    """Check if ANY innings has super_over = true"""
    return any(inning.get('super_over') == True for inning in innings)


def resolve_match_outcome(*, vars_dict, innings, team_name_map):
    """
    Resolve match status, method, winner_id, and result message
    """

    outcome = vars_dict.get("outcome", {}) or {}
    result = safe_lower(vars_dict.get("result"))
    reason = safe_lower(vars_dict.get("reason"))
    raw_method = safe_upper(vars_dict.get("method"))

    win_by_runs = vars_dict.get("win_by_runs")
    win_by_wickets = vars_dict.get("win_by_wickets")

    # Detect conditions
    is_tie = result == "tie"
    is_no_result = result == "no result"
    has_eliminator = bool(outcome.get("eliminator"))
    super_over_played = has_eliminator or has_super_over(innings)

    # Resolve winner name
    winner_name = None
    if outcome.get("winner"):
        winner_name = outcome["winner"]          # Normal win
    elif has_eliminator:
        winner_name = outcome["eliminator"]      # Super over winner

    winner_id = team_name_map.get(winner_name.lower()) if winner_name else None

    # Status logic
    if is_no_result:
        status = "rain_abandoned" if reason == "rain" else "no_result"
    elif is_tie:
        status = "completed" if super_over_played else "tie"
    else:
        status = "completed"

    # Method logic
    if super_over_played:
        method = "superover"
    elif raw_method in ("D/L", "DLS"):
        method = "DLS"
    else:
        method = "normal"

    # Dashboard-friendly result message
    if winner_name:
        winner_display = " ".join(w.capitalize() for w in winner_name.split())
        if win_by_runs:
            result_msg = f"{winner_display} won by {win_by_runs} runs"
        elif win_by_wickets:
            result_msg = f"{winner_display} won by {win_by_wickets} wickets"
        elif super_over_played:
            result_msg = f"{winner_display} won via Super Over"
        else:
            result_msg = f"{winner_display} won"
    elif is_tie:
        result_msg = "Match tied"
    else:
        result_msg = "No result"

    return {
        "status": status,
        "method": method,
        "winner_id": winner_id,
        "winner_name": winner_name,
        "result_msg": result_msg
    }
    

def load_competition(*, json_data, vars_dict, args, db, runtime, context, live=None):
    """
    Load competition master data
    """
    
    try:
        code = vars_dict.get("competition_code")
        name = vars_dict.get("competition_name")  # None if missing
        format_ = vars_dict.get("cli_format") or vars_dict.get("match_type")
        category = vars_dict.get("cli_category") or vars_dict.get("team_type")
        gender = vars_dict.get("gender")  # None if not present
        balls_per_over = vars_dict.get("balls_per_over", 6)
      
        # Check if Competition exists
        comp_id = db_get_one(
            """
            SELECT id FROM Competition 
            WHERE code = ? AND name = ? AND gender = ?
            """,
            [code, name, gender]
        )
        
        if comp_id:
            runtime.competition_id = comp_id
            context["stage_status"]["Competition"] = f"{name} ({code})"
            context["stage_badge"]["Competition"] = "↺"   # exists
        else:
            comp_id = db_execute(
                """
                INSERT INTO Competition (code, name, format, category, gender, ballsPerOver) 
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [code, name, format_, category, gender, balls_per_over]
            )
            runtime.competition_id = comp_id
            context["stage_status"]["Competition"] = f"{name} ({code})"
            context["stage_badge"]["Competition"] = "✔"        # created
            
        # Refresh dashboard live
        if live: live.update(render_dashboard(context))

    except (sqlite3.OperationalError, sqlite3.ProgrammingError, sqlite3.IntegrityError, TypeError, ValueError) as e:
        # ❌ Wrap any DB/type errors
        raise StageLoadError(
            stage="Competition",
            message=f"DB operation failed",
            reason=str(e)
        )
        
    
def load_season(*, json_data, vars_dict, args, db, runtime, context, live=None):
    """
    Load season data
    """
    #  Validate dependency
    try:
        comp_id = runtime.competition_id
        if not comp_id: raise StageLoadError(stage="Season", message="season_id missing (load_competition not executed?)")
        
        season_year = vars_dict.get("season_year")
        
        # Check if season exists
        season_id = db_get_one(
            """
            SELECT id FROM Season
            WHERE competitionId = ? AND year = ?
            """,
            [comp_id, season_year]
        )

        if season_id:
            runtime.season_id = season_id
            context["stage_status"]["Season"] = f"Season {season_year}"
            context["stage_badge"]["Season"] = "↺"   # exists
        else:
            season_id = db_execute(
                """
                INSERT INTO Season (competitionId, year)
                VALUES (?, ?)
                """,
                [comp_id, season_year]
            )
            runtime.season_id = season_id
            context["stage_status"]["Season"] = f"Season {season_year}"
            context["stage_badge"]["Season"] = "✔"        # created
            
        if live: live.update(render_dashboard(context))

    except (sqlite3.OperationalError, sqlite3.ProgrammingError, sqlite3.IntegrityError, TypeError, ValueError) as e:
        raise StageLoadError(
            stage="Season",
            message="Failed to load season",
            reason=str(e)
        )
   

def load_teams(*, json_data, vars_dict, args, db, runtime, context, live=None):
    """
    Load teams for this match
    """

    try:
        season_id = runtime.season_id
        if not season_id: raise StageLoadError(stage="Teams", message="season_id missing (load_season not executed?)")

        gender = vars_dict.get("gender") 
        teams_raw = vars_dict.get("teams", [])
        team_type = vars_dict.get("cli_team_type") or vars_dict.get("team_type")
        
        display_names = []
    
        for team_name in teams_raw:
            short_name = make_code(team_name)
            display_names.append(team_name)

            team_id = db_get_one(
                """
                SELECT id FROM Team 
                WHERE name = ? AND shortName = ? AND gender = ?
                """,
                [team_name, short_name, gender]
            )
            
            if not team_id:
                team_id = db_execute(
                    """
                    INSERT INTO Team (name, shortName, teamType, gender)
                    VALUES (?, ?, ?, ?)
                    """,
                    [team_name, short_name, team_type, gender]
                )

            # Update runtime context (last processed team)
            runtime.team_name_map[team_name.lower()] = team_id
            
            # Mapping for SeasonTeam
            seasonTeam_id = db_get_one(
                """
                SELECT id FROM SeasonTeam 
                WHERE seasonId = ? AND teamId = ? 
                """,
                [season_id, team_id]
            )
            
            if not seasonTeam_id:
                seasonTeam_id = db_execute(
                    """
                    INSERT INTO SeasonTeam (seasonId, teamId) 
                    VALUES (?, ?)
                    """,
                    [season_id, team_id]
                )
                
            runtime.seasonTeam_id = seasonTeam_id
            
            # Update dashboard context
            context["stage_status"]["Teams"] = " vs ".join(display_names)
            context["stage_badge"]["Teams"] = "✔"
            if live: live.update(render_dashboard(context))
    
    except (sqlite3.OperationalError, sqlite3.ProgrammingError, sqlite3.IntegrityError, TypeError, ValueError) as e:
        raise StageLoadError(stage="Teams", message="Failed to load teams", reason=str(e))


def load_matches(*, json_data, vars_dict, args, db, runtime, context, live=None):
    """
    Load match metadata ( Venue, Match)
    """
    
    try: 
        # Venue
        venue_name = vars_dict.get("venue")
        city = vars_dict.get("city")
        
        venue_id = db_get_one(
            """
            SELECT id FROM Venue 
            WHERE name = ? AND city = ?
            """,
            [venue_name, city]
        )
        
        if not venue_id:
            venue_id = db_execute(
                """
                INSERT INTO Venue (name, city)
                VALUES (?, ?)""",
                [venue_name, city]
            )
            
        runtime.venue_id = venue_id
        
        # Match fields
        season_id = runtime.season_id 
        if not season_id: raise StageLoadError(stage="Matches", message="season_id missing (load_season not executed?)")
            
        team_name_map = runtime.team_name_map 
        if not team_name_map: raise StageLoadError(stage="Matches", message="team_name_map missing (load_teams not executed?)")
        
        match_number = vars_dict.get('match_number')  # Returns None if key not present
        match_date = vars_dict.get("match_date")
        match_date = match_date[:10] if match_date else None
        stage = (vars_dict.get('event_stage') or "").lower()
        toss_winner = (vars_dict.get("toss_winner") or "").lower() 
        toss_decision = vars_dict.get('toss_decision')  
        
        win_by_runs = vars_dict.get('win_by_runs')
        win_by_wickets = vars_dict.get('win_by_wickets') 
        innings = vars_dict.get("innings", []) 
        balls_per_over = vars_dict.get("balls_per_over", 6)
        innings = vars_dict.get("innings", [])
        
        team_ids_sorted = [team_id for team_name, team_id in sorted(team_name_map.items())]
        team1_id, team2_id = team_ids_sorted[:2]  # first two teams alphabetically
        
        toss_winner_id = team_name_map.get(toss_winner.lower()) if toss_winner else None
         
        outcome_data = resolve_match_outcome(
            vars_dict=vars_dict,
            innings=innings,
            team_name_map=team_name_map
        )
        
        status = outcome_data["status"]
        method = outcome_data["method"]
        winner_id = outcome_data["winner_id"]
        result_msg = outcome_data["result_msg"]
                
        
        match_id = db_get_one(
            """
            SELECT id FROM Match 
            WHERE seasonId = ? AND stage = ? AND date = ? AND team1Id = ? AND team2Id = ?
            """,
            [season_id, stage, match_date, team1_id, team2_id]
        )
        
        if not match_id:
            match_id = db_execute(
                """
                INSERT INTO Match (seasonId, team1Id, team2Id, venueId, matchNumber, date, status, method, stage, 
                    tossWinnerId, tossDecision, winnerTeamId, winByRuns, winByWickets, ballsPerOver)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [season_id, team1_id, team2_id, venue_id, match_number, match_date, status, method, stage,
                toss_winner_id, toss_decision, winner_id, win_by_runs, win_by_wickets, balls_per_over]
            )
                
        runtime.match_id = match_id
        
        # Dashboard message
        # Optional match number
        match_no_str = f"Match {match_number}" if match_number else ""
        
        # Update dashboard context
        context["stage_status"]["Matches"] = f"{match_no_str} | {result_msg}"
        context["stage_badge"]["Matches"] = "✔"
        if live: live.update(render_dashboard(context))
        
    except (sqlite3.OperationalError, sqlite3.ProgrammingError, sqlite3.IntegrityError, TypeError, ValueError) as e:
        raise StageLoadError(stage="Matches", message="Failed to load Match data", reason=str(e))
    

def load_officials(*, json_data, vars_dict, args, db, runtime, context, live=None):
    """
    Load match officials (umpires, referees, tv umpires, etc.)
    """
    try: 
        match_id = runtime.match_id 
        if not match_id: raise StageLoadError(stage="Officials", message="match_id missing (load_matches not executed?)")
        
        officials = vars_dict.get("officials")
        # No officials block or wrong type → silently skip
        if not officials or not isinstance(officials, dict): return
        
        for role, names in officials.items():
            # Skip invalid / empty roles
            if not role or not names: continue
        
        role_clean = role.strip().lower()

        # Normalize names to list
        if not isinstance(names, list): names = [names]
        
        for name in names:
            if not name or not isinstance(name, str): continue
        
            name_clean = name.strip()
            if not name_clean: continue
            
            # Get or insert Official
            official_id = db_get_one(
                "SELECT id FROM Official WHERE name = ?",
                [name_clean]
            )

            if not official_id:
                official_id = db_execute(
                    "INSERT INTO Official (name) VALUES (?)",
                    [name_clean]
                )
                
            exists = db_get_one(
                """
                SELECT id FROM MatchOfficial
                WHERE matchId = ? AND officialId = ? AND role = ?
                """,
                [match_id, official_id, role_clean]
            )

            if not exists:
                db_execute(
                    """
                    INSERT INTO MatchOfficial (matchId, officialId, role)
                    VALUES (?, ?, ?)
                    """,
                    [match_id, official_id, role_clean]
                )
        context["stage_status"]["Officials"] = f"Processed Officials "     
        context["stage_badge"]["Officials"] = "✔"
        if live: live.update(render_dashboard(context))
                
    except (sqlite3.OperationalError, sqlite3.ProgrammingError, sqlite3.IntegrityError, TypeError, ValueError) as e:
        raise StageLoadError(stage="Officials", message="Failed to load Officials data", reason=str(e))


def process_team_players(*, team_players, team_id, match_id, registry_people_map, csv_data , db, runtime, context, live=None):
    if not isinstance(team_players, list):
        return

    for player in team_players:
        process_single_player(
            player=player,
            team_id=team_id,
            match_id=match_id,
            registry_people_map=registry_people_map,
            csv_data=csv_data,
            db=db,
            runtime=runtime,
            context=context,
            live=live
        )


def process_single_player(*, player, team_id, match_id, registry_people_map, csv_data , db, runtime, context, live=None):
    player_name = normalize_name(player)
    if not player_name: return

    registry_key = registry_people_map.get(player_name.lower())
    cricinfo_key = extract_cricinfo_id(registry_key, csv_data)
    
    player_id = resolve_or_create_player(
        player_name=player_name,
        cricinfo_key=cricinfo_key,
        registry_key=registry_key,
        team_id=team_id,
        match_id=match_id,
        csv_data=csv_data,
        db=db,
        runtime= runtime
    )
    
    runtime.player_map[player_name.lower()] = player_id
    link_match_player(match_id, team_id, player_id)
    
    context["last_event"] = f"Processed player ( {player_id} - {player_name} )"
    if live: live.update(render_dashboard(context))


def resolve_or_create_player(*, player_name, cricinfo_key, registry_key, team_id, match_id, csv_data, db, runtime):
    if cricinfo_key or registry_key:
        player_id = db_get_one(
            """
            SELECT id FROM Player 
            WHERE keyCricinfo = ? OR registryId = ?
            """,
            [cricinfo_key, registry_key]
        )
        if player_id: return player_id
        
    # Fallback check for name
    player_id = db_get_one('SELECT id FROM Player WHERE name = ?', [player_name])
    if player_id: return player_id
    
    # Create new minimal player + enrich from CSV
    player_data = create_minimal_player(player_name, registry_key, csv_data, db)
    if player_data:
        process_player_aliases(registry_key, player_data['id'], player_data['name'], csv_data['names'])
        return player_data['id']
        
    return None


def link_match_player(match_id, team_id, player_id):
    db_execute(
        """
        INSERT OR IGNORE INTO MatchPlayer (matchId, teamId, playerId) 
        VALUES (?, ?, ?)
        """,
        [match_id, team_id, player_id]
    )


def process_player_aliases(registry_key, player_id, main_name, names_data):
    for row in names_data:
        if row['identifier'] == registry_key and len(row['name']) >= 2:
            if not db_get('SELECT id FROM PlayerAlias WHERE playerId = ? AND alias = ?', [player_id, row['name']]):
                db_execute('INSERT INTO PlayerAlias (playerId, alias) VALUES (?, ?)', [player_id, row['name']])


def normalize_name(name):
    if not name: return None
    return name.strip()
 
    
def extract_cricinfo_id(registry_key, csv_data):
    if registry_key: 
        people_row = next((row for row in csv_data['people'] if row['identifier'] == registry_key), None)
        return people_row['key_cricinfo'] if people_row else None


def create_minimal_player(player_name, registry_key, csv_data, db):
    player_data = {
        'name': player_name, 'keyCricinfo': None, 'registryId': registry_key, 'country': None, 
        'role': None, 'battingStyle': None, 'bowlingStyle': None, 'status': 'active', 'dead': False
    }
    
    if registry_key:
        people_row = next((row for row in csv_data['people'] if row['identifier'] == registry_key), None)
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
        
        db_execute(
            """
            INSERT INTO Player (name, country, role, battingStyle, bowlingStyle, keyCricinfo, registryId, status, dead) 
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [player_data['name'], player_data['country'], player_data['role'], player_data['battingStyle'], player_data['bowlingStyle'],
            player_data['keyCricinfo'], player_data['registryId'], player_data['status'], player_data['dead']]
        )
        
        player_id = db_get_one('SELECT id FROM Player WHERE registryId = ?', [registry_key])
        if player_id:
            player_data['id'] = player_id
            return player_data
    
    return None


def load_players(*, json_data, vars_dict, args, db, runtime, context, live=None):
    """
    Load match players (global player system)
    """
    try:
        match_id = runtime.match_id 
        if not match_id: raise StageLoadError(stage="Players", message="match_id missing (load_matches not executed?)")

        team_name_map = runtime.team_name_map 
        if not team_name_map: raise StageLoadError(stage="Players", message="team_name_map missing (load_teams not executed?)")

        csv_data = {
            'people': load_csv(BASE_DIR / 'players/people.csv'),
            'cricket': load_csv(BASE_DIR / 'players/cricket-players.csv'),
            'names': load_csv(BASE_DIR / 'players/names.csv')
        }
        
        if not csv_data: raise StageLoadError(stage="Players", message="Failed to load Players CSV data", reason=str(e))
        
        players = vars_dict.get("players")
        if not isinstance(players, dict):
            players = {}
            
        registry = vars_dict.get("registry_people") or {}
        registry_people_map = {
            name.lower(): rid
            for name, rid in registry.items()
            if name and rid
        }
        
        for team_name, team_players in players.items():
            if not team_players: continue
            
            team_id = team_name_map.get(team_name.lower()) if team_name else None
            if not team_id: continue
        
            process_team_players(
                team_players=team_players,
                team_id=team_id,
                match_id=match_id,
                registry_people_map=registry_people_map,
                csv_data=csv_data,
                db=db,
                runtime=runtime,
                context=context,
                live=live
            )

        context.setdefault("stage_status", {})["Players"] = "Processed"
        context.setdefault("stage_badge", {})["Players"] = "✔"
        if live: live.update(render_dashboard(context))
        
    except (sqlite3.OperationalError, sqlite3.ProgrammingError, sqlite3.IntegrityError, TypeError, ValueError) as e:
        raise StageLoadError(stage="Players", message="Failed to load Players data", reason=str(e))


def load_innings(*, json_data, vars_dict, args, db, runtime, context, live=None):
    """
    Load innings summary
    """
    # TODO:
    pass


def load_awards(*, json_data, vars_dict, args, db, runtime, context, live=None):
    """
    Load awards / player of match
    """
    # TODO:
    context['last_event'] = f"Processed Awards..."
    if live:
        live.update(render_dashboard(context))
    
