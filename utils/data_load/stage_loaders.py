# utils/data_load/stage_loaders.py

#context["stage_status"]["Teams"] = f"{len(teams)} Teams"
#context["stage_status"]["Matches"] = f"{num_matches} Match"

import csv
import sqlite3
from db_utils import db, handle_db_error
from dashboard_utils import render_dashboard 
from csv_utils import load_all_player_csvs
from errors import LoaderError, ValidationError, StageLoadError, SkipFileError, format_error
from db_utils import create_savepoint, release_savepoint, rollback_savepoint, db
from pathlib import Path

BASE_DIR = Path.cwd() / 'data'



def update_dashboard(context, message, live=None):
    context['last_event'] = message
    if live: live.update(render_dashboard(context))


def load_csv(csv_path):
    """Load CSV to list of dicts"""
    if not csv_path.exists(): return []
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
        handle_db_error(
        stage="Competition",
        exc=e,
        context_msg=f"Competition: {name} ({code}), Gender: {gender}"
    )
  
    
def load_season(*, json_data, vars_dict, args, db, runtime, context, live=None):
    """
    Load season data
    """
    #  Validate dependency
    try:
        competition_id = runtime.competition_id
        if not competition_id:
            raise StageLoadError(stage="Teams", message="competition_id missing (load_competition not executed?)")
    
        year = vars_dict.get("season_year")
    
        # Check if team exists
        season_id = db_get_one(
            "SELECT id FROM Season WHERE year = ? AND competitionId = ?",
            [year, competition_id]
        )
    
        if season_id:
            runtime.season_id = season_id
            context["stage_status"]["Season"] = f"Season {year}"
            context["stage_badge"]["Season"] = "↺"   # exists
        else:
            season_id = db_execute(
                "INSERT INTO Season (year, competitionId) VALUES (?, ?)",
                [year, competition_id]
            )
            context["stage_status"]["Season"] = f"Season {year}"
            context["stage_badge"]["Season"] = "✔"        # created
            runtime.season_id = season_id
    
        # Refresh dashboard live
        if live: live.update(render_dashboard(context))
    
    except Exception as e:
        # Fallback in case something unexpected happens
        raise StageLoadError(stage="Season", message="Unexpected error in load_season", reason=str(e))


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
    Load match metadata: Venue + Match
    """
    try:
        # ---- Venue ----
        venue_name = vars_dict.get("venue")
        city = vars_dict.get("city")

        try:
            venue_id = db_get_one(
                "SELECT id FROM Venue WHERE name = ? AND city = ?",
                [venue_name, city]
            )
            if not venue_id:
                venue_id = db_execute(
                    "INSERT INTO Venue (name, city) VALUES (?, ?)",
                    [venue_name, city]
                )
            runtime.venue_id = venue_id
        except (sqlite3.OperationalError, sqlite3.ProgrammingError, sqlite3.IntegrityError, TypeError, ValueError) as e:
            handle_db_error(stage="Matches", exc=e, context_msg=f"Venue: {venue_name}, City: {city}")

        # Preconditions
        season_id = runtime.season_id
        if not season_id:
            raise StageLoadError(stage="Matches", message="season_id missing (load_season not executed?)")

        team_name_map = runtime.team_name_map
        if not team_name_map:
            raise StageLoadError(stage="Matches", message="team_name_map missing (load_teams not executed?)")

        # Match fields
        match_number = vars_dict.get('match_number')
        match_date = vars_dict.get("match_date")
        match_date = match_date[:10] if match_date else None
        stage = (vars_dict.get('event_stage') or "").lower()
        toss_winner = (vars_dict.get("toss_winner") or "").lower()
        toss_decision = vars_dict.get('toss_decision')
        win_by_runs = vars_dict.get('win_by_runs')
        win_by_wickets = vars_dict.get('win_by_wickets')
        innings = vars_dict.get("innings", [])
        balls_per_over = vars_dict.get("balls_per_over", 6)

        # Team IDs (alphabetical order)
        team_ids_sorted = [team_id for team_name, team_id in sorted(team_name_map.items())]
        team1_id, team2_id = team_ids_sorted[:2]

        toss_winner_id = team_name_map.get(toss_winner) if toss_winner else None
        
        # Resolve match outcome
        outcome_data = resolve_match_outcome(
            vars_dict=vars_dict,
            innings=innings,
            team_name_map=team_name_map
        )
        status = outcome_data["status"]
        method = outcome_data["method"]
        winner_id = outcome_data["winner_id"]
        result_msg = outcome_data["result_msg"]

        # Match existence check
        match_id = db_get_one(
            "SELECT id FROM Match WHERE seasonId = ? AND stage = ? AND matchNumber = ? AND date = ? AND team1Id = ? AND team2Id = ?",
            [season_id, stage, match_number, match_date, team1_id, team2_id]
        )
            
        if match_id:
            context['stage_status']["Matches"] = "Skipped (match already loaded)"
            context['stage_badge']["Matches"] = "⏭️"
            raise SkipFileError(
                "Match already processed",
                stage="Matches",
                reason="Match ID exists in DB"
            )
        
        # Insert Match
        match_id = db_execute(
            """
            INSERT INTO Match (seasonId, team1Id, team2Id, venueId, matchNumber, date, status, method, stage,
                tossWinnerId, tossDecision, winnerTeamId, winByRuns, winByWickets, ballsPerOver)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [season_id, team1_id, team2_id, runtime.venue_id, match_number, match_date, status, method, stage,
                toss_winner_id, toss_decision, winner_id, win_by_runs, win_by_wickets, balls_per_over]
            )
                
        runtime.match_id = match_id
        
        match_no_str = f"Match {match_number}" if match_number else ""
        context["stage_status"]["Matches"] = f"{match_no_str} | {result_msg}"
        context["stage_badge"]["Matches"] = "✔"
        
        if live: live.update(render_dashboard(context))
        
    except SkipFileError: 
        raise

    except StageLoadError: 
        raise
        
    except Exception as e: raise StageLoadError(stage="Matches", message="Unexpected error in load_matches", reason=str(e))
    

