import json
import os
import random
import sqlite3
from datetime import datetime, timedelta, timezone
from flask import Flask, request, render_template_string, jsonify, Response

app = Flask(__name__)
BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "quiznest_v3.db")
Q_FILE = os.path.join(BASE, "questions.json")
TEST_SIZE = 20
IST = timezone(timedelta(hours=5, minutes=30))


def today():
    return str(datetime.now(IST).date())


def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.execute(
        "CREATE TABLE IF NOT EXISTS scores ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "exam TEXT, mode TEXT, name TEXT, score INTEGER, total INTEGER, day TEXT)"
    )
    conn.commit()
    conn.close()


def load_questions():
    with open(Q_FILE, encoding="utf-8") as f:
        data = json.load(f)
    for i, q in enumerate(data):
        q["id"] = i
    return data


def pool_for(exam):
    return [q for q in load_questions() if q["exam"] == exam]


def exam_cards():
    counts = {}
    for q in load_questions():
        counts[q["exam"]] = counts.get(q["exam"], 0) + 1
    return [{"name": k, "count": v} for k, v in counts.items()]


def test_series(exam):
    pool = pool_for(exam)
    return [pool[i:i + TEST_SIZE] for i in range(0, len(pool), TEST_SIZE)]


def pick(exam, mode, n):
    if mode == "daily":
        pool = pool_for(exam)
        random.Random(exam + today()).shuffle(pool)
        return pool[:10], "Daily quiz: " + exam
    tests = test_series(exam)
    if not tests:
        return [], exam
    try:
        number = int(n)
    except ValueError:
        number = 1
    number = max(1, min(number, len(tests)))
    return tests[number - 1], exam + ": Test " + str(number)


