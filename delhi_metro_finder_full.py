import os
import csv
import sqlite3
import heapq
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, scrolledtext
from math import inf
from typing import Dict, List, Tuple, Optional

# ---------- Config ----------
DB_FILE = "delhi_metro.db"
CSV_DEFAULT_NAME = "DELHI_METRO_DATA.csv"
DEFAULT_TRAVEL_TIME = 3  # minutes between adjacent stations

# Color mapping for lines
LINE_COLORS = {
    "Red Line": "#FF6B6B",  # Soft Red
    "Blue Line": "#4ECDC4",  # Teal Blue
    "Yellow Line": "#FFD93D",  # Golden Yellow
    "Green Line": "#6BCF7F",  # Soft Green
    "Violet Line": "#9B59B6",  # Purple
    "Magenta Line": "#FF9FF3",  # Pink Magenta
    "Pink Line": "#FF7979",  # Coral Pink
    "Orange Line": "#F39C12",  # Orange
    "Gray Line": "#95A5A6",  # Gray
    "Line": "#34495E",  # Dark Blue Gray
    "Unknown": "#7F8C8D"  # Dark Gray
}

# App Color Theme
APP_COLORS = {
    "bg_primary": "#2C3E50",  # Dark Blue Gray
    "bg_secondary": "#34495E",  # Slightly lighter
    "bg_tertiary": "#ECF0F1",  # Light Gray
    "accent_primary": "#3498DB",  # Bright Blue
    "accent_secondary": "#E74C3C",  # Red
    "accent_tertiary": "#2ECC71",  # Green
    "text_primary": "#FFFFFF",  # White
    "text_secondary": "#ECF0F1",  # Light Gray
    "text_dark": "#2C3E50",  # Dark Text
    "success": "#27AE60",  # Green
    "warning": "#F39C12",  # Orange
    "error": "#E74C3C",  # Red
    "button_bg": "#3498DB",  # Blue
    "button_fg": "#FFFFFF",  # White text on buttons
    "button_hover": "#2980B9",  # Darker Blue
    "header_bg": "#1ABC9C",  # Teal
    "border": "#BDC3C7"  # Light Gray
}

# ---------- Database Utilities ----------
def get_db_path() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), DB_FILE)

def get_csv_default_path() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), CSV_DEFAULT_NAME)

def get_conn():
    return sqlite3.connect(get_db_path())

