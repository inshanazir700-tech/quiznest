import json
import os
import random
import sqlite3
from datetime import date
from flask import Flask, request, render_template_string, jsonify, Response

app = Flask(__name__)
BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "quiznest_v3.db")
Q_FILE = os.path.join(BASE, "questions.json")
TEST_SIZE = 20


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


def exams_list(questions):
    names = []
    for q in questions:
        if q["exam"] not in names:
            names.append(q["exam"])
    return names


def daily_questions(questions, exam):
    pool = [q for q in questions if q["exam"] == exam]
    rng = random.Random(exam + str(date.today()))
    rng.shuffle(pool)
    return pool[:10]


def test_series(questions, exam):
    pool = [q for q in questions if q["exam"] == exam]
    tests = []
    for i in range(0, len(pool), TEST_SIZE):
        tests.append(pool[i:i + TEST_SIZE])
    return tests


HEAD = """
<link rel="manifest" href="/manifest.json">
<meta name="theme-color" content="#5b3df5">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="apple-touch-icon" href="/icon.svg">
<script>
  if ('serviceWorker' in navigator) { navigator.serviceWorker.register('/sw.js'); }
  let installPrompt = null;
  window.addEventListener('beforeinstallprompt', function (e) {
    e.preventDefault();
    installPrompt = e;
    var b = document.getElementById('installBtn');
    if (b) { b.style.display = 'inline-block'; }
  });
  function installApp() { if (installPrompt) { installPrompt.prompt(); } }
</script>
<style>
  * { box-sizing: border-box; }
  body { font-family: Arial, sans-serif; background: #f3f0ff; margin: 0; color: #222; }
  header { background: #5b3df5; color: white; padding: 18px 20px; font-size: 24px; font-weight: bold; }
  main { max-width: 640px; margin: 0 auto; padding: 20px; }
  .card { background: white; border-radius: 12px; padding: 18px; margin-bottom: 14px; box-shadow: 0 2px 6px rgba(0,0,0,0.08); }
  a.btn, button { display: inline-block; background: #5b3df5; color: white; border: none; padding: 12px 20px; border-radius: 8px; font-size: 16px; text-decoration: none; cursor: pointer; margin-right: 8px; margin-top: 6px; }
  a.plain { text-decoration: none; color: #222; }
  label { display: block; padding: 6px 0; }
  input[type=text] { padding: 10px; width: 100%; border: 1px solid #ccc; border-radius: 8px; font-size: 16px; }
  .right { color: #0a8a3a; font-weight: bold; }
  .wrong { color: #c62828; font-weight: bold; }
  .small { color: #666; font-size: 14px; }
</style>
"""

HEADER = '<header>QuizNest <button id="installBtn" onclick="installApp()" style="display:none; float:right; background:white; color:#5b3df5;">Install app</button></header>'

HOME_PAGE = HEAD + HEADER + """
<main>
  <h2>Pick an exam</h2>
  {% for e in exams %}
    <div class="card">
      <b>{{ e }}</b><br>
      <a class="btn" href="/daily?exam={{ e }}">Daily 10</a>
      <a class="btn" href="/tests?exam={{ e }}">Test series</a>
    </div>
  {% endfor %}
  <a class="btn" href="/leaderboard">Leaderboard</a>
</main>
"""

TESTS_PAGE = HEAD + HEADER + """
<main>
  <h2>{{ exam }}: test series</h2>
  {% for t in tests %}
    <div class="card">
      <b>Test {{ loop.index }}</b> <span class="small">({{ t|length }} questions)</span><br>
      <a class="btn" href="/test?exam={{ exam }}&n={{ loop.index }}">Start</a>
    </div>
  {% endfor %}
  <a class="btn" href="/">Home</a>
</main>
"""

QUIZ_PAGE = HEAD + HEADER + """
<main>
  <h2>{{ title }}</h2>
  <form method="post" action="/submit">
    <input type="hidden" name="exam" value="{{ exam }}">
    <input type="hidden" name="mode" value="{{ mode }}">
    <input type="hidden" name="n" value="{{ n }}">
    <div class="card"><input type="text" name="name" placeholder="Your name" required></div>
    {% for q in questions %}
      <div class="card">
        <b>{{ loop.index }}. {{ q['question'] }}</b><br>
        <span class="small">{{ q['subject'] }}</span>
        <label><input type="radio" name="q{{ q['id'] }}" value="a"> {{ q['a'] }}</label>
        <label><input type="radio" name="q{{ q['id'] }}" value="b"> {{ q['b'] }}</label>
        <label><input type="radio" name="q{{ q['id'] }}" value="c"> {{ q['c'] }}</label>
        <label><input type="radio" name="q{{ q['id'] }}" value="d"> {{ q['d'] }}</label>
      </div>
    {% endfor %}
    <button type="submit">Submit</button>
  </form>
</main>
"""

