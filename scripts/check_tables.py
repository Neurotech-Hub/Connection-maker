import sqlite3
conn = sqlite3.connect("data/connection_maker.db")
rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
print("Tables:", [r[0] for r in rows])
