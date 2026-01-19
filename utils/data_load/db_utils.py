# utils/data_load/db_utils.py

import sqlite3
from errors import StageLoadError

DB_PATH = './dev.db'
db = sqlite3.connect(DB_PATH, check_same_thread=False)
db.execute('PRAGMA foreign_keys = ON')

savepoint_counter = 0

def create_savepoint():
    global savepoint_counter
    savepoint_counter += 1
    name = f"SP_{savepoint_counter}"
    db.execute(f"SAVEPOINT {name}")
    return name

def release_savepoint(name):
    db.execute(f"RELEASE SAVEPOINT {name}")
    db.commit()

def rollback_savepoint(name):
    db.execute(f"ROLLBACK TO SAVEPOINT {name}")
    db.execute(f"RELEASE SAVEPOINT {name}")
    

def handle_db_error(stage, exc, context_msg=None):
    """
    Analyze sqlite3 error and raise StageLoadError with finer granularity.
    """
    msg = context_msg or str(exc)
    
    if isinstance(exc, sqlite3.IntegrityError):
        # Constraint violation or duplicate
        if "UNIQUE" in str(exc).upper():
            reason = f"Duplicate entry or unique constraint failed | {msg}"
        elif "FOREIGN KEY" in str(exc).upper():
            reason = f"Foreign key violation (missing dependency) | {msg}"
        else:
            reason = f"Integrity error | {msg}"
    elif isinstance(exc, sqlite3.OperationalError):
        reason = f"Operational error | {msg}"
    elif isinstance(exc, sqlite3.ProgrammingError):
        reason = f"Programming error | {msg}"
    else:
        reason = msg

    raise StageLoadError(stage=stage, message="DB operation failed", reason=reason)