RESULT_PAGE = HEAD + HEADER + """
<main>
  <div class="card">
    <h2>{{ name }}, you scored {{ score }} out of {{ total }}</h2>
    <p>{{ title }}</p>
  </div>
  {% for r in review %}
    <div class="card">
      <b>{{ loop.index }}. {{ r['question'] }}</b><br>
      {% if r['correct'] %}<span class="right">Correct</span>{% else %}<span class="wrong">Wrong</span>{% endif %}
      <br>Right answer: {{ r['right_text'] }}
      <br><span class="small">{{ r['explanation'] }}</span>
    </div>
  {% endfor %}
  <a class="btn" href="/">Home</a>
  <a class="btn" href="/leaderboard">Leaderboard</a>
</main>
"""

BOARD_PAGE = HEAD + HEADER + """
<main>
  <h2>Leaderboard</h2>
  {% for s in scores %}
    <div class="card"><b>{{ s['name'] }}</b>: {{ s['score'] }} / {{ s['total'] }}<br>
    <span class="small">{{ s['exam'] }} ({{ s['mode'] }})</span></div>
  {% endfor %}
  <a class="btn" href="/">Home</a>
</main>
"""


def pick(questions, exam, mode, n):
    if mode == "daily":
        return daily_questions(questions, exam), "Daily 10: " + exam
    tests = test_series(questions, exam)
    idx = max(1, min(int(n or 1), len(tests))) - 1
    return tests[idx], exam + ": Test " + str(idx + 1)


@app.route("/")
def home():
    return render_template_string(HOME_PAGE, exams=exams_list(load_questions()))


@app.route("/daily")
def daily():
    exam = request.args.get("exam", "")
    qs, title = pick(load_questions(), exam, "daily", 1)
    return render_template_string(QUIZ_PAGE, questions=qs, title=title, exam=exam, mode="daily", n=1)


@app.route("/tests")
def tests():
    exam = request.args.get("exam", "")
    return render_template_string(TESTS_PAGE, exam=exam, tests=test_series(load_questions(), exam))


@app.route("/test")
def test():
    exam = request.args.get("exam", "")
    n = request.args.get("n", 1)
    qs, title = pick(load_questions(), exam, "test", n)
    return render_template_string(QUIZ_PAGE, questions=qs, title=title, exam=exam, mode="test", n=n)


@app.route("/submit", methods=["POST"])
def submit():
    exam = request.form.get("exam", "")
    mode = request.form.get("mode", "daily")
    n = request.form.get("n", 1)
    name = request.form.get("name", "Anonymous")
    qs, title = pick(load_questions(), exam, mode, n)
    score = 0
    review = []
    for q in qs:
        given = request.form.get("q" + str(q["id"]))
        ok = given == q["answer"]
        if ok:
            score += 1
        review.append({
            "question": q["question"],
            "correct": ok,
            "right_text": q[q["answer"]],
            "explanation": q.get("explanation", ""),
        })
    conn = get_db()
    conn.execute(
        "INSERT INTO scores (exam, mode, name, score, total, day) VALUES (?, ?, ?, ?, ?, ?)",
        (exam, mode, name, score, len(qs), str(date.today())),
    )
    conn.commit()
    conn.close()
    return render_template_string(RESULT_PAGE, name=name, score=score, total=len(qs), title=title, review=review)


@app.route("/leaderboard")
def leaderboard():
    conn = get_db()
    scores = conn.execute("SELECT * FROM scores ORDER BY score DESC, id ASC LIMIT 10").fetchall()
    conn.close()
    return render_template_string(BOARD_PAGE, scores=scores)


@app.route("/manifest.json")
def manifest():
    return jsonify({
        "name": "QuizNest",
        "short_name": "QuizNest",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#f3f0ff",
        "theme_color": "#5b3df5",
        "icons": [{"src": "/icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any"}],
    })


@app.route("/icon.svg")
def icon():
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">'
        '<rect width="512" height="512" rx="96" fill="#5b3df5"/>'
        '<text x="256" y="340" font-size="280" text-anchor="middle" '
        'fill="white" font-family="Arial" font-weight="bold">Q</text>'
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