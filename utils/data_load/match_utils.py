# utils/data_load/match_utils.py

def resolve_match_context(vars_dict, args):
    """
    Apply CLI overrides and normalize match context.
    Returns a ready-to-use vars_dict for DB stages.
    """

    # CLI overrides take priority
    vars_dict["competition_code"] = (
        args.code or vars_dict.get("competition_code")
    )

    vars_dict["season_year"] = (
        args.season or vars_dict.get("season_year")
    )

    vars_dict["cli_category"] = args.category
    vars_dict["cli_team_type"] = args.team_type
    vars_dict["cli_format"] = args.format

    return vars_dict
    
def validate_match_context(vars_dict):
    """
    Validate required fields before DB insert.
    Raise exceptions so savepoint rollback works.
    """

    required_fields = [
        "competition_name",
        "competition_code",
        "season_year",
        "match_type",
        "teams",
        "outcome"
    ]

    for field in required_fields:
        if not vars_dict.get(field):
            raise ValueError(f"Missing required field: {field}")

    if len(vars_dict["teams"]) < 2:
        raise ValueError("Invalid teams data")

    return True