import ast
import os
import random
import sqlite3
from datetime import datetime

from flask import (
    Flask,
    flash,
    redirect,
    render_template_string,
    request,
    url_for,
)
from flask_login import (
    LoginManager,
    UserMixin,
    current_user,
    login_required,
    login_user,
    logout_user,
)
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-change-me")
DB_PATH = "hempforge_saas.db"

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"

LOW = list(range(1, 21))
MID = list(range(21, 46))
HIGH = list(range(46, 70))
PB_RANGE = list(range(1, 27))

historical_draws = [
    [10, 20, 30, 40, 50],
    [5, 15, 25, 35, 45],
    [12, 22, 32, 42, 52],
    [3, 13, 23, 33, 43],
    [7, 17, 27, 37, 47],
    [8, 18, 28, 38, 48],
    [9, 19, 29, 39, 49],
]

BASE_HTML = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>HempForge SaaS</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <style>
    body { margin:0; font-family:Arial,sans-serif; background:#0d1117; color:#c9d1d9; }
    .nav { background:#161b22; padding:14px 20px; display:flex; justify-content:space-between; }
    .nav a { color:#58a6ff; text-decoration:none; margin-right:14px; }
    .wrap { max-width:1100px; margin:24px auto; padding:0 16px; }
    .card { background:#161b22; border:1px solid #30363d; border-radius:10px; padding:18px; margin-bottom:18px; }
    .grid { display:grid; grid-template-columns:1fr 1fr; gap:18px; }
    input, select {
      width:100%; padding:10px; margin-top:6px; margin-bottom:14px;
      background:#0d1117; color:white; border:1px solid #30363d; border-radius:8px;
      box-sizing:border-box;
    }
    button {
      background:#238636; color:white; border:none; border-radius:8px;
      padding:10px 16px; cursor:pointer; font-weight:bold;
    }
    .btn-secondary { background:#21262d; }
    .flash { padding:10px 12px; border-radius:8px; margin-bottom:12px; }
    .flash.error { background:#3d1f24; color:#ff7b72; }
    .flash.success { background:#132a13; color:#56d364; }
    .muted { color:#8b949e; }
    .pick {
      background:#0d1117; border:1px solid #30363d; border-radius:8px;
      padding:10px; margin-bottom:10px;
    }
    .numbers { font-size:18px; font-weight:bold; color:#58a6ff; }
    .tiny { font-size:12px; color:#8b949e; }
    @media (max-width: 850px) { .grid { grid-template-columns:1fr; } }
  </style>
</head>
<body>
  <div class="nav">
    <div>
      <a href="{{ url_for('index') }}"><strong>HempForge</strong></a>
      {% if current_user.is_authenticated %}
        <a href="{{ url_for('dashboard') }}">Dashboard</a>
      {% endif %}
      <a href="{{ url_for('pricing') }}">Pricing</a>
    </div>
    <div>
      {% if current_user.is_authenticated %}
        <span style="margin-right:12px;">{{ current_user.email }} ({{ current_user.plan }})</span>
        <a href="{{ url_for('logout') }}">Logout</a>
      {% else %}
        <a href="{{ url_for('login') }}">Login</a>
        <a href="{{ url_for('register') }}">Register</a>
      {% endif %}
    </div>
  </div>

  <div class="wrap">
    {% with messages = get_flashed_messages(with_categories=true) %}
      {% for category, message in messages %}
        <div class="flash {{ category }}">{{ message }}</div>
      {% endfor %}
    {% endwith %}
    {{ content|safe }}
  </div>
</body>
</html>
"""

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            plan TEXT NOT NULL DEFAULT 'free',
            created_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            strategy TEXT NOT NULL,
            ai_mode INTEGER NOT NULL,
            picks TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS winning_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            winning_numbers TEXT NOT NULL,
            powerball INTEGER NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    conn.commit()
    conn.close()

class User(UserMixin):
    def __init__(self, row):
        self.id = str(row["id"])
        self.email = row["email"]
        self.plan = row["plan"]

@login_manager.user_loader
def load_user(user_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE id = ?", (user_id,))
    row = cur.fetchone()
    conn.close()
    return User(row) if row else None

def load_number_frequency():
    freq = {n: 0 for n in range(1, 70)}

    for draw in historical_draws:
        for n in draw:
            freq[n] += 1

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT winning_numbers FROM winning_history ORDER BY id DESC LIMIT 200")
    rows = cur.fetchall()
    conn.close()

    for row in rows:
        for x in row["winning_numbers"].split(","):
            x = x.strip()
            if x.isdigit():
                n = int(x)
                if 1 <= n <= 69:
                    freq[n] += 3

    return freq

def get_hot_and_cold_numbers():
    freq = load_number_frequency()
    hot = [n for n, _ in sorted(freq.items(), key=lambda x: x[1], reverse=True)[:15]]
    cold = [n for n, _ in sorted(freq.items(), key=lambda x: x[1])[:15]]
    return hot, cold, freq

def generate_standard_line():
    nums = random.sample(LOW, 1) + random.sample(MID, 2) + random.sample(HIGH, 2)
    nums = sorted(list(set(nums)))
    while len(nums) < 5:
        n = random.randint(1, 69)
        if n not in nums:
            nums.append(n)
    return sorted(nums), random.choice(PB_RANGE)

def weighted_pick(pool, hot_numbers, frequency_map):
    weighted = []
    for n in pool:
        weight = 1
        if n in hot_numbers:
            weight += 3
        weight += min(frequency_map.get(n, 0), 5)
        weighted.extend([n] * weight)
    return random.choice(weighted)

def score_line(nums):
    hot_numbers, cold_numbers, frequency_map = get_hot_and_cold_numbers()
    score = 0
    for n in nums:
        score += frequency_map.get(n, 0)
        if n in hot_numbers:
            score += 2
        if n in cold_numbers:
            score -= 1

    spread = max(nums) - min(nums)
    if 25 <= spread <= 55:
        score += 4

    odd_count = sum(1 for n in nums if n % 2 == 1)
    if 2 <= odd_count <= 3:
        score += 3

    low_count = sum(1 for n in nums if n <= 35)
    if 2 <= low_count <= 3:
        score += 3

    return score

def generate_ai_line(strategy="Balanced"):
    hot_numbers, _, frequency_map = get_hot_and_cold_numbers()

    if strategy == "Conservative":
        pool = list(range(1, 41))
    elif strategy == "Aggressive":
        pool = list(range(20, 70))
    else:
        pool = list(range(1, 60))

    picks = set()
    while len(picks) < 5:
        picks.add(weighted_pick(pool, hot_numbers, frequency_map))

    return sorted(picks), random.randint(1, 26)

def generate_best_ai_line(strategy="Balanced"):
    best_nums, best_pb, best_score = None, None, -999999
    for _ in range(30):
        nums, pb = generate_ai_line(strategy)
        s = score_line(nums)
        if s > best_score:
            best_nums, best_pb, best_score = nums, pb, s
    return best_nums, best_pb, best_score

def make_picks(ai_mode: bool, strategy: str, count: int):
    lines = []
    for _ in range(count):
        if ai_mode:
            nums, pb, score = generate_best_ai_line(strategy)
            lines.append({"numbers": nums, "powerball": pb, "score": score})
        else:
            nums, pb = generate_standard_line()
            lines.append({"numbers": nums, "powerball": pb, "score": None})
    return lines

def page(content: str):
    return render_template_string(BASE_HTML, content=content)

@app.route("/")
def index():
    content = """
    <div class="card">
      <h1>HempForge Powerball Pro SaaS</h1>
      <p class="muted">Login, saved sessions, AI picks, and plan-based limits.</p>
      {% if current_user.is_authenticated %}
        <a href="{{ url_for('dashboard') }}"><button>Go to Dashboard</button></a>
      {% else %}
        <a href="{{ url_for('register') }}"><button>Create Account</button></a>
        <a href="{{ url_for('login') }}"><button class="btn-secondary">Login</button></a>
      {% endif %}
    </div>
    """
    return page(content)

@app.route("/pricing")
def pricing():
    content = """
    <div class="card">
      <h2>Pricing</h2>
      <div class="grid">
        <div class="card">
          <h3>Free</h3>
          <p>Up to 3 lines per generation</p>
          <p>AI mode available</p>
        </div>
        <div class="card">
          <h3>Pro</h3>
          <p>Up to 10 lines per generation</p>
          <p>Best for paid SaaS plan</p>
          {% if current_user.is_authenticated %}
            <a href="{{ url_for('upgrade_demo') }}"><button>Upgrade Demo</button></a>
          {% else %}
            <a href="{{ url_for('register') }}"><button>Register First</button></a>
          {% endif %}
        </div>
      </div>
    </div>
    """
    return page(content)

@app.route("/upgrade-demo")
@login_required
def upgrade_demo():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE users SET plan = 'pro' WHERE id = ?", (current_user.id,))
    conn.commit()
    conn.close()
    flash("Demo upgrade applied. Your plan is now pro.", "success")
    return redirect(url_for("dashboard"))

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "").strip()

        if not email or not password:
            flash("Email and password are required.", "error")
            return redirect(url_for("register"))

        conn = get_db()
        cur = conn.cursor()
        try:
            cur.execute(
                "INSERT INTO users (email, password_hash, plan, created_at) VALUES (?, ?, ?, ?)",
                (email, generate_password_hash(password), "free", datetime.utcnow().isoformat()),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            conn.close()
            flash("That email is already registered.", "error")
            return redirect(url_for("register"))

        cur.execute("SELECT * FROM users WHERE email = ?", (email,))
        row = cur.fetchone()
        conn.close()
        login_user(User(row))
        flash("Account created.", "success")
        return redirect(url_for("dashboard"))

    content = """
    <div class="card" style="max-width:480px;">
      <h2>Create account</h2>
      <form method="post">
        <label>Email</label>
        <input name="email" type="email" required>
        <label>Password</label>
        <input name="password" type="password" required>
        <button type="submit">Register</button>
      </form>
    </div>
    """
    return page(content)

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "").strip()

        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT * FROM users WHERE email = ?", (email,))
        row = cur.fetchone()
        conn.close()

        if not row or not check_password_hash(row["password_hash"], password):
            flash("Invalid email or password.", "error")
            return redirect(url_for("login"))

        login_user(User(row))
        flash("Logged in.", "success")
        return redirect(url_for("dashboard"))

    content = """
    <div class="card" style="max-width:480px;">
      <h2>Login</h2>
      <form method="post">
        <label>Email</label>
        <input name="email" type="email" required>
        <label>Password</label>
        <input name="password" type="password" required>
        <button type="submit">Login</button>
      </form>
    </div>
    """
    return page(content)

@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Logged out.", "success")
    return redirect(url_for("index"))

@app.route("/dashboard", methods=["GET", "POST"])
@login_required
def dashboard():
    picks = None
    strategy = "Balanced"
    ai_mode = True
    count = 5

    if request.method == "POST":
        strategy = request.form.get("strategy", "Balanced")
        ai_mode = request.form.get("ai_mode") == "on"
        count = int(request.form.get("count", "5"))

        count = min(count, 3) if current_user.plan == "free" else min(count, 10)
        picks = make_picks(ai_mode=ai_mode, strategy=strategy, count=count)

        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO sessions (user_id, strategy, ai_mode, picks, created_at) VALUES (?, ?, ?, ?, ?)",
            (int(current_user.id), strategy, 1 if ai_mode else 0, str(picks), datetime.utcnow().isoformat()),
        )
        conn.commit()
        conn.close()

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM sessions WHERE user_id = ? ORDER BY id DESC LIMIT 10", (current_user.id,))
    recent_sessions = cur.fetchall()
    conn.close()

    hot_numbers, cold_numbers, _ = get_hot_and_cold_numbers()

    content = """
    <div class="grid">
      <div class="card">
        <h2>Generate Picks</h2>
        <form method="post">
          <label>Strategy</label>
          <select name="strategy">
            <option value="Conservative" {% if strategy == "Conservative" %}selected{% endif %}>Conservative</option>
            <option value="Balanced" {% if strategy == "Balanced" %}selected{% endif %}>Balanced</option>
            <option value="Aggressive" {% if strategy == "Aggressive" %}selected{% endif %}>Aggressive</option>
          </select>

          <label style="display:flex; align-items:center; gap:8px; margin:10px 0 14px;">
            <input type="checkbox" name="ai_mode" style="width:auto; margin:0;" {% if ai_mode %}checked{% endif %}>
            AI Mode
          </label>

          <label>Number of lines</label>
          <select name="count">
            {% for n in range(1, 11) %}
              <option value="{{ n }}" {% if count == n %}selected{% endif %}>{{ n }}</option>
            {% endfor %}
          </select>

          <button type="submit">Generate</button>
        </form>

        <p class="muted">Free plan capped at 3 lines. Pro plan can go up to 10.</p>
      </div>

      <div class="card">
        <h2>AI Snapshot</h2>
        <p><strong>Hot numbers:</strong> {{ hot_numbers }}</p>
        <p><strong>Cold numbers:</strong> {{ cold_numbers }}</p>
      </div>
    </div>

    {% if picks %}
    <div class="card">
      <h2>Generated Picks</h2>
      {% for p in picks %}
        <div class="pick">
          <div class="numbers">{{ p.numbers }} | PB {{ p.powerball }}</div>
          {% if p.score is not none %}
            <div class="tiny">AI Score: {{ p.score }}</div>
          {% endif %}
        </div>
      {% endfor %}
    </div>
    {% endif %}

    <div class="card">
      <h2>Recent Sessions</h2>
      {% if recent_sessions %}
        {% for s in recent_sessions %}
          <div class="pick">
            <strong>{{ s.created_at }}</strong><br>
            Strategy: {{ s.strategy }} |
            AI: {{ "ON" if s.ai_mode else "OFF" }}<br>
            <span class="tiny">{{ s.picks }}</span>
          </div>
        {% endfor %}
      {% else %}
        <p class="muted">No sessions yet.</p>
      {% endif %}
    </div>
    """
    return render_template_string(
        BASE_HTML,
        content=content,
        picks=picks,
        strategy=strategy,
        ai_mode=ai_mode,
        count=count,
        recent_sessions=recent_sessions,
        hot_numbers=hot_numbers[:10],
        cold_numbers=cold_numbers[:10],
    )

if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=5000, debug=True)