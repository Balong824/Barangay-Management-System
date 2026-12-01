from flask import Flask, render_template, request, redirect, url_for, flash, session
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from pathlib import Path
import sqlite3
from io import BytesIO
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

app = Flask(__name__)
app.secret_key = "replace-this-with-a-long-random-secret"
DB_PATH = Path(__file__).with_name("barangay.db")

def connect():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con

def init_db():
    with connect() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'staff'
        );
        CREATE TABLE IF NOT EXISTS residents(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            household_no TEXT, first_name TEXT NOT NULL, middle_name TEXT,
            last_name TEXT NOT NULL, birthdate TEXT, sex TEXT, civil_status TEXT,
            contact TEXT, purok TEXT, address TEXT, occupation TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS requests(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            resident_id INTEGER NOT NULL, document_type TEXT NOT NULL,
            purpose TEXT, status TEXT NOT NULL DEFAULT 'Pending',
            remarks TEXT, requested_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(resident_id) REFERENCES residents(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS complaints(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            complainant TEXT NOT NULL, subject TEXT NOT NULL, details TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Pending', action_taken TEXT,
            filed_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        """)
        if not con.execute("SELECT id FROM users WHERE username='admin'").fetchone():
            con.execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,?)",
                        ("admin", generate_password_hash("admin123"), "admin"))

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

@app.route("/")
@login_required
def dashboard():
    with connect() as con:
        stats = {
            "residents": con.execute("SELECT COUNT(*) FROM residents").fetchone()[0],
            "requests": con.execute("SELECT COUNT(*) FROM requests").fetchone()[0],
            "pending": con.execute("SELECT COUNT(*) FROM requests WHERE status='Pending'").fetchone()[0],
            "complaints": con.execute("SELECT COUNT(*) FROM complaints WHERE status='Pending'").fetchone()[0]
        }
        recent = con.execute("""SELECT r.*, p.first_name, p.last_name FROM requests r
            JOIN residents p ON p.id=r.resident_id ORDER BY r.id DESC LIMIT 6""").fetchall()
    return render_template("dashboard.html", stats=stats, recent=recent)

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        with connect() as con:
            user = con.execute("SELECT * FROM users WHERE username=?",
                               (request.form.get("username","").strip(),)).fetchone()
        if user and check_password_hash(user["password_hash"], request.form.get("password","")):
            session.update(user_id=user["id"], username=user["username"], role=user["role"])
            return redirect(url_for("dashboard"))
        flash("Incorrect username or password.", "error")
    return render_template("login.html")

@app.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/residents")
@login_required
def residents():
    q = request.args.get("q","").strip()
    with connect() as con:
        people = con.execute("""SELECT * FROM residents
          WHERE first_name LIKE ? OR last_name LIKE ? OR household_no LIKE ?
          ORDER BY last_name, first_name""", (f"%{q}%",f"%{q}%",f"%{q}%")).fetchall()
    return render_template("residents.html", people=people, q=q)

@app.route("/residents/add", methods=["GET","POST"])
@app.route("/residents/<int:rid>/edit", methods=["GET","POST"])
@login_required
def resident_form(rid=None):
    fields = ["household_no","first_name","middle_name","last_name","birthdate","sex",
              "civil_status","contact","purok","address","occupation"]
    with connect() as con:
        person = con.execute("SELECT * FROM residents WHERE id=?", (rid,)).fetchone() if rid else None
        if rid and not person:
            flash("Resident not found.", "error")
            return redirect(url_for("residents"))
        if request.method == "POST":
            values = [request.form.get(f,"").strip() for f in fields]
            if not values[1] or not values[3]:
                flash("First name and last name are required.", "error")
            elif rid:
                con.execute("UPDATE residents SET "+",".join(f"{f}=?" for f in fields)+" WHERE id=?",
                            values+[rid])
                flash("Resident record updated.", "success")
                return redirect(url_for("residents"))
            else:
                con.execute("INSERT INTO residents("+",".join(fields)+") VALUES("+",".join("?" for _ in fields)+")", values)
                flash("Resident successfully added.", "success")
                return redirect(url_for("residents"))
    return render_template("resident_form.html", person=person)

@app.post("/residents/<int:rid>/delete")
@login_required
def resident_delete(rid):
    with connect() as con:
        con.execute("DELETE FROM residents WHERE id=?", (rid,))
    flash("Resident deleted.", "success")
    return redirect(url_for("residents"))

@app.route("/documents")
@login_required
def documents():
    with connect() as con:
        rows = con.execute("""SELECT d.*, p.first_name, p.last_name FROM requests d
            JOIN residents p ON p.id=d.resident_id ORDER BY d.id DESC""").fetchall()
        people = con.execute("SELECT id,first_name,last_name FROM residents ORDER BY last_name").fetchall()
    return render_template("documents.html", rows=rows, people=people)

@app.post("/documents/add")
@login_required
def document_add():
    resident_id = request.form.get("resident_id")
    doc_type = request.form.get("document_type","").strip()
    if resident_id and doc_type:
        with connect() as con:
            con.execute("INSERT INTO requests(resident_id,document_type,purpose) VALUES(?,?,?)",
                        (resident_id,doc_type,request.form.get("purpose","").strip()))
        flash("Document request added.", "success")
    else:
        flash("Choose a resident and document type.", "error")
    return redirect(url_for("documents"))

@app.post("/documents/<int:did>/update")
@login_required
def document_update(did):
    status = request.form.get("status","Pending")
    allowed = ["Pending","Processing","Approved","Released","Rejected"]
    if status not in allowed:
        status = "Pending"
    with connect() as con:
        con.execute("UPDATE requests SET status=?,remarks=? WHERE id=?",
                    (status,request.form.get("remarks","").strip(),did))
    flash("Request status updated.", "success")
    return redirect(url_for("documents"))

@app.route("/complaints", methods=["GET"])
@login_required
def complaints():
    with connect() as con:
        rows = con.execute("SELECT * FROM complaints ORDER BY id DESC").fetchall()
    return render_template("complaints.html", rows=rows)

@app.post("/complaints/add")
@login_required
def complaint_add():
    values = [request.form.get(x,"").strip() for x in ["complainant","subject","details"]]
    if all(values):
        with connect() as con:
            con.execute("INSERT INTO complaints(complainant,subject,details) VALUES(?,?,?)", values)
        flash("Complaint recorded.", "success")
    else:
        flash("Please complete all complaint fields.", "error")
    return redirect(url_for("complaints"))

@app.post("/complaints/<int:cid>/update")
@login_required
def complaint_update(cid):
    status = request.form.get("status","Pending")
    if status not in ["Pending","Under Review","Resolved","Dismissed"]:
        status = "Pending"
    with connect() as con:
        con.execute("UPDATE complaints SET status=?,action_taken=? WHERE id=?",
                    (status,request.form.get("action_taken","").strip(),cid))
    flash("Complaint updated.", "success")
    return redirect(url_for("complaints"))



@app.get("/documents/<int:did>/print")
@login_required
def document_print(did):
    """Create a printable PDF for approved/released document requests."""
    with connect() as con:
        row = con.execute("""SELECT d.*, p.first_name, p.middle_name, p.last_name, p.address
            FROM requests d JOIN residents p ON p.id=d.resident_id WHERE d.id=?""", (did,)).fetchone()
    if not row:
        flash("Document request not found.", "error")
        return redirect(url_for("documents"))
    if row["status"] not in ("Approved", "Released"):
        flash("PDF generation is available only after the request is approved.", "error")
        return redirect(url_for("documents"))

    def safe(value):
        return (value or "________________").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    full_name = " ".join(x for x in [row["first_name"], row["middle_name"], row["last_name"]] if x)
    styles = getSampleStyleSheet()
    heading = ParagraphStyle("BarangayHeading", parent=styles["Title"], alignment=TA_CENTER,
                             fontSize=16, leading=21, textColor=colors.HexColor("#142b4a"))
    center = ParagraphStyle("Centered", parent=styles["Normal"], alignment=TA_CENTER, fontSize=10)
    body = ParagraphStyle("CertificateBody", parent=styles["BodyText"], fontSize=11, leading=19,
                          alignment=4, spaceBefore=24)
    buffer = BytesIO()
    pdf = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=58, leftMargin=58, topMargin=52, bottomMargin=52)
    title = safe(row["document_type"]).upper()
    purpose = safe(row["purpose"])
    address = safe(row["address"])
    name = safe(full_name)
    if row["document_type"] == "Certificate of Residency":
        wording = f"This is to certify that <b>{name}</b> is a resident of <b>{address}</b>. This certification is issued upon the request of the above-named person for the purpose of <b>{purpose}</b>."
    elif row["document_type"] == "Certificate of Indigency":
        wording = f"This is to certify that <b>{name}</b>, residing at <b>{address}</b>, has requested this Certificate of Indigency for <b>{purpose}</b>. Issuance is subject to verification and confirmation by the Barangay Office."
    elif row["document_type"] == "Barangay Clearance":
        wording = f"This is to certify that <b>{name}</b>, a resident of <b>{address}</b>, has requested this Barangay Clearance for <b>{purpose}</b>. This document is issued subject to the applicable barangay verification and requirements."
    else:
        wording = f"This document certifies that <b>{name}</b> has an approved request for <b>{title}</b> for the stated purpose of <b>{purpose}</b>. Please verify all information before signing and release."
    story = [Paragraph("REPUBLIC OF THE PHILIPPINES", center), Spacer(1, 5),
             Paragraph("BARANGAY SANTO ROSARIO, SANTO DOMINGO, NUEVA ECIJA", heading),
             Paragraph("OFFICE OF THE PUNONG BARANGAY", center), Spacer(1, 34),
             Paragraph(title, heading), Paragraph(wording, body), Spacer(1, 34),
             Paragraph("Issued this __________ day of __________________, 20____.", styles["Normal"]),
             Spacer(1, 60), Paragraph("____________________________________", center),
             Paragraph("PUNONG BARANGAY", center), Spacer(1, 25),
             Paragraph(f"Request Reference: BRG-{did:05d}", center)]
    pdf.build(story)
    buffer.seek(0)
    from flask import send_file
    return send_file(buffer, mimetype="application/pdf", as_attachment=False,
                     download_name=f"Barangay_Document_{did}.pdf")


@app.route("/account", methods=["GET","POST"])
@login_required
def account():
    if request.method == "POST":
        old, new = request.form.get("old_password",""), request.form.get("new_password","")
        with connect() as con:
            user = con.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
            if not check_password_hash(user["password_hash"], old):
                flash("Current password is incorrect.", "error")
            elif len(new) < 8:
                flash("New password must be at least 8 characters.", "error")
            else:
                con.execute("UPDATE users SET password_hash=? WHERE id=?",
                            (generate_password_hash(new),session["user_id"]))
                flash("Password updated.", "success")
    return render_template("account.html")

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
