// Run this to auto-generate from your SQLite DB
const fs = require('fs');
const sqlite3 = require('sqlite3').verbose();

const db = new sqlite3.Database('cricket.db');

db.all(`
  SELECT 
    competition, 
    COUNT(DISTINCT season) as seasons,
    COUNT(*) as matches,
    MIN(season) as start_year,
    MAX(season) as end_year
  FROM matches 
  GROUP BY competition 
  ORDER BY matches DESC 
  LIMIT 5
`, (err, rows) => {
  const competitions = rows.map(row => ({
    name: row.competition,
    emoji: "🏏",
    seasons: row.seasons,
    matches: row.matches,
    years: `${row.start_year}-${row.end_year || new Date().getFullYear()}`
  }));
  
  fs.writeFileSync('public/data/competitions.json', JSON.stringify(competitions, null, 2));
  console.log('✅ competitions.json generated!');
  db.close();
});