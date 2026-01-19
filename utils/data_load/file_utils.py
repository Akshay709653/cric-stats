# utils/data_load/file_utils.py

#!/usr/bin/env python3
import json
import argparse
from pathlib import Path
from rich.console import Console

BASE_DIR = Path.cwd() / 'data'

def parse_cli_args():
    parser = argparse.ArgumentParser(description="Bulk JSON → SQLite")
    parser.add_argument('input', help="Files or folders")
    parser.add_argument('--code', help="Competition code override")
    parser.add_argument('--format', help="Match format override")
    parser.add_argument('--season', help="Season override")
    parser.add_argument('--category', help="Category override")
    parser.add_argument('--team-type', dest='team_type', help="Team type override")
    parser.add_argument('--overwrite', action="store_true", help="Overwrite existing entries")
    return parser.parse_args()


def collect_json_files(input_arg: str):
    """
    Dumb file collector.
    """
    valid_files = []
    skipped_files = []
    paths_to_check = []

    # IPL//file1.json,file2.json
    if '//' in input_arg:
        folder, file_list = input_arg.split('//')
        paths_to_check = [
            BASE_DIR / folder / f.strip()
            for f in file_list.split(',')
        ]

    # IPL/[file1,file2]
    elif '/[' in input_arg:
        folder, file_list = input_arg.split('/[')
        paths_to_check = [
            BASE_DIR / folder / (f.strip() + '.json')
            for f in file_list.rstrip(']').split(',')
        ]

    # Single JSON file
    elif input_arg.endswith('.json'):
        paths_to_check = [BASE_DIR / input_arg]

    # Folder (recursive)
    else:
        paths_to_check = list((BASE_DIR / input_arg).rglob('*.json'))

    for f in paths_to_check:
        if not f.exists():
            skipped_files.append((str(f), "File does not exist"))
            continue

        try:
            with open(f, "r", encoding="utf-8") as jf:
                json.load(jf)
        except json.JSONDecodeError:
            skipped_files.append((str(f), "Invalid or corrupted JSON"))
            continue

        valid_files.append({
            "path": f,
            "display": f.relative_to(BASE_DIR)
        })

    return valid_files, skipped_files


def parse_loader_args():
    args = parse_cli_args()
    valid_files, skipped_files = collect_json_files(args.input)
    return {"args": args, "valid_files": valid_files, "skipped_files": skipped_files}