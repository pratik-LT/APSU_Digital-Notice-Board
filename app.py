
from flask import (
    Flask, render_template, request,
    redirect, url_for, session, flash
)
import sqlite3
import os
import sys
import getpass
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)

app.secret_key = os.environ.get(
    "FLASK_SECRET_KEY",
    "replace-this-with-a-long-private-random-key"
)

DATABASE = os.path.join(os.path.dirname(__file__), "database.db")


# ---------------- DATABASE ----------------

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db_connection()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS notices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            notice_date TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS admins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)

    columns = [
        row["name"]
        for row in conn.execute(
            "PRAGMA table_info(admins)"
        ).fetchall()
    ]

    if "role" not in columns:
        conn.execute("""
            ALTER TABLE admins
            ADD COLUMN role TEXT NOT NULL DEFAULT 'admin'
        """)

    if "status" not in columns:
        conn.execute("""
            ALTER TABLE admins
            ADD COLUMN status TEXT NOT NULL DEFAULT 'pending'
        """)

    if "email" not in columns:
        conn.execute("""
            ALTER TABLE admins ADD COLUMN email TEXT
        """)

    conn.commit()
    conn.close()


# ---------------- SUPER ADMIN SETUP ----------------

def setup_super_admin():
    init_db()
    conn = get_db_connection()

    existing = conn.execute("""
        SELECT id FROM admins
        WHERE role = 'super_admin'
    """).fetchone()

    if existing:
        print("Super Admin already exists.")
        conn.close()
        return

    print("\n--- CREATE SUPER ADMIN ---")

    username = input("Enter Super Admin Username: ").strip()
    password = getpass.getpass("Enter Password: ")
    confirm = getpass.getpass("Confirm Password: ")

    if not username or len(password) < 12:
        print("Username required. Password must be at least 12 characters.")
        conn.close()
        return

    if password != confirm:
        print("Passwords do not match.")
        conn.close()
        return

    try:
        conn.execute("""
            INSERT INTO admins
            (username, password, role, status)
            VALUES (?, ?, 'super_admin', 'approved')
        """, (
            username,
            generate_password_hash(password)
        ))

        conn.commit()
        print("Super Admin created successfully!")

    except sqlite3.IntegrityError:
        print("This username already exists.")

    finally:
        conn.close()


# ---------------- ACCESS CONTROL ----------------

def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if "admin_id" not in session:
            return redirect(url_for("login"))
        return function(*args, **kwargs)
    return wrapper


def admin_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if session.get("admin_role") not in ("admin", "super_admin"):
            flash("Admin permission required.", "error")
            return redirect(url_for("login"))
        return function(*args, **kwargs)
    return wrapper


def super_admin_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if session.get("admin_role") != "super_admin":
            flash("Super Admin permission required.", "error")
            return redirect(url_for("admin"))
        return function(*args, **kwargs)
    return wrapper


# ---------------- HOME PAGE ----------------

@app.route("/")
def home():
    conn = get_db_connection()

    notices = conn.execute("""
        SELECT * FROM notices
        ORDER BY id DESC
    """).fetchall()

    conn.close()

    return render_template("index.html", notices=notices)

# ---------------- NOTICE DETAILS ----------------

@app.route("/notice/<int:notice_id>")
def notice_details(notice_id):

    conn = get_db_connection()

    notice = conn.execute("""
        SELECT * FROM notices
        WHERE id = ?
    """, (notice_id,)).fetchone()

    conn.close()

    if not notice:
        flash("Notice not found.", "error")
        return redirect(url_for("home"))

    return render_template("notice_details.html", notice=notice)



# ---------------- ADMIN REGISTRATION ----------------

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":

        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        if not username or not email or len(password) < 8:
            flash(
                "Please enter valid details and an 8-character password.",
                "error"
            )
            return redirect(url_for("register"))

        conn = get_db_connection()

        try:
            conn.execute("""
                INSERT INTO admins
                (username, email, password, role, status)
                VALUES (?, ?, ?, 'admin', 'pending')
            """, (
                username,
                email,
                generate_password_hash(password)
            ))

            conn.commit()

            flash(
                "Request submitted. Wait for Super Admin approval.",
                "success"
            )

        except sqlite3.IntegrityError:
            flash("Username already exists.", "error")

        finally:
            conn.close()

        return redirect(url_for("login"))

    return render_template("register.html")


# ---------------- ADMIN LOGIN ----------------

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        conn = get_db_connection()

        admin = conn.execute("""
            SELECT * FROM admins
            WHERE username = ?
        """, (username,)).fetchone()

        conn.close()

        if admin and check_password_hash(admin["password"], password):

            if admin["status"] != "approved":
                flash(
                    "Your Admin request is not approved yet.",
                    "error"
                )
                return redirect(url_for("login"))

            session.clear()

            session["admin_id"] = admin["id"]
            session["admin_username"] = admin["username"]
            session["admin_role"] = admin["role"]

            if admin["role"] == "super_admin":
                return redirect(url_for("super_admin"))

            return redirect(url_for("admin"))

        flash("Invalid username or password.", "error")

    return render_template("login.html")


# ---------------- ADMIN DASHBOARD ----------------

@app.route("/admin")
@login_required
@admin_required
def admin():

    conn = get_db_connection()

    notices = conn.execute("""
        SELECT * FROM notices
        ORDER BY id DESC
    """).fetchall()

    conn.close()

    return render_template("admin.html", notices=notices)


# ---------------- ADD NOTICE ----------------