def init_db(force_reset: bool = False):
    dbpath = get_db_path()
    if force_reset and os.path.exists(dbpath):
        os.remove(dbpath)
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS lines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            color TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS stations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS edges (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            station_a INTEGER NOT NULL,
            station_b INTEGER NOT NULL,
            travel_time INTEGER NOT NULL,
            line_id INTEGER,
            FOREIGN KEY(station_a) REFERENCES stations(id),
            FOREIGN KEY(station_b) REFERENCES stations(id),
            FOREIGN KEY(line_id) REFERENCES lines(id)
        )
    """)
    conn.commit()
    conn.close()

def verify_or_rebuild_db():
    try:
        conn = get_conn()
        c = conn.cursor()
        c.execute("PRAGMA table_info(stations)")
        cols = [r[1].lower() for r in c.fetchall()]
        conn.close()
        if "name" not in cols:
            init_db(force_reset=True)
    except Exception:
        init_db(force_reset=True)

def clear_db():
    conn = get_conn()
    c = conn.cursor()
    for tbl in ["edges", "stations", "lines"]:
        c.execute(f"DELETE FROM {tbl}")
    conn.commit()
    conn.close()

def insert_line(name: str, color: Optional[str] = None) -> int:
    conn = get_conn()
    c = conn.cursor()
    try:
        c.execute("INSERT INTO lines (name, color) VALUES (?, ?)", (name, color))
        conn.commit()
        lid = c.lastrowid
    except sqlite3.IntegrityError:
        c.execute("SELECT id FROM lines WHERE name=?", (name,))
        row = c.fetchone()
        lid = row[0] if row else None
    conn.close()
    return lid

def insert_station(name: str) -> int:
    conn = get_conn()
    c = conn.cursor()
    try:
        c.execute("INSERT INTO stations (name) VALUES (?)", (name,))
        conn.commit()
        sid = c.lastrowid
    except sqlite3.IntegrityError:
        c.execute("SELECT id FROM stations WHERE name=?", (name,))
        row = c.fetchone()
        sid = row[0] if row else None
    conn.close()
    return sid

def insert_edge(a: int, b: int, travel_time: int = DEFAULT_TRAVEL_TIME, line_id: Optional[int] = None):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT 1 FROM edges WHERE station_a=? AND station_b=? AND line_id=?", (a, b, line_id))
    if not c.fetchone():
        c.execute("INSERT INTO edges (station_a, station_b, travel_time, line_id) VALUES (?,?,?,?)",
                  (a, b, travel_time, line_id))
        conn.commit()
    conn.close()

# ---------- Graph Utilities ----------
def load_graph() -> Dict[int, List[Tuple[int, int, Optional[int]]]]:
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT station_a, station_b, travel_time, line_id FROM edges")
    rows = c.fetchall()
    conn.close()
    adj = {}
    for a, b, t, l in rows:
        adj.setdefault(a, []).append((b, t, l))
        adj.setdefault(b, []).append((a, t, l))
    return adj

def station_name_to_id(name: str):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT id FROM stations WHERE name=?", (name,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else None

def station_id_to_name(sid: int):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT name FROM stations WHERE id=?", (sid,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else None

def line_id_to_name_color(lid: Optional[int]):
    if lid is None:
        return "Line", None
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT name, color FROM lines WHERE id=?", (lid,))
    row = c.fetchone()
    conn.close()
    return (row[0], row[1]) if row else ("Unknown", None)

# ---------- CSV Import ----------
def parse_csv_file(path: str):
    records = []
    with open(path, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            station = row.get('Station') or row.get('station') or ''
            line = row.get('Line') or row.get('line') or ''
            connected = row.get('Connected To') or row.get('connected to') or ''
            if station and line:
                records.append({'Station': station.strip(),
                                'Line': line.strip(),
                                'Connected To': connected.strip()})
    return records

def build_db_from_csv(path: str):
    try:
        records = parse_csv_file(path)
    except Exception as e:
        return False, f"CSV parse error: {e}"
    if not records:
        return False, "CSV is empty or invalid."

    init_db(force_reset=True)
    lines = {}
    for rec in records:
        lines.setdefault(rec['Line'], []).append(rec)

    # Assign colors to known lines
    line_colors = {
        "Red Line": "🔴 Red",
        "Blue Line": "🔵 Blue",
        "Yellow Line": "🟡 Yellow",
        "Green Line": "🟢 Green",
        "Violet Line": "🟣 Violet",
        "Magenta Line": "🟤 Magenta",
        "Pink Line": "💗 Pink",
        "Orange Line": "🟠 Orange",
        "Gray Line": "⚫ Gray"
    }

    station_to_id = {}
    for lname, recs in lines.items():
        lid = insert_line(lname, line_colors.get(lname))
        for r in recs:
            s = r['Station']
            if s not in station_to_id:
                station_to_id[s] = insert_station(s)

    for lname, recs in lines.items():
        lid = insert_line(lname)
        for r in recs:
            sid = station_to_id[r['Station']]
            connected = r['Connected To']
            if connected:
                for nb in [n.strip() for n in connected.split(',') if n.strip()]:
                    nid = station_to_id.get(nb) or insert_station(nb)
                    station_to_id[nb] = nid
                    insert_edge(sid, nid, DEFAULT_TRAVEL_TIME, lid)
    return True, f"Imported {len(station_to_id)} stations, {len(lines)} lines."

# ---------- Dijkstra ----------
def dijkstra(adj, start, goal):
    if start == goal:
        return 0, [start], []
    dist = {n: inf for n in adj}
    dist[start] = 0
    prev = {}
    pq = [(0, start)]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist[u]:
            continue
        if u == goal:
            break
        for v, t, l in adj.get(u, []):
            nd = d + t
            if nd < dist.get(v, inf):
                dist[v] = nd
                prev[v] = (u, l, t)
                heapq.heappush(pq, (nd, v))
    if dist.get(goal, inf) == inf:
        return None, None, None
    path, edges = [], []
    cur = goal
    while cur != start:
        path.append(cur)
        pnode, lid, ttime = prev[cur]
        edges.append((pnode, cur, lid, ttime))
        cur = pnode
    path.append(start)
    path.reverse()
    edges.reverse()
    return dist[goal], path, edges

# ---------- GUI ----------
class MetroApp:
    def __init__(self, root):
        self.root = root
        self.root.title("🚇 Delhi Metro Route Finder")
        self.root.geometry("1000x700")
        self.root.configure(bg=APP_COLORS["bg_primary"])
        
        # Configure styles
        self.configure_styles()
        
        verify_or_rebuild_db()
        init_db()
        self.build_ui()
        self.load_stations()
        
        # Configure text widget tags for colors
        self.configure_text_tags()

    def configure_styles(self):
        """Configure ttk styles for the application"""
        style = ttk.Style()
        
        # Configure main styles
        style.configure("TFrame", background=APP_COLORS["bg_primary"])
        style.configure("TLabel", 
                       background=APP_COLORS["bg_primary"],
                       foreground=APP_COLORS["text_primary"],
                       font=("Arial", 10))
        
        style.configure("Header.TLabel",
                       background=APP_COLORS["header_bg"],
                       foreground=APP_COLORS["text_dark"],
                       font=("Arial", 18, "bold"),
                       padding=10)
        
        style.configure("TCombobox",
                       fieldbackground=APP_COLORS["bg_tertiary"],
                       background=APP_COLORS["bg_tertiary"],
                       foreground=APP_COLORS["text_dark"],
                       font=("Arial", 10))
        
        style.configure("TScrollbar",
                       background=APP_COLORS["accent_primary"],
                       troughcolor=APP_COLORS["bg_secondary"])

    def configure_text_tags(self):
        """Configure text tags for colored output"""
        self.output.config(state="normal")
        for line_name, color in LINE_COLORS.items():
            # Create tag for each line with background color
            self.output.tag_configure(f"bg_{line_name}", 
                                    background=color, 
                                    foreground="white",
                                    font=("Arial", 10, "bold"),
                                    relief="raised",
                                    borderwidth=1)
        self.output.config(state="disabled")

    def create_button(self, parent, text, command, bg_color=None, fg_color=None):
        """Create a custom button with visible text"""
        if bg_color is None:
            bg_color = APP_COLORS["button_bg"]
        if fg_color is None:
            fg_color = APP_COLORS["button_fg"]
            
        btn = tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg_color,
            fg=fg_color,
            font=("Arial", 10, "bold"),
            relief="raised",
            bd=2,
            padx=15,
            pady=8,
            cursor="hand2"
        )
        
        # Add hover effect
        def on_enter(e):
            btn['bg'] = APP_COLORS["button_hover"]
            
        def on_leave(e):
            btn['bg'] = bg_color
            
        btn.bind("<Enter>", on_enter)
        btn.bind("<Leave>", on_leave)
        
        return btn

    def build_ui(self):
        # Main container with gradient effect
        main_frame = ttk.Frame(self.root, style="TFrame", padding=15)
        main_frame.pack(fill="both", expand=True)

        # Header
        header_frame = ttk.Frame(main_frame, style="TFrame")
        header_frame.grid(row=0, column=0, columnspan=4, sticky="ew", pady=(0, 20))
        
        ttk.Label(header_frame, text="🚇 Delhi Metro Route Finder", style="Header.TLabel").pack(fill="x")

        # Input Section
        input_frame = ttk.Frame(main_frame, style="TFrame")
        input_frame.grid(row=1, column=0, columnspan=4, sticky="ew", pady=(0, 15))

        ttk.Label(input_frame, text="Origin Station:", font=("Arial", 11, "bold"), foreground=APP_COLORS["text_primary"]).grid(row=0, column=0, sticky="w", padx=(0, 10))
        self.origin = tk.StringVar()
        self.dest = tk.StringVar()
        
        self.origin_cb = ttk.Combobox(input_frame, textvariable=self.origin, width=35, font=("Arial", 10))
        self.origin_cb.grid(row=0, column=1, padx=(0, 20))
        
        ttk.Label(input_frame, text="Destination Station:", font=("Arial", 11, "bold"), foreground=APP_COLORS["text_primary"]).grid(row=0, column=2, sticky="w", padx=(0, 10))
        self.dest_cb = ttk.Combobox(input_frame, textvariable=self.dest, width=35, font=("Arial", 10))
        self.dest_cb.grid(row=0, column=3)

        # Buttons Section - Using regular tk.Button for better color control
        button_frame = ttk.Frame(main_frame, style="TFrame")
        button_frame.grid(row=2, column=0, columnspan=4, sticky="ew", pady=(0, 20))

        # Create buttons with custom colors
        self.find_route_btn = self.create_button(button_frame, "🔍 Find Route", self.find_route)
        self.find_route_btn.grid(row=0, column=0, padx=(0, 10))
        
        def swap_stations():
            o, d = self.origin.get(), self.dest.get()
            self.origin.set(d)
            self.dest.set(o)
        self.swap_btn = self.create_button(button_frame, "🔄 Swap Stations", swap_stations)
        self.swap_btn.grid(row=0, column=1, padx=(0, 10))

        self.import_btn = self.create_button(button_frame, "📁 Import CSV", self.import_csv)
        self.import_btn.grid(row=0, column=2, padx=(0, 10))

        self.rebuild_btn = self.create_button(button_frame, "🔄 Rebuild DB", self.rebuild_from_default, 
                                            bg_color=APP_COLORS["accent_tertiary"])
        self.rebuild_btn.grid(row=0, column=3, padx=(0, 10))

        # Results and Stations Section
        results_frame = ttk.Frame(main_frame, style="TFrame")
        results_frame.grid(row=3, column=0, columnspan=4, sticky="nsew")
        main_frame.rowconfigure(3, weight=1)
        main_frame.columnconfigure(0, weight=1)

        # Results Section
        results_left = ttk.Frame(results_frame, style="TFrame")
        results_left.grid(row=0, column=0, sticky="nsew", padx=(0, 15))
        results_frame.columnconfigure(0, weight=3)

        ttk.Label(results_left, text="📊 Route Results:", font=("Arial", 12, "bold"), foreground=APP_COLORS["text_primary"]).grid(row=0, column=0, sticky="w", pady=(0, 5))
        
        self.output = scrolledtext.ScrolledText(results_left, width=70, height=25, state="disabled", 
                                               wrap="word", font=("Arial", 10),
                                               bg=APP_COLORS["bg_tertiary"],
                                               fg=APP_COLORS["text_dark"],
                                               relief="solid",
                                               borderwidth=1,
                                               padx=10,
                                               pady=10)
        self.output.grid(row=1, column=0, sticky="nsew")
        results_left.rowconfigure(1, weight=1)

        # Stations List Section
        results_right = ttk.Frame(results_frame, style="TFrame")
        results_right.grid(row=0, column=1, sticky="ns")
        results_frame.columnconfigure(1, weight=1)

        ttk.Label(results_right, text="📋 Stations List:", font=("Arial", 12, "bold"), foreground=APP_COLORS["text_primary"]).grid(row=0, column=0, sticky="w", pady=(0, 5))
        
        listbox_frame = ttk.Frame(results_right, style="TFrame")
        listbox_frame.grid(row=1, column=0, sticky="ns")
        
        self.station_list = tk.Listbox(listbox_frame, width=35, height=25, 
                                      font=("Arial", 10),
                                      bg=APP_COLORS["bg_tertiary"],
                                      fg=APP_COLORS["text_dark"],
                                      selectbackground=APP_COLORS["accent_primary"],
                                      selectforeground=APP_COLORS["text_primary"],
                                      relief="solid",
                                      borderwidth=1)
        self.station_list.pack(side="left", fill="both", expand=True)
        
        listbox_scrollbar = ttk.Scrollbar(listbox_frame, orient="vertical", command=self.station_list.yview)
        listbox_scrollbar.pack(side="right", fill="y")
        self.station_list.config(yscrollcommand=listbox_scrollbar.set)

        # Status Bar
        self.status = tk.StringVar(value="✅ Ready - Select stations to find your route")
        status_bar = ttk.Label(self.root, textvariable=self.status, relief="sunken", anchor="w", 
                              background=APP_COLORS["accent_primary"],
                              foreground=APP_COLORS["text_primary"],
                              font=("Arial", 9),
                              padding=5)
        status_bar.pack(fill="x", side="bottom")

    def load_stations(self):
        conn = get_conn()
        c = conn.cursor()
        c.execute("SELECT name FROM stations ORDER BY name COLLATE NOCASE")
        stations = [r[0] for r in c.fetchall()]
        conn.close()
        self.origin_cb['values'] = stations
        self.dest_cb['values'] = stations
        self.station_list.delete(0, "end")
        for s in stations:
            self.station_list.insert("end", s)
        self.status.set(f"✅ Loaded {len(stations)} stations - Ready to find routes")

    def import_csv(self):
        path = filedialog.askopenfilename(
            title="Select CSV File", 
            filetypes=[("CSV Files", "*.csv"), ("All Files", "*.*")]
        )
        if not path:
            return
        ok, msg = build_db_from_csv(path)
        if ok:
            messagebox.showinfo("Success ✅", f"Database imported successfully!\n{msg}")
        else:
            messagebox.showerror("Error ❌", f"Failed to import CSV:\n{msg}")
        self.load_stations()

    def rebuild_from_default(self):
        p = get_csv_default_path()
        if not os.path.exists(p):
            messagebox.showerror("Missing File ❌", f"Default CSV file not found at:\n{p}")
            return
        ok, msg = build_db_from_csv(p)
        if ok:
            messagebox.showinfo("Database Rebuilt 🔄", f"Database has been rebuilt!\n{msg}")
        else:
            messagebox.showerror("Error ❌", f"Failed to rebuild database:\n{msg}")
        self.load_stations()

    def get_line_color_tag(self, line_name: str) -> str:
        """Get the appropriate color tag for a line"""
        clean_line_name = line_name.split(' ')[0] + " Line" if "Line" not in line_name else line_name
        return f"bg_{clean_line_name}" if clean_line_name in LINE_COLORS else "bg_Unknown"

    def find_route(self):
        o = self.origin.get().strip()
        d = self.dest.get().strip()
        if not o or not d:
            messagebox.showwarning("Missing Input ⚠️", "Please select both origin and destination stations.")
            return
        s_id, t_id = station_name_to_id(o), station_name_to_id(d)
        if not s_id or not t_id:
            messagebox.showerror("Error ❌", "One or both stations not found in database.")
            return
            
        self.status.set("🔍 Finding best route...")
        self.root.update()
        
        total, path, edges = dijkstra(load_graph(), s_id, t_id)
        if not path:
            messagebox.showinfo("No Route Found ❌", f"No route found between {o} and {d}.")
            self.status.set("❌ No route found between selected stations")
            return

        self.output.config(state="normal")
        self.output.delete("1.0", "end")
        
        # Header information with better formatting
        self.output.insert("end", "🚇 DELHI METRO ROUTE PLANNER\n\n", "header")
        self.output.insert("end", f"📍 From: {o}\n", "subheader")
        self.output.insert("end", f"🎯 To: {d}\n\n", "subheader")
        self.output.insert("end", f"⏱️  Total Journey Time: {total} minutes\n", "highlight")
        self.output.insert("end", f"🚉 Total Stations: {len(path)}\n\n", "highlight")
        
        self.output.insert("end", "🛣️  ROUTE DETAILS:\n", "section_header")
        self.output.insert("end", "―" * 50 + "\n\n", "divider")
        
        current_line = None
        transfers = 0
        segment_count = 0
        
        for i, (fr, to, lid, tt) in enumerate(edges):
            lname, lcolor = line_id_to_name_color(lid)
            a, b = station_id_to_name(fr), station_id_to_name(to)
            color_tag = self.get_line_color_tag(lname)
            
            if current_line != lname:
                if current_line:
                    transfers += 1
                    self.output.insert("end", "\n")
                
                segment_count += 1
                action = "🔄 Transfer to" if current_line else "🚆 Start with"
                self.output.insert("end", f"{action} ", "bold")
                self.output.insert("end", f" {lname} ", color_tag)
                self.output.insert("end", f"\n", "bold")
                self.output.insert("end", f"   📍 Board at: {a}\n", "normal")
                self.output.insert("end", f"   📍 Get off at: {b} ", "normal")
                self.output.insert("end", f"({tt} min)\n", "time")
                current_line = lname
            else:
                self.output.insert("end", f"   ➡️  Continue to: {b} ", "normal")
                self.output.insert("end", f"({tt} min)\n", "time")
        
        # Summary Section
        self.output.insert("end", "\n" + "―" * 50 + "\n", "divider")
        self.output.insert("end", "📊 JOURNEY SUMMARY:\n", "section_header")
        self.output.insert("end", f"• 🕒 Total Time: {total} minutes\n", "summary")
        self.output.insert("end", f"• 🚉 Stations Covered: {len(path)}\n", "summary")
        self.output.insert("end", f"• 🔄 Number of Transfers: {transfers}\n", "summary")
        self.output.insert("end", f"• 🛤️  Route Segments: {segment_count}\n\n", "summary")
        
        # Legend Section
        self.output.insert("end", "🎨 LINE COLORS LEGEND:\n", "section_header")
        unique_lines = set()
        for _, _, lid, _ in edges:
            lname, _ = line_id_to_name_color(lid)
            unique_lines.add(lname)
        
        for line in sorted(unique_lines):
            color_tag = self.get_line_color_tag(line)
            self.output.insert("end", "  • ", "normal")
            self.output.insert("end", f" {line} ", color_tag)
            self.output.insert("end", "\n", "normal")

        # Configure text styles
        self.output.tag_configure("header", font=("Arial", 14, "bold"), foreground=APP_COLORS["accent_primary"])
        self.output.tag_configure("subheader", font=("Arial", 12, "bold"), foreground=APP_COLORS["text_dark"])
        self.output.tag_configure("section_header", font=("Arial", 11, "bold"), foreground=APP_COLORS["accent_secondary"])
        self.output.tag_configure("highlight", font=("Arial", 11, "bold"), foreground=APP_COLORS["success"])
        self.output.tag_configure("bold", font=("Arial", 10, "bold"), foreground=APP_COLORS["text_dark"])
        self.output.tag_configure("normal", font=("Arial", 10), foreground=APP_COLORS["text_dark"])
        self.output.tag_configure("time", font=("Arial", 10, "italic"), foreground=APP_COLORS["warning"])
        self.output.tag_configure("summary", font=("Arial", 10), foreground=APP_COLORS["accent_primary"])
        self.output.tag_configure("divider", foreground=APP_COLORS["border"])
        
        self.output.config(state="disabled")
        self.status.set(f"✅ Route found! {total} min journey with {transfers} transfers")

# ---------- Main ----------
if __name__ == "__main__":
    root = tk.Tk()
    
    # Set window icon and position
    root.iconbitmap(default=None)  # You can add an icon file here if needed
    root.eval('tk::PlaceWindow . center')  # Center the window
    
    app = MetroApp(root)
    root.mainloop()