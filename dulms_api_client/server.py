import sys
import os
import uuid
import time
from flask import Flask, request, jsonify, render_template, send_from_directory
from flask_cors import CORS

# Add parent directory to sys.path to allow importing dulms_api_client package
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dulms_api_client.client import DULMSClient, AuthenticationError

app = Flask(__name__, static_folder="static", template_folder="templates")
CORS(app)

# In-memory session store mapping session_token -> { client, cache }
SESSIONS = {}
CACHE_TTL = 300  # 5 minutes

def get_session():
    token = request.headers.get("X-Session-Token")
    if not token or token not in SESSIONS:
        return None
    return SESSIONS[token]

def get_client():
    session = get_session()
    return session["client"] if session else None

def get_cached(session, key, fetcher):
    """Cache-through: return cached data if fresh, else call fetcher."""
    cache = session.get("cache", {})
    entry = cache.get(key)
    now = time.time()
    if entry and (now - entry["ts"]) < CACHE_TTL:
        return entry["data"]
    data = fetcher()
    cache[key] = {"data": data, "ts": now}
    session["cache"] = cache
    return data

def serialize(obj):
    if hasattr(obj, "__dict__"):
        return {k: serialize(v) for k, v in obj.__dict__.items()}
    elif isinstance(obj, list):
        return [serialize(item) for item in obj]
    elif isinstance(obj, dict):
        return {k: serialize(v) for k, v in obj.items()}
    return obj

# Decorator to require authentication
def require_auth(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        session = get_session()
        if not session:
            return jsonify({"error": "Unauthorized. Please login first."}), 401
        return f(session, *args, **kwargs)
    return decorated

@app.route("/")
def serve_index():
    return render_template("index.html")

@app.route("/api/auth/login", methods=["POST"])
def api_login():
    data = request.json or {}
    student_id = data.get("student_id")
    password = data.get("password")

    if not student_id or not password:
        return jsonify({"error": "Student ID and password are required."}), 400

    try:
        client = DULMSClient()
        client.login(str(student_id), str(password))

        if client.is_authenticated():
            token = uuid.uuid4().hex
            SESSIONS[token] = {"client": client, "cache": {}}
            return jsonify({
                "message": "Login successful",
                "token": token,
                "student_id": student_id
            })
        else:
            return jsonify({"error": "Authentication failed."}), 401
    except AuthenticationError as e:
        return jsonify({"error": str(e)}), 401
    except Exception as e:
        return jsonify({"error": f"An error occurred: {str(e)}"}), 500

@app.route("/api/auth/logout", methods=["POST"])
def api_logout():
    token = request.headers.get("X-Session-Token")
    if token in SESSIONS:
        try:
            SESSIONS[token]["client"].logout()
        except:
            pass
        del SESSIONS[token]
    return jsonify({"message": "Logout successful"})

# ==================== Student Endpoints ====================

@app.route("/api/student/profile", methods=["GET"])
@require_auth
def api_profile(session):
    try:
        client = session["client"]
        data = get_cached(session, "profile", lambda: serialize(client.get_profile()))
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/student/semester", methods=["GET"])
@require_auth
def api_semester(session):
    try:
        client = session["client"]
        data = get_cached(session, "semester", lambda: client.get_current_semester())
        return jsonify({"semester": data})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/student/grades", methods=["GET"])
@require_auth
def api_grades(session):
    try:
        client = session["client"]
        data = get_cached(session, "grades", lambda: serialize(client.get_grades()))
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/student/final_results", methods=["GET"])
@require_auth
def api_final_results(session):
    try:
        client = session["client"]
        data = get_cached(session, "final_results", lambda: serialize(client.get_final_results()))
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/student/schedule", methods=["GET"])
@require_auth
def api_schedule(session):
    try:
        client = session["client"]
        data = get_cached(session, "schedule", lambda: serialize(client.get_schedule()))
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/student/exam_schedule", methods=["GET"])
@require_auth
def api_exam_schedule(session):
    try:
        client = session["client"]
        data = get_cached(session, "exam_schedule", lambda: serialize(client.get_exam_schedule()))
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/student/attendance", methods=["GET"])
@require_auth
def api_attendance(session):
    try:
        client = session["client"]
        def fetch():
            attendance = client.get_attendance()
            warnings = client.get_absence_warnings()
            d = serialize(attendance)
            d["warnings_count"] = warnings
            return d
        data = get_cached(session, "attendance", fetch)
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/student/messages", methods=["GET"])
@require_auth
def api_messages(session):
    try:
        client = session["client"]
        # Messages are NOT cached — always fresh for notification engine
        messages = client.get_messages()
        return jsonify(serialize(messages))
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/student/notifications", methods=["GET"])
@require_auth
def api_notifications(session):
    try:
        client = session["client"]
        # Notifications are NOT cached — always fresh for notification engine
        notifications = client.get_notifications()
        return jsonify(serialize(notifications))
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/student/assignments", methods=["GET"])
@require_auth
def api_assignments(session):
    try:
        client = session["client"]
        data = get_cached(session, "assignments", lambda: serialize(client.get_assignments()))
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/student/quizzes", methods=["GET"])
@require_auth
def api_quizzes(session):
    try:
        client = session["client"]
        data = get_cached(session, "quizzes", lambda: serialize(client.get_quizzes()))
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/student/financial", methods=["GET"])
@require_auth
def api_financial(session):
    try:
        client = session["client"]
        def fetch():
            balances = client.get_student_balances()
            statement = client.get_financial_statement()
            return {"balances": balances, "statement": statement}
        data = get_cached(session, "financial", fetch)
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ==================== NEW: Course History & Program Chart ====================

@app.route("/api/student/course_history", methods=["GET"])
@require_auth
def api_course_history(session):
    try:
        client = session["client"]
        data = get_cached(session, "course_history", lambda: serialize(client.get_course_history()))
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/student/program_chart", methods=["GET"])
@require_auth
def api_program_chart(session):
    try:
        client = session["client"]
        data = get_cached(session, "program_chart", lambda: serialize(client.get_program_chart()))
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ==================== Aggregated Dashboard Endpoint ====================

@app.route("/api/student/dashboard", methods=["GET"])
@require_auth
def api_dashboard(session):
    """Single call for overview: profile + semester + attendance + counts."""
    try:
        client = session["client"]
        profile = get_cached(session, "profile", lambda: serialize(client.get_profile()))
        semester = get_cached(session, "semester", lambda: client.get_current_semester())

        def fetch_attendance():
            att = client.get_attendance()
            w = client.get_absence_warnings()
            d = serialize(att)
            d["warnings_count"] = w
            return d
        attendance = get_cached(session, "attendance", fetch_attendance)

        return jsonify({
            "profile": profile,
            "semester": semester,
            "attendance": attendance,
            "unread_notifications": len([n for n in client.get_notifications() if not n.is_seen]),
            "unread_messages": len([m for m in client.get_messages() if not m.is_seen])
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    print("Starting DULMS Smart Portal on http://localhost:5000")
    app.run(host="localhost", port=5000, debug=True)
