import os, sqlite3, json, secrets
from datetime import datetime, date, timedelta
from functools import wraps
from flask import Flask, render_template, request, jsonify, redirect, url_for, session, flash
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
from werkzeug.security import generate_password_hash, check_password_hash

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "true_tracker.db")
app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", secrets.token_hex(32))
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
          email TEXT NOT NULL UNIQUE, password TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS subjects(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          name TEXT NOT NULL, color TEXT DEFAULT '#8b7cff', target_hours REAL DEFAULT 5,
          created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS topics(
          id INTEGER PRIMARY KEY AUTOINCREMENT, subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
          title TEXT NOT NULL, status TEXT DEFAULT 'Not started', confidence INTEGER DEFAULT 2,
          due_date TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS tasks(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          title TEXT NOT NULL, description TEXT DEFAULT '', due_date TEXT, priority TEXT DEFAULT 'Medium',
          status TEXT DEFAULT 'Pending', subject_id INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
          created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS study_sessions(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          subject_id INTEGER REFERENCES subjects(id) ON DELETE SET NULL, topic TEXT DEFAULT '',
          duration INTEGER NOT NULL, session_date TEXT NOT NULL, notes TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS notes(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          title TEXT NOT NULL, body TEXT DEFAULT '', subject_id INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
          updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS goals(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          title TEXT NOT NULL, target INTEGER NOT NULL, current INTEGER DEFAULT 0, unit TEXT DEFAULT 'hours',
          deadline TEXT, completed INTEGER DEFAULT 0);
        """)
init_db()

def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            if request.path.startswith("/api/"): return jsonify({"error":"Authentication required"}), 401
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapped

def current_user():
    with db() as c:
        return c.execute("SELECT id,name,email FROM users WHERE id=?", (session["user_id"],)).fetchone()

@app.route("/")
def home():
    return redirect(url_for("dashboard") if session.get("user_id") else url_for("login"))

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        name=request.form.get("name","").strip()
        email=request.form.get("email","").strip().lower()
        password=request.form.get("password","")
        if not name or not email or len(password)<8:
            flash("Enter your name, a valid email and a password with at least 8 characters.")
            return render_template("auth.html", mode="register")
        try:
            with db() as c:
                c.execute("INSERT INTO users(name,email,password) VALUES(?,?,?)",
                          (name,email,generate_password_hash(password)))
            session["user_id"]=c.execute("SELECT id FROM users WHERE email=?",(email,)).fetchone()["id"]
            return redirect(url_for("dashboard"))
        except sqlite3.IntegrityError:
            flash("An account with this email already exists.")
    return render_template("auth.html", mode="register")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method=="POST":
        email=request.form.get("email","").strip().lower()
        with db() as c: user=c.execute("SELECT * FROM users WHERE email=?",(email,)).fetchone()
        if user and check_password_hash(user["password"],request.form.get("password","")):
            session.clear(); session["user_id"]=user["id"]
            return redirect(url_for("dashboard"))
        flash("Incorrect email or password.")
    return render_template("auth.html", mode="login")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    return render_template("index.html", user=current_user())

@app.get("/api/overview")
@login_required
def overview():
    uid=session["user_id"]
    today=date.today().isoformat()
    week=(date.today()-timedelta(days=6)).isoformat()
    with db() as c:
        subjects=c.execute("""SELECT s.*, COUNT(t.id) topic_count,
            SUM(CASE WHEN t.status='Completed' THEN 1 ELSE 0 END) done_topics
            FROM subjects s LEFT JOIN topics t ON t.subject_id=s.id
            WHERE s.user_id=? GROUP BY s.id ORDER BY s.created_at DESC""",(uid,)).fetchall()
        tasks=c.execute("""SELECT t.*,s.name subject FROM tasks t LEFT JOIN subjects s ON s.id=t.subject_id
            WHERE t.user_id=? ORDER BY CASE t.priority WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END,
            COALESCE(t.due_date,'9999-12-31') LIMIT 8""",(uid,)).fetchall()
        total_minutes=c.execute("SELECT COALESCE(SUM(duration),0) n FROM study_sessions WHERE user_id=? AND session_date>=?",(uid,week)).fetchone()["n"]
        today_minutes=c.execute("SELECT COALESCE(SUM(duration),0) n FROM study_sessions WHERE user_id=? AND session_date=?",(uid,today)).fetchone()["n"]
        completed=c.execute("SELECT COUNT(*) n FROM tasks WHERE user_id=? AND status='Completed'",(uid,)).fetchone()["n"]
        pending=c.execute("SELECT COUNT(*) n FROM tasks WHERE user_id=? AND status!='Completed'",(uid,)).fetchone()["n"]
        sessions=c.execute("""SELECT session_date, SUM(duration) minutes FROM study_sessions
            WHERE user_id=? AND session_date>=? GROUP BY session_date ORDER BY session_date""",(uid,week)).fetchall()
        goals=c.execute("SELECT * FROM goals WHERE user_id=? ORDER BY completed, deadline LIMIT 5",(uid,)).fetchall()
        recent=c.execute("""SELECT ss.*,s.name subject FROM study_sessions ss LEFT JOIN subjects s ON s.id=ss.subject_id
            WHERE ss.user_id=? ORDER BY ss.id DESC LIMIT 5""",(uid,)).fetchall()
        topic_count=c.execute("""SELECT COUNT(*) n FROM topics t JOIN subjects s ON s.id=t.subject_id
            WHERE s.user_id=?""",(uid,)).fetchone()["n"]
        done_count=c.execute("""SELECT COUNT(*) n FROM topics t JOIN subjects s ON s.id=t.subject_id
            WHERE s.user_id=? AND t.status='Completed'""",(uid,)).fetchone()["n"]
    return jsonify({"subjects":[dict(x) for x in subjects],"tasks":[dict(x) for x in tasks],
      "week_minutes":total_minutes,"today_minutes":today_minutes,"completed_tasks":completed,
      "pending_tasks":pending,"sessions":[dict(x) for x in sessions],"goals":[dict(x) for x in goals],
      "recent":[dict(x) for x in recent],"topic_count":topic_count,"done_topics":done_count})

@app.get("/api/subjects")
@login_required
def get_subjects():
    with db() as c:
        rows=c.execute("SELECT * FROM subjects WHERE user_id=? ORDER BY name",(session["user_id"],)).fetchall()
    return jsonify([dict(x) for x in rows])

@app.post("/api/subjects")
@login_required
def add_subject():
    d=request.json or {}; name=(d.get("name") or "").strip()
    if not name: return jsonify(error="Subject name is required"),400
    with db() as c:
        cur=c.execute("INSERT INTO subjects(user_id,name,color,target_hours) VALUES(?,?,?,?)",
          (session["user_id"],name,d.get("color","#8b7cff"),float(d.get("target_hours",5))))
        sid=cur.lastrowid
    return jsonify(id=sid,message="Subject created")

@app.delete("/api/subjects/<int:sid>")
@login_required
def delete_subject(sid):
    with db() as c: c.execute("DELETE FROM subjects WHERE id=? AND user_id=?",(sid,session["user_id"]))
    return jsonify(ok=True)

@app.get("/api/topics")
@login_required
def get_topics():
    with db() as c:
        rows=c.execute("""SELECT t.*,s.name subject,s.color FROM topics t JOIN subjects s ON s.id=t.subject_id
          WHERE s.user_id=? ORDER BY COALESCE(t.due_date,'9999-12-31'),t.id DESC""",(session["user_id"],)).fetchall()
    return jsonify([dict(x) for x in rows])

@app.post("/api/topics")
@login_required
def add_topic():
    d=request.json or {}
    if not d.get("title") or not d.get("subject_id"): return jsonify(error="Topic and subject are required"),400
    with db() as c:
        cur=c.execute("""INSERT INTO topics(subject_id,title,status,confidence,due_date)
          SELECT id,?,?,?,? FROM subjects WHERE id=? AND user_id=?""",
          (d["title"].strip(),d.get("status","Not started"),int(d.get("confidence",2)),d.get("due_date"),d["subject_id"],session["user_id"]))
        if not cur.rowcount: return jsonify(error="Subject not found"),404
        tid=cur.lastrowid
    return jsonify(id=tid,ok=True)

@app.patch("/api/topics/<int:tid>")
@login_required
def update_topic(tid):
    d=request.json or {}
    allowed={"status","confidence","due_date","title"}
    fields={k:v for k,v in d.items() if k in allowed}
    if not fields: return jsonify(error="No valid fields"),400
    with db() as c:
        row=c.execute("SELECT t.id FROM topics t JOIN subjects s ON s.id=t.subject_id WHERE t.id=? AND s.user_id=?",(tid,session["user_id"])).fetchone()
        if not row:return jsonify(error="Topic not found"),404
        c.execute("UPDATE topics SET "+",".join(k+"=?" for k in fields)+" WHERE id=?",(*fields.values(),tid))
    return jsonify(ok=True)

@app.delete("/api/topics/<int:tid>")
@login_required
def delete_topic(tid):
    with db() as c:
        c.execute("DELETE FROM topics WHERE id IN (SELECT t.id FROM topics t JOIN subjects s ON s.id=t.subject_id WHERE t.id=? AND s.user_id=?)",(tid,session["user_id"]))
    return jsonify(ok=True)

@app.get("/api/tasks")
@login_required
def get_tasks():
    with db() as c:
        rows=c.execute("""SELECT t.*,s.name subject FROM tasks t LEFT JOIN subjects s ON s.id=t.subject_id
          WHERE t.user_id=? ORDER BY CASE t.status WHEN 'Pending' THEN 0 ELSE 1 END,
          CASE t.priority WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END,
          COALESCE(t.due_date,'9999-12-31'),t.id DESC""",(session["user_id"],)).fetchall()
    return jsonify([dict(x) for x in rows])

@app.post("/api/tasks")
@login_required
def add_task():
    d=request.json or {}; title=(d.get("title") or "").strip()
    if not title:return jsonify(error="Task title is required"),400
    with db() as c:
        sid=d.get("subject_id") or None
        if sid:
            owned=c.execute("SELECT id FROM subjects WHERE id=? AND user_id=?",(sid,session["user_id"])).fetchone()
            if not owned: return jsonify(error="Subject not found"),404
        cur=c.execute("""INSERT INTO tasks(user_id,title,description,due_date,priority,subject_id)
          VALUES(?,?,?,?,?,?)""",(session["user_id"],title,d.get("description",""),d.get("due_date"),d.get("priority","Medium"),sid))
    return jsonify(id=cur.lastrowid,ok=True)

@app.patch("/api/tasks/<int:tid>")
@login_required
def update_task(tid):
    d=request.json or {}; fields={k:v for k,v in d.items() if k in {"status","priority","due_date","title"}}
    if not fields:return jsonify(error="No valid fields"),400
    with db() as c:
        c.execute("UPDATE tasks SET "+",".join(k+"=?" for k in fields)+" WHERE id=? AND user_id=?",(*fields.values(),tid,session["user_id"]))
    return jsonify(ok=True)

@app.delete("/api/tasks/<int:tid>")
@login_required
def delete_task(tid):
    with db() as c:c.execute("DELETE FROM tasks WHERE id=? AND user_id=?",(tid,session["user_id"]))
    return jsonify(ok=True)

@app.post("/api/sessions")
@login_required
def add_session():
    d=request.json or {}; duration=int(d.get("duration",0))
    if duration<1 or duration>1440:return jsonify(error="Duration must be between 1 and 1440 minutes"),400
    with db() as c:
        sid=d.get("subject_id") or None
        if sid:
            owned=c.execute("SELECT id FROM subjects WHERE id=? AND user_id=?",(sid,session["user_id"])).fetchone()
            if not owned: return jsonify(error="Subject not found"),404
        c.execute("""INSERT INTO study_sessions(user_id,subject_id,topic,duration,session_date,notes)
          VALUES(?,?,?,?,?,?)""",(session["user_id"],sid,d.get("topic",""),duration,
          d.get("session_date") or date.today().isoformat(),d.get("notes","")))
    return jsonify(ok=True)

@app.route("/api/notes",methods=["GET","POST"])
@login_required
def notes():
    uid=session["user_id"]
    if request.method=="POST":
        d=request.json or {}; title=(d.get("title") or "").strip()
        if not title:return jsonify(error="Note title required"),400
        with db() as c:
            sid=d.get("subject_id") or None
            if sid:
                owned=c.execute("SELECT id FROM subjects WHERE id=? AND user_id=?",(sid,uid)).fetchone()
                if not owned: return jsonify(error="Subject not found"),404
            cur=c.execute("INSERT INTO notes(user_id,title,body,subject_id) VALUES(?,?,?,?)",(uid,title,d.get("body",""),sid))
        return jsonify(id=cur.lastrowid,ok=True)
    with db() as c: rows=c.execute("SELECT n.*,s.name subject FROM notes n LEFT JOIN subjects s ON s.id=n.subject_id WHERE n.user_id=? ORDER BY n.updated_at DESC",(uid,)).fetchall()
    return jsonify([dict(x) for x in rows])

@app.delete("/api/notes/<int:nid>")
@login_required
def delete_note(nid):
    with db() as c:c.execute("DELETE FROM notes WHERE id=? AND user_id=?",(nid,session["user_id"]))
    return jsonify(ok=True)

@app.post("/api/goals")
@login_required
def add_goal():
    d=request.json or {}; title=(d.get("title") or "").strip(); target=int(d.get("target",0))
    if not title or target<1:return jsonify(error="Enter a goal and a positive target"),400
    with db() as c:
        cur=c.execute("INSERT INTO goals(user_id,title,target,unit,deadline) VALUES(?,?,?,?,?)",(session["user_id"],title,target,d.get("unit","hours"),d.get("deadline")))
    return jsonify(id=cur.lastrowid,ok=True)

@app.patch("/api/goals/<int:gid>")
@login_required
def update_goal(gid):
    d=request.json or {}
    with db() as c:
        c.execute("UPDATE goals SET current=MIN(target,current+?), completed=CASE WHEN MIN(target,current+?)>=target THEN 1 ELSE 0 END WHERE id=? AND user_id=?",
          (int(d.get("increment",1)),int(d.get("increment",1)),gid,session["user_id"]))
    return jsonify(ok=True)

@app.get("/api/recommendations")
@login_required
def recommendations():
    """Generate recommendations from the signed-in student's actual learning data."""
    uid = session["user_id"]
    today = date.today()
    with db() as c:
        subjects = c.execute("""SELECT s.id,s.name,s.target_hours,COUNT(t.id) total,
            SUM(CASE WHEN t.status='Completed' THEN 1 ELSE 0 END) done,
            AVG(t.confidence) confidence
            FROM subjects s LEFT JOIN topics t ON t.subject_id=s.id
            WHERE s.user_id=? GROUP BY s.id ORDER BY s.name""", (uid,)).fetchall()
        topics = c.execute("""SELECT t.title,t.status,t.confidence,t.due_date,s.name subject
            FROM topics t JOIN subjects s ON s.id=t.subject_id
            WHERE s.user_id=? AND t.status!='Completed'
            ORDER BY CASE WHEN t.due_date IS NULL THEN 1 ELSE 0 END,t.due_date,t.confidence LIMIT 12""", (uid,)).fetchall()
        tasks = c.execute("""SELECT title,due_date,priority,status,s.name subject
            FROM tasks LEFT JOIN subjects s ON s.id=tasks.subject_id
            WHERE tasks.user_id=? AND tasks.status!='Completed'
            ORDER BY CASE priority WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END,
            COALESCE(due_date,'9999-12-31') LIMIT 10""", (uid,)).fetchall()
        study = c.execute("""SELECT COALESCE(SUM(duration),0) minutes FROM study_sessions
            WHERE user_id=? AND session_date>=?""", (uid, (today-timedelta(days=6)).isoformat())).fetchone()["minutes"]
        today_study = c.execute("SELECT COALESCE(SUM(duration),0) minutes FROM study_sessions WHERE user_id=? AND session_date=?", (uid,today.isoformat())).fetchone()["minutes"]
        goals = c.execute("SELECT title,target,current,unit,deadline FROM goals WHERE user_id=? AND completed=0 ORDER BY deadline LIMIT 5", (uid,)).fetchall()
    context = {"today":today.isoformat(),"subjects":[dict(x) for x in subjects],"unfinished_topics":[dict(x) for x in topics],
               "pending_tasks":[dict(x) for x in tasks],"study_minutes_last_7_days":study,"study_minutes_today":today_study,"active_goals":[dict(x) for x in goals]}
    api_key = os.getenv("OPENAI_API_KEY")
    if api_key:
        try:
            from openai import OpenAI
            client = OpenAI(api_key=api_key)
            response = client.chat.completions.create(
                model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"), temperature=0.3,
                messages=[
                    {"role":"system","content":"You are True Tracker's academic recommendation engine. Analyze only the supplied student data. Return 3 to 5 specific, realistic recommendations for TODAY. Prioritize overdue/near-due tasks, low-confidence unfinished topics, weak subject completion and the student's available study pattern. Include a short reason and a suggested duration for each. Do not invent exams, deadlines, availability or data. If there is too little data, tell the student exactly what to add. Use concise numbered recommendations and end with one encouraging sentence."},
                    {"role":"user","content":json.dumps(context)}
                ])
            return jsonify(items=[], answer=response.choices[0].message.content, mode="AI powered", context_ready=bool(subjects or tasks or topics))
        except Exception:
            app.logger.exception("AI recommendation generation failed; using local recommendations")
    # Transparent local rules-based recommendations; no claim that these are AI-generated.
    recs=[]
    urgent=[t for t in tasks if t.get("due_date") and t["due_date"] <= (today+timedelta(days=2)).isoformat()]
    high=[t for t in tasks if t["priority"]=="High"]
    weak=[s for s in subjects if s["total"] and ((s["done"] or 0)/s["total"] < .5 or (s["confidence"] or 0)<2.5)]
    low_conf=[t for t in topics if int(t.get("confidence") or 0)<=2]
    if urgent:
        t=urgent[0]; recs.append({"title":f"Prioritize: {t['title']}","reason":f"This task is due {t['due_date']}. Complete the smallest next step first.","duration":"30–45 min","tag":"Deadline"})
    elif high:
        t=high[0]; recs.append({"title":f"Start your high-priority task: {t['title']}","reason":"It is marked high priority and is still pending.","duration":"25–40 min","tag":"Priority"})
    if weak:
        s=weak[0]; recs.append({"title":f"Strengthen {s['name']}","reason":f"Less than half of its tracked topics are complete or your average confidence is low.","duration":"35 min","tag":"Weak area"})
    if low_conf:
        t=low_conf[0]; recs.append({"title":f"Revise {t['title']}","reason":f"Your confidence is {t['confidence']}/5 in {t['subject']}. Use active recall, then solve 3 practice questions.","duration":"25 min","tag":"Revision"})
    if not recs and subjects:
        s=subjects[0]; recs.append({"title":f"Make progress in {s['name']}","reason":"Choose one unfinished topic and move it to In progress, then complete a focused practice block.","duration":"30 min","tag":"Next step"})
    if study < 120:
        recs.append({"title":"Build a consistent study rhythm","reason":f"You have logged {study//60}h {study%60}m in the last 7 days. Start with a manageable focused session today.","duration":"25 min","tag":"Consistency"})
    if not recs:
        recs.append({"title":"Set up your learning profile","reason":"Add subjects, topics, tasks and due dates so True Tracker can create recommendations based on your real workload.","duration":"5 min","tag":"Get started"})
    return jsonify(items=recs[:5], answer="", mode="Rule-based fallback", context_ready=bool(subjects or tasks or topics))

@app.post("/api/coach")
@login_required
def coach():
    d=request.json or {}; prompt=(d.get("prompt") or "").strip()
    if not prompt:return jsonify(error="Ask the coach a question"),400
    uid=session["user_id"]
    with db() as c:
        subjects=c.execute("""SELECT s.name,COUNT(t.id) total,SUM(CASE WHEN t.status='Completed' THEN 1 ELSE 0 END) done
          FROM subjects s LEFT JOIN topics t ON t.subject_id=s.id WHERE s.user_id=? GROUP BY s.id""",(uid,)).fetchall()
        tasks=c.execute("SELECT title,due_date,priority,status FROM tasks WHERE user_id=? AND status!='Completed' ORDER BY due_date LIMIT 8",(uid,)).fetchall()
        minutes=c.execute("SELECT COALESCE(SUM(duration),0) n FROM study_sessions WHERE user_id=? AND session_date>=?",(uid,(date.today()-timedelta(days=6)).isoformat())).fetchone()["n"]
    context={"subjects":[dict(x) for x in subjects],"pending_tasks":[dict(x) for x in tasks],"study_minutes_last_7_days":minutes}
    api_key=os.getenv("OPENAI_API_KEY")
    if api_key:
        try:
            from openai import OpenAI
            client=OpenAI(api_key=api_key)
            response=client.chat.completions.create(model=os.getenv("OPENAI_MODEL","gpt-4o-mini"),temperature=0.4,
              messages=[{"role":"system","content":"You are True Tracker, a practical and encouraging academic coach. Use the student's data, give realistic actionable plans, avoid fabricated facts. Format with short headings and bullets. If data is missing, say so."},
                        {"role":"user","content":"Student data: "+json.dumps(context)+"\n\nStudent request: "+prompt}])
            return jsonify(answer=response.choices[0].message.content,mode="AI")
        except Exception as e:
            app.logger.exception("AI provider error")
    # Honest offline fallback: personalized rule-based coaching
    weak=[s["name"] for s in context["subjects"] if s["total"] and (s["done"] or 0)/s["total"]<0.5]
    answer="Here is a practical plan based on your True Tracker data:\n\n"
    if weak: answer+="**Prioritize:** "+", ".join(weak)+". These subjects have the lowest topic completion. Start with one 25-minute focused block.\n\n"
    if tasks: answer+="**Pending work:** Finish '"+tasks[0]["title"]+"' first"+(f" (due {tasks[0]['due_date']})" if tasks[0]["due_date"] else "")+". Break it into a 25-minute first step.\n\n"
    answer+=f"**Recent effort:** You logged {minutes//60}h {minutes%60}m in the last 7 days. Aim for one extra focused block per day rather than an unrealistic jump.\n\n"
    answer+="**Suggested session:** 5 min recall → 25 min focused study → 5 min break → 10 min practice questions → 3 min note what remains.\n\n"
    answer+="This is the built-in offline coach. Add an OpenAI API key to enable conversational AI responses."
    return jsonify(answer=answer,mode="Offline coach")

@app.get("/api/export")
@login_required
def export_data():
    uid=session["user_id"]; data={}
    with db() as c:
        for table in ["subjects","tasks","study_sessions","notes","goals"]:
            data[table]=[dict(r) for r in c.execute(f"SELECT * FROM {table} WHERE user_id=?",(uid,)).fetchall()]
        data["topics"]=[dict(r) for r in c.execute("SELECT t.* FROM topics t JOIN subjects s ON s.id=t.subject_id WHERE s.user_id=?",(uid,)).fetchall()]
    return app.response_class(json.dumps(data,indent=2),mimetype="application/json",
      headers={"Content-Disposition":"attachment; filename=true-tracker-backup.json"})

@app.get("/health")
def health(): return jsonify(status="ok",service="True Tracker")

if __name__=="__main__":
    app.run(host="127.0.0.1",port=int(os.getenv("PORT",5000)),debug=os.getenv("FLASK_DEBUG")=="1")
