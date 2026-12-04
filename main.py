# Made by Araaf (Fixed & Cleaned - PySide6 Video_player Subprocess + Right-Click Delete)

import atexit
import base64
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog as sd, ttk
import uuid
import zipfile

from tkinterdnd2 import DND_FILES, TkinterDnD

BASE_DIR = Path(__file__).resolve().parent
TOOLS_DIR = BASE_DIR / "Tools"

TEMP_TRACKER = []
VIDEO_EXTENSIONS = {".mp4", ".avi", ".mkv", ".mov", ".wmv", ".flv", ".webm"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".ogg", ".flac", ".m4a", ".aac", ".wma", ".opus"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".ico"}


def cleanup_all_temps(*args):
    """Forcefully removes all tracked temp files and directories."""
    for path in TEMP_TRACKER:
        try:
            if os.path.exists(path):
                if os.path.isdir(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    os.remove(path)
        except OSError:
            pass
    if args:
        sys.exit(0)


atexit.register(cleanup_all_temps)
if sys.platform != "win32":
    signal.signal(signal.SIGTERM, cleanup_all_temps)
    signal.signal(signal.SIGHUP, cleanup_all_temps)
signal.signal(signal.SIGINT, cleanup_all_temps)


def ensure_binary(data):
    """Shields binary files from corruption and decodes base64 Vault entries when needed."""
    if not data:
        return b""
    if isinstance(data, str):
        data = data.encode("utf-8", errors="ignore")

    binary_headers = (
        b"ftyp",
        b"\xff\xd8",
        b"\x89PNG",
        b"GIF8",
        b"BM",
        b"PK",
        b"\x00\x00\x00",
        b"\x1aE\xdf\xa3",
        b"ID3",
    )
    if any(data.startswith(h) for h in binary_headers):
        return data

    try:
        candidate = data.strip().strip(b'"').strip(b"'")
        return base64.b64decode(candidate, validate=True)
    except Exception:
        return data


def smart_decode(file_path):
    """Safely reads a file as raw binary without modification."""
    try:
        with open(file_path, "rb") as f:
            return f.read()
    except Exception as e:
        print(f"Read Error: {e}")
        return b""


def get_temp_path(ext):
    """Generates a tracked temporary file path."""
    if ext and not ext.startswith("."):
        ext = f".{ext}"
    temp_file = os.path.join(tempfile.gettempdir(), f"{uuid.uuid4()}{ext}")
    TEMP_TRACKER.append(temp_file)
    return temp_file


def show_themed_error(parent, title, message):
    """Displays a cyberpunk-themed error overlay."""
    err_win = tk.Toplevel(parent)
    err_win.overrideredirect(True)
    err_win.attributes("-topmost", True)
    err_win.configure(bg="#0a0a0a", highlightbackground="#00FF41", highlightthickness=2)
    parent.update_idletasks()
    x = max(0, parent.winfo_x() + parent.winfo_width() // 2 - 150)
    y = max(0, parent.winfo_y() + parent.winfo_height() // 2 - 75)
    err_win.geometry(f"300x150+{x}+{y}")

    tk.Label(
        err_win,
        text=f" ⚠ {title} ",
        bg="#00FF41",
        fg="#000000",
        font=("Consolas", 10, "bold"),
    ).pack(fill="x")
    tk.Label(
        err_win,
        text=message,
        bg="#0a0a0a",
        fg="#00FF41",
        font=("Consolas", 10),
        wraplength=250,
        pady=20,
    ).pack()

    btn = tk.Label(
        err_win,
        text="[ DISMISS ]",
        bg="#0a0a0a",
        fg="#00FF41",
        font=("Consolas", 10, "bold"),
        cursor="hand2",
    )
    btn.pack(pady=5)
    btn.bind("<Button-1>", lambda e: err_win.destroy())


class ThemedProperties(tk.Toplevel):
    def __init__(self, parent, title, stats_dict):
        super().__init__(parent)
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg="#000000", highlightthickness=0)
        w, h = 420, 320
        px, py = parent.winfo_x(), parent.winfo_y()
        self.geometry(f"{w}x{h}+{px + 50}+{py + 50}")
        self._drag_data = {"x": 0, "y": 0}

        header = tk.Frame(self, bg="#0a0a0a", height=35)
        header.pack(fill="x", side="top")
        header.pack_propagate(False)

        self.exit_btn = tk.Label(
            header,
            text="✕",
            bg="#0a0a0a",
            fg="#ff4141",
            font=("Consolas", 12, "bold"),
            cursor="hand2",
            width=4,
        )
        self.exit_btn.pack(side="right", fill="y")
        self.exit_btn.bind("<Button-1>", lambda e: self.destroy())

        title_lbl = tk.Label(
            header,
            text=f" 📂 PROPERTIES {title.upper()}",
            bg="#0a0a0a",
            fg="#00FF41",
            font=("Consolas", 10, "bold"),
        )
        title_lbl.pack(side="left", padx=10)

        for widget in (header, title_lbl):
            widget.bind("<ButtonPress-1>", self.start_move)
            widget.bind("<B1-Motion>", self.do_move)

        content = tk.Frame(self, bg="#000000", padx=20, pady=20)
        content.pack(fill="both", expand=True)
        for key, value in stats_dict.items():
            row = tk.Frame(content, bg="#000000")
            row.pack(fill="x", pady=2)
            tk.Label(
                row,
                text=f"> {str(key).ljust(12)}:",
                bg="#000000",
                fg="#00FF41",
                font=("Consolas", 10),
            ).pack(side="left")
            tk.Label(
                row,
                text=str(value),
                bg="#000000",
                fg="#00FF41",
                font=("Consolas", 10, "bold"),
            ).pack(side="left", padx=10)

        self.grab_set()

    def start_move(self, event):
        self._drag_data["x"] = event.x
        self._drag_data["y"] = event.y

    def do_move(self, event):
        deltax = event.x - self._drag_data["x"]
        deltay = event.y - self._drag_data["y"]
        x = self.winfo_x() + deltax
        y = self.winfo_y() + deltay
        self.geometry(f"+{x}+{y}")


class VaultResizer:
    def __init__(self, target_window, color="#00FF41"):
        self.target = target_window
        self.grip = tk.Label(
            self.target,
            text="◢",
            bg="#000000",
            fg=color,
            font=("Consolas", 10),
            cursor="size_nw_se",
        )
        self.grip.place(relx=1.0, rely=1.0, anchor="se")
        self.grip.bind("<Button-1>", self.start_resize)
        self.grip.bind("<B1-Motion>", self.do_resize)

    def start_resize(self, event):
        self.start_w = self.target.winfo_width()
        self.start_h = self.target.winfo_height()
        self.start_x = event.x_root
        self.start_y = event.y_root

    def do_resize(self, event):
        new_w = max(300, self.start_w + (event.x_root - self.start_x))
        new_h = max(200, self.start_h + (event.y_root - self.start_y))
        self.target.geometry(f"{new_w}x{new_h}")
        self.target.update_idletasks()


class VaultBrowser:
    def __init__(self, vault_path=None, raw_data=None):
        self.root = TkinterDnD.Tk()
        self.root.title("Universal Vault Archive Manager")
        self.root.geometry("850x500")
        self.root.configure(bg="#000000")

        self.current_dir = ""
        self.vault_path = vault_path
        self.raw = raw_data
        self.active_procs = {}
        self.clipboard = None
        self._drag_x = 0
        self._drag_y = 0

        # entries[rel_path] = {"is_dir": bool, "data": bytes}
        self.entries = {}
        if self.vault_path and os.path.exists(self.vault_path):
            self.load_zip_archive(self.vault_path)
        elif self.raw:
            self.entries["raw_input.bin"] = {
                "is_dir": False,
                "data": ensure_binary(self.raw),
            }

        self.header = tk.Frame(self.root, bg="#0a0a0a", height=32)
        self.header.pack(side="top", fill="x")
        self.header.pack_propagate(False)

        self.title_label = tk.Label(
            self.header,
            text=" 📂 Universal Vault Archive Manager",
            bg="#0a0a0a",
            fg="#00FF41",
            font=("Consolas", 10),
        )
        self.title_label.pack(side="left", padx=10)

        exit_btn = tk.Label(
            self.header,
            text="✕",
            bg="#0a0a0a",
            fg="#ff4141",
            font=("Consolas", 12, "bold"),
            cursor="hand2",
        )
        exit_btn.pack(side="right", padx=10)
        exit_btn.bind("<Button-1>", lambda e: self.root.destroy())

        self.help_btn = tk.Button(
            self.header,
            text=" [?] HELP ",
            command=self.show_help,
            bg="#000000",
            fg="#aaaaaa",
            font=("Consolas", 9, "bold"),
            activebackground="#00FF41",
            activeforeground="#000000",
            bd=1,
            relief="flat",
        )
        self.help_btn.pack(side="right", padx=10, pady=4)

        for widget in (self.header, self.title_label):
            widget.bind("<ButtonPress-1>", self.start_move)
            widget.bind("<B1-Motion>", self.do_move)

        self.root.bind("<F11>", self.toggle_fullscreen)
        self.root.bind("<Escape>", lambda e: self.root.attributes("-fullscreen", False))
        self.root.drop_target_register(DND_FILES)
        self.root.dnd_bind("<<Drop>>", self.drop_to_open)

        self.setup_ui()
        VaultResizer(self.root)
        self.pulse_state = 0
        self.system_pulse()
        self.refresh_view()

    def start_move(self, event):
        self._drag_x = event.x
        self._drag_y = event.y

    def do_move(self, event):
        deltax = event.x - self._drag_x
        deltay = event.y - self._drag_y
        new_x = self.root.winfo_x() + deltax
        new_y = self.root.winfo_y() + deltay
        self.root.geometry(f"+{new_x}+{new_y}")

    def toggle_fullscreen(self, event=None):
        current = bool(self.root.attributes("-fullscreen"))
        self.root.attributes("-fullscreen", not current)

    def system_pulse(self):
        states = ["[ SYSTEM ACTIVE ]", "[ VAULT READY ]", "[ MONITORING ]"]
        if hasattr(self, "status_label") and self.status_label.winfo_exists():
            self.status_label.config(text=states[self.pulse_state % len(states)])
            self.pulse_state += 1
            self.root.after(2000, self.system_pulse)

    def setup_ui(self):
        bg_main = "#000000"
        bg_header = "#0a0a0a"
        fg_neon = "#00FF41"
        accent_blue = "#003366"

        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Treeview",
            background=bg_main,
            foreground=fg_neon,
            fieldbackground=bg_main,
            rowheight=25,
            borderwidth=0,
            font=("Consolas", 10),
        )
        style.configure(
            "Treeview.Heading",
            background=bg_header,
            foreground="#888888",
            relief="flat",
            font=("Consolas", 10, "bold"),
        )
        style.map("Treeview", background=[("selected", accent_blue)])

        toolbar = tk.Frame(self.root, bg=bg_header, bd=0)
        toolbar.pack(side="top", fill="x")

        btn_params = {
            "bg": "#111111",
            "fg": "#aaaaaa",
            "activebackground": fg_neon,
            "activeforeground": "black",
            "relief": "flat",
            "padx": 12,
            "pady": 5,
            "font": ("Consolas", 9, "bold"),
        }
        tk.Button(toolbar, text="OPEN VAULT", **btn_params, command=self.open_vault_dialog).pack(
            side="left", padx=1
        )
        tk.Button(toolbar, text="SAVE VAULT", **btn_params, command=self.save_vault_dialog).pack(
            side="left", padx=1
        )
        tk.Button(toolbar, text="SELECT ALL", **btn_params, command=self.toggle_all).pack(
            side="left", padx=1
        )
        tk.Button(toolbar, text="EXTRACT", **btn_params, command=self.extract_selected).pack(
            side="left", padx=1
        )
        tk.Button(toolbar, text="UP", **btn_params, command=lambda: self.navigate_to("..")).pack(
            side="left", padx=1
        )

        self.status_label = tk.Label(
            toolbar,
            text="[ SYSTEM ACTIVE ]",
            bg=bg_header,
            fg=fg_neon,
            font=("Consolas", 9),
        )
        self.status_label.pack(side="right", padx=10)

        self.address_frame = tk.Frame(self.root, bg="#000000", pady=4)
        self.address_frame.pack(side="top", fill="x")
        self.address_var = tk.StringVar(value="Vault:/")
        self.address_bar = tk.Entry(
            self.address_frame,
            textvariable=self.address_var,
            bg="#0a0a0a",
            fg="#00FF41",
            insertbackground="#00FF41",
            relief="flat",
            font=("Consolas", 10),
        )
        self.address_bar.pack(side="left", fill="x", expand=True, padx=5)
        self.address_bar.bind("<Return>", lambda e: self.navigate_to(self.address_var.get()))

        self.tree = ttk.Treeview(
            self.root,
            columns=("size", "packed", "type"),
            show="tree headings",
            selectmode="extended",
        )
        self.tree.heading("#0", text="NAME", anchor="w")
        self.tree.heading("size", text="SIZE", anchor="e")
        self.tree.heading("packed", text="PACKED", anchor="e")
        self.tree.heading("type", text="TYPE", anchor="w")
        self.tree.column("#0", width=380)
        self.tree.column("size", width=100, anchor="e")
        self.tree.column("packed", width=100, anchor="e")
        self.tree.column("type", width=150)
        self.tree.pack(fill="both", expand=True)

        self.tree.bind("<Double-1>", lambda e: self.run_selected_ctx())
        self.tree.bind("<Button-3>", self.show_context_menu)

        self.context_menu = tk.Menu(
            self.root,
            tearoff=0,
            bg=bg_header,
            fg=fg_neon,
            activebackground=fg_neon,
            activeforeground="black",
            font=("Consolas", 10),
        )
        self.context_menu.add_command(label=" RUN / OPEN", command=self.run_selected_ctx)
        self.context_menu.add_command(label=" IMPORT FILE...", command=self.import_external_file)
        self.context_menu.add_command(label=" REFRESH VIEW", command=self.refresh_view)
        self.context_menu.add_separator()

        self.new_submenu = tk.Menu(
            self.context_menu,
            tearoff=0,
            bg=bg_header,
            fg=fg_neon,
            activebackground=fg_neon,
            activeforeground="black",
            font=("Consolas", 10),
        )
        self.new_submenu.add_command(label="Folder", command=self.add_folder)
        self.new_submenu.add_command(
            label="Text Document (.txt)", command=lambda: self.create_new_doc(".txt")
        )
        self.context_menu.add_cascade(label="> NEW", menu=self.new_submenu)
        self.context_menu.add_separator()

        self.org_submenu = tk.Menu(
            self.context_menu,
            tearoff=0,
            bg="#0a0a0a",
            fg="#00FF41",
            activebackground="#00FF41",
            activeforeground="#000000",
            font=("Consolas", 9),
        )
        self.org_submenu.add_command(label=" COPY DATA", command=lambda: self.copy_entry(move=False))
        self.org_submenu.add_command(label=" CUT DATA", command=lambda: self.copy_entry(move=True))
        self.org_submenu.add_command(label=" PASTE DATA", command=self.paste_entry)
        self.context_menu.add_cascade(label="> MANAGE DATA", menu=self.org_submenu)

        self.encoding_menu = tk.Menu(
            self.context_menu,
            tearoff=0,
            bg="#0a0a0a",
            fg="#00FF41",
            activebackground="#00FF41",
            activeforeground="#000000",
            font=("Consolas", 9),
        )
        self.encoding_menu.add_command(
            label=" Base64 ENCODE", command=self.base64_encode_entry
        )
        self.encoding_menu.add_command(
            label=" Base64 DECODE", command=self.base64_decode_entry
        )
        self.context_menu.add_cascade(label="> ENCODING", menu=self.encoding_menu)
        self.context_menu.add_separator()
        self.context_menu.add_command(label=" DELETE", command=self.delete_selected)
        self.context_menu.add_separator()
        self.context_menu.add_command(label=" PROPERTIES", command=self.show_properties)

    def show_context_menu(self, event):
        row = self.tree.identify_row(event.y)
        if row and row not in self.tree.selection():
            self.tree.selection_set(row)
        self.context_menu.post(event.x_root, event.y_root)

    def _rel_path(self, name: str) -> str:
        return f"{self.current_dir}/{name}".strip("/")

    def load_zip_archive(self, path: str):
        self.entries.clear()
        with zipfile.ZipFile(path, "r") as zf:
            for info in zf.infolist():
                clean_name = info.filename.strip("/")
                if not clean_name:
                    continue
                if info.is_dir():
                    self.entries[clean_name] = {"is_dir": True, "data": b""}
                else:
                    self.entries[clean_name] = {"is_dir": False, "data": zf.read(info.filename)}
        self.vault_path = path
        self.current_dir = ""

    def save_zip_archive(self, path: str):
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for rel_path, meta in sorted(self.entries.items()):
                if meta["is_dir"]:
                    zf.writestr(rel_path.rstrip("/") + "/", b"")
                else:
                    zf.writestr(rel_path, meta["data"])
        self.vault_path = path

    def open_vault_dialog(self):
        path = filedialog.askopenfilename(
            title="Open Vault Archive",
            filetypes=[("Vault / ZIP Archives", "*.zip *.vault *.axv"), ("All Files", "*.*")],
        )
        if path:
            try:
                self.load_zip_archive(path)
                self.refresh_view()
            except Exception as e:
                show_themed_error(self.root, "OPEN ERROR", str(e))

    def save_vault_dialog(self):
        path = filedialog.asksaveasfilename(
            title="Save Vault Archive",
            defaultextension=".zip",
            filetypes=[("ZIP Archive", "*.zip"), ("Vault Archive", "*.vault"), ("All Files", "*.*")],
        )
        if path:
            try:
                self.save_zip_archive(path)
                messagebox.showinfo("Saved", f"Vault saved to:\n{path}")
            except Exception as e:
                show_themed_error(self.root, "SAVE ERROR", str(e))

    def drop_to_open(self, event):
        paths = self.root.tk.splitlist(event.data)
        for p in paths:
            p = p.strip("{}")
            if not os.path.exists(p):
                continue
            if zipfile.is_zipfile(p):
                self.load_zip_archive(p)
            elif os.path.isfile(p):
                rel = self._rel_path(os.path.basename(p))
                self.entries[rel] = {"is_dir": False, "data": smart_decode(p)}
        self.refresh_view()

    def navigate_to(self, target: str):
        target = target.replace("Vault:", "").strip()
        if target in ("", "/"):
            self.current_dir = ""
        elif target == "..":
            if self.current_dir:
                parts = self.current_dir.split("/")
                self.current_dir = "/".join(parts[:-1])
        else:
            candidate = target.strip("/")
            if candidate in self.entries and self.entries[candidate]["is_dir"]:
                self.current_dir = candidate
            else:
                rel = self._rel_path(candidate)
                if rel in self.entries and self.entries[rel]["is_dir"]:
                    self.current_dir = rel
        self.refresh_view()

    def refresh_view(self):
        for item in self.tree.get_children():
            self.tree.delete(item)

        prefix = f"{self.current_dir}/" if self.current_dir else ""
        shown_dirs = set()
        shown_files = []

        for rel_path, meta in sorted(self.entries.items()):
            if prefix and not rel_path.startswith(prefix):
                continue
            remainder = rel_path[len(prefix) :]
            if not remainder:
                continue
            if "/" in remainder:
                top_dir = remainder.split("/", 1)[0]
                if top_dir not in shown_dirs:
                    shown_dirs.add(top_dir)
                    self.tree.insert(
                        "",
                        "end",
                        iid=self._rel_path(top_dir),
                        text=f"📁 {top_dir}",
                        values=("—", "—", "Folder"),
                    )
            else:
                if meta["is_dir"]:
                    if remainder not in shown_dirs:
                        shown_dirs.add(remainder)
                        self.tree.insert(
                            "",
                            "end",
                            iid=rel_path,
                            text=f"📁 {remainder}",
                            values=("—", "—", "Folder"),
                        )
                else:
                    shown_files.append((rel_path, remainder, meta["data"]))

        for rel_path, name, data in shown_files:
            ext = os.path.splitext(name)[1].lower() or "File"
            size_kb = f"{len(data) / 1024:.1f} KB"
            self.tree.insert(
                "",
                "end",
                iid=rel_path,
                text=f"📄 {name}",
                values=(size_kb, size_kb, ext),
            )

        self.address_var.set(
            f"Vault:/{self.current_dir}".rstrip("/") + ("/" if not self.current_dir else "")
        )

    def toggle_all(self):
        all_ids = self.tree.get_children()
        if len(self.tree.selection()) == len(all_ids):
            self.tree.selection_remove(all_ids)
        else:
            self.tree.selection_set(all_ids)

    def run_selected_ctx(self):
        sel = self.tree.selection()
        if not sel:
            return
        rel_path = sel[0]
        meta = self.entries.get(rel_path)
        if not meta:
            return
        if meta["is_dir"]:
            self.current_dir = rel_path
            self.refresh_view()
            return

        ext = os.path.splitext(rel_path)[1].lower()
        temp_path = get_temp_path(ext or ".bin")
        with open(temp_path, "wb") as f:
            f.write(ensure_binary(meta["data"]))

        if ext in VIDEO_EXTENSIONS:
            proc = subprocess.Popen([sys.executable, str(TOOLS_DIR / "Video_player.py"), temp_path])
            self.active_procs[temp_path] = proc
            TEMP_TRACKER.append(temp_path)
            return

        if ext in AUDIO_EXTENSIONS:
            proc = subprocess.Popen([sys.executable, str(TOOLS_DIR / "Audio_player.py"), temp_path])
            self.active_procs[temp_path] = proc
            TEMP_TRACKER.append(temp_path)
            return

        if ext in IMAGE_EXTENSIONS:
            proc = subprocess.Popen([sys.executable, str(TOOLS_DIR / "Picture_viewer.py"), temp_path])
            self.active_procs[temp_path] = proc
            TEMP_TRACKER.append(temp_path)
            return

        try:
            if sys.platform == "win32":
                os.startfile(temp_path)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", temp_path])
            else:
                subprocess.Popen(["xdg-open", temp_path])
        except Exception as e:
            show_themed_error(self.root, "OPEN FAILED", str(e))

    def import_external_file(self):
        paths = filedialog.askopenfilenames(title="Import Files into Vault")
        for p in paths:
            if os.path.isfile(p):
                rel = self._rel_path(os.path.basename(p))
                self.entries[rel] = {"is_dir": False, "data": smart_decode(p)}
        self.refresh_view()

    def add_folder(self):
        name = sd.askstring("New Folder", "Enter folder name:", parent=self.root)
        if name:
            rel = self._rel_path(name.strip("/"))
            self.entries[rel] = {"is_dir": True, "data": b""}
            self.refresh_view()

    def create_new_doc(self, ext: str):
        name = sd.askstring("New Document", f"Enter file name ({ext}):", parent=self.root)
        if not name:
            return
        if not name.endswith(ext):
            name += ext
        content = sd.askstring("Document Content", "Initial text:", parent=self.root) or ""
        rel = self._rel_path(name)
        self.entries[rel] = {"is_dir": False, "data": content.encode("utf-8")}
        self.refresh_view()

    def copy_entry(self, move: bool = False):
        sel = self.tree.selection()
        if not sel:
            return
        rel_path = sel[0]
        meta = self.entries.get(rel_path)
        if not meta:
            return
        self.clipboard = {
            "source": rel_path,
            "name": os.path.basename(rel_path),
            "meta": {"is_dir": meta["is_dir"], "data": bytes(meta["data"])},
            "move": move,
        }

    def paste_entry(self):
        if not self.clipboard:
            return
        dest = self._rel_path(self.clipboard["name"])
        self.entries[dest] = {
            "is_dir": self.clipboard["meta"]["is_dir"],
            "data": bytes(self.clipboard["meta"]["data"]),
        }
        if self.clipboard["move"] and self.clipboard["source"] != dest:
            self.entries.pop(self.clipboard["source"], None)
            self.clipboard["move"] = False
        self.refresh_view()

    def delete_selected(self):
        sel = self.tree.selection()
        if not sel:
            return
        for rel_path in sel:
            self.entries.pop(rel_path, None)
            prefix = f"{rel_path.rstrip('/')}/"
            for child_key in [k for k in self.entries if k.startswith(prefix)]:
                self.entries.pop(child_key, None)
        self.refresh_view()

    def extract_selected(self):
        sel = self.tree.selection()
        if not sel:
            return
        out_dir = filedialog.askdirectory(title="Extract To Folder")
        if not out_dir:
            return
        for rel_path in sel:
            meta = self.entries.get(rel_path)
            if not meta or meta["is_dir"]:
                continue
            target = os.path.join(out_dir, os.path.basename(rel_path))
            with open(target, "wb") as f:
                f.write(ensure_binary(meta["data"]))
        messagebox.showinfo("Extracted", f"Extracted {len(sel)} item(s) to:\n{out_dir}")

    def base64_encode_entry(self):
        sel = self.tree.selection()
        if not sel:
            return
        for rel_path in sel:
            meta = self.entries.get(rel_path)
            if meta and not meta["is_dir"]:
                meta["data"] = base64.b64encode(meta["data"])
        self.refresh_view()

    def base64_decode_entry(self):
        sel = self.tree.selection()
        if not sel:
            return
        for rel_path in sel:
            meta = self.entries.get(rel_path)
            if meta and not meta["is_dir"]:
                try:
                    meta["data"] = base64.b64decode(meta["data"].strip(), validate=True)
                except Exception as e:
                    show_themed_error(self.root, "DECODE ERROR", str(e))
        self.refresh_view()

    def show_properties(self):
        sel = self.tree.selection()
        target = sel[0] if sel else (self.current_dir or "Vault:/")
        meta = self.entries.get(target)
        stats = {
            "Path": target,
            "Type": "Folder" if (not meta or meta["is_dir"]) else "File",
            "Size": "—" if (not meta or meta["is_dir"]) else f"{len(meta['data'])} bytes",
            "Vault File": self.vault_path or "Unsaved Memory",
        }
        ThemedProperties(self.root, os.path.basename(target) or "ROOT", stats)

    def show_help(self):
        messagebox.showinfo(
            "Universal Vault Help",
            "• Double-click folders to enter, pictures to view, audio or video files to play, or files to open.\n"
            "• Drag & drop files or ZIP archives onto the window.\n"
            "• Right-click items for New, Manage Data, Encoding, Delete, and Properties.\n"
            "• Press F11 for fullscreen.",
        )

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    app = VaultBrowser()
    app.run()