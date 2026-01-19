# utils/data_load/json_utils.py

def make_code(name: str) -> str:
    """Indian Premier League → IPL"""
    return ''.join(word[0].upper() for word in name.split())
    
def extract_match_vars(json_data):
    info = json_data.get('info', {})
    innings = json_data.get('innings', [])

    targets = {i + 1: inning['target'] for i, inning in enumerate(innings) if inning.get('target')}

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