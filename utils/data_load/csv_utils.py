# utils/data_load/csv_utils.py
from pathlib import Path
from errors import ValidationError, StageLoadError, StageDataError
import csv

REQUIRED_COLUMNS = {
    "people": ["identifier", "key_cricinfo", "name"],
    "cricket": ["ID", "NAME", "COUNTRY", "Playing role", "Batting style", "Bowling style", "Died"],
    "names": ["identifier", "name"]
}

def load_csv_validated(csv_path: Path, required_columns: list):
    """
    Load a CSV and ensure required columns exist.
    Returns list of dicts.
    """
    if not csv_path.exists():
        raise StageLoadError(stage="Players", message=f"{csv_path.name} not found")

    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

        # Check required columns
        missing_cols = [c for c in required_columns if c not in reader.fieldnames]
        if missing_cols:
            raise StageLoadError(
                stage="Players",
                message=f"{csv_path.name} missing required columns: {missing_cols}"
            )

        # Normalize optional fields (example: 'Died')
        if 'Died' in reader.fieldnames:
            for row in rows:
                row['Died'] = bool(row.get('Died'))

        return rows


def load_all_player_csvs(base_dir: Path):
    return {
        "people": load_csv_validated(base_dir / 'players/people.csv', REQUIRED_COLUMNS["people"]),
        "cricket": load_csv_validated(base_dir / 'players/cricket-players.csv', REQUIRED_COLUMNS["cricket"]),
        "names": load_csv_validated(base_dir / 'players/names.csv', REQUIRED_COLUMNS["names"])
    }