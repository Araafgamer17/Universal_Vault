# Made by Araaf

import atexit
import os
from pathlib import Path
import runpy
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog as sd, ttk
import uuid
import zipfile

from tkinterdnd2 import DND_FILES, TkinterDnD

BASE_DIR = Path(__file__).resolve().parent
TOOLS_DIR = BASE_DIR / "Tools"
TOOL_MODULES = {
    "terminal": ("Tools.Terminal", "Terminal.py"),
    "ide": ("Tools.IDE", "IDE.py"),
    "paint": ("Tools.Paint", "Paint.py"),
    "audio_player": ("Tools.Audio_player", "Audio_player.py"),
    "picture_viewer": ("Tools.Picture_viewer", "Picture_viewer.py"),
    "text_editor": ("Tools.Text_editor", "Text_editor.py"),
    "video_player": ("Tools.Video_player", "Video_player.py"),
}

TEMP_TRACKER = []
VIDEO_EXTENSIONS = {".mp4", ".avi", ".mkv", ".mov", ".wmv", ".flv", ".webm"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".ogg", ".flac", ".m4a", ".aac", ".wma", ".opus"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".ico"}
VAULT_ROOT_IID = "__universal_vault_root__"
TEXT_EXTENSIONS = {
    ".txt", ".md", ".py", ".pyi", ".pyw", ".json", ".csv", ".log", ".xml",
    ".html", ".htm", ".css", ".js", ".jsx", ".ts", ".tsx", ".yaml", ".yml",
    ".ini", ".toml", ".rst", ".sql", ".sh", ".bat", ".ps1", ".c", ".h",
    ".cpp", ".java", ".cs", ".go", ".rs", ".php", ".rb", ".swift", ".kt",
    ".kts",
}
CODE_EXTENSIONS = {
    ".py", ".pyi", ".pyw", ".js", ".jsx", ".ts", ".tsx", ".html", ".htm",
    ".css", ".json", ".yaml", ".yml", ".toml", ".sql", ".sh", ".bat",
    ".ps1", ".c", ".h", ".cpp", ".java", ".cs", ".go", ".rs", ".php",
    ".rb", ".swift", ".kt", ".kts",
}


def tool_command(tool_name: str, *args: str) -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--vault-tool", tool_name, *args]
    script_name = TOOL_MODULES[tool_name][1]
    return [sys.executable, str(TOOLS_DIR / script_name), *args]


def run_bundled_tool() -> bool:
    if len(sys.argv) < 2 or sys.argv[1] != "--vault-tool":
        return False
    if len(sys.argv) < 3 or sys.argv[2] not in TOOL_MODULES:
        raise SystemExit("Missing or unknown bundled tool name.")

    module_name = TOOL_MODULES[sys.argv[2]][0]
    sys.argv = [sys.argv[0], *sys.argv[3:]]
    runpy.run_module(module_name, run_name="__main__")
    return True


def _remove_readonly_and_retry(function, path, error):
    if not isinstance(error, PermissionError):
        raise error
    try:
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
        function(path)
    except OSError as retry_error:
        raise retry_error from error


def cleanup_all_temps(*args):
    """Forcefully removes all tracked temp files and directories."""
    for path in TEMP_TRACKER:
        try:
            if os.path.exists(path):
                if os.path.isdir(path):
                    shutil.rmtree(path, onexc=_remove_readonly_and_retry)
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
    """Return file data as bytes without interpreting or transforming its contents."""
    if not data:
        return b""
    if isinstance(data, str):
        return data.encode("utf-8")
    return bytes(data)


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


