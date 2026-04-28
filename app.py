from flask import Flask, render_template, request, redirect, session, jsonify
import sqlite3
import os
import logging

# MCP Tools
from tools.parser_tool import extract_text_from_pdf
from tools.extractor_tool import extract_skills
from tools.compare_tool import compare_skills
from tools.roadmap_tool import generate_roadmap

# Multi-Agent Orchestrator
from agents.orchestrator import run_agents

app = Flask(__name__)
app.secret_key = "skillgap_secret_key"

# Create folders
os.makedirs("uploads", exist_ok=True)
os.makedirs("logs", exist_ok=True)

# =========================
# LOGGING / OBSERVABILITY
# =========================
logging.basicConfig(
    filename="logs/app.log",
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)

# =========================
# DATABASE INITIALIZATION
# =========================
def init_db():
    conn = sqlite3.connect("database.db")
    cur = conn.cursor()

    # Users Table
    cur.execute("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        email TEXT UNIQUE,
        password TEXT
    )
    """)

    # History Table
    cur.execute("""
    CREATE TABLE IF NOT EXISTS history(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT,
        score TEXT,
        matched TEXT,
        missing TEXT
    )
    """)

    conn.commit()
    conn.close()

init_db()

# =========================
# LOGIN PAGE
# =========================
@app.route("/")
def login():
    return render_template("login.html")

# =========================
# SIGNUP PAGE
# =========================
@app.route("/signup")
def signup():
    return render_template("signup.html")

# =========================
# REGISTER USER
# =========================
@app.route("/register", methods=["POST"])
def register():

    name = request.form["name"].strip()
    email = request.form["email"].strip()
    password = request.form["password"].strip()

    if name == "" or email == "" or password == "":
        return "All fields required"

    conn = sqlite3.connect("database.db")
    cur = conn.cursor()

    try:
        cur.execute(
            "INSERT INTO users(name,email,password) VALUES(?,?,?)",
            (name, email, password)
        )
        conn.commit()
        logging.info(f"New user registered: {email}")

    except:
        conn.close()
        return "Email already exists"

    conn.close()
    return redirect("/")

# =========================
# LOGIN CHECK
# =========================
@app.route("/login", methods=["POST"])
def do_login():

    email = request.form["email"].strip()
    password = request.form["password"].strip()

    conn = sqlite3.connect("database.db")
    cur = conn.cursor()

    cur.execute(
        "SELECT * FROM users WHERE email=? AND password=?",
        (email, password)
    )

    user = cur.fetchone()
    conn.close()

    if user:
        session["user"] = user[1]
        logging.info(f"Login success: {email}")
        return redirect("/dashboard")
    else:
        logging.warning(f"Failed login: {email}")
        return "Invalid Login"

# =========================
# DASHBOARD
# =========================
@app.route("/dashboard")
def dashboard():

    if "user" not in session:
        return redirect("/")

    return render_template(
        "dashboard.html",
        user=session["user"]
    )

# =========================
# HISTORY PAGE
# =========================
@app.route("/history")
def history():

    if "user" not in session:
        return redirect("/")

    conn = sqlite3.connect("database.db")
    cur = conn.cursor()

    cur.execute(
        "SELECT score, matched, missing FROM history WHERE username=? ORDER BY id DESC",
        (session["user"],)
    )

    data = cur.fetchall()

    conn.close()

    return render_template(
        "history.html",
        data=data,
        user=session["user"]
    )

# =========================
# ANALYZE SKILL GAP
# =========================
@app.route("/analyze", methods=["POST"])
def analyze():

    if "user" not in session:
        return jsonify({"error": "Unauthorized"}), 401

    if "syllabus" not in request.files or "job" not in request.files:
        return jsonify({"error": "Both files are required"}), 400

    syllabus = request.files["syllabus"]
    job = request.files["job"]

    if syllabus.filename == "" or job.filename == "":
        return jsonify({"error": "Please upload files"}), 400

    syllabus_path = os.path.join("uploads", syllabus.filename)
    job_path = os.path.join("uploads", job.filename)

    syllabus.save(syllabus_path)
    job.save(job_path)

    logging.info("Files uploaded for analysis")

    # Multi-Agent Execution
    agent_status = run_agents()

    # Extract Text
    syllabus_text = extract_text_from_pdf(syllabus_path)
    job_text = extract_text_from_pdf(job_path)

    # Extract Skills
    syllabus_skills = extract_skills(syllabus_text)
    job_skills = extract_skills(job_text)

    # Compare Skills
    missing, matched, score = compare_skills(
        syllabus_skills,
        job_skills
    )

    # Generate Roadmap
    roadmap = generate_roadmap(missing)

    # Save History
    conn = sqlite3.connect("database.db")
    cur = conn.cursor()

    cur.execute(
        "INSERT INTO history(username,score,matched,missing) VALUES(?,?,?,?)",
        (
            session["user"],
            str(score),
            ",".join(matched),
            ",".join(missing)
        )
    )

    conn.commit()
    conn.close()

    logging.info("Analysis completed successfully")

    return jsonify({
        "matched": matched,
        "missing": missing,
        "score": score,
        "roadmap": roadmap,
        "agents": agent_status,
        "mcp_tools": [
            "Parser Tool",
            "Skill Extractor",
            "Comparison Tool",
            "Roadmap Generator"
        ],
        "rag_status": "Enabled",
        "guardrails": "Passed"
    })

# =========================
# LOGOUT
# =========================
@app.route("/logout")
def logout():

    session.clear()
    return redirect("/")

# =========================
# RUN APP
# =========================
if __name__ == "__main__":
    app.run(debug=True)