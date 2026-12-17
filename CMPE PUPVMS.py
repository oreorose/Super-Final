"""PUP Visitor Management System
Academic desktop prototype built with Python, Tkinter, and SQLite3.
Run: python pup_visitor_management.py
Database: Documents/PUP_Visitor_Management/pup_visitor_management.db
"""
from __future__ import annotations

import csv
import re
import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime
from pathlib import Path

APP_TITLE = "PUP | Visitor Management System"
DATA_DIR = Path.home() / "Documents" / "PUP_Visitor_Management"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "pup_visitor_management.db"

MAROON = "#800000"
DEEP_MAROON = "#570000"
GOLD = "#D4AF37"
PALE_GOLD = "#F5EBCB"
WHITE = "#FFFFFF"
PAPER = "#FAF9F6"
INK = "#292524"
MUTED = "#716B64"
BORDER = "#E7DFD2"

PURPOSES = [
    "General Campus Visitor / Guest",
    "Administrative Office Transaction / Transferring Inquiries",
    "Academic Office / Department Transaction",
    "Faculty Consultation",
    "Director's Office Appointment",
    "Cashier Transaction",
    "Clinic / Dental Consultation",
    "Academic Program Event Participant",
    "Alumni / Former Student",
    "Contractor / Maintenance / Vendor",
    "Official Guest / Institutional Partner",
]
ID_TYPES = [
    "N/A", "National ID", "Student ID", "Passport", "Driver's License",
    "UMID", "PhilHealth ID", "Voter's ID", "Other",
]


def timestamp() -> str:
    return datetime.now().astimezone().strftime("%Y/%m/%d %I:%M %p")


def today_string() -> str:
    return datetime.now().astimezone().strftime("%Y/%m/%d")


