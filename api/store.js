import { DatabaseSync } from "node:sqlite";
import pg from "pg";

const schema = `CREATE TABLE IF NOT EXISTS sessions (
  sid TEXT NOT NULL, profile TEXT NOT NULL, preferences TEXT NOT NULL DEFAULT '{}',
  PRIMARY KEY (sid, profile)
);
CREATE TABLE IF NOT EXISTS feedback (
  sid TEXT NOT NULL, profile TEXT NOT NULL, article TEXT NOT NULL, value INTEGER NOT NULL,
  PRIMARY KEY (sid, profile, article),
  CHECK (value IN (-1, 1))
);`;

export async function createStore(url, localPath = "vestiaire.sqlite") {
  let query;
  if (url) {
    const pool = new pg.Pool({ connectionString: url, connectionTimeoutMillis: 3000 });
    await pool.query(schema);
    query = async (sql, args) => (await pool.query(sql, args)).rows;
  } else {
    const db = new DatabaseSync(localPath);
    db.exec(schema);
    query = async (sql, args) => {
      const statement = db.prepare(sql.replace(/\$\d+/g, "?"));
      if (sql.startsWith("SELECT")) return statement.all(...args);
      statement.run(...args);
      return [];
    };
  }
  return {
    async get(sid, profile) {
      const [row] = await query("SELECT preferences FROM sessions WHERE sid=$1 AND profile=$2", [sid, profile]);
      const votes = await query("SELECT article,value FROM feedback WHERE sid=$1 AND profile=$2 ORDER BY article LIMIT 300", [sid, profile]);
      return { preferences: JSON.parse(row?.preferences ?? "{}"),
        feedback: Object.fromEntries(votes.map(({ article, value }) => [article, value])) };
    },
    async preferences(sid, profile, preferences) {
      await query(`INSERT INTO sessions(sid,profile,preferences) VALUES($1,$2,$3)
        ON CONFLICT(sid,profile) DO UPDATE SET preferences=excluded.preferences`,
        [sid, profile, JSON.stringify(preferences)]);
    },
    async feedback(sid, profile, article, value) {
      if (!value) {
        await query("DELETE FROM feedback WHERE sid=$1 AND profile=$2 AND article=$3", [sid, profile, article]);
        return;
      }
      await query(`INSERT INTO feedback(sid,profile,article,value) VALUES($1,$2,$3,$4)
        ON CONFLICT(sid,profile,article) DO UPDATE SET value=excluded.value`, [sid, profile, article, value]);
    },
  };
}