def load_officials(*, json_data, vars_dict, args, db, runtime, context, live=None):
    """
    Load match officials (umpires, referees, tv umpires, etc.)
    """
    try:
        match_id = runtime.match_id
        if not match_id:
            raise StageLoadError(stage="Officials", message="match_id missing (load_matches not executed?)")

        officials = vars_dict.get("officials")
        if not officials or not isinstance(officials, dict):
            # No officials to process → skip gracefully
            context["stage_status"]["Officials"] = "No officials to process"
            context["stage_badge"]["Officials"] = "↺"
            if live: live.update(render_dashboard(context))
            return

        for role, names in officials.items():
            if not role or not names:
                continue  # skip empty roles

            role_clean = role.strip().lower()

            if not isinstance(names, list):
                names = [names]

            for name in names:
                if not name or not isinstance(name, str):
                    continue

                name_clean = name.strip()
                if not name_clean:
                    continue

                # ---- Get or create Official ----
                try:
                    official_id = db_get_one(
                        "SELECT id FROM Official WHERE name = ?",
                        [name_clean]
                    )
                    if not official_id:
                        official_id = db_execute(
                            "INSERT INTO Official (name) VALUES (?)",
                            [name_clean]
                        )
                except (sqlite3.OperationalError, sqlite3.ProgrammingError, sqlite3.IntegrityError, TypeError, ValueError) as e:
                    handle_db_error(stage="Officials", exc=e, context_msg=f"Official name: {name_clean}")

                # ---- Link Official to Match ----
                try:
                    exists = db_get_one(
                        "SELECT id FROM MatchOfficial WHERE matchId = ? AND officialId = ? AND role = ?",
                        [match_id, official_id, role_clean]
                    )
                    if not exists:
                        db_execute(
                            "INSERT INTO MatchOfficial (matchId, officialId, role) VALUES (?, ?, ?)",
                            [match_id, official_id, role_clean]
                        )
                except (sqlite3.OperationalError, sqlite3.ProgrammingError, sqlite3.IntegrityError, TypeError, ValueError) as e:
                    handle_db_error(
                        stage="Officials",
                        exc=e,
                        context_msg=f"Linking official '{name_clean}' as '{role_clean}' to match {match_id}"
                    )

        # ---- Dashboard update ----
        context["stage_status"]["Officials"] = "📋 Match officials processed"
        context["stage_badge"]["Officials"] = "✔"
        if live: live.update(render_dashboard(context))

    except Exception as e:
        raise StageLoadError(stage="Officials", message="Unexpected error in load_officials", reason=str(e))


