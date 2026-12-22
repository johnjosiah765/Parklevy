import os
import sqlite3
from functools import wraps
from flask import Flask, request, redirect, session, render_template_string
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.urandom(24)
DB = "parklevy.db"
ROLES = ("driver", "clerk", "chairman")

BASE = """
<!doctype html>
<html><head><title>ParkLevy</title>
<style>
body{font-family:Arial,sans-serif;background:#f4f6f8;margin:0}
header{background:#1b5e20;color:#fff;padding:14px 24px}
header a{color:#fff;margin-left:12px}
.who{float:right}
main{max-width:640px;margin:30px auto;background:#fff;padding:24px;border-radius:8px}
input{width:100%;padding:8px;margin:6px 0 14px;box-sizing:border-box}
button{background:#1b5e20;color:#fff;border:0;padding:8px 16px;border-radius:5px}
table{width:100%;border-collapse:collapse}
th,td{text-align:left;padding:8px;border-bottom:1px solid #ddd}
.msg{color:#b71c1c}
.solved{background:#e6f4ea;border-left:5px solid #2e7d32;padding:14px;margin-bottom:16px;font-weight:bold}
</style></head><body>
<header><b>ParkLevy</b> - Ring Road Central Motor Park (fictional)
{% if user %}
<span class="who">{{ user['username'] }} ({{ user['role'] }})
<a href="/dashboard">Home</a>
{% if user['role'] == 'driver' %}<a href="/tickets">My tickets</a>{% endif %}
{% if user['role'] == 'clerk' %}<a href="/clerk/issue">Issue levy</a><a href="/clerk/tickets">All tickets</a>{% endif %}
{% if user['role'] == 'chairman' %}<a href="/chairman/users">Users</a>{% endif %}
<a href="/profile">Profile</a>
<a href="/about">About</a>
<a href="/logout">Log out</a></span>
{% endif %}
</header>
<main>{{ content|safe }}</main>
</body></html>
"""

REGISTER_FORM = """
<h2>Driver registration</h2><p class="msg">{{ message }}</p>
<form method="post">Username<input name="username" required>
Password<input name="password" type="password" required><button>Register</button></form>
<p><a href="/login">Already registered? Log in</a></p>
"""

LOGIN_FORM = """
<h2>Log in</h2><p class="msg">{{ message }}</p>
<form method="post">Username<input name="username" required>
Password<input name="password" type="password" required><button>Log in</button></form>
<p><a href="/register">New driver? Register</a></p>
"""

DASHBOARD = """
{% if solved or (user["username"] == "driver1" and user["role"] == "chairman") %}<div class="solved" style="background:#d1fae5;color:#065f46;border:1px solid #10b981;padding:12px 16px;border-radius:6px;margin-bottom:16px;"><strong>Congratulations!</strong> You solved the lab and escalated <b>driver1</b> to <b>chairman</b>.</div>{% endif %}
<h2>Welcome, {{ user['username'] }}</h2>
<p>Your role: <b>{{ user['role'] }}</b></p>
{% if user['role'] == 'driver' %}<p>You can view your levy tickets and edit your profile.</p>{% endif %}
{% if user['role'] == 'clerk' %}<p>You can issue levy tickets and mark them paid.</p>{% endif %}
{% if user['role'] == 'chairman' %}<p>You can manage users and assign roles.</p>{% endif %}
<form method="post" action="/reset-lab" style="margin-top:16px;"><button type="submit">Reset Lab</button></form>
"""

FORBIDDEN = "<h2>403 - Not allowed</h2><p>Your role cannot do this.</p>"

TICKETS = """
<h2>My levy tickets</h2><table><tr><th>#</th><th>Amount (N)</th><th>Status</th><th>Date</th></tr>
{% for t in tickets %}<tr><td>{{ t['id'] }}</td><td>{{ t['amount'] }}</td><td>{{ t['status'] }}</td><td>{{ t['created_at'] }}</td></tr>
{% else %}<tr><td colspan="4">No tickets yet.</td></tr>{% endfor %}</table>
"""

ISSUE_FORM = """
<h2>Issue levy ticket</h2><p class="msg">{{ message }}</p>
<form method="post">Driver username<input name="username" required>
Amount (N)<input name="amount" type="number" value="500" min="1" max="10000" required>
<button>Issue ticket</button></form>
"""

