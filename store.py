"""SQLite persistence and the report -> review -> repair workflow."""
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path

from matching import suggest

BLOCKS = ("Block A", "Block B", "Block C", "Block D")
CATEGORIES = ("Plumbing", "Electrical", "Internet", "Facilities")
STATUSES = ("Open", "In progress", "Resolved")


class Problem(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


@contextmanager
def connection(path, write=False):
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db
        db.commit()
    finally:
        db.close()


WINGS = ("East", "West", "North", "South")
FLOORS = ("Ground", "1", "2", "3", "4", "5")
SCOPES = ("Reported location", "Whole wing", "Whole block")


def migrate_locations(db):
    if db.execute("PRAGMA user_version").fetchone()[0] >= 1:
        return
    for table in ("reports", "incidents"):
        for field in ("wing", "floor"):
            db.execute(f"ALTER TABLE {table} ADD COLUMN {field} TEXT NOT NULL DEFAULT ''")
    db.execute("ALTER TABLE incidents ADD COLUMN scope TEXT NOT NULL DEFAULT 'Reported location'")
    db.execute("PRAGMA user_version=1")


def timestamp():
    return int(time.time())


def required(data, field, minimum, maximum):
    value = data.get(field)
    if not isinstance(value, str) or not minimum <= len(value.strip()) <= maximum:
        raise Problem(f"{field.capitalize()} must contain {minimum}–{maximum} characters.")
    return value.strip()


def fields(data):
    title = required(data, "title", 4, 100)
    description = required(data, "description", 5, 1000)
    if data.get("block") not in BLOCKS or data.get("category") not in CATEGORIES:
        raise Problem("Choose a listed block and category.")
    wing, floor = data.get("wing", ""), data.get("floor", "")
    if wing not in ("", *WINGS) or floor not in ("", *FLOORS):
        raise Problem("Choose a listed wing and floor.")
    return title, description, data["block"], data["category"], wing, floor


def init(path, demo=True):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    schema = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(schema)
    with connection(path, True) as db:
        migrate_locations(db)
        if db.execute("SELECT 1 FROM settings WHERE name='initialized'").fetchone():
            return
        db.execute("INSERT INTO settings VALUES ('initialized')")
        if demo:
            seed(db)


CASE_VIEW = """SELECT i.*, COUNT(r.id) AS reports, MAX(r.created) AS last_report
               FROM incidents i JOIN reports r ON r.incident_id=i.id GROUP BY i.id"""


def cases(db):
    return [dict(row) for row in db.execute(CASE_VIEW + " ORDER BY i.updated DESC, i.id DESC")]


def history(db, case_id):
    return [dict(row) for row in db.execute(
        "SELECT status,note,created FROM updates WHERE incident_id=? ORDER BY created DESC,id DESC", (case_id,))]


def details(db, case_id):
    row = db.execute("SELECT * FROM (" + CASE_VIEW + ") WHERE id=?", (case_id,)).fetchone()
    if not row:
        raise Problem("Incident not found.", 404)
    return {**dict(row), "updates": history(db, case_id)}


def board(db):
    activity = db.execute("""SELECT u.status,u.note,u.created,i.title,i.block,i.id AS incident_id
        FROM updates u JOIN incidents i ON i.id=u.incident_id ORDER BY u.created DESC,u.id DESC LIMIT 6""")
    return {"incidents": cases(db), "activity": [dict(row) for row in activity],
            "pending": db.execute("SELECT count(*) FROM reports WHERE incident_id IS NULL").fetchone()[0],
            "blocks": BLOCKS, "categories": CATEGORIES, "statuses": STATUSES, "wings": WINGS, "floors": FLOORS, "scopes": SCOPES}


def add_report(db, data, created=None):
    values = fields(data)
    key = required(data, "request_key", 32, 80)
    existing = db.execute("SELECT * FROM reports WHERE request_key=?", (key,)).fetchone()
    if existing:
        if tuple(existing[k] for k in ("title","description","block","category","wing","floor")) != values:
            raise Problem("This submission key has already been used.", 409)
        return {"code": existing["code"], "id": existing["id"]}
    code = secrets.token_hex(6).upper()
    cursor = db.execute("""INSERT INTO reports(title,description,block,category,wing,floor,created,code,request_key)
        VALUES(?,?,?,?,?,?,?,?,?)""", (*values, timestamp() if created is None else created, code, key))
    return {"code": code, "id": cursor.lastrowid}


def track(db, code):
    row = db.execute("""SELECT id,title,description,block,category,wing,floor,created,incident_id
        FROM reports WHERE code=?""", (code.strip().upper(),)).fetchone()
    if not row:
        raise Problem("No report found. Check the 12-character tracking code.", 404)
    return {"report": dict(row), "incident": details(db, row["incident_id"]) if row["incident_id"] else None}


def queue(db):
    available = cases(db)
    pending = db.execute("""SELECT id,title,description,block,category,wing,floor,created
                            FROM reports WHERE incident_id IS NULL ORDER BY created,id""")
    return [{**dict(r), "matches": suggest(r, available, timestamp())} for r in pending]


def review(db, report_id, target, when=None):
    r = db.execute("SELECT * FROM reports WHERE id=?", (report_id,)).fetchone()
    if not r:
        raise Problem("Report not found.", 404)
    if r["incident_id"]:
        raise Problem("Another review already processed this report. Refresh the queue.", 409)
    now = timestamp() if when is None else when
    if target is None:
        target = db.execute("""INSERT INTO incidents(title,description,block,category,wing,floor,status,updated)
            VALUES(?,?,?,?,?,?,'Open',?)""", (r["title"],r["description"],r["block"],r["category"],r["wing"],r["floor"],now)).lastrowid
        status, note = "Open", "Incident opened after review."
    else:
        if type(target) is not int or target not in {m["incident_id"] for m in suggest(r, cases(db), now)}:
            raise Problem("That match is no longer available. Refresh the queue.", 409)
        status = db.execute("SELECT status FROM incidents WHERE id=?", (target,)).fetchone()[0]
        note = "Another student report was linked to this repair."
    db.execute("UPDATE reports SET incident_id=? WHERE id=?", (target, report_id))
    db.execute("UPDATE incidents SET updated=? WHERE id=?", (now, target))
    db.execute("INSERT INTO updates(incident_id,status,note,created) VALUES(?,?,?,?)", (target,status,note,now))
    return target


def update(db, case_id, data, when=None):
    note = required(data, "note", 3, 400)
    case = details(db, case_id)
    status = data.get("status")
    if status not in STATUSES:
        raise Problem("Choose a listed status.")
    if data.get("previous") != case["status"]:
        raise Problem("The status changed in another window. Reopen the incident.", 409)
    now = timestamp() if when is None else when
    scope = data.get("scope", case["scope"])
    if scope not in SCOPES or (scope == "Whole wing" and not case["wing"]):
        raise Problem("Choose a valid repair scope.")
    if scope != case["scope"]:
        note = f"{note} (Scope: {scope}.)"
    db.execute("UPDATE incidents SET status=?, scope=?, updated=? WHERE id=?", (status,scope,now,case_id))
    db.execute("INSERT INTO updates(incident_id,status,note,created) VALUES(?,?,?,?)", (case_id,status,note,now))


def seed(db):
    now = timestamp()
    examples = [
        ("No water in the east washrooms", "The taps are dry in the east wing washrooms.", "Block A", "Plumbing", 190),
        ("Wi-Fi down in the study lounge", "Devices connect but there is no internet in the study lounge.", "Block C", "Internet", 140),
        ("Corridor lights flickering", "Two lights outside the first-floor common room keep flickering.", "Block B", "Electrical", 90),
        ("Reading room door won’t lock", "The reading room door has a broken lock.", "Block D", "Facilities", 1800),
    ]
    def sample(title, description, block, category, minutes):
        return add_report(db, dict(title=title, description=description, block=block, category=category,
                                  request_key=secrets.token_hex(16)), now-minutes*60)["id"]
    for n, example in enumerate(examples):
        when = now-example[-1]*60
        case_id = review(db, sample(*example), None, when)
        if n == 0:
            review(db, sample("Dry taps in east wing", "Nothing from the tap in the east washrooms.",
                              "Block A", "Plumbing", 120), case_id, now-119*60)
            update(db,case_id,dict(status="In progress",previous="Open",note="Plumber is checking the east wing supply valve."),now-12*60)
        if n == 3:
            update(db,case_id,dict(status="Resolved",previous="Open",note="Latch replaced and tested by the caretaker."),now-65*60)
    sample("Taps dry near the east stairs", "No water in the east washrooms this morning.", "Block A","Plumbing",8)
    sample("Ceiling fan makes a scraping sound", "The common room fan scrapes whenever it turns.", "Block B","Electrical",5)