def terminal_path(root: Path, relative_path: str) -> Path:
    parts = relative_path.split("/")
    if (
        not relative_path
        or relative_path.startswith("/")
        or "\\" in relative_path
        or any(part in ("", ".", "..") or ":" in part for part in parts)
    ):
        raise ValueError(f"Unsafe vault path cannot be opened in a terminal: {relative_path}")
    target = root.joinpath(*parts)
    try:
        target.resolve().relative_to(root.resolve())
    except ValueError as error:
        raise ValueError(
            f"Vault path resolves outside the terminal folder: {relative_path}"
        ) from error
    return target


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
        self.root.protocol("WM_DELETE_WINDOW", self.request_close)
        self.root.title("Universal Vault File Explorer")
        self.root.geometry("850x500")
        self.root.configure(bg="#000000")

        self.current_dir = ""
        self.view_mode = "vault" if vault_path or raw_data else "filesystem"
        self.current_fs_path = None
        self.vault_path = vault_path
        self.raw = raw_data
        self.active_procs = {}
        self.editor_sessions = {}
        self._editor_poll_scheduled = False
        self.image_edit_sessions = {}
        self._image_edit_poll_scheduled = False
        self.terminal_sessions = {}
        self.ide_sessions = {}
        self._terminal_poll_scheduled = False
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
            text=" 📂 Universal Vault File Explorer",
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
        exit_btn.bind("<Button-1>", lambda e: self.request_close())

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
        tk.Button(toolbar, text="OPEN IDE", **btn_params, command=self.open_ide).pack(
            side="left", padx=1
        )
        tk.Button(
            toolbar,
            text="THIS PC",
            **btn_params,
            command=lambda: self.navigate_to("This PC"),
        ).pack(side="left", padx=1)
        tk.Button(toolbar, text="SELECT ALL", **btn_params, command=self.toggle_all).pack(
            side="left", padx=1
        )
        self.extract_button = tk.Button(
            toolbar,
            text="EXTRACT",
            **btn_params,
            command=self.extract_selected,
        )
        self.extract_button.pack(side="left", padx=1)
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
        self.address_bar.bind("<Return>", self.submit_address)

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
        self.tree.column("size", width=100, anchor="e")
        self.tree.column("packed", width=100, anchor="e")
        self.tree.column("type", width=150, anchor="w")
        self.tree.column("#0", width=380)
        self.tree.column("size", width=100, anchor="e")
        self.tree.column("packed", width=100, anchor="e")
        self.tree.column("type", width=150)
        self.tree.pack(fill="both", expand=True)

        self.tree.bind("<Double-1>", lambda e: self.run_selected_ctx())
        self.tree.bind("<Button-3>", self.show_context_menu)

        self.context_actions = {}
        self.context_menu = tk.Menu(
            self.root,
            tearoff=0,
            bg=bg_header,
            fg=fg_neon,
            activebackground=fg_neon,
            activeforeground="black",
            font=("Consolas", 10),
        )
        self.context_menu.add_command(label=" OPEN", command=self.run_selected_ctx)
        self.context_actions["open"] = self.context_menu.index("end")
        self.context_menu.add_command(
            label=" EDIT WITH PAINT", command=self.edit_selected_image
        )
        self.context_actions["edit_paint"] = self.context_menu.index("end")
        self.context_menu.add_command(
            label=" OPEN WITH IDE", command=self.open_selected_with_ide
        )
        self.context_actions["open_ide"] = self.context_menu.index("end")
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
        self.new_submenu.add_command(label="New folder...", command=self.add_folder)
        self.new_submenu.add_command(
            label="Create Photo...", command=self.create_new_photo
        )
        self.new_submenu.add_command(
            label="New text document...", command=lambda: self.create_new_doc(".txt")
        )
        self.context_menu.add_cascade(label="NEW", menu=self.new_submenu)
        self.context_actions["new"] = self.context_menu.index("end")
        self.context_menu.add_command(
            label=" IMPORT FILE...", command=self.import_external_file
        )
        self.context_actions["import"] = self.context_menu.index("end")
        self.context_menu.add_command(label=" REFRESH", command=self.refresh_view)
        self.context_actions["refresh"] = self.context_menu.index("end")
        self.context_menu.add_command(
            label=" RENAME...", command=self.rename_selected
        )
        self.context_actions["rename"] = self.context_menu.index("end")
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
        self.clipboard_actions = {}
        self.org_submenu.add_command(
            label="COPY", command=lambda: self.copy_entry(move=False)
        )
        self.clipboard_actions["copy"] = self.org_submenu.index("end")
        self.org_submenu.add_command(
            label="CUT", command=lambda: self.copy_entry(move=True)
        )
        self.clipboard_actions["cut"] = self.org_submenu.index("end")
        self.org_submenu.add_command(label="PASTE", command=self.paste_entry)
        self.clipboard_actions["paste"] = self.org_submenu.index("end")
        self.context_menu.add_cascade(label="MANAGE DATA", menu=self.org_submenu)
        self.context_actions["manage"] = self.context_menu.index("end")
        self.context_menu.add_separator()
        self.context_menu.add_command(label=" EXTRACT SELECTED", command=self.extract_selected)
        self.context_actions["extract"] = self.context_menu.index("end")
        self.context_menu.add_command(label=" DELETE SELECTED", command=self.delete_selected)
        self.context_actions["delete"] = self.context_menu.index("end")
        self.context_menu.add_separator()
        self.context_menu.add_command(label=" PROPERTIES", command=self.show_properties)
        self.context_actions["properties"] = self.context_menu.index("end")

    def show_context_menu(self, event):
        row = self.tree.identify_row(event.y)
        selection = self.tree.selection()
        if row and row not in selection:
            if selection:
                self.tree.selection_remove(*selection)
            self.tree.selection_set(row)
        elif not row:
            self.tree.selection_remove(*self.tree.selection())
        self._update_context_menu()
        self.context_menu.post(event.x_root, event.y_root)

    def _selected_meta(self, path=None):
        if path is None:
            selection = self.tree.selection()
            if len(selection) != 1:
                return None
            path = selection[0]
        if self.view_mode == "vault":
            return self.entries.get(path)
        if path == VAULT_ROOT_IID:
            return {"is_dir": True, "is_vault_root": True}
        try:
            item_path = Path(path)
            info = item_path.stat()
        except OSError:
            return None
        return {
            "is_dir": item_path.is_dir(),
            "path": item_path,
            "size": info.st_size,
            "modified": info.st_mtime,
        }

    def _context_directory(self):
        if self.view_mode == "filesystem":
            selection = self.tree.selection()
            if len(selection) == 1:
                selected = selection[0]
                if selected == VAULT_ROOT_IID:
                    return None
                metadata = self._selected_meta(selected)
                if metadata and metadata["is_dir"]:
                    return Path(selected)
            return self.current_fs_path
        selection = self.tree.selection()
        if len(selection) == 1:
            meta = self.entries.get(selection[0])
            if meta and meta["is_dir"]:
                return selection[0]
        return self.current_dir

    def _update_context_menu(self):
        selection = self.tree.selection()
        selected_meta = self._selected_meta() if len(selection) == 1 else None
        open_label = " OPEN"
        if selected_meta:
            if selected_meta.get("is_vault_root"):
                open_label = " OPEN VAULT"
            elif selected_meta["is_dir"]:
                open_label = " OPEN FOLDER"
            else:
                ext = os.path.splitext(selection[0])[1].lower()
                if ext in TEXT_EXTENSIONS:
                    open_label = " EDIT TEXT"
                elif ext in VIDEO_EXTENSIONS or ext in AUDIO_EXTENSIONS:
                    open_label = " PLAY MEDIA"
                elif ext in IMAGE_EXTENSIONS:
                    open_label = " VIEW IMAGE"
                else:
                    open_label = " OPEN FILE"
        elif len(selection) > 1:
            open_label = " OPEN (SELECT ONE)"

        self.context_menu.entryconfigure(
            self.context_actions["open"],
            label=open_label,
            state="normal" if len(selection) == 1 else "disabled",
        )
        can_edit_paint = bool(
            selected_meta
            and not selected_meta["is_dir"]
            and os.path.splitext(selection[0])[1].lower() in IMAGE_EXTENSIONS
            and not selected_meta.get("is_vault_root")
        )
        self.context_menu.entryconfigure(
            self.context_actions["edit_paint"],
            state="normal" if can_edit_paint else "disabled",
        )
        can_open_ide = bool(
            selected_meta
            and not selected_meta["is_dir"]
            and not selected_meta.get("is_vault_root")
            and os.path.splitext(selection[0])[1].lower() in CODE_EXTENSIONS
            and not (self.terminal_sessions or self.ide_sessions)
        )
        self.context_menu.entryconfigure(
            self.context_actions["open_ide"],
            state="normal" if can_open_ide else "disabled",
        )
        can_rename = bool(
            selected_meta
            and not selected_meta.get("is_vault_root")
            and not (
                self.view_mode == "filesystem"
                and Path(selection[0]).parent == Path(selection[0])
            )
            and not (self.terminal_sessions or self.ide_sessions)
        )
        self.context_menu.entryconfigure(
            self.context_actions["rename"],
            state="normal" if can_rename else "disabled",
        )
        self.context_menu.entryconfigure(
            self.context_actions["extract"],
            state=(
                "normal"
                if self.view_mode == "vault" and any(
                    path in self.entries and not self.entries[path]["is_dir"]
                    for path in selection
                )
                else "disabled"
            ),
        )
        self.context_menu.entryconfigure(
            self.context_actions["delete"],
            state=(
                "normal"
                if selection
                and all(
                    (meta := self._selected_meta(path)) is not None
                    and not meta.get("is_vault_root")
                    and not (
                        self.view_mode == "filesystem"
                        and Path(path).parent == Path(path)
                    )
                    for path in selection
                )
                else "disabled"
            ),
        )
        self.context_menu.entryconfigure(
            self.context_actions["properties"],
            state="normal" if len(selection) <= 1 else "disabled",
        )

        can_copy = bool(
            len(selection) == 1
            and selected_meta is not None
            and not selected_meta.get("is_vault_root")
            and not (
                self.view_mode == "filesystem"
                and Path(selection[0]).parent == Path(selection[0])
            )
        )
        destination = self._context_directory()
        can_paste = bool(
            self.clipboard
            and destination is not None
            and self.clipboard.get("mode") == self.view_mode
        )
        if can_paste and self.view_mode == "vault":
            paste_path = f"{destination}/{self.clipboard['name']}".strip("/")
            source = self.clipboard["source"]
            if paste_path == source:
                can_paste = False
            elif self.clipboard["meta"]["is_dir"]:
                source_prefix = source.rstrip("/") + "/"
                can_paste = not paste_path.startswith(source_prefix)
        elif can_paste:
            source_path = Path(self.clipboard["source"])
            paste_path = destination / self.clipboard["name"]
            can_paste = paste_path != source_path
            if self.clipboard["meta"]["is_dir"]:
                try:
                    paste_path.relative_to(source_path)
                except ValueError:
                    pass
                else:
                    can_paste = False
        self.org_submenu.entryconfigure(
            self.clipboard_actions["copy"],
            state="normal" if can_copy else "disabled",
        )
        self.org_submenu.entryconfigure(
            self.clipboard_actions["cut"],
            state="normal" if can_copy else "disabled",
        )
        self.org_submenu.entryconfigure(
            self.clipboard_actions["paste"],
            state="normal" if can_paste else "disabled",
        )
        self.context_menu.entryconfigure(
            self.context_actions["manage"],
            state="normal" if can_copy or self.clipboard else "disabled",
        )
        can_create = destination is not None
        self.context_menu.entryconfigure(
            self.context_actions["new"],
            state="normal" if can_create else "disabled",
        )
        self.context_menu.entryconfigure(
            self.context_actions["import"],
            state="normal" if can_create else "disabled",
        )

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
        self.view_mode = "vault"
        self.current_fs_path = None

    def save_zip_archive(self, path: str):
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for rel_path, meta in sorted(self.entries.items()):
                if meta["is_dir"]:
                    zf.writestr(rel_path.rstrip("/") + "/", b"")
                else:
                    zf.writestr(rel_path, meta["data"])
        self.vault_path = path

    def open_vault_dialog(self):
        if self._vault_image_sessions_open():
            show_themed_error(
                self.root,
                "PAINT STILL OPEN",
                "Close Paint before switching to another vault.",
            )
            return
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
        if self._vault_image_sessions_open():
            show_themed_error(
                self.root,
                "PAINT STILL OPEN",
                "Close Paint so its image changes can be saved into the vault first.",
            )
            return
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
                if self._vault_image_sessions_open():
                    show_themed_error(
                        self.root,
                        "PAINT STILL OPEN",
                        "Close Paint before switching to another vault.",
                    )
                    continue
                self.load_zip_archive(p)
            elif os.path.isfile(p):
                if self.view_mode == "filesystem":
                    if self.current_fs_path is None:
                        show_themed_error(
                            self.root,
                            "CHOOSE A FOLDER",
                            "Open a folder before dropping files into the computer view.",
                        )
                        continue
                    try:
                        shutil.copy2(p, self.current_fs_path / os.path.basename(p))
                    except OSError as error:
                        show_themed_error(self.root, "IMPORT FAILED", str(error))
                else:
                    rel = self._rel_path(os.path.basename(p))
                    self.entries[rel] = {"is_dir": False, "data": smart_decode(p)}
        self.refresh_view()

    def navigate_to(self, target: str):
        target = target.strip()
        if target.casefold() == "this pc":
            self.view_mode = "filesystem"
            self.current_fs_path = None
            self.refresh_view()
            return
        if target.casefold().startswith("vault:"):
            self.view_mode = "vault"
            self.current_fs_path = None
            self.current_dir = target[len("Vault:"):].strip("/\\")
            self.refresh_view()
            return

        if os.name == "nt" and len(target) == 2 and target[1] == ":":
            target += "\\"
        absolute_path = Path(target)
        if absolute_path.is_absolute():
            try:
                if absolute_path.is_dir():
                    self.view_mode = "filesystem"
                    self.current_fs_path = absolute_path.resolve(strict=True)
                    self.refresh_view()
                else:
                    show_themed_error(
                        self.root,
                        "LOCATION NOT FOUND",
                        f"Folder not found:\n{absolute_path}",
                    )
            except OSError as error:
                show_themed_error(self.root, "LOCATION ERROR", str(error))
            return

        if self.view_mode == "filesystem":
            if target in ("", "/"):
                self.current_fs_path = None
            elif target == "..":
                if self.current_fs_path is not None:
                    parent = self.current_fs_path.parent
                    self.current_fs_path = (
                        None if parent == self.current_fs_path else parent
                    )
            else:
                candidate = Path(target)
                if self.current_fs_path is not None:
                    candidate = self.current_fs_path / candidate
                try:
                    if candidate.is_dir():
                        self.current_fs_path = candidate.resolve(strict=True)
                    else:
                        show_themed_error(
                            self.root,
                            "LOCATION NOT FOUND",
                            f"Folder not found:\n{candidate}",
                        )
                        return
                except OSError as error:
                    show_themed_error(self.root, "LOCATION ERROR", str(error))
                    return
            self.refresh_view()
            return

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

    def submit_address(self, event=None):
        target = self.address_var.get().strip()
        if target.casefold() == "cmd":
            self.open_terminal()
        else:
            self.navigate_to(target)
        return "break"

    def request_close(self):
        if self.terminal_sessions or self.ide_sessions or self.image_edit_sessions:
            messagebox.showwarning(
                "Workspace Still Open",
                "Close open editors, terminal sessions, and IDE workspaces before closing.",
                parent=self.root,
            )
            return
        self.root.destroy()

    def _create_terminal_workspace(self):
        work_dir = Path(tempfile.mkdtemp(prefix="universal-vault-terminal-"))
        TEMP_TRACKER.append(str(work_dir))
        try:
            for rel_path, meta in self.entries.items():
                target = terminal_path(work_dir, rel_path)
                if meta["is_dir"]:
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(bytes(meta["data"]))
        except (OSError, ValueError):
            shutil.rmtree(work_dir, onexc=_remove_readonly_and_retry)
            TEMP_TRACKER.remove(str(work_dir))
            raise
        return work_dir

    def open_terminal(self):
        if self.view_mode == "filesystem":
            working_dir = self.current_fs_path or Path.home()
            try:
                subprocess.Popen(
                    tool_command("terminal", str(working_dir)),
                    cwd=str(working_dir),
                )
            except OSError as error:
                show_themed_error(self.root, "TERMINAL FAILED", str(error))
            return

        if self.terminal_sessions or self.ide_sessions:
            show_themed_error(
                self.root,
                "WORKSPACE OPEN",
                "Close the current terminal or IDE before opening another workspace.",
            )
            return

        try:
            work_dir = self._create_terminal_workspace()
            working_dir = terminal_path(work_dir, self.current_dir) if self.current_dir else work_dir
            working_dir.mkdir(parents=True, exist_ok=True)
            process = subprocess.Popen(
                tool_command(
                    "terminal",
                    str(working_dir),
                    str(work_dir),
                    self.current_dir.replace("/", "\\") or "Vault",
                ),
                cwd=str(working_dir),
            )
        except (OSError, ValueError) as error:
            if "work_dir" in locals() and str(work_dir) in TEMP_TRACKER:
                shutil.rmtree(work_dir, onexc=_remove_readonly_and_retry)
                TEMP_TRACKER.remove(str(work_dir))
            show_themed_error(self.root, "TERMINAL FAILED", str(error))
            return

        self.terminal_sessions[process.pid] = {
            "process": process,
            "work_dir": work_dir,
        }
        self._schedule_terminal_poll()

    def open_selected_with_ide(self):
        selection = self.tree.selection()
        if len(selection) != 1:
            return

        if self.view_mode == "filesystem":
            path = Path(selection[0])
            if (
                not path.is_file()
                or path.suffix.lower() not in CODE_EXTENSIONS
            ):
                return
            try:
                subprocess.Popen(
                    tool_command("ide", str(path.parent), str(path)),
                    cwd=str(path.parent),
                )
            except OSError as error:
                show_themed_error(self.root, "IDE FAILED", str(error))
            return

        rel_path = selection[0]
        meta = self.entries.get(rel_path)
        if (
            not meta
            or meta["is_dir"]
            or os.path.splitext(rel_path)[1].lower() not in CODE_EXTENSIONS
        ):
            return
        if self.terminal_sessions or self.ide_sessions:
            show_themed_error(
                self.root,
                "WORKSPACE OPEN",
                "Close the current terminal or IDE before opening another workspace.",
            )
            return

        work_dir = None
        try:
            work_dir = self._create_terminal_workspace()
            ide_file = terminal_path(work_dir, rel_path)
            process = subprocess.Popen(
                tool_command("ide", str(work_dir), str(ide_file)),
                cwd=str(work_dir),
            )
        except (OSError, ValueError) as error:
            if work_dir is not None and str(work_dir) in TEMP_TRACKER:
                shutil.rmtree(work_dir, onexc=_remove_readonly_and_retry)
                TEMP_TRACKER.remove(str(work_dir))
            show_themed_error(self.root, "IDE FAILED", str(error))
            return

        self.ide_sessions[process.pid] = {
            "process": process,
            "work_dir": work_dir,
        }
        self._schedule_terminal_poll()

    def open_ide(self):
        working_directory = str(
            (self.current_fs_path or Path.home())
            if self.view_mode == "filesystem"
            else Path.cwd()
        )
        try:
            subprocess.Popen(
                tool_command("ide", working_directory),
                cwd=working_directory,
            )
        except OSError as error:
            show_themed_error(self.root, "IDE FAILED", str(error))

    def _schedule_terminal_poll(self):
        if not self._terminal_poll_scheduled:
            self._terminal_poll_scheduled = True
            self.root.after(500, self._poll_terminal_sessions)

    def _sync_terminal_workspace(self, work_dir: Path):
        if not work_dir.is_dir():
            raise FileNotFoundError(f"Terminal folder no longer exists: {work_dir}")

        updated_entries = {}

        def raise_walk_error(error):
            raise error

        for current_path, directories, filenames in os.walk(
            work_dir, topdown=True, followlinks=False, onerror=raise_walk_error
        ):
            current = Path(current_path)
            directories.sort()
            filenames.sort()

            for name in list(directories):
                directory_path = current / name
                if directory_path.is_symlink():
                    raise ValueError(f"Cannot sync symbolic link: {directory_path}")
                relative_path = directory_path.relative_to(work_dir).as_posix()
                terminal_path(work_dir, relative_path)
                updated_entries[relative_path] = {
                    "is_dir": True,
                    "data": b"",
                }

            for name in filenames:
                file_path = current / name
                if file_path.is_symlink():
                    raise ValueError(f"Cannot sync symbolic link: {file_path}")
                relative_path = file_path.relative_to(work_dir).as_posix()
                terminal_path(work_dir, relative_path)
                updated_entries[relative_path] = {
                    "is_dir": False,
                    "data": file_path.read_bytes(),
                }

        self.entries.clear()
        self.entries.update(updated_entries)
        self.refresh_view()

    def _poll_terminal_sessions(self):
        self._terminal_poll_scheduled = False
        self._poll_workspace_sessions(self.terminal_sessions, "TERMINAL")
        self._poll_workspace_sessions(self.ide_sessions, "IDE")
        if self.terminal_sessions or self.ide_sessions:
            self._schedule_terminal_poll()

    def _poll_workspace_sessions(self, sessions, name):
        for process_id, session in list(sessions.items()):
            process = session["process"]
            return_code = process.poll()
            if return_code is None:
                continue

            sessions.pop(process_id, None)
            work_dir = session["work_dir"]
            try:
                self._sync_terminal_workspace(work_dir)
            except (OSError, ValueError) as error:
                if str(work_dir) in TEMP_TRACKER:
                    TEMP_TRACKER.remove(str(work_dir))
                show_themed_error(
                    self.root,
                    f"{name} SYNC ERROR",
                    f"{error}\nRecovery copy kept at:\n{work_dir}",
                )
                continue

            if return_code:
                show_themed_error(
                    self.root,
                    f"{name} EXITED",
                    f"The {name.lower()} exited with code {return_code}.",
                )
            try:
                shutil.rmtree(work_dir, onexc=_remove_readonly_and_retry)
            except OSError as error:
                show_themed_error(self.root, "TEMP CLEANUP ERROR", str(error))
            else:
                if str(work_dir) in TEMP_TRACKER:
                    TEMP_TRACKER.remove(str(work_dir))

    def refresh_view(self):
        for item in self.tree.get_children():
            self.tree.delete(item)

        self.extract_button.config(
            state="normal" if self.view_mode == "vault" else "disabled"
        )
        if self.view_mode == "filesystem":
            self._refresh_filesystem_view()
            return

        self.tree.heading("size", text="SIZE", anchor="e")
        self.tree.heading("packed", text="PACKED", anchor="e")
        self.tree.heading("type", text="TYPE", anchor="w")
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
        self.status_label.config(text="[ VAULT READY ]")

    def _filesystem_roots(self):
        if os.name == "nt":
            return [
                Path(f"{letter}:\\")
                for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                if os.path.exists(f"{letter}:\\")
            ]
        return [Path("/")]

    def _refresh_filesystem_view(self):
        self.tree.heading("size", text="DATE MODIFIED", anchor="w")
        self.tree.heading("packed", text="TYPE", anchor="w")
        self.tree.heading("type", text="SIZE", anchor="e")
        self.tree.column("size", width=150, anchor="w")
        self.tree.column("packed", width=140, anchor="w")
        self.tree.column("type", width=100, anchor="e")

        if self.current_fs_path is None:
            roots = self._filesystem_roots()
            for drive in roots:
                drive_text = f"{drive.drive} ({drive})" if os.name == "nt" else str(drive)
                self.tree.insert(
                    "",
                    "end",
                    iid=str(drive),
                    text=f"💽 {drive_text}",
                    values=("", "Drive", ""),
                )
            self.tree.insert(
                "",
                "end",
                iid=VAULT_ROOT_IID,
                text="📦 Vault:/",
                values=("", "Universal Vault", ""),
            )
            self.address_var.set("This PC")
            self.status_label.config(text=f"[ {len(roots)} DRIVE(S) ]")
            return

        self.address_var.set(str(self.current_fs_path))
        try:
            children = list(self.current_fs_path.iterdir())
        except OSError as error:
            show_themed_error(self.root, "FOLDER ERROR", str(error))
            self.status_label.config(text="[ ACCESS ERROR ]")
            return

        rows = []
        failures = []
        for path in children:
            try:
                metadata = path.stat()
                is_dir = path.is_dir()
            except OSError as error:
                failures.append(f"{path.name}: {error}")
                continue
            modified = time.strftime(
                "%m/%d/%Y %I:%M %p",
                time.localtime(metadata.st_mtime),
            )
            extension = path.suffix.lower()
            item_type = "File folder" if is_dir else (
                f"{extension[1:].upper()} File" if extension else "File"
            )
            size = "" if is_dir else f"{metadata.st_size / 1024:.1f} KB"
            rows.append((is_dir, path, modified, item_type, size))

        for is_dir, path, modified, item_type, size in sorted(
            rows,
            key=lambda row: (not row[0], row[1].name.casefold()),
        ):
            self.tree.insert(
                "",
                "end",
                iid=str(path),
                text=f"{'📁' if is_dir else '📄'} {path.name}",
                values=(modified, item_type, size),
            )

        self.status_label.config(text=f"[ {len(rows)} ITEM(S) ]")
        if failures:
            show_themed_error(
                self.root,
                "ITEM ACCESS ERROR",
                "\n".join(failures[:5]),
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
        if self.view_mode == "filesystem":
            selected = sel[0]
            if selected == VAULT_ROOT_IID:
                self.view_mode = "vault"
                self.current_dir = ""
                self.current_fs_path = None
                self.refresh_view()
                return
            path = Path(selected)
            try:
                if path.is_dir():
                    self.current_fs_path = path.resolve(strict=True)
                    self.refresh_view()
                    return
            except OSError as error:
                show_themed_error(self.root, "LOCATION ERROR", str(error))
                return
            self.open_local_file(path)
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
        if ext in TEXT_EXTENSIONS:
            self.edit_text_entry(rel_path)
            return

        temp_path = get_temp_path(ext or ".bin")
        with open(temp_path, "wb") as f:
            f.write(ensure_binary(meta["data"]))

        if ext in VIDEO_EXTENSIONS:
            proc = subprocess.Popen(tool_command("video_player", temp_path))
            self.active_procs[temp_path] = proc
            TEMP_TRACKER.append(temp_path)
            return

        if ext in AUDIO_EXTENSIONS:
            proc = subprocess.Popen(tool_command("audio_player", temp_path))
            self.active_procs[temp_path] = proc
            TEMP_TRACKER.append(temp_path)
            return

        if ext in IMAGE_EXTENSIONS:
            proc = subprocess.Popen(tool_command("picture_viewer", temp_path))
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

    def open_local_file(self, path):
        try:
            path = Path(path).resolve(strict=True)
            extension = path.suffix.lower()
            if extension in TEXT_EXTENSIONS:
                command = tool_command("text_editor", str(path))
            elif extension in VIDEO_EXTENSIONS:
                command = tool_command("video_player", str(path))
            elif extension in AUDIO_EXTENSIONS:
                command = tool_command("audio_player", str(path))
            elif extension in IMAGE_EXTENSIONS:
                command = tool_command("picture_viewer", str(path))
            else:
                if os.name == "nt":
                    os.startfile(str(path))
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", str(path)], cwd=str(path.parent))
                else:
                    subprocess.Popen(["xdg-open", str(path)], cwd=str(path.parent))
                return
            subprocess.Popen(command, cwd=str(path.parent))
        except OSError as error:
            show_themed_error(self.root, "OPEN FAILED", str(error))

    def edit_selected_image(self):
        selection = self.tree.selection()
        if len(selection) != 1:
            return
        path = selection[0]
        meta = self._selected_meta(path)
        if not meta or meta["is_dir"] or os.path.splitext(path)[1].lower() not in IMAGE_EXTENSIONS:
            return
        if self.view_mode == "filesystem":
            self._start_local_image_editor(Path(path))
        else:
            self._start_vault_image_editor(path)

    def _start_local_image_editor(self, path):
        try:
            process = subprocess.Popen(
                tool_command("paint", "--edit-image", str(path.resolve())),
                cwd=str(path.parent),
            )
        except OSError as error:
            show_themed_error(self.root, "PAINT FAILED", str(error))
            return
        session_id = f"local:{process.pid}"
        self.image_edit_sessions[session_id] = {
            "process": process,
            "local_path": path,
        }
        self._schedule_image_edit_poll()

    def _start_vault_image_editor(self, rel_path, temp_path=None):
        meta = self.entries.get(rel_path)
        if not meta or meta["is_dir"]:
            return
        if temp_path is None:
            temp_path = get_temp_path(Path(rel_path).suffix or ".png")
        try:
            if not Path(temp_path).exists():
                Path(temp_path).write_bytes(ensure_binary(meta["data"]))
            process = subprocess.Popen(
                tool_command("paint", "--edit-image", temp_path),
                cwd=str(Path(temp_path).parent),
            )
        except OSError as error:
            try:
                os.remove(temp_path)
            except FileNotFoundError:
                pass
            except OSError as cleanup_error:
                show_themed_error(self.root, "TEMP CLEANUP ERROR", str(cleanup_error))
            show_themed_error(self.root, "PAINT FAILED", str(error))
            return

        self.image_edit_sessions[temp_path] = {
            "process": process,
            "rel_path": rel_path,
        }
        TEMP_TRACKER.append(temp_path)
        self._schedule_image_edit_poll()

    def _schedule_image_edit_poll(self):
        if not self._image_edit_poll_scheduled:
            self._image_edit_poll_scheduled = True
            self.root.after(500, self._poll_image_edit_sessions)

    def _vault_image_sessions_open(self):
        return any(
            "rel_path" in session
            for session in self.image_edit_sessions.values()
        )

    def _poll_image_edit_sessions(self):
        self._image_edit_poll_scheduled = False
        for temp_path, session in list(self.image_edit_sessions.items()):
            process = session["process"]
            if process.poll() is None:
                continue
            self.image_edit_sessions.pop(temp_path, None)
            if process.returncode:
                show_themed_error(
                    self.root,
                    "PAINT EXITED",
                    f"Paint exited with code {process.returncode}.",
                )
            if "local_path" in session:
                if self.view_mode == "filesystem":
                    self.refresh_view()
                continue
            try:
                updated_data = Path(temp_path).read_bytes()
            except OSError as error:
                show_themed_error(self.root, "IMAGE READ ERROR", str(error))
            else:
                meta = self.entries.get(session["rel_path"])
                if meta and not meta["is_dir"]:
                    meta["data"] = updated_data
                    if self.view_mode == "vault":
                        self.refresh_view()
            try:
                os.remove(temp_path)
                if temp_path in TEMP_TRACKER:
                    TEMP_TRACKER.remove(temp_path)
            except FileNotFoundError:
                pass
            except OSError as error:
                show_themed_error(self.root, "TEMP CLEANUP ERROR", str(error))
        if self.image_edit_sessions:
            self._schedule_image_edit_poll()

    def edit_selected_text(self):
        selection = self.tree.selection()
        if not selection:
            return
        rel_path = selection[0]
        if os.path.splitext(rel_path)[1].lower() not in TEXT_EXTENSIONS:
            show_themed_error(
                self.root, "NOT A TEXT FILE", "Select a supported text file to edit."
            )
            return
        self.edit_text_entry(rel_path)

    def edit_text_entry(self, rel_path: str):
        meta = self.entries.get(rel_path)
        if not meta or meta["is_dir"]:
            return

        temp_path = get_temp_path(os.path.splitext(rel_path)[1] or ".txt")
        try:
            with open(temp_path, "wb") as file:
                file.write(meta["data"])
            process = subprocess.Popen(
                tool_command("text_editor", temp_path)
            )
        except OSError as error:
            show_themed_error(self.root, "EDITOR FAILED", str(error))
            return

        self.active_procs[temp_path] = process
        self.editor_sessions[temp_path] = rel_path
        self._schedule_editor_poll()

    def _schedule_editor_poll(self):
        if not self._editor_poll_scheduled:
            self._editor_poll_scheduled = True
            self.root.after(500, self._poll_editor_sessions)

    def _poll_editor_sessions(self):
        self._editor_poll_scheduled = False
        for temp_path, rel_path in list(self.editor_sessions.items()):
            process = self.active_procs.get(temp_path)
            if process is None:
                self.editor_sessions.pop(temp_path, None)
                show_themed_error(
                    self.root, "EDITOR ERROR", "The text editor process could not be found."
                )
                continue
            if process.poll() is None:
                continue

            self.editor_sessions.pop(temp_path, None)
            self.active_procs.pop(temp_path, None)
            if process.returncode:
                show_themed_error(
                    self.root,
                    "EDITOR EXITED",
                    f"The text editor exited with code {process.returncode}.",
                )
            try:
                with open(temp_path, "rb") as file:
                    updated_data = file.read()
            except OSError as error:
                show_themed_error(self.root, "EDITOR READ ERROR", str(error))
            else:
                meta = self.entries.get(rel_path)
                if meta and not meta["is_dir"]:
                    meta["data"] = updated_data
                    self.refresh_view()

            try:
                os.remove(temp_path)
                if temp_path in TEMP_TRACKER:
                    TEMP_TRACKER.remove(temp_path)
            except FileNotFoundError:
                pass
            except OSError as error:
                show_themed_error(self.root, "TEMP FILE CLEANUP ERROR", str(error))

        if self.editor_sessions:
            self._schedule_editor_poll()

    def import_external_file(self):
        destination = self._context_directory()
        if self.view_mode == "filesystem" and destination is None:
            show_themed_error(
                self.root,
                "CHOOSE A FOLDER",
                "Open a folder before copying files into it.",
            )
            return
        title = (
            "Copy Files into Folder"
            if self.view_mode == "filesystem"
            else "Import Files into Vault"
        )
        paths = filedialog.askopenfilenames(title=title)
        for p in paths:
            if os.path.isfile(p):
                if self.view_mode == "filesystem":
                    target = destination / os.path.basename(p)
                    if target.exists():
                        show_themed_error(
                            self.root,
                            "ITEM EXISTS",
                            f"An item already exists:\n{target}",
                        )
                        continue
                    try:
                        shutil.copy2(p, target)
                    except OSError as error:
                        show_themed_error(self.root, "COPY FAILED", str(error))
                else:
                    rel = self._rel_path(os.path.basename(p))
                    self.entries[rel] = {"is_dir": False, "data": smart_decode(p)}
        self.refresh_view()

    def add_folder(self):
        name = sd.askstring("New Folder", "Enter folder name:", parent=self.root)
        if not name:
            return
        if not self._valid_item_name(name):
            show_themed_error(self.root, "INVALID NAME", "Enter a valid folder name.")
            return
        if self.view_mode == "filesystem":
            destination = self._context_directory()
            if destination is None:
                return
            target = destination / name
            try:
                target.mkdir()
            except OSError as error:
                show_themed_error(self.root, "CREATE FOLDER FAILED", str(error))
        else:
            rel = f"{self._context_directory()}/{name.strip('/')}".strip("/")
            self.entries[rel] = {"is_dir": True, "data": b""}
        self.refresh_view()

    def create_new_photo(self):
        destination = self._context_directory()
        if destination is None:
            return
        name = sd.askstring(
            "Create Photo",
            "Image file name:",
            initialvalue="New Photo.png",
            parent=self.root,
        )
        if not name:
            return
        name = name.strip()
        if not name.lower().endswith(".png"):
            name += ".png"
        if not self._valid_item_name(name):
            show_themed_error(
                self.root,
                "INVALID NAME",
                "Enter a file name without path separators or reserved characters.",
            )
            return

        if self.view_mode == "filesystem":
            target = destination / name
            if target.exists():
                show_themed_error(
                    self.root,
                    "ITEM EXISTS",
                    f"An item already exists:\n{target}",
                )
                return
            try:
                self._create_blank_png(target)
            except OSError as error:
                show_themed_error(self.root, "CREATE PHOTO FAILED", str(error))
                return
            self.refresh_view()
            self._start_local_image_editor(target)
            return

        rel_path = f"{destination}/{name}".strip("/")
        if rel_path in self.entries:
            show_themed_error(
                self.root,
                "ITEM EXISTS",
                f"An item already exists:\n{rel_path}",
            )
            return
        temp_path = get_temp_path(".png")
        try:
            self._create_blank_png(Path(temp_path))
            self.entries[rel_path] = {
                "is_dir": False,
                "data": Path(temp_path).read_bytes(),
            }
        except OSError as error:
            try:
                os.remove(temp_path)
            except FileNotFoundError:
                pass
            except OSError as cleanup_error:
                show_themed_error(self.root, "TEMP CLEANUP ERROR", str(cleanup_error))
            show_themed_error(self.root, "CREATE PHOTO FAILED", str(error))
            return
        self.refresh_view()
        self._start_vault_image_editor(rel_path, temp_path=temp_path)

    @staticmethod
    def _create_blank_png(path):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QImage

        image = QImage(512, 512, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        if not image.save(str(path), "PNG"):
            raise OSError(f"Could not create image file: {path}")

    @staticmethod
    def _valid_item_name(name):
        return bool(
            name
            and name not in {".", ".."}
            and not any(character in name for character in '<>:"/\\|?*')
            and not any(ord(character) < 32 for character in name)
        )

    def create_new_doc(self, ext: str):
        name = sd.askstring("New Document", f"Enter file name ({ext}):", parent=self.root)
        if not name:
            return
        if not name.lower().endswith(ext.lower()):
            name += ext
        if not self._valid_item_name(name):
            show_themed_error(self.root, "INVALID NAME", "Enter a valid file name.")
            return
        if self.view_mode == "filesystem":
            destination = self._context_directory()
            if destination is None:
                return
            path = destination / name
            try:
                path.touch(exist_ok=False)
            except OSError as error:
                show_themed_error(self.root, "CREATE FILE FAILED", str(error))
                return
            self.refresh_view()
            self.open_local_file(path)
            return
        rel = f"{self._context_directory()}/{name}".strip("/")
        self.entries[rel] = {"is_dir": False, "data": b""}
        self.refresh_view()
        self.edit_text_entry(rel)

    def copy_entry(self, move: bool = False):
        sel = self.tree.selection()
        if not sel:
            return
        if self.view_mode == "filesystem":
            path = sel[0]
            meta = self._selected_meta(path)
            if not meta or meta.get("is_vault_root") or Path(path).parent == Path(path):
                return
            self.clipboard = {
                "mode": "filesystem",
                "source": str(Path(path).resolve()),
                "name": Path(path).name,
                "meta": {"is_dir": meta["is_dir"]},
                "move": move,
            }
            return

        rel_path = sel[0]
        meta = self.entries.get(rel_path)
        if not meta:
            return
        prefix = f"{rel_path.rstrip('/')}/"
        copied_entries = {
            path: {"is_dir": entry["is_dir"], "data": bytes(entry["data"])}
            for path, entry in self.entries.items()
            if path == rel_path or path.startswith(prefix)
        }
        self.clipboard = {
            "mode": "vault",
            "source": rel_path,
            "name": os.path.basename(rel_path),
            "meta": {"is_dir": meta["is_dir"], "data": bytes(meta["data"])},
            "items": copied_entries,
            "move": move,
        }

    def paste_entry(self):
        if not self.clipboard:
            return
        dest_dir = self._context_directory()
        if dest_dir is None or self.clipboard.get("mode") != self.view_mode:
            return
        if self.view_mode == "filesystem":
            source = Path(self.clipboard["source"])
            destination = dest_dir / self.clipboard["name"]
            if destination == source:
                return
            if self.clipboard["meta"]["is_dir"]:
                try:
                    destination.relative_to(source)
                except ValueError:
                    pass
                else:
                    return
            if destination.exists():
                show_themed_error(
                    self.root,
                    "ITEM EXISTS",
                    f"An item already exists:\n{destination}",
                )
                return
            try:
                if self.clipboard["move"]:
                    shutil.move(str(source), str(destination))
                elif self.clipboard["meta"]["is_dir"]:
                    shutil.copytree(source, destination)
                else:
                    shutil.copy2(source, destination)
            except OSError as error:
                show_themed_error(self.root, "PASTE FAILED", str(error))
                return
            if self.clipboard["move"]:
                self.clipboard = None
            self.refresh_view()
            return

        dest = f"{dest_dir}/{self.clipboard['name']}".strip("/")
        source = self.clipboard["source"]
        if dest == source or (
            self.clipboard["meta"]["is_dir"]
            and dest.startswith(f"{source.rstrip('/')}/")
        ):
            return

        source_prefix = source.rstrip("/")
        targets = {}
        for path, meta in self.clipboard["items"].items():
            relative_path = path[len(source_prefix):].lstrip("/")
            target = f"{dest}/{relative_path}".rstrip("/") if relative_path else dest
            targets[target] = {"is_dir": meta["is_dir"], "data": bytes(meta["data"])}

        collisions = [path for path in targets if path in self.entries]
        if collisions and not messagebox.askyesno(
            "Replace Items",
            f"Replace {len(collisions)} existing item(s)?",
            parent=self.root,
        ):
            return

        self.entries.update(targets)
        if self.clipboard["move"]:
            for path in self.clipboard["items"]:
                self.entries.pop(path, None)
            self.clipboard["move"] = False
        self.refresh_view()

    def delete_selected(self):
        sel = self.tree.selection()
        if not sel:
            return
        if self.view_mode == "vault" and self._vault_image_sessions_open():
            show_themed_error(
                self.root,
                "PAINT STILL OPEN",
                "Close Paint before deleting vault items.",
            )
            return
        if self.view_mode == "filesystem":
            deletable = [
                Path(path)
                for path in sel
                if path != VAULT_ROOT_IID
                and Path(path).parent != Path(path)
            ]
            if not deletable:
                return
            if not messagebox.askyesno(
                "Permanently Delete",
                f"Permanently delete {len(deletable)} selected item(s)?",
                parent=self.root,
            ):
                return
            for path in deletable:
                try:
                    if path.is_dir() and not path.is_symlink():
                        shutil.rmtree(path)
                    else:
                        path.unlink()
                except OSError as error:
                    show_themed_error(self.root, "DELETE FAILED", str(error))
            self.refresh_view()
            return

        if not messagebox.askyesno(
            "Delete Items",
            f"Delete {len(sel)} selected item(s)?",
            parent=self.root,
        ):
            return
        for rel_path in sel:
            self.entries.pop(rel_path, None)
            prefix = f"{rel_path.rstrip('/')}/"
            for child_key in [k for k in self.entries if k.startswith(prefix)]:
                self.entries.pop(child_key, None)
        self.refresh_view()

    def rename_selected(self):
        selection = self.tree.selection()
        if len(selection) != 1:
            return
        if (
            self.terminal_sessions
            or self.ide_sessions
            or (
                self.view_mode == "vault"
                and self._vault_image_sessions_open()
            )
            or (self.view_mode == "filesystem" and self.image_edit_sessions)
        ):
            show_themed_error(
                self.root,
                "WORKSPACE OPEN",
                "Close the current editor, terminal, or IDE before renaming items.",
            )
            return

        source = selection[0]
        if self.view_mode == "filesystem":
            if source == VAULT_ROOT_IID:
                return
            source_path = Path(source)
            old_name = source_path.name
            new_name = sd.askstring(
                "Rename Item",
                "Enter a new name:",
                initialvalue=old_name,
                parent=self.root,
            )
            if new_name is None:
                return
            new_name = new_name.strip()
            if not self._valid_item_name(new_name):
                show_themed_error(
                    self.root,
                    "INVALID NAME",
                    "Use a non-empty name without path separators or reserved characters.",
                )
                return
            destination = source_path.with_name(new_name)
            if destination.exists():
                show_themed_error(
                    self.root,
                    "ITEM EXISTS",
                    f"An item already exists:\n{destination}",
                )
                return
            try:
                source_path.rename(destination)
            except OSError as error:
                show_themed_error(self.root, "RENAME FAILED", str(error))
                return
            self.refresh_view()
            if self.tree.exists(str(destination)):
                self.tree.selection_set(str(destination))
            return

        if source not in self.entries:
            return
        old_name = source.rsplit("/", 1)[-1]
        new_name = sd.askstring(
            "Rename Item",
            "Enter a new name:",
            initialvalue=old_name,
            parent=self.root,
        )
        if new_name is None:
            return
        new_name = new_name.strip()
        if not self._valid_item_name(new_name):
            show_themed_error(
                self.root,
                "INVALID NAME",
                "Use a non-empty name without path separators or reserved characters.",
            )
            return

        parent = source.rpartition("/")[0]
        destination = f"{parent}/{new_name}".strip("/")
        source_prefix = source.rstrip("/") + "/"
        moving_paths = {
            path
            for path in self.entries
            if path == source or path.startswith(source_prefix)
        }
        path_map = {
            path: destination + path[len(source):]
            for path in moving_paths
        }
        external_paths = set(self.entries) - moving_paths
        for target in path_map.values():
            target_folded = target.casefold()
            for existing in external_paths:
                existing_folded = existing.casefold()
                if (
                    existing_folded == target_folded
                    or existing_folded.startswith(target_folded + "/")
                    or (
                        target_folded.startswith(existing_folded + "/")
                        and not self.entries[existing]["is_dir"]
                    )
                ):
                    show_themed_error(
                        self.root,
                        "NAME ALREADY EXISTS",
                        f"An item already occupies this path:\n{target}",
                    )
                    return

        for old_path, new_path in path_map.items():
            self.entries[new_path] = self.entries.pop(old_path)
        for temp_path, open_path in self.editor_sessions.items():
            if open_path in path_map:
                self.editor_sessions[temp_path] = path_map[open_path]

        self.clipboard = None
        self.refresh_view()
        if self.tree.exists(destination):
            self.tree.selection_set(destination)

    def extract_selected(self):
        if self.view_mode != "vault":
            return
        sel = self.tree.selection()
        if not sel:
            return
        files = [
            (rel_path, self.entries[rel_path])
            for rel_path in sel
            if rel_path in self.entries and not self.entries[rel_path]["is_dir"]
        ]
        if not files:
            return
        out_dir = filedialog.askdirectory(title="Extract To Folder")
        if not out_dir:
            return
        for rel_path, meta in files:
            target = os.path.join(out_dir, os.path.basename(rel_path))
            with open(target, "wb") as f:
                f.write(ensure_binary(meta["data"]))
        messagebox.showinfo(
            "Extracted", f"Extracted {len(files)} item(s) to:\n{out_dir}"
        )

    def show_properties(self):
        sel = self.tree.selection()
        if self.view_mode == "filesystem":
            if not sel:
                target = "This PC"
                stats = {
                    "Path": target,
                    "Type": "Computer",
                    "Drives": str(len(self._filesystem_roots())),
                }
                ThemedProperties(self.root, "This PC", stats)
                return
            selected = sel[0]
            if selected == VAULT_ROOT_IID:
                ThemedProperties(
                    self.root,
                    "Vault:/",
                    {
                        "Path": "Vault:/",
                        "Type": "Virtual Vault",
                        "Items": str(len(self.entries)),
                    },
                )
                return
            path = Path(selected)
            try:
                metadata = path.stat()
            except OSError as error:
                show_themed_error(self.root, "PROPERTIES ERROR", str(error))
                return
            stats = {
                "Path": str(path),
                "Type": "Folder" if path.is_dir() else (path.suffix or "File"),
                "Size": "—" if path.is_dir() else f"{metadata.st_size} bytes",
                "Modified": time.strftime(
                    "%Y-%m-%d %H:%M:%S",
                    time.localtime(metadata.st_mtime),
                ),
            }
            ThemedProperties(self.root, path.name or str(path), stats)
            return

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
            "Universal Vault File Explorer Help",
            "• Browse local disks from This PC, or open Vault:/ to work with archive contents.\n"
            "• Double-click folders to enter, media files to play, and text files to edit.\n"
            "• Drag & drop files or ZIP archives onto the window.\n"
            "• Right-click a folder, choose New > Create Photo; right-click an image to edit it in Paint.\n"
            "• Press Ctrl+S in Paint to save; save the vault after Paint closes.\n"
            "• Type cmd in the address bar to open a terminal in the current folder.\n"
            "• Press F11 for fullscreen.",
        )

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    if not run_bundled_tool():
        app = VaultBrowser()
        app.run()