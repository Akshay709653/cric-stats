import express from 'express';
import Database from 'better-sqlite3';

const app = express();
const db = new Database('dev.db');

app.set('view engine', 'ejs');
app.use(express.static('public'));

// Function to get all tables and their data
function getAllTablesData() {
  try {
    // Get all table names
    const tables = db.prepare(`
      SELECT name 
      FROM sqlite_master 
      WHERE type='table' AND name NOT LIKE 'sqlite_%'
    `).all();
    
    // Get data for each table (limit 50 rows for display)
    const tablesData = tables.map(table => {
      const countStmt = db.prepare(`SELECT COUNT(*) as count FROM ${table.name}`);
      const count = countStmt.get().count;
      
      const dataStmt = db.prepare(`SELECT * FROM ${table.name} LIMIT 50`);
      const data = dataStmt.all();
      
      // Get column names
      const colsStmt = db.prepare(`
        PRAGMA table_info(${table.name})
      `);
      const columns = colsStmt.all().map(col => col.name);
      
      return {
        name: table.name,
        count: count,
        columns: columns,
        data: data,
        hasMore: count > 50
      };
    });
    
    return tablesData;
  } catch (error) {
    console.error('Error fetching tables:', error);
    return [];
  }
}

// 🏠 HOME - Enhanced IPL-style landing page
app.get('/', (req, res) => {
  // Get competitions WITH season & match counts
  const competitionsRaw = db.prepare(`
    SELECT 
      c.*, 
      COUNT(DISTINCT s.id) as seasonsCount,
      COUNT(DISTINCT m.id) as matchesCount
    FROM Competition c 
    LEFT JOIN Season s ON c.id = s.competitionId 
    LEFT JOIN Match m ON s.id = m.seasonId 
    GROUP BY c.id
  `).all();

  // Get global counts for hero stats
  const competitionsCount = db.prepare('SELECT COUNT(*) as count FROM Competition').get().count;
  const seasonsCount = db.prepare('SELECT COUNT(*) as count FROM Season').get().count;
  const matchesCount = db.prepare('SELECT COUNT(*) as count FROM Match').get().count;
  const deliveriesCount = db.prepare('SELECT COUNT(*) as count FROM Delivery').get().count;

  const competitions = competitionsRaw.map(c => ({
    ...c,
    seasonsCount: Number(c.seasonsCount || 0),
    matchesCount: Number(c.matchesCount || 0)
  }));

  res.render('home', { 
    competitions,
    competitionsCount,
    seasonsCount,
    matchesCount,
    deliveriesCount 
  });
});

// 👥 Players page
app.get('/players', (req, res) => {
  const players = db.prepare('SELECT * FROM Player LIMIT 20').all();
  res.send(`
    <h1>Players</h1>
    <ul>${players.map(p => `<li>${p.name}</li>`).join('')}</ul>
    <a href="/">Home</a> | <a href="/tables">Tables</a>
  `);
});

// 📊 Tables explorer
app.get('/tables', (req, res) => {
  const tablesData = getAllTablesData();
  res.render('tables', { tablesData });
});

// 🏆 Competitions page (new)
app.get('/competitions', (req, res) => {
  const competitions = db.prepare(`
    SELECT 
      c.*, 
      COUNT(DISTINCT s.id) as seasonsCount,
      COUNT(DISTINCT m.id) as matchesCount
    FROM Competition c 
    LEFT JOIN Season s ON c.id = s.competitionId 
    LEFT JOIN Match m ON s.id = m.seasonId 
    GROUP BY c.id
    ORDER BY c.name
  `).all();
  
  res.render('competitions', { 
    competitions: competitions.map(c => ({
      ...c,
      seasonsCount: Number(c.seasonsCount || 0),
      matchesCount: Number(c.matchesCount || 0)
    }))
  });
});

// 📈 Live stats (placeholder)
app.get('/live', (req, res) => {
  res.send(`
    <div style="padding: 2rem; text-align: center; background: linear-gradient(135deg, #1e3a8a, #7c2d12); min-height: 100vh; color: white;">
      <h1 style="font-size: 4rem; background: linear-gradient(45deg, #fbbf24, #f59e0b); -webkit-background-clip: text; -webkit-text-fill-color: transparent;">
        Live Stats Coming Soon!
      </h1>
      <p style="font-size: 1.5rem; margin-top: 2rem;">Real-time ball-by-ball analysis</p>
      <a href="/" style="display: inline-block; margin-top: 2rem; padding: 1rem 2rem; background: linear-gradient(45deg, #fbbf24, #f59e0b); color: black; text-decoration: none; border-radius: 9999px; font-weight: bold;">← Back to Home</a>
    </div>
  `);
});

// 📊 Stats page (placeholder)
app.get('/stats', (req, res) => {
  res.send(`
    <div style="padding: 2rem; text-align: center; background: linear-gradient(135deg, #1e3a8a, #7c2d12); min-height: 100vh; color: white;">
      <h1 style="font-size: 4rem; background: linear-gradient(45deg, #fbbf24, #f59e0b); -webkit-background-clip: text; -webkit-text-fill-color: transparent;">
        Advanced Stats Coming Soon!
      </h1>
      <p style="font-size: 1.5rem; margin-top: 2rem;">Player rankings • Match insights • Trends</p>
      <a href="/" style="display: inline-block; margin-top: 2rem; padding: 1rem 2rem; background: linear-gradient(45deg, #fbbf24, #f59e0b); color: black; text-decoration: none; border-radius: 9999px; font-weight: bold;">← Back to Home</a>
    </div>
  `);
});

// Competition detail page
app.get('/competition/:id', (req, res) => {
  const competitionId = req.params.id;
  const competition = db.prepare('SELECT * FROM Competition WHERE id = ?').get(competitionId);
  
  if (!competition) {
    return res.status(404).send('Competition not found');
  }
  
  const seasons = db.prepare(`
    SELECT s.*, COUNT(m.id) as matchesCount 
    FROM Season s 
    LEFT JOIN Match m ON s.id = m.seasonId 
    WHERE s.competitionId = ? 
    GROUP BY s.id 
    ORDER BY s.name DESC
  `).all(competitionId);
  
  res.render('competition', { competition, seasons });
});

app.listen(3000, () => {
  console.log('🚀 CricStats Lab running at http://localhost:3000');
  console.log('📱 Mobile: http://localhost:3000');
  console.log('🏏 Full IPL-style landing page loaded!');
});