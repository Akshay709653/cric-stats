# utils/data_load/runtime_contex.py

from dataclasses import dataclass, field

@dataclass
class RuntimeContext:
    # match abondant without toss, no ball bowled
    skip = False
    
    # Core
    competition_id: int | None = None
    season_id: int | None = None

    # Teams
    seasonTeam_id: int | None = None
    team_name_map: dict = field(default_factory=dict)  # optional, not a FK

    # Venues
    venue_id: int | None = None

    # Matches
    match_id: int | None = None

    # Players
    player_map: dict = field(default_factory=dict)         # lower(player name) -> player_id

    # Deliveries
    delivery_id: int | None = None

    # Wickets
    wicket_id: int | None = None

    # Officials
    official_id: int | None = None