@app.route("/admin/add", methods=["GET", "POST"])
@login_required
@admin_required
def add_notice():

    if request.method == "POST":

        title = request.form.get("title", "").strip()
        category = request.form.get("category", "").strip()
        description = request.form.get("description", "").strip()
        notice_date = request.form.get("notice_date", "").strip()

        allowed_categories = [
            "Academic", "Examination", "Event", "Student"
        ]

        if (
            not title or
            category not in allowed_categories or
            not description or
            not notice_date
        ):
            flash("Please fill all notice fields correctly.", "error")
            return redirect(url_for("add_notice"))

        conn = get_db_connection()

        conn.execute("""
            INSERT INTO notices
            (title, category, description, notice_date)
            VALUES (?, ?, ?, ?)
        """, (
            title,
            category,
            description,
            notice_date
        ))

        conn.commit()
        conn.close()

        flash("Notice published successfully!", "success")
        return redirect(url_for("admin"))

    return render_template("add_notice.html")


# ---------------- EDIT NOTICE ----------------

@app.route("/admin/edit/<int:notice_id>", methods=["GET", "POST"])
@login_required
@admin_required
def edit_notice(notice_id):

    conn = get_db_connection()

    notice = conn.execute("""
        SELECT * FROM notices
        WHERE id = ?
    """, (notice_id,)).fetchone()

    if not notice:
        conn.close()
        flash("Notice not found.", "error")
        return redirect(url_for("admin"))

    if request.method == "POST":

        title = request.form.get("title", "").strip()
        category = request.form.get("category", "").strip()
        description = request.form.get("description", "").strip()
        notice_date = request.form.get("notice_date", "").strip()

        allowed_categories = [
            "Academic", "Examination", "Event", "Student"
        ]

        if (
            not title or
            category not in allowed_categories or
            not description or
            not notice_date
        ):
            conn.close()
            flash("Please fill all notice fields correctly.", "error")
            return redirect(url_for("edit_notice", notice_id=notice_id))

        conn.execute("""
            UPDATE notices
            SET title = ?,
                category = ?,
                description = ?,
                notice_date = ?
            WHERE id = ?
        """, (
            title,
            category,
            description,
            notice_date,
            notice_id
        ))

        conn.commit()
        conn.close()

        flash("Notice updated successfully!", "success")
        return redirect(url_for("admin"))

    conn.close()

    return render_template("edit_notice.html", notice=notice)


# ---------------- DELETE NOTICE ----------------

@app.route("/admin/delete/<int:notice_id>", methods=["POST"])
@login_required
@admin_required
def delete_notice(notice_id):

    conn = get_db_connection()

    cursor = conn.execute("""
        DELETE FROM notices
        WHERE id = ?
    """, (notice_id,))

    conn.commit()
    deleted = cursor.rowcount
    conn.close()

    if deleted:
        flash("Notice deleted successfully.", "success")
    else:
        flash("Notice not found.", "error")

    return redirect(url_for("admin"))


# ---------------- SUPER ADMIN DASHBOARD ----------------

@app.route("/super-admin")
@login_required
@super_admin_required
def super_admin():

    conn = get_db_connection()

    pending_admins = conn.execute("""
        SELECT id, username, email
        FROM admins
        WHERE role = 'admin' AND status = 'pending'
        ORDER BY id DESC
    """).fetchall()

    approved_admins = conn.execute("""
        SELECT id, username, email
        FROM admins
        WHERE role = 'admin' AND status = 'approved'
        ORDER BY id DESC
    """).fetchall()

    conn.close()

    return render_template(
        "super_admin.html",
        pending_admins=pending_admins,
        approved_admins=approved_admins
    )


# ---------------- APPROVE ADMIN ----------------

@app.route("/approve/<int:admin_id>", methods=["POST"])
@login_required
@super_admin_required
def approve_admin(admin_id):

    conn = get_db_connection()

    conn.execute("""
        UPDATE admins
        SET status = 'approved'
        WHERE id = ?
        AND role = 'admin'
        AND status = 'pending'
    """, (admin_id,))

    conn.commit()
    conn.close()

    flash("Admin approved successfully.", "success")
    return redirect(url_for("super_admin"))


# ---------------- REJECT ADMIN ----------------

@app.route("/reject/<int:admin_id>", methods=["POST"])
@login_required
@super_admin_required
def reject_admin(admin_id):

    conn = get_db_connection()

    conn.execute("""
        DELETE FROM admins
        WHERE id = ?
        AND role = 'admin'
        AND status = 'pending'
    """, (admin_id,))

    conn.commit()
    conn.close()

    flash("Admin request rejected.", "success")
    return redirect(url_for("super_admin"))


# ---------------- REMOVE ADMIN ----------------

@app.route("/remove-admin/<int:admin_id>", methods=["POST"])
@login_required
@super_admin_required
def remove_admin(admin_id):

    conn = get_db_connection()

    conn.execute("""
        DELETE FROM admins
        WHERE id = ?
        AND role = 'admin'
        AND status = 'approved'
    """, (admin_id,))

    conn.commit()
    conn.close()

    flash("Admin removed successfully.", "success")
    return redirect(url_for("super_admin"))


# ---------------- LOGOUT ----------------

@app.route("/logout")
@login_required
def logout():

    session.clear()
    return redirect(url_for("home"))


# ---------------- RUN APPLICATION ----------------

if __name__ == "__main__":

    if len(sys.argv) > 1 and sys.argv[1] == "setup-superadmin":
        setup_super_admin()

    else:
        init_db()
        app.run(debug=True)