TOP = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>QuizNest</title>
<link rel="manifest" href="/manifest.json">
<meta name="theme-color" content="#7a4e3a">
<link rel="apple-touch-icon" href="/icon.svg">
<style>
  * { box-sizing: border-box; }
  body { margin: 0; font-family: 'Segoe UI', Arial, sans-serif; background: #fbf5ee; color: #3d2c24; }
  nav { display: flex; gap: 14px; align-items: center; padding: 14px 18px; background: #fffaf4; border-bottom: 1px solid #eadccd; flex-wrap: wrap; }
  nav a { color: #7a4e3a; text-decoration: none; font-weight: 600; }
  nav .logo { font-size: 22px; margin-right: auto; }
  main { max-width: 680px; margin: 0 auto; padding: 20px; }
  .hero { background: linear-gradient(135deg, #f6d9c3, #f3e7c9); border-radius: 24px; padding: 32px 24px; text-align: center; margin-bottom: 20px; }
  .hero h1 { margin: 0 0 8px; }
  .card { background: #fffaf4; border: 1px solid #eadccd; border-radius: 18px; padding: 18px; margin-bottom: 14px; box-shadow: 0 4px 14px rgba(122,78,58,0.08); }
  .btn, button { display: inline-block; background: #b5694a; color: white; border: 0; border-radius: 999px; padding: 12px 22px; font-size: 16px; text-decoration: none; cursor: pointer; margin: 8px 8px 0 0; }
  .soft { background: #6f8f72; }
  .option { display: block; border: 1px solid #eadccd; border-radius: 12px; padding: 12px; margin-top: 8px; cursor: pointer; }
  .option:has(input:checked) { background: #f6d9c3; border-color: #b5694a; }
  input[type=text] { width: 100%; padding: 12px; border: 1px solid #d9c6b4; border-radius: 12px; font-size: 16px; }
  .small { color: #8a7366; font-size: 14px; }
  .right { color: #3f7d4a; font-weight: bold; }
  .wrong { color: #b23b3b; font-weight: bold; }
</style>
<script>
  if ('serviceWorker' in navigator) { navigator.serviceWorker.register('/sw.js'); }
  let installPrompt = null;
  window.addEventListener('beforeinstallprompt', function (e) {
    e.preventDefault();
    installPrompt = e;
    document.getElementById('installBtn').style.display = 'inline-block';
  });
  function installApp() { if (installPrompt) { installPrompt.prompt(); } }
</script>
</head>
<body>
<nav>
  <a class="logo" href="/">&#129722; QuizNest</a>
  <a href="/">Home</a>
  <a href="/exams">Exams</a>
  <a href="/leaderboard">Leaderboard</a>
  <button id="installBtn" onclick="installApp()" style="display:none; margin:0;">Install app</button>
</nav>
<main>
"""

BOTTOM = "</main></body></html>"

HOME = """
<div class="hero">
  <h1>Your cozy corner for exam practice</h1>
  <p>A little practice every day.</p>
  <a class="btn" href="/exams">Pick an exam</a>
</div>
<div class="card"><b>Daily quiz</b><br>Up to 10 questions, mixed again each day.</div>
<div class="card"><b>Test series</b><br>Longer practice with answers and explanations.</div>
"""

EXAMS = """
<h2>Pick an exam</h2>
{% for e in exams %}
  <div class="card">
    <b>{{ e['name'] }}</b><br>
    <span class="small">{{ e['count'] }} questions</span><br>
    <a class="btn" href="/daily?exam={{ e['name']|urlencode }}">Daily quiz</a>
    <a class="btn soft" href="/tests?exam={{ e['name']|urlencode }}">Test series</a>
  </div>
{% endfor %}
"""

TESTS = """
<h2>{{ exam }}</h2>
{% for t in tests %}
  <div class="card">
    <b>Test {{ loop.index }}</b> <span class="small">({{ t|length }} questions)</span><br>
    <a class="btn" href="/test?exam={{ exam|urlencode }}&n={{ loop.index }}">Start</a>
  </div>
{% endfor %}
"""

QUIZ = """
<h2>{{ title }}</h2>
<form method="post" action="/submit">
  <input type="hidden" name="exam" value="{{ exam }}">
  <input type="hidden" name="mode" value="{{ mode }}">
  <input type="hidden" name="n" value="{{ n }}">
  <div class="card"><input type="text" id="studentName" name="name" placeholder="Your name" required></div>
  {% for q in questions %}
    <div class="card">
      <span class="small">{{ q['subject'] }}</span><br>
      <b>{{ loop.index }}. {{ q['question'] }}</b>
      {% for letter in ['a', 'b', 'c', 'd'] %}
        <label class="option"><input type="radio" name="q{{ q['id'] }}" value="{{ letter }}"> {{ q[letter] }}</label>
      {% endfor %}
    </div>
  {% endfor %}
    <button type="submit">Submit</button> </form> <script>   var box = document.getElementById('studentName');   box.value = localStorage.getItem('quiznestName') || '';   box.form.addEventListener('submit', function () {     localStorage.setItem('quiznestName', box.value);   }); </script> <form style="display:none">
</form>
"""

RESULT = """
<div class="hero">
  <h1>{{ score }} / {{ total }}</h1>
  <p>Well done for practising, {{ name }}.</p>
</div>
{% for r in review %}
  <div class="card">
    <b>{{ loop.index }}. {{ r['question'] }}</b><br>
    {% if r['ok'] %}<span class="right">Correct</span>{% else %}<span class="wrong">Not correct</span>{% endif %}
    <br>Answer: {{ r['answer'] }}
    <br><span class="small">{{ r['explanation'] }}</span>
  </div>
{% endfor %}
<a class="btn" href="/exams">More practice</a>
"""

BOARD = """
<h2>Leaderboard</h2>
{% for s in scores %}
  <div class="card"><b>{{ s['name'] }}</b>: {{ s['score'] }} / {{ s['total'] }}<br>
  <span class="small">{{ s['exam'] }}</span></div>
{% else %}
  <div class="card">No scores yet.</div>
{% endfor %}
"""


def page(body, **data):
    return render_template_string(TOP + body + BOTTOM, **data)


@app.route("/")
def home():
    return page(HOME)


@app.route("/exams")
def exams():
    return page(EXAMS, exams=exam_cards())


@app.route("/daily")
def daily():
    exam = request.args.get("exam", "")
    questions, title = pick(exam, "daily", 1)
    return page(QUIZ, questions=questions, title=title, exam=exam, mode="daily", n=1)


@app.route("/tests")
def tests():
    exam = request.args.get("exam", "")
    return page(TESTS, exam=exam, tests=test_series(exam))


@app.route("/test")
def test():
    exam = request.args.get("exam", "")
    n = request.args.get("n", "1")
    questions, title = pick(exam, "test", n)
    return page(QUIZ, questions=questions, title=title, exam=exam, mode="test", n=n)


@app.route("/submit", methods=["POST"])
def submit():
    exam = request.form.get("exam", "")
    mode = request.form.get("mode", "daily")
    name = request.form.get("name", "Friend")
    questions, title = pick(exam, mode, request.form.get("n", "1"))
    score = 0
    review = []
    for q in questions:
        ok = request.form.get("q" + str(q["id"])) == q["answer"]
        if ok:
            score += 1
        review.append({
            "question": q["question"],
            "ok": ok,
            "answer": q[q["answer"]],
            "explanation": q.get("explanation", ""),
        })
    conn = get_db()
    conn.execute(
        "INSERT INTO scores (exam, mode, name, score, total, day) VALUES (?, ?, ?, ?, ?, ?)",
        (exam, mode, name, score, len(questions), today()),
    )
    conn.commit()
    conn.close()
    return page(RESULT, name=name, score=score, total=len(questions), review=review)


@app.route("/leaderboard")
def leaderboard():
    conn = get_db()
    scores = conn.execute("SELECT * FROM scores ORDER BY score DESC, id ASC LIMIT 10").fetchall()
    conn.close()
    return page(BOARD, scores=scores)


@app.route("/manifest.json")
def manifest():
    return jsonify({
        "name": "QuizNest",
        "short_name": "QuizNest",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#fbf5ee",
        "theme_color": "#7a4e3a",
        "icons": [{"src": "/icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any"}],
    })


@app.route("/icon.svg")
def icon():
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">'
        '<rect width="512" height="512" rx="110" fill="#b5694a"/>'
        '<text x="256" y="350" font-size="280" text-anchor="middle" '
        'fill="#fffaf4" font-family="Arial" font-weight="bold">Q</text>'
        '</svg>'
    )
    return Response(svg, mimetype="image/svg+xml")


@app.route("/sw.js")
def service_worker():
    js = (
        "self.addEventListener('install', function(e){ self.skipWaiting(); });"
        "self.addEventListener('fetch', function(e){});"
    )
    return Response(js, mimetype="application/javascript")


init_db()

if __name__ == "__main__":
    app.run(debug=True)
