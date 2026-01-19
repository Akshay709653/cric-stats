//
//      # 1. Find IPL 2008 matches
//      node utils/calculate_innings.js IPL2008
//
//      # 2. Show scorecard for Match ID 42  
//      node utils/calculate_innings.js 42
//
//      # 3. First RCB vs KKR match (IPL historic opener)
//      node utils/calculate_innings.js 335982  # Use your actual match ID from tables page
//

import Database from 'better-sqlite3';
import { readFileSync } from 'fs';

const db = new Database('dev.db');

// ✅ EXACT QUERY from your bulk_loader.py (perfect match!)
function getInningsSummary(matchId, inning) {
  const query = `
    SELECT 
      COALESCE(SUM(runsBatter + runsExtras), 0) as runs,
      COUNT(CASE WHEN w.id IS NOT NULL THEN 1 END) as wickets,
      ROUND(COUNT(CASE WHEN legalDelivery=1 THEN 1 END) / 6.0, 1) as overs
    FROM Delivery d
    LEFT JOIN Wicket w ON d.id = w.deliveryId
    WHERE d.matchId = ? AND d.inning = ?
  `;
  
  return db.prepare(query).get(matchId, inning);
}

// 🎯 MAIN: Show all innings summaries for a match
function showMatchScorecard(matchId) {
  console.log(`
🏏 MATCH ${matchId} SCOREBOARD
`);
  
  const innings = db.prepare(`
    SELECT DISTINCT inning 
    FROM Delivery 
    WHERE matchId = ? 
    ORDER BY inning
  `).all(matchId);
  
  innings.forEach(({ inning }) => {
    const summary = getInningsSummary(matchId, inning);
    console.log(`Inning ${inning}: ${summary.runs}/${summary.wickets} (${summary.overs} overs)`);
  });
}

// 🔍 Find matches by code/year
function findMatches(code, year) {
  const matchIdPattern = `${code}${year}`;
  const matches = db.prepare(`
    SELECT id, matchId, date 
    FROM Match 
    WHERE matchId LIKE ? 
    ORDER BY id
  `).all(`${matchIdPattern}%`);
  
  return matches;
}

// 🚀 CLI Usage
const args = process.argv.slice(2);
if (args.length === 0) {
  console.log("Usage: node utils/calculate_innings.js IPL2008");
  console.log("       node utils/calculate_innings.js 42  # match ID");
  process.exit(1);
}

const input = args[0];
if (args.length === 1 && !isNaN(input)) {
  // Single match ID
  showMatchScorecard(parseInt(input));
} else {
  // Code + Year (IPL2008)
  const code = input.slice(0, 3);
  const year = input.slice(3);
  const matches = findMatches(code, year);
  
  console.log(`Found ${matches.length} ${code} ${year} matches:
`);
  matches.slice(0, 5).forEach(m => {
    console.log(`${m.matchId.padEnd(12)} → node utils/calculate_innings.js ${m.id}`);
  });
}