CLERK_TICKETS = """
<h2>All levy tickets</h2><table><tr><th>#</th><th>Driver</th><th>Amount (N)</th><th>Status</th><th></th></tr>
{% for t in tickets %}<tr><td>{{ t['id'] }}</td><td>{{ t['username'] }}</td><td>{{ t['amount'] }}</td><td>{{ t['status'] }}</td>
<td>{% if t['status'] == 'unpaid' %}<form method="post" action="/clerk/tickets/{{ t['id'] }}/paid"><button>Mark paid</button></form>{% endif %}</td></tr>
{% else %}<tr><td colspan="5">No tickets yet.</td></tr>{% endfor %}</table>
"""

USERS_PAGE = """
<h2>Users and roles</h2><table><tr><th>#</th><th>Username</th><th>Role</th><th>Change role</th></tr>
{% for u in users %}<tr><td>{{ u['id'] }}</td><td>{{ u['username'] }}</td><td>{{ u['role'] }}</td>
<td><form method="post" action="/chairman/users/{{ u['id'] }}/role">
<select name="role">{% for r in roles %}<option {% if r == u['role'] %}selected{% endif %}>{{ r }}</option>{% endfor %}</select>
<button>Save</button></form></td></tr>{% endfor %}</table>
"""

PROFILE_FORM = """
<h2>My profile</h2><p class="msg">{{ message }}</p>
<form method="post">Username<input value="{{ user['username'] }}" disabled>
Full name<input name="full_name" value="{{ user['full_name'] or '' }}">
Phone<input name="phone" value="{{ user['phone'] or '' }}">
<button>Save</button></form><p>Role: <b>{{ user['role'] }}</b></p>
"""


