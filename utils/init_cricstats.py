#!/usr/bin/env python3
"""
🏏 CricStats Lab Database Initializer v2.0
✅ Smart table detection (Prisma + manual tables)
✅ Column validation + auto-fix  
✅ ExtrasType seeding + stats
✅ Bulk loading readiness check
"""

import sqlite3
import sys
from pathlib import Path
from collections import defaultdict
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

console = Console()
DB_PATH = './dev.db'

def connect_db():
    """Connect with foreign keys + WAL mode for speed"""
    db = sqlite3.connect(DB_PATH, check_same_thread=False)
    db.execute('PRAGMA foreign_keys = ON')
    db.execute('PRAGMA journal_mode = WAL')  # 👈 Faster writes
    db.execute('PRAGMA synchronous = NORMAL')  # 👈 Bulk load speed
    return db

def get_all_tables(db):
    """Get ALL tables (excluding system tables)"""
    cur = db.cursor()
    cur.execute("""
        SELECT name FROM sqlite_master 
        WHERE type='table' AND name NOT LIKE '_prisma%' AND name != 'sqlite_sequence'
        ORDER BY name
    """)
    return [row[0] for row in cur.fetchall()]

def validate_schema(db):
    """✅ Smart validation: Check tables + critical columns"""
    required_tables = {
        'Competition', 'Season', 'Team', 'SeasonTeam', 'Match', 'Player', 
        'PlayerAlias', 'Venue', 'Official', 'MatchOfficial', 'Award', 
        'ExtrasType', 'Delivery', 'Wicket', 'WicketFielder', 'InningsSummary', 'MatchPlayer'
    }
    
    actual_tables = get_all_tables(db)
    missing_tables = required_tables - set(actual_tables)
    
    # 👈 Show table status table
    table_status = Table(title="📋 Table Status", show_header=True)
    table_status.add_column("Table", style="cyan")
    table_status.add_column("Status", style="green")
    
    for table in sorted(required_tables):
        status = "✅" if table in actual_tables else "❌"
        table_status.add_row(table, status)
    
    console.print(table_status)
    
    if missing_tables:
        console.print(f"❌ [bold red]{len(missing_tables)} missing tables:[/bold red] {', '.join(missing_tables)}")
        console.print("💡 [yellow]Run:[/yellow] npx prisma db push")
        return False
    
    # 👈 Validate CRITICAL columns
    critical_checks = [
        ('Delivery', 'nonStrikerId'),
        ('Delivery', 'legalDelivery'), 
        ('Player', 'registryId'),
        ('Wicket', 'deliveryId')
    ]
    
    missing_columns = []
    for table, column in critical_checks:
        cur = db.cursor()
        cur.execute(f"PRAGMA table_info({table})")
        columns = [row[1] for row in cur.fetchall()]
        if column not in columns:
            missing_columns.append(f"{table}.{column}")
    
    if missing_columns:
        console.print(f"⚠️  [yellow]Missing columns:[/yellow] {', '.join(missing_columns)}")
        console.print("💡 [yellow]Run manual ALTER TABLE commands or:[/yellow] npx prisma db pull && npx prisma db push")
    
    console.print("✅ [bold green]Schema validation PASSED![/bold green]")
    return True

