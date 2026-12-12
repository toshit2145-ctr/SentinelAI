import re
import sqlite3
import requests
from datetime import datetime

LLM = "qwen2.5:1.5b"
DB = "violations.db"

SCHEMA = """Table violations(
  id INTEGER,
  time TEXT,          -- format 'YYYY-MM-DD HH:MM:SS'
  type TEXT,          -- sirf 'no-helmet' ya 'no-vest'
  track_id INTEGER,
  confidence REAL,
  snapshot TEXT,
  description TEXT    -- VLM ka description
)"""

EXAMPLES = """Q: aaj kitne no-helmet violations hue?
SELECT COUNT(*) FROM violations WHERE type='no-helmet' AND date(time)=date('now','localtime');

Q: kal kitne violations hue?
SELECT COUNT(*) FROM violations WHERE date(time)=date('now','localtime','-1 day');

Q: sabse latest 3 violations dikha
SELECT time, type, description FROM violations ORDER BY id DESC LIMIT 3;

Q: kitne no-vest violations hain total?
SELECT COUNT(*) FROM violations WHERE type='no-vest';

Q: 11 baje ke baad kya hua?
SELECT time, type FROM violations WHERE time >= date('now','localtime') || ' 11:00:00' ORDER BY time;

Q: pichle 1 ghante mein kitne violations hue?
SELECT COUNT(*) FROM violations WHERE time >= datetime('now','localtime','-1 hour');

Q: har type ke kitne violations hain?
SELECT type, COUNT(*) FROM violations GROUP BY type;

Q: kis din sabse zyada violations hue?
SELECT date(time) AS din, COUNT(*) AS total FROM violations GROUP BY din ORDER BY total DESC LIMIT 1;
"""

BLOCKED = ["insert", "update", "delete", "drop", "alter", "create",
           "attach", "pragma", "replace", "vacuum"]

def llm(prompt, max_tokens=150):
    r = requests.post(
        "http://localhost:11434/api/generate",
        json={
            "model": LLM,
            "prompt": prompt,
            "stream": False,
            "keep_alive": "10m",
            "options": {"temperature": 0, "num_predict": max_tokens, "num_gpu": 0},
        },
        timeout=300,
    )
    data = r.json()
    if data.get("error"):
        raise RuntimeError(data["error"])
    return (data.get("response") or "").strip()

def clean_sql(text):
    text = re.sub(r"```sql|```", "", text)
    m = re.search(r"select\b.*", text, re.IGNORECASE | re.DOTALL)
    if not m:
        raise ValueError("Model ne SELECT query nahi banayi, sawaal thoda alag tareeke se puch")
    sql = m.group(0).split(";")[0].strip() + ";"
    low = sql.lower()
    for word in BLOCKED:
        if re.search(rf"\b{word}\b", low):
            raise ValueError(f"'{word}' allowed nahi hai")
    return sql

def make_sql(question):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    prompt = f"""You write SQLite queries. Current time: {now}.
{SCHEMA}

Rules: only one SELECT statement. No explanations. Output only the SQL query.

{EXAMPLES}
Q: {question}
"""
    return clean_sql(llm(prompt))

def run_sql(sql):
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
    finally:
        con.close()
    return cols, rows

def format_answer(cols, rows):
    # jawab code banata hai, LLM nahi, taaki galat na bole
    if not rows:
        return "Koi result nahi mila."
    if len(rows) == 1 and len(cols) == 1:
        return f"Jawab: {rows[0][0]}"
    lines = []
    for r in rows[:15]:
        lines.append(" | ".join(f"{c}: {v}" for c, v in zip(cols, r)))
    extra = f"\n... aur {len(rows) - 15} rows" if len(rows) > 15 else ""
    return "\n".join(lines) + extra

print("SentinelAI chat (band karne ke liye 'exit' likh)")
print("Aaj ki tareekh:", datetime.now().strftime("%Y-%m-%d"))
while True:
    q = input("\nTu: ").strip()
    if q.lower() in ("exit", "quit", "q"):
        break
    if not q:
        continue
    try:
        sql = make_sql(q)
        print("SQL:", sql)
        cols, rows = run_sql(sql)
        print(format_answer(cols, rows))
    except Exception as e:
        print("Dikkat aayi:", e)