class Database:
    """SQLite data-access layer with persistent storage and migrations."""

    def __init__(self, path: Path | str = DB_PATH):
        self.path = str(Path(path).resolve())
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self):
        con = sqlite3.connect(self.path, timeout=15)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA busy_timeout=15000")
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA synchronous=FULL")
        return con

    def initialize(self):
        con = self.connect()
        try:
            with con:
                con.executescript("""
                    CREATE TABLE IF NOT EXISTS purposes (
                        purpose_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        purpose_name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                        is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
                        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                    );
                    CREATE TABLE IF NOT EXISTS visitors (
                        visitor_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        full_name TEXT NOT NULL CHECK(length(trim(full_name)) >= 2),
                        contact_number TEXT NOT NULL,
                        address TEXT NOT NULL DEFAULT '',
                        identification_type TEXT NOT NULL DEFAULT '',
                        identification_number TEXT NOT NULL DEFAULT '',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS visits (
                        visit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        visitor_id INTEGER NOT NULL,
                        purpose_id INTEGER NOT NULL,
                        vehicle_plate TEXT NOT NULL DEFAULT '',
                        office_to_visit TEXT NOT NULL DEFAULT '',
                        time_in TEXT NOT NULL,
                        time_out TEXT,
                        visit_status TEXT NOT NULL DEFAULT 'INSIDE'
                            CHECK(visit_status IN ('INSIDE','COMPLETED')),
                        remarks TEXT NOT NULL DEFAULT '',
                        FOREIGN KEY(visitor_id) REFERENCES visitors(visitor_id) ON DELETE RESTRICT,
                        FOREIGN KEY(purpose_id) REFERENCES purposes(purpose_id) ON DELETE RESTRICT,
                        CHECK((visit_status='INSIDE' AND time_out IS NULL) OR
                              (visit_status='COMPLETED' AND time_out IS NOT NULL))
                    );
                    CREATE INDEX IF NOT EXISTS idx_visits_time_in ON visits(time_in);
                    CREATE INDEX IF NOT EXISTS idx_visits_status ON visits(visit_status);
                    CREATE INDEX IF NOT EXISTS idx_visitors_name ON visitors(full_name);
                    CREATE INDEX IF NOT EXISTS idx_visits_visitor_status
                        ON visits(visitor_id, visit_status);
                """)
                visitor_cols = {r[1] for r in con.execute("PRAGMA table_info(visitors)")}
                if "address" not in visitor_cols:
                    con.execute("ALTER TABLE visitors ADD COLUMN address TEXT NOT NULL DEFAULT ''")
                    if "organization" in visitor_cols:
                        con.execute("UPDATE visitors SET address=organization WHERE address=''")
                if "updated_at" not in visitor_cols:
                    con.execute("ALTER TABLE visitors ADD COLUMN updated_at TEXT NOT NULL DEFAULT ''")
                    con.execute("UPDATE visitors SET updated_at=created_at WHERE updated_at=''")
                visit_cols = {r[1] for r in con.execute("PRAGMA table_info(visits)")}
                if "vehicle_plate" not in visit_cols:
                    con.execute("ALTER TABLE visits ADD COLUMN vehicle_plate TEXT NOT NULL DEFAULT ''")
                    if "person_to_visit" in visit_cols:
                        con.execute("UPDATE visits SET vehicle_plate=person_to_visit WHERE vehicle_plate=''")
                if "office_to_visit" not in visit_cols:
                    con.execute("ALTER TABLE visits ADD COLUMN office_to_visit TEXT NOT NULL DEFAULT ''")
                for purpose in PURPOSES:
                    con.execute("INSERT OR IGNORE INTO purposes(purpose_name) VALUES(?)", (purpose,))
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            con.close()

    @staticmethod
    def _validate_visitor_fields(data):
        name = str(data.get("name", "")).strip()
        contact = str(data.get("contact", "")).strip()
        address = str(data.get("address", "")).strip()
        if not name:
            raise ValueError("Visitor Full Name is required.")
        if not all(ch.isalpha() or ch == " " for ch in name):
            raise ValueError("INVALID VISITOR FULL NAME!\n\nFull name must contain letters and spaces only.\nNumbers and special characters are not allowed.\n\nExample: Juan Dela Cruz")
        if len(name.replace(" ", "")) < 2:
            raise ValueError("Full name must contain at least two letters.")
        if not contact:
            raise ValueError("Contact Number is required.")
        if not re.fullmatch(r"09[0-9]{9}", contact):
            raise ValueError("INVALID CONTACT NUMBER!\n\nEnter a valid Philippine mobile number containing exactly 11 digits, starting with 09.\nLetters, spaces, and special characters are not allowed.\n\nExample: 09123456789")
        if not address:
            raise ValueError("Address is required.")
        if len(address) < 3:
            raise ValueError("Address must contain at least three characters.")

    def list_purposes(self, active_only=False):
        con = self.connect()
        try:
            sql = "SELECT purpose_id,purpose_name,is_active FROM purposes"
            if active_only:
                sql += " WHERE is_active=1"
            return con.execute(sql + " ORDER BY purpose_id").fetchall()
        finally:
            con.close()

    def add_purpose(self, name):
        clean = name.strip()
        if not clean:
            raise ValueError("Purpose name cannot be empty.")
        con = self.connect()
        try:
            with con:
                con.execute("INSERT INTO purposes(purpose_name) VALUES(?)", (clean,))
        finally:
            con.close()

    def update_purpose(self, purpose_id, name):
        clean = name.strip()
        if not clean:
            raise ValueError("Purpose name cannot be empty.")
        con = self.connect()
        try:
            with con:
                cur = con.execute("UPDATE purposes SET purpose_name=? WHERE purpose_id=?", (clean, purpose_id))
                if not cur.rowcount:
                    raise ValueError("The selected purpose no longer exists.")
        finally:
            con.close()

    def set_purpose_active(self, purpose_id, active):
        con = self.connect()
        try:
            with con:
                cur = con.execute("UPDATE purposes SET is_active=? WHERE purpose_id=?", (int(active), purpose_id))
                if not cur.rowcount:
                    raise ValueError("The selected purpose no longer exists.")
        finally:
            con.close()

    def delete_purpose(self, purpose_id):
        con = self.connect()
        try:
            with con:
                cur = con.execute("DELETE FROM purposes WHERE purpose_id=?", (purpose_id,))
                if not cur.rowcount:
                    raise ValueError("The selected purpose no longer exists.")
        finally:
            con.close()

    def _get_or_create_visitor(self, con, data):
        now = timestamp()
        row = con.execute("""SELECT visitor_id FROM visitors
            WHERE lower(trim(full_name))=lower(trim(?)) AND contact_number=?""",
            (data["name"].strip(), data["contact"].strip())).fetchone()
        if row:
            con.execute("""UPDATE visitors SET full_name=?,contact_number=?,address=?,
                identification_type=?,updated_at=? WHERE visitor_id=?""",
                (data["name"].strip(), data["contact"].strip(), data["address"].strip(),
                 data.get("id_type", "").strip(), now, row["visitor_id"]))
            return row["visitor_id"]
        cur = con.execute("""INSERT INTO visitors(full_name,contact_number,address,
            identification_type,identification_number,created_at,updated_at)
            VALUES(?,?,?,?, '',?,?)""",
            (data["name"].strip(), data["contact"].strip(), data["address"].strip(),
             data.get("id_type", "").strip(), now, now))
        return cur.lastrowid

    def register_visit(self, data):
        self._validate_visitor_fields(data)
        if not data.get("purpose_id"):
            raise ValueError("Please select a Purpose of Visit.")
        if len(data.get("vehicle_plate", "").strip()) > 25:
            raise ValueError("Vehicle Plate Number must not exceed 25 characters.")
        con = self.connect()
        try:
            with con:
                visitor_id = self._get_or_create_visitor(con, data)
                active = con.execute("SELECT visit_id FROM visits WHERE visitor_id=? AND visit_status='INSIDE'", (visitor_id,)).fetchone()
                if active:
                    raise ValueError(f"This visitor already has an active visit (Visit ID {active['visit_id']}). Record time-out first.")
                cur = con.execute("""INSERT INTO visits(visitor_id,purpose_id,vehicle_plate,
                    office_to_visit,time_in,visit_status,remarks)
                    VALUES(?,?,?,'',?,'INSIDE',?)""",
                    (visitor_id, data["purpose_id"], data.get("vehicle_plate", "").strip().upper(),
                     timestamp(), data.get("remarks", "").strip()))
                visit_id = cur.lastrowid
            return visit_id
        finally:
            con.close()

    def time_out(self, visit_id):
        con = self.connect()
        try:
            with con:
                cur = con.execute("""UPDATE visits SET time_out=?,visit_status='COMPLETED'
                    WHERE visit_id=? AND visit_status='INSIDE' AND time_out IS NULL""", (timestamp(), visit_id))
                if cur.rowcount != 1:
                    raise ValueError("This visit is no longer active. Refresh the records and try again.")
        finally:
            con.close()

    def list_visits(self, search="", status="All"):
        con = self.connect()
        try:
            sql = """SELECT v.visit_id,v.visitor_id,v.purpose_id,p.full_name,p.contact_number,
                p.address,p.identification_type,pu.purpose_name,v.vehicle_plate,v.time_in,
                v.time_out,v.visit_status,v.remarks FROM visits v
                JOIN visitors p ON p.visitor_id=v.visitor_id
                JOIN purposes pu ON pu.purpose_id=v.purpose_id WHERE 1=1"""
            args = []
            if status in ("INSIDE", "COMPLETED"):
                sql += " AND v.visit_status=?"
                args.append(status)
            if search.strip():
                term = f"%{search.strip()}%"
                sql += " AND (p.full_name LIKE ? OR p.contact_number LIKE ? OR p.address LIKE ? OR p.identification_type LIKE ? OR v.vehicle_plate LIKE ? OR pu.purpose_name LIKE ? OR CAST(v.visit_id AS TEXT) LIKE ?)"
                args.extend([term] * 7)
            return con.execute(sql + " ORDER BY v.visit_id DESC", args).fetchall()
        finally:
            con.close()

    def update_visit(self, visit_id, data):
        self._validate_visitor_fields(data)
        if not data.get("purpose_id"):
            raise ValueError("Please select a Purpose of Visit.")
        if len(data.get("vehicle_plate", "").strip()) > 25:
            raise ValueError("Vehicle Plate Number must not exceed 25 characters.")
        con = self.connect()
        try:
            with con:
                visit = con.execute("SELECT visitor_id FROM visits WHERE visit_id=?", (visit_id,)).fetchone()
                if not visit:
                    raise ValueError("The selected visit no longer exists.")
                con.execute("""UPDATE visitors SET full_name=?,contact_number=?,address=?,
                    identification_type=?,updated_at=? WHERE visitor_id=?""",
                    (data["name"].strip(), data["contact"].strip(), data["address"].strip(),
                     data.get("id_type", "").strip(), timestamp(), visit["visitor_id"]))
                con.execute("UPDATE visits SET purpose_id=?,vehicle_plate=?,remarks=? WHERE visit_id=?",
                    (data["purpose_id"], data.get("vehicle_plate", "").strip().upper(),
                     data.get("remarks", "").strip(), visit_id))
        finally:
            con.close()

    def delete_visit(self, visit_id):
        con = self.connect()
        try:
            with con:
                cur = con.execute("DELETE FROM visits WHERE visit_id=?", (visit_id,))
                if not cur.rowcount:
                    raise ValueError("The selected visit no longer exists.")
        finally:
            con.close()

    def dashboard_stats(self):
        con = self.connect()
        try:
            today = today_string()
            total = con.execute("SELECT COUNT(*) FROM visits WHERE substr(time_in,1,10)=?", (today,)).fetchone()[0]
            inside = con.execute("SELECT COUNT(*) FROM visits WHERE visit_status='INSIDE'").fetchone()[0]
            completed = con.execute("SELECT COUNT(*) FROM visits WHERE visit_status='COMPLETED' AND substr(time_in,1,10)=?", (today,)).fetchone()[0]
            visitors = con.execute("SELECT COUNT(*) FROM visitors").fetchone()[0]
            return total, inside, completed, visitors
        finally:
            con.close()

    def flush_to_disk(self):
        con = self.connect()
        try:
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            con.close()