def load_players(*, json_data, vars_dict, args, db, runtime, context, live=None):
    """
    Load match players with robust CSV + registry + Cricinfo handling.
    """

    try:
        match_id = runtime.match_id
        if not match_id:
            raise StageLoadError(stage="Players", message="match_id missing (load_matches not executed?)")

        team_name_map = runtime.team_name_map
        if not team_name_map:
            raise StageLoadError(stage="Players", message="team_name_map missing (load_teams not executed?)")

        # ---- Load & validate CSVs ----
        try:
            csv_data = load_all_player_csvs(BASE_DIR)
        except Exception as e:
            raise StageLoadError(stage="Players", message="Failed to load player CSVs", reason=str(e))

        # ---- Prepare registry mapping ----
        registry = vars_dict.get("registry_people") or {}
        registry_people_map = {
            name.lower(): rid
            for name, rid in registry.items()
            if name and rid
        }

        players = vars_dict.get("players")
        if not isinstance(players, dict):
            players = {}
            
        if not players or not isinstance(players, dict):
            # No players to process → skip gracefully
            runtime.skip = True
            context["stage_status"]["Players"] = "No players to process"
            context["stage_badge"]["Players"] = "⏭️"
            if live: live.update(render_dashboard(context))
            return

        # ---- Process each team ----
        for team_name, team_players in players.items():
            if not team_players:
                update_dashboard(context, f"No players for {team_name}", live)
                continue

            team_id = team_name_map.get(team_name.lower())
            if not team_id:
                update_dashboard(context, f"Skipping {team_name}: team_id not found", live)
                continue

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

        # ---- Final stage badge ----
        context.setdefault("stage_status", {})["Players"] = "Processed all teams"
        context.setdefault("stage_badge", {})["Players"] = "✔"
        if live: live.update(render_dashboard(context))

    except (StageLoadError, sqlite3.OperationalError, sqlite3.ProgrammingError, sqlite3.IntegrityError, TypeError, ValueError) as e:
        handle_db_error(stage="Players", exc=e, context_msg=f"Player: {player_name}")


# Team-level processing
def process_team_players(*, team_players, team_id, match_id, registry_people_map, csv_data, db, runtime, context, live=None):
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


# Single player processing
def process_single_player(*, player, team_id, match_id, registry_people_map, csv_data, db, runtime, context, live=None):
    player_name = normalize_name(player)
    if not player_name:
        return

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
        runtime=runtime
    )

    if not player_id:
        update_dashboard(context, f"Skipped player {player_name} (unable to resolve ID)", live)
        return

    runtime.player_map[player_name.lower()] = player_id
    link_match_player(match_id, team_id, player_id)
    update_dashboard(context, f"Processed player: {player_id} - {player_name}", live)


# Player resolution / creation
def resolve_or_create_player(*, player_name, cricinfo_key, registry_key, team_id, match_id, csv_data, db, runtime):
    # 1️⃣ Try existing by registry or cricinfo
    if cricinfo_key or registry_key:
        player_id = db_get_one(
            "SELECT id FROM Player WHERE keyCricinfo = ? OR registryId = ?",
            [cricinfo_key, registry_key]
        )
        if player_id:
            return player_id

    # 2️⃣ Try fallback by name
    player_id = db_get_one("SELECT id FROM Player WHERE name = ?", [player_name])
    if player_id:
        return player_id

    # 3️⃣ Create minimal player
    player_data = create_minimal_player(player_name, registry_key, csv_data, db)
    if player_data:
        process_player_aliases(registry_key, player_data['id'], player_data['name'], csv_data['names'])
        return player_data['id']

    return None


# Player aliases
def process_player_aliases(registry_key, player_id, main_name, names_data):
    for row in names_data:
        if row['identifier'] == registry_key and len(row['name']) >= 2:
            if not db_get_one('SELECT id FROM PlayerAlias WHERE playerId = ? AND alias = ?', [player_id, row['name']]):
                db_execute('INSERT INTO PlayerAlias (playerId, alias) VALUES (?, ?)', [player_id, row['name']])


# Helpers-
def normalize_name(name):
    return name.strip() if isinstance(name, str) else None


def extract_cricinfo_id(registry_key, csv_data):
    if registry_key:
        person = next((row for row in csv_data['people'] if row['identifier'] == registry_key), None)
        return person['key_cricinfo'] if person else None


