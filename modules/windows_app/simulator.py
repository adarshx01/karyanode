"""
KARYA Node — Simulated Legacy Windows Application
A Tkinter-based simulation of a district relief application entry system.
This is the TARGET application that KARYA's Windows controller interacts with.
Run this separately: python modules/windows_app/simulator.py
"""
import tkinter as tk
from tkinter import ttk, messagebox
import json
import sqlite3
from datetime import datetime
import sys
import os

SIMULATOR_DB = "simulator_records.db"


def init_simulator_db():
    conn = sqlite3.connect(SIMULATOR_DB)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS relief_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            application_id TEXT UNIQUE,
            applicant_name TEXT,
            applicant_id TEXT,
            district TEXT,
            category TEXT,
            damage_type TEXT,
            amount_requested REAL,
            date_of_incident TEXT,
            phone TEXT,
            status TEXT DEFAULT 'entered',
            entered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()


class KaryaLegacyApp:
    """Simulated district relief management application."""

    APP_TITLE = "District Disaster Relief Management System v2.1"

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(self.APP_TITLE)
        self.root.geometry("900x700")
        self.root.configure(bg="#1a1a2e")

        # Make window identifiable for automation
        self.root.wm_attributes("-topmost", False)

        self._build_ui()
        self._load_records()

        # Crash simulation flag (for demo)
        self._simulate_crash_at = None

    def _build_ui(self):
        # Header
        header = tk.Frame(self.root, bg="#16213e", height=60)
        header.pack(fill=tk.X)
        tk.Label(
            header,
            text="🏛️ " + self.APP_TITLE,
            bg="#16213e", fg="#e2e8f0",
            font=("Arial", 12, "bold"), pady=15
        ).pack(side=tk.LEFT, padx=20)

        # Main notebook
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # Tab 1: New Entry
        entry_frame = tk.Frame(self.notebook, bg="#1a1a2e")
        self.notebook.add(entry_frame, text="New Application")
        self._build_entry_form(entry_frame)

        # Tab 2: Records
        records_frame = tk.Frame(self.notebook, bg="#1a1a2e")
        self.notebook.add(records_frame, text="View Records")
        self._build_records_view(records_frame)

        # Tab 3: Status
        status_frame = tk.Frame(self.notebook, bg="#1a1a2e")
        self.notebook.add(status_frame, text="System Status")
        self._build_status_view(status_frame)

    def _build_entry_form(self, parent):
        style_kwargs = {"bg": "#1a1a2e", "fg": "#e2e8f0", "font": ("Arial", 10)}
        entry_kwargs = {"bg": "#0f3460", "fg": "#e2e8f0", "font": ("Arial", 10),
                       "relief": tk.FLAT, "highlightbackground": "#4a90d9"}

        # Form fields
        fields = [
            ("Application ID", "app_id"),
            ("Applicant Name", "applicant_name"),
            ("Aadhaar / Applicant ID", "applicant_id"),
            ("District", "district"),
            ("Category", "category"),
            ("Damage Type", "damage_type"),
            ("Amount Requested (₹)", "amount_requested"),
            ("Date of Incident", "date_of_incident"),
            ("Phone Number", "phone"),
        ]

        self.form_vars = {}
        for i, (label, key) in enumerate(fields):
            row = i // 2
            col_base = (i % 2) * 3

            tk.Label(parent, text=label + ":", **style_kwargs).grid(
                row=row, column=col_base, padx=15, pady=8, sticky="e"
            )
            var = tk.StringVar()
            self.form_vars[key] = var

            if key == "category":
                widget = ttk.Combobox(parent, textvariable=var, width=25,
                                      values=["flood", "earthquake", "fire", "drought", "cyclone", "landslide", "other"])
            else:
                widget = tk.Entry(parent, textvariable=var, width=28, **entry_kwargs)

            widget.grid(row=row, column=col_base + 1, padx=5, pady=8, sticky="w")

            # Automation-friendly names
            widget_name = f"entry_{key}"
            widget.winfo_name()

        # Buttons
        btn_frame = tk.Frame(parent, bg="#1a1a2e")
        btn_frame.grid(row=10, column=0, columnspan=6, pady=20)

        tk.Button(
            btn_frame, text="💾 Save Application",
            command=self._save_application,
            bg="#4CAF50", fg="white", font=("Arial", 11, "bold"),
            padx=20, pady=8, relief=tk.FLAT, cursor="hand2",
            name="btn_save"
        ).pack(side=tk.LEFT, padx=10)

        tk.Button(
            btn_frame, text="🗑️ Clear Form",
            command=self._clear_form,
            bg="#f44336", fg="white", font=("Arial", 11, "bold"),
            padx=20, pady=8, relief=tk.FLAT, cursor="hand2",
            name="btn_clear"
        ).pack(side=tk.LEFT, padx=10)

        # Status label
        self.status_var = tk.StringVar(value="Ready")
        self.status_label = tk.Label(
            parent, textvariable=self.status_var,
            bg="#1a1a2e", fg="#4CAF50", font=("Arial", 10, "italic"),
            name="lbl_status"
        )
        self.status_label.grid(row=11, column=0, columnspan=6, pady=10)

    def _build_records_view(self, parent):
        columns = ("app_id", "applicant_name", "district", "category", "amount", "status", "entered_at")
        self.tree = ttk.Treeview(parent, columns=columns, show="headings", height=20)

        for col in columns:
            self.tree.heading(col, text=col.replace("_", " ").title())
            self.tree.column(col, width=120)

        scrollbar = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Refresh button
        tk.Button(
            parent, text="🔄 Refresh",
            command=self._load_records,
            bg="#2196F3", fg="white", font=("Arial", 10)
        ).pack(pady=5)

    def _build_status_view(self, parent):
        self.status_text = tk.Text(parent, bg="#0f3460", fg="#e2e8f0",
                                   font=("Courier", 10), relief=tk.FLAT)
        self.status_text.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        self._update_status_text()

    def _save_application(self):
        data = {k: v.get().strip() for k, v in self.form_vars.items()}

        if not data.get("applicant_name") or not data.get("applicant_id"):
            self.status_var.set("❌ Error: Name and Applicant ID are required")
            self.status_label.config(fg="#f44336")
            return

        try:
            conn = sqlite3.connect(SIMULATOR_DB)
            conn.execute(
                """INSERT OR REPLACE INTO relief_records
                   (application_id, applicant_name, applicant_id, district, category,
                    damage_type, amount_requested, date_of_incident, phone)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    data.get("app_id") or f"APP-{datetime.now().strftime('%Y%m%d%H%M%S')}",
                    data["applicant_name"], data["applicant_id"],
                    data.get("district"), data.get("category"),
                    data.get("damage_type"),
                    float(data.get("amount_requested", 0) or 0),
                    data.get("date_of_incident"), data.get("phone")
                )
            )
            conn.commit()
            conn.close()

            self.status_var.set(f"✅ Saved successfully: {data['applicant_name']}")
            self.status_label.config(fg="#4CAF50")
            self._clear_form()
            self._load_records()
        except Exception as e:
            self.status_var.set(f"❌ Error saving: {e}")
            self.status_label.config(fg="#f44336")

    def _clear_form(self):
        for var in self.form_vars.values():
            var.set("")

    def _load_records(self):
        if not hasattr(self, 'tree'):
            return
        for item in self.tree.get_children():
            self.tree.delete(item)
        try:
            conn = sqlite3.connect(SIMULATOR_DB)
            rows = conn.execute(
                "SELECT application_id, applicant_name, district, category, amount_requested, status, entered_at FROM relief_records ORDER BY entered_at DESC"
            ).fetchall()
            conn.close()
            for row in rows:
                self.tree.insert("", tk.END, values=row)
        except Exception:
            pass

    def _update_status_text(self):
        try:
            conn = sqlite3.connect(SIMULATOR_DB)
            count = conn.execute("SELECT COUNT(*) FROM relief_records").fetchone()[0]
            conn.close()
            info = f"""KARYA Legacy App — System Status
================================
Records in database: {count}
App version: 2.1 (Simulated)
Automation target: ACTIVE
Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

Window title identifiers:
  - Main: "{self.APP_TITLE}"
  - Save button: btn_save
  - Status label: lbl_status

This window can be controlled by KARYA's Windows Automation module.
"""
            self.status_text.delete(1.0, tk.END)
            self.status_text.insert(tk.END, info)
        except Exception:
            pass


def main():
    init_simulator_db()
    root = tk.Tk()
    app = KaryaLegacyApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