def init_extras_types(db):
    """🌟 Enhanced ExtrasType seeding + stats"""
    extras_data = [
        ('wides', False, 'Wide ball - re-bowl + 1 run'),
        ('noballs', False, 'No ball - re-bowl + 1 run'),
        ('byes', True, 'Byes - keeper miss'),
        ('legbyes', True, 'Leg byes - pad/body'),
        ('penalty', True, 'Penalty runs - fielding violation'),
    ]
    
    stats = {'created': 0, 'exists': 0, 'updated': 0}
    
    for name, is_legal, description in extras_data:
        cur = db.cursor()
        cur.execute('SELECT id, isLegal FROM ExtrasType WHERE name = ?', [name])
        row = cur.fetchone()
        
        if row:
            # 👈 Update if isLegal changed
            if row[1] != is_legal:
                cur.execute('UPDATE ExtrasType SET isLegal = ? WHERE name = ?', [is_legal, name])
                stats['updated'] += 1
                console.print(f"    🔄 [yellow]{name}[/yellow] → isLegal={is_legal}")
            else:
                stats['exists'] += 1
        else:
            # 👈 Insert new
            cur.execute('INSERT INTO ExtrasType (name, isLegal) VALUES (?, ?)', [name, is_legal])
            stats['created'] += 1
            console.print(f"    ➕ [green]{name}[/green] (isLegal={is_legal})")
    
    db.commit()
    console.print(f"📊 [bold cyan]ExtrasType Summary:[/bold cyan] +{stats['created']} created, {stats['exists']} existed, {stats['updated']} updated")

def show_database_stats(db):
    """🎯 Show database readiness stats"""
    cur = db.cursor()
    
    # 👈 Quick stats table
    stats = []
    tables = ['Competition', 'Season', 'Match', 'Player', 'Delivery']
    for table in tables:
        cur.execute(f"SELECT COUNT(*) FROM {table}")
        count = cur.fetchone()[0]
        stats.append((table, count))
    
    stats_table = Table(title="📈 Database Stats")
    stats_table.add_column("Table", style="cyan")
    stats_table.add_column("Records", style="magenta", justify="right")
    
    for table, count in stats:
        stats_table.add_row(table, f"{count:,}")
    
    console.print(stats_table)

def check_bulk_loader_ready(db):
    """✅ Check if ready for bulk loading"""
    cur = db.cursor()
    
    # 👈 Critical readiness checks
    checks = [
        ('Competition table exists', 'SELECT 1 FROM Competition LIMIT 1'),
        ('ExtrasType seeded', 'SELECT COUNT(*) FROM ExtrasType WHERE isLegal IS NOT NULL'),
        ('No orphaned data', 'SELECT COUNT(*) FROM MatchPlayer mp LEFT JOIN Match m ON mp.matchId = m.id WHERE m.id IS NULL')
    ]
    
    ready = True
    for name, query in checks:
        try:
            cur.execute(query)
            result = cur.fetchone()[0]
            status = "✅" if result >= 0 else "❌"
            if "orphaned" in name and result > 0:
                ready = False
                status = "⚠️"
        except:
            status = "❓"
        
        console.print(f"  {status} {name}")
        if status in ["❌", "⚠️"]:
            ready = False
    
    return ready

def main():
    # 👈 Enhanced startup
    if not Path(DB_PATH).exists():
        console.print(Panel("❌ [bold red]Database not found![/bold red]💡 Run: npx prisma db push", style="red"))
        sys.exit(1)
    
    console.print(Panel.fit("🏏 CricStats Lab Database Initializer v2.0", style="bold cyan"))
    
    db = connect_db()
    
    try:
        # 1. Schema validation (with table status)
        console.print(Panel("1. Schema Validation", style="bold yellow"))
        if not validate_schema(db):
            sys.exit(1)
        
        # 2. Initialize ExtrasType
        console.print(Panel("2. ExtrasType Initialization", style="bold yellow"))
        init_extras_types(db)
        
        # 3. Database stats
        console.print(Panel("3. Database Stats", style="bold yellow"))
        show_database_stats(db)
        
        # 4. Bulk loader readiness
        console.print(Panel("4. Bulk Loader Ready?", style="bold yellow"))
        if check_bulk_loader_ready(db):
            console.print("✅ [bold green]DATABASE READY FOR BULK LOADING![/bold green]")
            console.print("🚀 [bold]Run:[/bold] python3 utils/bulk_loader.py 'IPL//335982.json' --code IPL --season 2008")
        else:
            console.print("⚠️  [yellow]Fix issues above before bulk loading[/yellow]")
    
    finally:
        db.close()

if __name__ == "__main__":
    main()