def create_minimal_player(player_name, registry_key, csv_data, db):
    """
    Create a minimal player record using CSV enrichment
    """
    player_data = {
        'name': player_name,
        'keyCricinfo': None,
        'registryId': registry_key,
        'country': None,
        'role': None,
        'battingStyle': None,
        'bowlingStyle': None,
        'status': 'active',
        'dead': False
    }

    if registry_key:
        person = next((row for row in csv_data['people'] if row['identifier'] == registry_key), None)
        if person:
            player_data['keyCricinfo'] = person['key_cricinfo']
            cricket_row = next((row for row in csv_data['cricket'] if row['ID'] == person['key_cricinfo']), None)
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
                [player_data['name'], player_data['country'], player_data['role'],
                 player_data['battingStyle'], player_data['bowlingStyle'],
                 player_data['keyCricinfo'], player_data['registryId'], player_data['status'], player_data['dead']]
            )
            player_id = db_get_one('SELECT id FROM Player WHERE registryId = ?', [registry_key])
            if player_id:
                player_data['id'] = player_id
                return player_data

    return None


def link_match_player(match_id, team_id, player_id):
    db_execute(
        "INSERT OR IGNORE INTO MatchPlayer (matchId, teamId, playerId) VALUES (?, ?, ?)",
        [match_id, team_id, player_id]
    )


