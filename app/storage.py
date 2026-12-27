import json
import sqlite3
from pathlib import Path


class Library:
    def __init__(self, filename):
        Path(filename).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(filename)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS articles (
                url TEXT PRIMARY KEY, record TEXT NOT NULL, rating INTEGER, auto INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS preferences (topic TEXT PRIMARY KEY, weight REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS recommendations (url TEXT PRIMARY KEY, record TEXT);
            CREATE UNIQUE INDEX IF NOT EXISTS one_current_recommendation
                ON recommendations ((1)) WHERE record IS NOT NULL;
            CREATE TABLE IF NOT EXISTS vectors (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)

    def recommendation(self):
        row = self.db.execute(
            "SELECT record FROM recommendations WHERE record IS NOT NULL"
        ).fetchone()
        return json.loads(row[0]) if row else None

    def recommended_urls(self):
        return {url for (url,) in self.db.execute("SELECT url FROM recommendations")}

    def save_recommendation(self, article):
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO recommendations VALUES (?, ?)",
                            (article["url"], json.dumps(article, ensure_ascii=False)))

    def finish_recommendation(self, url):
        with self.db:
            return bool(self.db.execute(
                "UPDATE recommendations SET record=NULL WHERE url=? AND record IS NOT NULL",
                (url,)
            ).rowcount)

    def articles(self):
        return [dict(json.loads(record), rating=rating, auto=bool(auto))
                for record, rating, auto in self.db.execute(
                    "SELECT record, rating, auto FROM articles ORDER BY rowid")]

    def save(self, article, auto=False, refresh=False):
        with self.db:
            cursor = self.db.execute(
                """INSERT INTO articles VALUES (?, ?, NULL, ?)
                ON CONFLICT(url) DO UPDATE SET record=excluded.record WHERE ?""",
                (article["url"], json.dumps(article, ensure_ascii=False), int(auto), refresh))
        return bool(cursor.rowcount)

    def delete(self, url):
        with self.db:
            if not self.db.execute("DELETE FROM articles WHERE url=?", (url,)).rowcount:
                raise ValueError("Статья уже отсутствует в базе")

    def rate(self, url, rating):
        with self.db:
            if not self.db.execute("UPDATE articles SET rating=? WHERE url=?", (rating, url)).rowcount:
                raise ValueError("Сначала добавь статью в базу")

    def preferences(self):
        return dict(self.db.execute("SELECT topic, weight FROM preferences ORDER BY topic"))

    def prefer(self, topic, weight):
        with self.db:
            if weight:
                self.db.execute("INSERT OR REPLACE INTO preferences VALUES (?, ?)", (topic, weight))
            else:
                self.db.execute("DELETE FROM preferences WHERE topic=?", (topic,))