def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'driver',
        full_name TEXT,
        phone TEXT
    );
    CREATE TABLE IF NOT EXISTS tickets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        driver_id INTEGER NOT NULL,
        amount INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'unpaid',
        issued_by INTEGER,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """)
    seed = [
        ("chairman1", "Chair#LabOnly1", "chairman", "Park Chairman"),
        ("clerk1", "Clerk#LabOnly1", "clerk", "Park Clerk"),
    ]
    for name, pw, role, full in seed:
        conn.execute(
            "INSERT OR IGNORE INTO users (username, password_hash, role, full_name) VALUES (?, ?, ?, ?)",
            (name, generate_password_hash(pw), role, full),
        )
    conn.commit()
    conn.close()


def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    conn = get_db()
    user = conn.execute(
        "SELECT id, username, role, full_name, phone FROM users WHERE id = ?", (uid,)
    ).fetchone()
    conn.close()
    return user


def page(inner_template, **context):
    user = current_user()
    inner = render_template_string(inner_template, user=user, **context)
    return render_template_string(BASE, content=inner, user=user)


def login_required(f):
    @wraps(f)
    def wrapper(*a, **k):
        if not current_user():
            session.clear()
            return redirect("/login")
        return f(*a, **k)
    return wrapper


def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def wrapper(*a, **k):
            user = current_user()
            if not user:
                session.clear()
                return redirect("/login")
            if user["role"] not in roles:
                return page(FORBIDDEN), 403
            return f(*a, **k)
        return wrapper
    return decorator


@app.route("/")
def home():
    return redirect("/dashboard")


@app.route("/register", methods=["GET", "POST"])
def register():
    message = ""
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]
        if len(username) < 3 or len(password) < 6:
            message = "Username needs 3+ characters and password 6+."
        else:
            conn = get_db()
            try:
                conn.execute(
                    "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'driver')",
                    (username, generate_password_hash(password)),
                )
                conn.commit()
                return redirect("/login")
            except sqlite3.IntegrityError:
                message = "That username is taken."
            finally:
                conn.close()
    return page(REGISTER_FORM, message=message)


@app.route("/login", methods=["GET", "POST"])
def login():
    message = ""
    if request.method == "POST":
        conn = get_db()
        user = conn.execute(
            "SELECT * FROM users WHERE username = ?", (request.form["username"],)
        ).fetchone()
        conn.close()
        if user and check_password_hash(user["password_hash"], request.form["password"]):
            session.clear()
            session["user_id"] = user["id"]
            return redirect("/dashboard")
        message = "Wrong username or password."
    return page(LOGIN_FORM, message=message)


@app.route("/dashboard")
@login_required
def dashboard():
    solved = session.pop("solved", False)
    return page(DASHBOARD, solved=solved)


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")



@app.route("/reset-lab", methods=["POST"])
@login_required
def reset_lab():
    conn = get_db()
    conn.execute("UPDATE users SET role = 'driver' WHERE username = 'driver1'")
    conn.execute("UPDATE users SET role = 'clerk' WHERE username = 'clerk1'")
    conn.execute("UPDATE users SET role = 'chairman' WHERE username = 'chairman1'")
    conn.commit()
    conn.close()
    session.pop("solved", None)
    return redirect("/dashboard")

@app.route("/tickets")
@role_required("driver")
def my_tickets():
    conn = get_db()
    rows = conn.execute(
        "SELECT id, amount, status, created_at FROM tickets WHERE driver_id = ? ORDER BY id DESC",
        (session["user_id"],),
    ).fetchall()
    conn.close()
    return page(TICKETS, tickets=rows)


@app.route("/clerk/issue", methods=["GET", "POST"])
@role_required("clerk")
def clerk_issue():
    message = ""
    if request.method == "POST":
        username = request.form["username"].strip()
        try:
            amount = int(request.form["amount"])
        except ValueError:
            amount = 0
        conn = get_db()
        driver = conn.execute(
            "SELECT id FROM users WHERE username = ? AND role = 'driver'", (username,)
        ).fetchone()
        if not driver:
            message = "No driver with that username."
        elif not 1 <= amount <= 10000:
            message = "Amount must be between 1 and 10000."
        else:
            conn.execute(
                "INSERT INTO tickets (driver_id, amount, issued_by) VALUES (?, ?, ?)",
                (driver["id"], amount, session["user_id"]),
            )
            conn.commit()
            message = "Ticket issued to " + username + "."
        conn.close()
    return page(ISSUE_FORM, message=message)


@app.route("/clerk/tickets")
@role_required("clerk")
def clerk_tickets():
    conn = get_db()
    rows = conn.execute(
        "SELECT t.id, t.amount, t.status, u.username FROM tickets t "
        "JOIN users u ON u.id = t.driver_id ORDER BY t.id DESC"
    ).fetchall()
    conn.close()
    return page(CLERK_TICKETS, tickets=rows)


@app.route("/clerk/tickets/<int:ticket_id>/paid", methods=["POST"])
@role_required("clerk")
def mark_paid(ticket_id):
    conn = get_db()
    conn.execute("UPDATE tickets SET status = 'paid' WHERE id = ?", (ticket_id,))
    conn.commit()
    conn.close()
    return redirect("/clerk/tickets")


@app.route("/chairman/users")
@role_required("chairman")
def chairman_users():
    conn = get_db()
    rows = conn.execute("SELECT id, username, role FROM users ORDER BY id").fetchall()
    conn.close()
    return page(USERS_PAGE, users=rows, roles=ROLES)


# --- THE PLANTED FLAW -------------------------------------------------
# This route accepts both POST and GET. The role check only runs for
# POST. A GET request with the same parameters in the query string
# skips the check entirely and still changes the role.
@app.route("/chairman/users/<int:user_id>/role", methods=["GET", "POST"])
def chairman_set_role(user_id):
    user = current_user()
    if not user:
        session.clear()
        return redirect("/login")

    if request.method == "POST":
        if user["role"] != "chairman":          # checked only on POST
            return page(FORBIDDEN), 403
        role = request.form.get("role")
    else:
        role = request.args.get("role")          # FLAW: GET has no role check here

    if role in ROLES:
        conn = get_db()
        conn.execute("UPDATE users SET role = ? WHERE id = ?", (role, user_id))
        conn.commit()
        conn.close()
        if user_id == user["id"] and role == "chairman" and user["role"] != "chairman":
            session["solved"] = True
    return redirect("/chairman/users" if user["role"] == "chairman" else "/dashboard")
# ------------------------------------------------------------------------


@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    message = ""
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()[:60]
        phone = request.form.get("phone", "").strip()[:60]
        conn = get_db()
        conn.execute(
            "UPDATE users SET full_name = ?, phone = ? WHERE id = ?",
            (full_name, phone, session["user_id"]),
        )
        conn.commit()
        conn.close()
        message = "Profile saved."
    return page(PROFILE_FORM, message=message)



@app.route("/about")
def about():
    return page("<h2>About ParkLevy</h2><p>ParkLevy is a fictional training "
                 "application built for the Tech4Youth Cybersecurity capstone "
                 "(Project Reference 02, Web Application Security Assessment). "
                 "It simulates a motor park levy-collection system and is not "
                 "a real organisation. It runs locally only, for educational "
                 "and lab purposes.</p>")


if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=5001)