class VisitEditDialog(tk.Toplevel):
    def __init__(self, parent, row, purpose_options):
        super().__init__(parent)
        self.title(f"Update Visit #{row['visit_id']}")
        self.configure(bg=PAPER)
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.result = None
        self.purpose_map = {p["purpose_name"]: p["purpose_id"] for p in purpose_options}
        self.vars = {
            "name": tk.StringVar(value=row["full_name"]),
            "contact": tk.StringVar(value=row["contact_number"]),
            "address": tk.StringVar(value=row["address"]),
            "id_type": tk.StringVar(value=row["identification_type"] or ""),
            "purpose": tk.StringVar(value=row["purpose_name"] if row["purpose_name"] in self.purpose_map else ""),
            "vehicle_plate": tk.StringVar(value=row["vehicle_plate"] or ""),
        }
        frm = ttk.Frame(self, padding=16)
        frm.pack(fill="both", expand=True)
        fields = [("Visitor Full Name *", "name", None), ("Contact Number *", "contact", None),
                  ("Address *", "address", None), ("Identification Type", "id_type", ID_TYPES),
                  ("Purpose of Visit *", "purpose", list(self.purpose_map)),
                  ("Vehicle Plate Number", "vehicle_plate", None)]
        self.widgets = {}
        for i, (label, key, values) in enumerate(fields):
            ttk.Label(frm, text=label, font=("Segoe UI", 9, "bold")).grid(row=i, column=0, sticky="w", padx=(0, 12), pady=5)
            if values is None:
                w = ttk.Entry(frm, textvariable=self.vars[key], width=40)
            else:
                w = ttk.Combobox(frm, textvariable=self.vars[key], state="readonly", values=values, width=37)
                self._bind_combo(w, self.vars[key])
            w.grid(row=i, column=1, sticky="ew", pady=5)
            self.widgets[key] = w
        ttk.Label(frm, text="Remarks", font=("Segoe UI", 9, "bold")).grid(row=6, column=0, sticky="nw", padx=(0, 12), pady=5)
        self.remarks = tk.Text(frm, height=3, width=40, font=("Segoe UI", 9), relief="solid", bd=1, wrap="word")
        self.remarks.insert("1.0", row["remarks"] or "")
        self.remarks.grid(row=6, column=1, sticky="ew", pady=5)
        buttons = ttk.Frame(frm)
        buttons.grid(row=7, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(buttons, text="Save Changes", style="Primary.TButton", command=self._save).pack(side="left", padx=4)
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="left")
        self.wait_window(self)

    @staticmethod
    def _bind_combo(widget, variable):
        def selected(_event=None):
            variable.set(widget.get())
        widget.bind("<<ComboboxSelected>>", selected)

    def _save(self):
        purpose = self.vars["purpose"].get()
        data = {k: v.get().strip() for k, v in self.vars.items()}
        data["purpose_id"] = self.purpose_map.get(purpose)
        data["vehicle_plate"] = data["vehicle_plate"].upper()
        data["remarks"] = self.remarks.get("1.0", "end").strip()
        try:
            Database._validate_visitor_fields(data)
            if not data["purpose_id"]:
                raise ValueError("Please select a Purpose of Visit.")
            if len(data["vehicle_plate"]) > 25:
                raise ValueError("Vehicle Plate Number must not exceed 25 characters.")
        except ValueError as exc:
            messagebox.showerror("Validation Error", str(exc), parent=self)
            return
        self.result = data
        self.destroy()


class VisitorManagementApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.db = Database()
        self.title(APP_TITLE)
        self.geometry("1200x740")
        self.minsize(1024, 660)
        self.configure(bg=PAPER)
        self.purpose_map = {}
        self.visits_by_id = {}
        self.purposes_by_id = {}
        self._configure_styles()
        self._build_header()
        self._build_notebook()
        self.refresh_all()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _on_close(self):
        try:
            self.db.flush_to_disk()
        except sqlite3.Error:
            pass
        self.destroy()

    def _configure_styles(self):
        s = ttk.Style(self)
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        s.configure("TFrame", background=PAPER)
        s.configure("TLabel", background=PAPER, foreground=INK, font=("Segoe UI", 9))
        s.configure("Heading.TLabel", background=PAPER, foreground=MAROON, font=("Segoe UI", 15, "bold"))
        s.configure("TButton", font=("Segoe UI", 9, "bold"), padding=(10, 5), background=WHITE, foreground=MAROON)
        s.map("TButton", background=[("active", PALE_GOLD), ("disabled", "#E8E4DD")], foreground=[("disabled", "#999999")])
        s.configure("Primary.TButton", background=MAROON, foreground=WHITE)
        s.map("Primary.TButton", background=[("active", DEEP_MAROON)])
        s.configure("Gold.TButton", background=GOLD, foreground=DEEP_MAROON)
        s.map("Gold.TButton", background=[("active", "#C29A26")])
        s.configure("Treeview", background=WHITE, fieldbackground=WHITE, foreground=INK, rowheight=27, font=("Segoe UI", 9))
        s.configure("Treeview.Heading", background=MAROON, foreground=WHITE, font=("Segoe UI", 9, "bold"), padding=5)
        s.map("Treeview", background=[("selected", PALE_GOLD)], foreground=[("selected", DEEP_MAROON)])
        s.configure("TNotebook", background=PAPER, borderwidth=0)
        s.configure("TNotebook.Tab", background="#EEE8DE", foreground=MAROON, padding=(13, 7), font=("Segoe UI", 9, "bold"))
        s.map("TNotebook.Tab", background=[("selected", MAROON)], foreground=[("selected", WHITE)])
        s.configure("TEntry", padding=4)
        s.configure("TCombobox", padding=4)

    def _build_header(self):
        header = tk.Frame(self, bg=MAROON, height=78)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Frame(header, bg=GOLD, height=4).pack(side="bottom", fill="x")
        tk.Label(header, text="PUP", bg=MAROON, fg=GOLD, font=("Georgia", 24, "bold")).pack(side="left", padx=(20, 14))
        brand = tk.Frame(header, bg=MAROON)
        brand.pack(side="left", fill="y", pady=11)
        tk.Label(brand, text="VISITOR MANAGEMENT SYSTEM", bg=MAROON, fg=WHITE, font=("Segoe UI", 15, "bold")).pack(anchor="w")
        tk.Label(brand, text="POLYTECHNIC UNIVERSITY OF THE PHILIPPINES  |  CAMPUS ENTRANCE MONITORING", bg=MAROON, fg="#F4E7C5", font=("Segoe UI", 8)).pack(anchor="w", pady=(2, 0))
        tk.Label(header, text="GUARDHOUSE\nVISITOR CONTROL DESK", bg=MAROON, fg=WHITE, justify="right", font=("Segoe UI", 9, "bold")).pack(side="right", padx=20)

    def _build_notebook(self):
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=14, pady=10)
        self.tabs = {}
        # Visitor Directory has intentionally been removed.
        for key, title in [("dashboard", "Dashboard"), ("register", "Visitor Registration"),
                           ("visits", "Visit Records"), ("purposes", "Purpose Lookup")]:
            frame = ttk.Frame(self.nb, padding=12)
            self.tabs[key] = frame
            self.nb.add(frame, text=title)
        self._build_dashboard()
        self._build_registration()
        self._build_visits()
        self._build_purposes()

    def _section(self, parent, title):
        ttk.Label(parent, text=title, style="Heading.TLabel").pack(anchor="w", pady=(0, 9))

    def _tree(self, parent, columns, specs, height=8):
        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True)
        tree = ttk.Treeview(frame, columns=columns, show="headings", selectmode="browse", height=height)
        for key, heading, width in specs:
            tree.heading(key, text=heading)
            tree.column(key, width=width, minwidth=60, anchor="w")
        y = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        x = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=y.set, xscrollcommand=x.set)
        tree.grid(row=0, column=0, sticky="nsew")
        y.grid(row=0, column=1, sticky="ns")
        x.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        return tree

    def _build_dashboard(self):
        p = self.tabs["dashboard"]
        self._section(p, "Visitor Overview")
        cards = tk.Frame(p, bg=PAPER)
        cards.pack(fill="x", pady=(2, 10))
        self.stat_vars = []
        for i, label in enumerate(["VISITS TODAY", "CURRENTLY INSIDE", "COMPLETED TODAY"]):
            card = tk.Frame(cards, bg=WHITE, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=9)
            card.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 8, 0))
            cards.grid_columnconfigure(i, weight=1)
            tk.Frame(card, bg=GOLD, height=3).pack(fill="x", pady=(0, 5))
            tk.Label(card, text=label, bg=WHITE, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(anchor="w")
            var = tk.StringVar(value="0")
            self.stat_vars.append(var)
            tk.Label(card, textvariable=var, bg=WHITE, fg=MAROON, font=("Segoe UI", 20, "bold")).pack(anchor="w", pady=(2, 0))
        bar = ttk.Frame(p)
        bar.pack(fill="x", pady=(0, 8))
        ttk.Button(bar, text="＋ Register Visitor", style="Primary.TButton", command=lambda: self.nb.select(self.tabs["register"])).pack(side="left")
        ttk.Button(bar, text="Refresh Dashboard", command=self.refresh_all).pack(side="left", padx=6)
        ttk.Label(p, text="VISITORS CURRENTLY INSIDE", foreground=MAROON, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 4))
        self.dashboard_tree = self._tree(p, ("id", "name", "address", "purpose", "plate", "timein"),
            [("id", "Visit ID", 70), ("name", "Visitor Name", 190), ("address", "Address", 220),
             ("purpose", "Purpose of Visit", 270), ("plate", "Vehicle Plate", 120), ("timein", "Time-In", 165)], 8)

    def _combo(self, parent, variable, values, width=None):
        # Tkinter requires an integer width; omit the option when not supplied.
        combo_options = {
            "textvariable": variable,
            "state": "readonly",
            "values": values,
        }
        if width is not None:
            combo_options["width"] = int(width)
        widget = ttk.Combobox(parent, **combo_options)
        # Explicitly synchronize the displayed text after a selection.
        widget.bind("<<ComboboxSelected>>", lambda _e, w=widget, v=variable: v.set(w.get()))
        return widget

    def _build_registration(self):
        p = self.tabs["register"]
        self._section(p, "Visitor Registration & Time-In")
        body = ttk.Frame(p)
        body.pack(fill="both", expand=True)
        self.reg_vars = {k: tk.StringVar(value="") for k in ["name", "contact", "address", "id_type", "purpose", "vehicle_plate"]}
        self.reg_widgets = {}
        fields = [("Visitor Full Name *", "name", 0, 0), ("Contact Number *", "contact", 0, 1),
                  ("Address *", "address", 1, 0), ("Identification Type", "id_type", 1, 1),
                  ("Purpose of Visit *", "purpose", 2, 0), ("Vehicle Plate Number", "vehicle_plate", 2, 1)]
        for label, key, r, c in fields:
            cell = ttk.Frame(body)
            cell.grid(row=r, column=c, sticky="ew", padx=(0, 14 if c == 0 else 0), pady=5)
            label_frame = ttk.Frame(cell)
            label_frame.pack(anchor="w", pady=(0, 2))
            ttk.Label(label_frame, text=label, font=("Segoe UI", 9, "bold")).pack(side="left")
            if key == "contact":
                ttk.Label(label_frame, text="(Example: 09123456789)", foreground=MUTED, font=("Segoe UI", 8)).pack(side="left", padx=(5, 0))
            if key == "id_type":
                w = self._combo(cell, self.reg_vars[key], ID_TYPES)
            elif key == "purpose":
                w = self._combo(cell, self.reg_vars[key], [])
            else:
                w = ttk.Entry(cell, textvariable=self.reg_vars[key])
            w.pack(fill="x")
            self.reg_widgets[key] = w
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=1)
        rm = ttk.Frame(body)
        rm.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(6, 4))
        ttk.Label(rm, text="Remarks (optional)", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 2))
        self.reg_remarks = tk.Text(rm, height=2, font=("Segoe UI", 9), relief="solid", bd=1, wrap="word", highlightthickness=1, highlightbackground=BORDER)
        self.reg_remarks.pack(fill="x")
        tk.Label(body, text="  REQUIRED FIELDS ARE MARKED WITH *     •     TIME-IN IS AUTOMATIC     •     VEHICLE PLATE IS OPTIONAL",
                 bg=PALE_GOLD, fg=DEEP_MAROON, anchor="w", padx=8, pady=7, font=("Segoe UI", 8, "bold")).grid(row=4, column=0, columnspan=2, sticky="ew", pady=6)
        buttons = ttk.Frame(body)
        buttons.grid(row=5, column=0, columnspan=2, sticky="w", pady=(2, 0))
        ttk.Button(buttons, text="Confirm Registration / Time-In", style="Primary.TButton", command=self.register_visit).pack(side="left")
        ttk.Button(buttons, text="Clear Form", command=self.clear_registration).pack(side="left", padx=8)

    def _build_visits(self):
        p = self.tabs["visits"]
        self._section(p, "Visit Records")
        bar = ttk.Frame(p)
        bar.pack(fill="x", pady=(0, 8))
        ttk.Label(bar, text="Search:").pack(side="left")
        self.visit_search = tk.StringVar()
        entry = ttk.Entry(bar, textvariable=self.visit_search, width=28)
        entry.pack(side="left", padx=6)
        entry.bind("<Return>", lambda _e: self.refresh_visits())
        ttk.Button(bar, text="Search", command=self.refresh_visits).pack(side="left")
        ttk.Button(bar, text="Clear", command=self.clear_visit_search).pack(side="left", padx=4)
        ttk.Label(bar, text="Status:").pack(side="left", padx=(12, 4))
        self.visit_filter = tk.StringVar(value="All")
        status = self._combo(bar, self.visit_filter, ["All", "INSIDE", "COMPLETED"], 12)
        status.pack(side="left")
        status.bind("<<ComboboxSelected>>", lambda _e: self.refresh_visits())
        ttk.Button(bar, text="Export CSV", style="Gold.TButton", command=self.export_visits).pack(side="right")
        # ID Type is placed between Purpose of Visit and Plate Number as requested.
        self.visit_tree = self._tree(p, ("id", "name", "contact", "address", "purpose", "idtype", "plate", "in", "out", "status"),
            [("id", "ID", 50), ("name", "Visitor Name", 145), ("contact", "Contact", 105),
             ("address", "Address", 160), ("purpose", "Purpose of Visit", 205), ("idtype", "ID Type", 115),
             ("plate", "Plate No.", 90), ("in", "Time-In", 140), ("out", "Time-Out", 140), ("status", "Status", 85)], 9)
        actions = ttk.Frame(p)
        actions.pack(fill="x", pady=(8, 0))
        ttk.Button(actions, text="Record Time-Out", style="Primary.TButton", command=self.record_timeout).pack(side="left")
        ttk.Button(actions, text="Update Selected", command=self.edit_visit).pack(side="left", padx=6)
        ttk.Button(actions, text="Delete Selected", command=self.delete_visit).pack(side="left")

    def _build_purposes(self):
        p = self.tabs["purposes"]
        self._section(p, "Purpose of Visit Lookup Table")
        bar = ttk.Frame(p)
        bar.pack(fill="x", pady=(0, 8))
        self.purpose_name = tk.StringVar()
        ttk.Label(bar, text="Purpose name:").pack(side="left")
        entry = ttk.Entry(bar, textvariable=self.purpose_name, width=48)
        entry.pack(side="left", padx=6)
        entry.bind("<Return>", lambda _e: self.add_purpose())
        ttk.Button(bar, text="Add Purpose", style="Primary.TButton", command=self.add_purpose).pack(side="left")
        self.purpose_tree = self._tree(p, ("id", "name", "status"),
            [("id", "Purpose ID", 90), ("name", "Purpose Name", 620), ("status", "Availability", 120)], 9)
        actions = ttk.Frame(p)
        actions.pack(fill="x", pady=(8, 0))
        ttk.Button(actions, text="Update Selected", command=self.edit_purpose).pack(side="left")
        ttk.Button(actions, text="Deactivate", command=lambda: self.set_purpose_active(False)).pack(side="left", padx=6)
        ttk.Button(actions, text="Reactivate", command=lambda: self.set_purpose_active(True)).pack(side="left")
        ttk.Button(actions, text="Delete Unused", command=self.delete_purpose).pack(side="left", padx=6)

    @staticmethod
    def _selected_id(tree):
        selected = tree.selection()
        if not selected:
            return None
        values = tree.item(selected[0], "values")
        return int(values[0]) if values else None

    def clear_registration(self):
        for var in self.reg_vars.values():
            var.set("")
        self.reg_remarks.delete("1.0", "end")

    def register_visit(self):
        purpose = self.reg_vars["purpose"].get()
        data = {k: v.get().strip() for k, v in self.reg_vars.items()}
        data["purpose_id"] = self.purpose_map.get(purpose)
        data["vehicle_plate"] = data["vehicle_plate"].upper()
        data["remarks"] = self.reg_remarks.get("1.0", "end").strip()
        try:
            Database._validate_visitor_fields(data)
            if not data["purpose_id"]:
                raise ValueError("Please select a Purpose of Visit.")
            if len(data["vehicle_plate"]) > 25:
                raise ValueError("Vehicle Plate Number must not exceed 25 characters.")
            visit_id = self.db.register_visit(data)
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Registration Failed", str(exc), parent=self)
            return
        messagebox.showinfo("Visit Recorded", f"Visitor checked in successfully (Visit ID #{visit_id}).", parent=self)
        self.clear_registration()
        self.refresh_all()

    def clear_visit_search(self):
        self.visit_search.set("")
        self.visit_filter.set("All")
        self.refresh_visits()

    def record_timeout(self):
        visit_id = self._selected_id(self.visit_tree)
        if not visit_id:
            messagebox.showwarning("No Selection", "Select a visit record first.", parent=self)
            return
        row = self.visits_by_id.get(visit_id)
        if row and row["visit_status"] != "INSIDE":
            messagebox.showinfo("Already Completed", "This visit already has a recorded time-out.", parent=self)
            return
        try:
            self.db.time_out(visit_id)
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Time-Out Failed", str(exc), parent=self)
            return
        messagebox.showinfo("Time-Out Recorded", f"Time-out recorded for Visit #{visit_id}.", parent=self)
        self.refresh_all()

    def edit_visit(self):
        visit_id = self._selected_id(self.visit_tree)
        if not visit_id:
            messagebox.showwarning("No Selection", "Select a visit record to update.", parent=self)
            return
        row = self.visits_by_id.get(visit_id)
        if not row:
            return
        dialog = VisitEditDialog(self, row, self.db.list_purposes(active_only=False))
        if dialog.result:
            try:
                self.db.update_visit(visit_id, dialog.result)
            except (ValueError, sqlite3.Error) as exc:
                messagebox.showerror("Update Failed", str(exc), parent=self)
                return
            self.refresh_all()

    def delete_visit(self):
        visit_id = self._selected_id(self.visit_tree)
        if not visit_id:
            messagebox.showwarning("No Selection", "Select a visit record to delete.", parent=self)
            return
        if not messagebox.askyesno("Confirm Delete", f"Delete Visit #{visit_id}? This cannot be undone.", parent=self):
            return
        try:
            self.db.delete_visit(visit_id)
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Delete Failed", str(exc), parent=self)
            return
        self.refresh_all()

    def export_visits(self):
        rows = self.db.list_visits(self.visit_search.get(), self.visit_filter.get())
        if not rows:
            messagebox.showinfo("Nothing to Export", "No visit records match the current filter.", parent=self)
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV files", "*.csv")],
            initialfile=f"pup_visits_{today_string().replace('/', '-')}.csv")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as file:
                writer = csv.writer(file)
                writer.writerow(["Visit ID", "Visitor Name", "Contact Number", "Address", "Purpose of Visit",
                                 "Identification Type", "Vehicle Plate Number", "Time-In", "Time-Out", "Status", "Remarks"])
                for row in rows:
                    writer.writerow([row["visit_id"], row["full_name"], row["contact_number"], row["address"],
                                     row["purpose_name"], row["identification_type"], row["vehicle_plate"],
                                     row["time_in"], row["time_out"] or "", row["visit_status"], row["remarks"]])
        except OSError as exc:
            messagebox.showerror("Export Failed", str(exc), parent=self)
            return
        messagebox.showinfo("Export Complete", f"Exported {len(rows)} visit records.", parent=self)

    def add_purpose(self):
        try:
            self.db.add_purpose(self.purpose_name.get())
        except (ValueError, sqlite3.IntegrityError) as exc:
            messagebox.showerror("Add Purpose Failed", str(exc) or "Purpose already exists.", parent=self)
            return
        self.purpose_name.set("")
        self.refresh_all()

    def edit_purpose(self):
        pid = self._selected_id(self.purpose_tree)
        if not pid:
            messagebox.showwarning("No Selection", "Select a purpose to update.", parent=self)
            return
        row = self.purposes_by_id.get(pid)
        if not row:
            return
        dialog = tk.Toplevel(self)
        dialog.title("Update Purpose")
        dialog.configure(bg=PAPER)
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()
        var = tk.StringVar(value=row["purpose_name"])
        frame = ttk.Frame(dialog, padding=14)
        frame.pack()
        ttk.Label(frame, text="Purpose Name:", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 4))
        entry = ttk.Entry(frame, textvariable=var, width=44)
        entry.pack(pady=(0, 10))
        entry.focus_set()
        def save():
            try:
                self.db.update_purpose(pid, var.get())
            except (ValueError, sqlite3.IntegrityError) as exc:
                messagebox.showerror("Update Failed", str(exc) or "Purpose name already exists.", parent=dialog)
                return
            dialog.destroy()
            self.refresh_all()
        ttk.Button(frame, text="Save", style="Primary.TButton", command=save).pack(side="left")
        ttk.Button(frame, text="Cancel", command=dialog.destroy).pack(side="left", padx=6)
        self.wait_window(dialog)

    def set_purpose_active(self, active):
        pid = self._selected_id(self.purpose_tree)
        if not pid:
            messagebox.showwarning("No Selection", "Select a purpose first.", parent=self)
            return
        try:
            self.db.set_purpose_active(pid, active)
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Update Failed", str(exc), parent=self)
            return
        self.refresh_all()

    def delete_purpose(self):
        pid = self._selected_id(self.purpose_tree)
        if not pid:
            messagebox.showwarning("No Selection", "Select a purpose to delete.", parent=self)
            return
        if not messagebox.askyesno("Confirm Delete", "Delete the selected purpose?", parent=self):
            return
        try:
            self.db.delete_purpose(pid)
        except sqlite3.IntegrityError:
            messagebox.showerror("Cannot Delete", "This purpose is linked to visit records and cannot be deleted.", parent=self)
            return
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Delete Failed", str(exc), parent=self)
            return
        self.refresh_all()

    def refresh_purposes_dropdown(self):
        active = self.db.list_purposes(active_only=True)
        self.purpose_map = {r["purpose_name"]: r["purpose_id"] for r in active}
        values = list(self.purpose_map)
        combo = self.reg_widgets["purpose"]
        combo["values"] = values
        if self.reg_vars["purpose"].get() not in values:
            self.reg_vars["purpose"].set("")

    def refresh_dashboard(self):
        for var, value in zip(self.stat_vars, self.db.dashboard_stats()):
            var.set(str(value))
        self.dashboard_tree.delete(*self.dashboard_tree.get_children())
        for row in self.db.list_visits(status="INSIDE"):
            self.dashboard_tree.insert("", "end", values=(row["visit_id"], row["full_name"], row["address"],
                row["purpose_name"], row["vehicle_plate"] or "-", row["time_in"]))

    def refresh_visits(self):
        self.visit_tree.delete(*self.visit_tree.get_children())
        self.visits_by_id.clear()
        for row in self.db.list_visits(self.visit_search.get(), self.visit_filter.get()):
            self.visits_by_id[row["visit_id"]] = row
            self.visit_tree.insert("", "end", values=(row["visit_id"], row["full_name"], row["contact_number"],
                row["address"], row["purpose_name"], row["identification_type"] or "-", row["vehicle_plate"] or "-",
                row["time_in"], row["time_out"] or "-", row["visit_status"]))

    def refresh_purposes_tab(self):
        self.purpose_tree.delete(*self.purpose_tree.get_children())
        self.purposes_by_id.clear()
        for row in self.db.list_purposes(active_only=False):
            self.purposes_by_id[row["purpose_id"]] = row
            self.purpose_tree.insert("", "end", values=(row["purpose_id"], row["purpose_name"],
                "Active" if row["is_active"] else "Inactive"))

    def refresh_all(self):
        self.refresh_purposes_dropdown()
        self.refresh_dashboard()
        self.refresh_visits()
        self.refresh_purposes_tab()


if __name__ == "__main__":
    app = VisitorManagementApp()
    app.mainloop()