def load_innings(*, json_data, vars_dict, args, db, runtime, context, live=None):
    """
    Load innings summary (Delivery + Wicket + WicketFielder + InningsSummary)
    """
    try:
        match_id = runtime.match_id
        if not match_id:
            raise StageLoadError(stage="Innings", message="match_id missing (load_matches not executed?)")

        team_name_map = runtime.team_name_map
        if not team_name_map:
            raise StageLoadError(stage="Innings", message="team_name_map missing (load_teams not executed?)")
            
        player_map = runtime.player_map
        if not player_map:
            raise StageLoadError(stage="Innings", message="player_map missing (load_players not executed?)")
            
        balls_per_over = vars_dict.get('balls_per_over', 6)
        innings_list = vars_dict.get('innings', [])
        if not innings_list:
            context.setdefault("stage_status", {})["Innings"] = "No innings data"
            context.setdefault("stage_badge", {})["Innings"] = "⏭️"
            if live: live.update(render_dashboard(context))
            return
        
        
        team_inning_counter = {team_id: 0 for team_id in team_name_map.values()}
        super_over_inning_count = 0
        
        scorecards = []
        
        for i, inning in enumerate(innings_list, start=1):
            match_inning = i
            batting_team_name = inning.get("team")  
            if not batting_team_name: raise StageLoadError(stage="Innings", message="Team missing for this inning data")
            batting_team_id = team_name_map.get(batting_team_name.lower())
            
            team_ids = list(team_name_map.values())

            if len(team_ids) != 2:
                raise StageLoadError(stage="Innings", message="Expected exactly 2 teams in match")
            
            fielding_team_id = (
                team_ids[1] if team_ids[0] == batting_team_id else team_ids[0]
            )
    
            overs = inning.get('overs', [])
            powerplays = inning.get("powerplays", [])  
            
            # Target runs and overs (optional, may not exist)
            target = inning.get("target", {})
            target_runs = target.get("runs") or None       # None if 0 or missing
            target_overs = target.get("overs") or None     # None if 0 or missing
            
            # super over
            is_super_over = bool(inning.get("super_over", False))
            super_over_inning_count += 1 if is_super_over else 0
            super_over_number = ((super_over_inning_count - 1) // 2 + 1) if is_super_over else None
            
            # Increment team-specific inning number
            team_inning_counter[batting_team_id] += 1
            team_inning_number = team_inning_counter[batting_team_id]
        
            
            inning_ball_count = 0
            inning_runs = 0
            inning_wickets = 0
            over_number = 0
            
            # Loop throght deliveries
            for over_data in overs:
                over_number = over_data.get("over", 0)
                legal_ball_in_over = 0      # counts only legal balls (max = balls_per_over)

                for ball_idx, delivery_data in enumerate(over_data.get("deliveries", []), start=1):
                    inning_ball_count += 1
                    
                    batter_id = resolve_player_id(
                        delivery_data.get("batter"),
                        player_map,
                        role="Batter",
                        stage="Innings"
                    )
                    
                    bowler_id = resolve_player_id(
                        delivery_data.get("bowler"),
                        player_map,
                        role="Bowler",
                        stage="Innings"
                    )
                    
                    non_striker_id = resolve_player_id(
                        delivery_data.get("non_striker"),
                        player_map,
                        role="Non-striker",
                        stage="Innings"
                    )
                    
                    # ---- Runs ----
                    runs_data = delivery_data.get("runs") or {}
                    
                    runs_batter = runs_data.get("batter", 0)
                    runs_extras = runs_data.get("extras", 0)
                    runs_total  = runs_data.get("total", runs_batter + runs_extras)
                    inning_runs += runs_total
                    
                    # ---- Extras ----
                    extras_obj = delivery_data.get("extras") or {}
                    extras_type_id, is_legal_delivery = resolve_extras(extras_obj, db)
                    
                    if is_legal_delivery: legal_ball_in_over += 1
                    isWicket = True if delivery_data.get("wickets") else False
                    
                    # Insert delivery
                    delivery_id = db_execute(
                        """
                        INSERT OR IGNORE INTO Delivery (
                            matchId, matchInning, teamId, teamInning, over, legalBall, ball,
                            batterId, nonStrikerId, bowlerId, extrasTypeId, runsBatter, runsExtras,
                            legalDelivery, isWicket)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """, 
                        [match_id, match_inning, batting_team_id, team_inning_number, over_number, legal_ball_in_over, ball_idx,
                        batter_id, bowler_id, non_striker_id, extras_type_id, runs_batter, runs_extras,
                        1 if is_legal_delivery else 0, 1 if isWicket else 0]
                    )
                    
                    # Wickets
                    if isWicket and delivery_id:
                        process_wickets(vars_dict, delivery_data['wickets'], delivery_id, match_id, fielding_team_id, bowler_id, player_map, db, runtime, context, live)
                        inning_wickets += 1
              
              
            overs = format_overs(over_number, legal_ball_in_over, balls_per_over)
                       
            db_execute(
                """
                INSERT INTO InningsSummary 
                    (matchId, matchInning, teamId, teamInning, runs, wickets, 
                    overs, targetRuns, targetOvers, isSuperOver, superOverNumber)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, 
                [match_id, match_inning, batting_team_id, team_inning_number, inning_runs, inning_wickets, 
                overs, target_runs, target_overs, 1 if is_super_over else 0, super_over_number]
            )
                    
            scorecards.append(f"{batting_team_name} {inning_runs}/{inning_wickets} ({overs})")
                    
        # ---- Final stage badge ----
        scorecard_display = " | ".join(scorecards)
        context.setdefault("stage_status", {})["Innings"] = scorecard_display
        context.setdefault("stage_badge", {})["Innings"] = "✔"
        if live: live.update(render_dashboard(context))

    except (StageLoadError, sqlite3.OperationalError, sqlite3.ProgrammingError, sqlite3.IntegrityError, TypeError, ValueError) as e:
        raise StageLoadError(stage="Innings", message="Unexpected error in load_innings", reason=str(e))


def resolve_player_id(player_name, player_map, *, role, stage="Innings"):
    if not player_name: return None

    pid = player_map.get(player_name.lower())
    if not pid:
        raise StageLoadError(
            stage=stage,
            message="Player not found in runtime player_map",
            reason=f"{role}: {player_name}"
        )
    return pid


def resolve_extras(extras_obj, db):
    """
    Returns (extras_type_id, is_legal_delivery)
    """
    EXTRAS_PRIORITY = ["wides", "noballs", "byes", "legbyes", "penalty"]
    
    if not extras_obj: return None, True
    
    is_legal = not any(key in ("wides", "noballs") for key in extras_obj)
    
    extras_key = None

    for key in extras_obj:
        if key in EXTRAS_PRIORITY:
            extras_key = key
            break  # stop at first known priority key
    
    # fallback: if no known key found, take the first one anyway
    if not extras_key and extras_obj:
        extras_key = next(iter(extras_obj))
    
    extras_type_id = None
    if extras_key: extras_type_id = get_or_create_extras_type(extras_key, db)
    
    return extras_type_id, is_legal


def get_or_create_extras_type(extras_key, db):
    name = extras_key.replace("_", " ").title()
    illegal_extras = {"noball", "wide", "wides", "noballs"}
    is_legal_delivery = extras_key not in illegal_extras
    
    extras_type_id = db_get_one(
        "SELECT id FROM ExtrasType WHERE name = ?",
        [name]
    )

    if extras_type_id: return extras_type_id

    return db_execute(
        """
        INSERT INTO ExtrasType (name, isLegal)
        VALUES (?, ?)
        """,
        [name, is_legal_delivery]
    )


def process_wickets(vars_dict, wicket_data, delivery_id, match_id, fielding_team_id, bowler_id_, player_map, db, runtime, context, live=None):
    for wicket in wicket_data:
        player_out_name = wicket.get('player_out')
        if not player_out_name:
            update_dashboard(context, f"Skipping wicket: player_out not specified in delivery {delivery_id}", live)
            continue

        player_out_id = player_map.get(player_out_name.lower())
        if not player_out_id: raise StageLoadError(stage="Innings", message=f"Wicket player not in player_map: {player_out_name}")
        
        wicket_kind = wicket.get("kind").lower() or ""
        if wicket_kind in ["bowled", "lbw", "caught", "caught and bowled", "stumped"]:
            bowler_id = bowler_id_
        else:
            # e.g., run out, retired out → no bowler credit
            bowler_id = None
        
        # Process wicket
        wicket_id = db_execute(
            """
            INSERT INTO Wicket (deliveryId, matchId, playerOutId, bowlerId, kind)
            VALUES (?, ?, ?, ?, ?)
            """, [delivery_id, match_id, player_out_id, bowler_id, wicket_kind]
        )
        
        for fielders_data in wicket.get('fielders', []):
            if isinstance(fielders_data, dict):
                fielder_name = fielders_data.get("name")
                is_substitute = fielders_data.get("substitute", False)
            else:
                fielder_name = fielders_data
                is_substitute = False
            
            if is_substitute:
                # check if player exists 
                registry = vars_dict.get("registry_people") or {}
                fielder_name = fielder_name.strip().lower()
                registry_key = registry.get(fielder_name)
                
                fielder_id = None
                if registry_key:
                    try:
                        csv_data = load_all_player_csvs(BASE_DIR)
                    except Exception as e:
                        raise StageLoadError(stage="Players", message="Failed to load player CSVs", reason=str(e))
                        
                    player_id = resolve_or_create_player(
                        player_name=fielder_name,
                        cricinfo_key="",
                        registry_key=registry_key,
                        team_id=fielding_team_id,
                        match_id=match_id,
                        csv_data=csv_data,
                        db=db,
                        runtime=runtime
                    )
                    
                    if player_id: fielder_id = player_id
            else: 
                fielder_id = resolve_player_id(
                    fielder_name,
                    player_map,
                    role="fielder",
                    stage="Innings"
                )
                    
            db_execute('INSERT OR IGNORE INTO WicketFielder (wicketId, fielderId) VALUES (?, ?)',
                [wicket_id, fielder_id])


def format_overs(over_index, legal_balls, balls_per_over=6):
    total_balls = (over_index * balls_per_over) + legal_balls
    completed_overs = total_balls // balls_per_over
    remaining_balls = total_balls % balls_per_over
    return f"{completed_overs}.{remaining_balls}"         


def load_awards(*, json_data, vars_dict, args, db, runtime, context, live=None):
    """
    Load awards / player of match
    """
    try:
        season_id = runtime.season_id
        if not season_id: raise StageLoadError(stage="Awards", message="season_id missing (load_season not executed?)")
        
        match_id = runtime.match_id
        if not match_id: raise StageLoadError(stage="Awards", message="match_id missing (load_matches not executed?)")
        
        player_map = runtime.player_map
        if not player_map: raise StageLoadError(stage="Awards", message="player_map missing (load_players not executed?)")
        
        pom_names = vars_dict.get('player_of_match', [])
        if not isinstance(pom_names, list): pom_names = [pom_names]
        
        for player_name in pom_names:
            player_id = resolve_player_id(
                player_name,
                player_map,
                role="POM",
                stage="Awards"
            )
            
            if player_id:
                db_execute(
                    """
                    INSERT OR IGNORE INTO Award (matchId, seasonId, playerId, type) 
                    VALUES (?, ?, ?, ?)
                    """,
                    [match_id, season_id, player_id, 'player_of_match']
                )
                
        pom_display = ', '.join(pom_names) if pom_names else "N/A"
        context.setdefault("stage_status", {})["Awards"] = f"Player(s) of the Match: {pom_display}"
        context.setdefault("stage_badge", {})["Awards"] = "🏆"
        if live: live.update(render_dashboard(context))
    
    except (StageLoadError, sqlite3.OperationalError, sqlite3.ProgrammingError, sqlite3.IntegrityError, TypeError, ValueError) as e:
        raise StageLoadError(stage="Awards", message="Unexpected error in load_awards", reason=str(e))