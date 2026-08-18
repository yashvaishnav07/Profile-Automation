import json
import os
import signal
import shutil
import subprocess
import tkinter as tk
from tkinter import messagebox, simpledialog
from pathlib import Path


# ============================================================
# CONFIG
# ============================================================

PROFILE_ROOT = Path.home() / "ChromeProfiles"
STATE_FILE = PROFILE_ROOT / ".profile_manager.json"

MAX_PROFILE_WIDTH = 850
SIDEBAR_WIDTH = 220


def find_chrome():
    candidates = [
        "google-chrome",
        "google-chrome-stable",
        "chromium",
        "chromium-browser",
    ]

    for name in candidates:
        path = shutil.which(name)
        if path:
            print(f"Chrome found: {path}")
            return path

    raise FileNotFoundError(
        "Could not find Google Chrome or Chromium."
    )


CHROME = find_chrome()


# ============================================================
# COLORS
# ============================================================

BG = "#0f1117"
SIDEBAR_BG = "#151821"
CARD_BG = "#1b1f2a"
CARD_HOVER = "#222735"

TEXT = "#f3f4f6"
TEXT_SECONDARY = "#8b93a7"

GREEN = "#22c55e"
GREEN_HOVER = "#16a34a"
GREEN_DARK = "#12351f"

RED = "#ef4444"
RED_HOVER = "#dc2626"

BLUE = "#3b82f6"
BLUE_HOVER = "#2563eb"

GRAY = "#374151"
GRAY_HOVER = "#4b5563"

STOPPED_BG = "#292d38"
STOPPED_TEXT = "#9ca3af"

BORDER = "#292e3b"
SEARCH_BG = "#20242f"
SELECTED_FOLDER_BG = "#22283a"


# ============================================================
# APP
# ============================================================

class ChromeProfileManager:
    ALL_FOLDER = "__all__"
    UNFILED_FOLDER = "__unfiled__"

    def __init__(self, root):
        self.root = root

        self.root.title("Chrome Profile Manager")
        self.root.geometry("1180x760")
        self.root.minsize(920, 580)
        self.root.configure(bg=BG)

        # profile_path -> subprocess.Popen
        self.processes = {}

        # profile_path -> widgets
        self.rows = {}

        self.search_var = tk.StringVar()

        # Virtual folder state is stored on disk in STATE_FILE.
        self.state = self.load_state()
        self.current_folder = self.ALL_FOLDER

        self.build_ui()
        self.build_folder_sidebar()
        self.scan_profiles()

        self.search_var.trace_add(
            "write",
            lambda *_: self.scan_profiles()
        )

        self.root.after(1000, self.check_processes)

    # ========================================================
    # PERSISTENT FOLDER STATE
    # ========================================================

    def default_state(self):
        return {
            "folders": [],
            "assignments": {}
        }

    def load_state(self):
        PROFILE_ROOT.mkdir(parents=True, exist_ok=True)

        if not STATE_FILE.exists():
            return self.default_state()

        try:
            with STATE_FILE.open("r", encoding="utf-8") as file:
                data = json.load(file)

            if not isinstance(data, dict):
                return self.default_state()

            folders = data.get("folders", [])
            assignments = data.get("assignments", {})

            if not isinstance(folders, list):
                folders = []

            if not isinstance(assignments, dict):
                assignments = {}

            folders = [
                str(folder).strip()
                for folder in folders
                if str(folder).strip()
            ]

            # Keep unique folder names while preserving order.
            unique_folders = []
            seen = set()

            for folder in folders:
                key = folder.casefold()
                if key not in seen:
                    seen.add(key)
                    unique_folders.append(folder)

            return {
                "folders": unique_folders,
                "assignments": {
                    str(profile): str(folder)
                    for profile, folder in assignments.items()
                }
            }

        except Exception as error:
            messagebox.showwarning(
                "State file warning",
                f"Could not read folder state.\n\n{error}\n\n"
                "The manager will start with an empty folder layout."
            )
            return self.default_state()

    def save_state(self):
        PROFILE_ROOT.mkdir(parents=True, exist_ok=True)
        temp_file = STATE_FILE.with_name(STATE_FILE.name + ".tmp")

        try:
            with temp_file.open("w", encoding="utf-8") as file:
                json.dump(
                    self.state,
                    file,
                    indent=4,
                    ensure_ascii=False
                )
                file.flush()
                os.fsync(file.fileno())

            temp_file.replace(STATE_FILE)

        except Exception as error:
            try:
                temp_file.unlink(missing_ok=True)
            except Exception:
                pass

            messagebox.showerror(
                "Save failed",
                f"Could not save profile folders.\n\n{error}"
            )

    # ========================================================
    # UI
    # ========================================================

    def build_ui(self):
        # ----------------------------------------------------
        # HEADER
        # ----------------------------------------------------

        header = tk.Frame(self.root, bg=BG)
        header.pack(
            fill="x",
            padx=30,
            pady=(25, 14)
        )

        title_area = tk.Frame(header, bg=BG)
        title_area.pack(side="left")

        tk.Label(
            title_area,
            text="Chrome Profiles",
            font=("Segoe UI", 22, "bold"),
            fg=TEXT,
            bg=BG
        ).pack(anchor="w")

        tk.Label(
            title_area,
            text="Manage and organize your local browser profiles",
            font=("Segoe UI", 10),
            fg=TEXT_SECONDARY,
            bg=BG
        ).pack(anchor="w", pady=(3, 0))

        buttons = tk.Frame(header, bg=BG)
        buttons.pack(side="right")

        self.make_button(
            buttons,
            "↻  Refresh",
            self.refresh_everything,
            GRAY,
            GRAY_HOVER
        ).pack(side="left", padx=5)

        self.make_button(
            buttons,
            "▶  Run All",
            self.run_all,
            GREEN,
            GREEN_HOVER
        ).pack(side="left", padx=5)

        self.make_button(
            buttons,
            "■  Stop All",
            self.stop_all,
            RED,
            RED_HOVER
        ).pack(side="left", padx=5)

        # ----------------------------------------------------
        # CONTENT: SIDEBAR + MAIN
        # ----------------------------------------------------

        content = tk.Frame(self.root, bg=BG)
        content.pack(
            fill="both",
            expand=True,
            padx=(30, 30),
            pady=(0, 20)
        )

        # Virtual folders live here.
        self.sidebar = tk.Frame(
            content,
            bg=SIDEBAR_BG,
            width=SIDEBAR_WIDTH,
            highlightbackground=BORDER,
            highlightthickness=1
        )
        self.sidebar.pack(
            side="left",
            fill="y",
            padx=(0, 18)
        )
        self.sidebar.pack_propagate(False)

        # Main profile area.
        main = tk.Frame(content, bg=BG)
        main.pack(
            side="left",
            fill="both",
            expand=True
        )

        # ----------------------------------------------------
        # SEARCH + PROFILE COUNT
        # ----------------------------------------------------

        toolbar = tk.Frame(main, bg=BG)
        toolbar.pack(
            fill="x",
            pady=(0, 12)
        )

        search_wrapper = tk.Frame(
            toolbar,
            bg=SEARCH_BG,
            highlightbackground=BORDER,
            highlightthickness=1
        )
        search_wrapper.pack(
            side="left",
            fill="x",
            expand=True
        )

        tk.Label(
            search_wrapper,
            text="⌕",
            bg=SEARCH_BG,
            fg=TEXT_SECONDARY,
            font=("Segoe UI", 15)
        ).pack(side="left", padx=(12, 5))

        self.search_entry = tk.Entry(
            search_wrapper,
            textvariable=self.search_var,
            bg=SEARCH_BG,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            borderwidth=0,
            font=("Segoe UI", 11)
        )
        self.search_entry.pack(
            side="left",
            fill="x",
            expand=True,
            ipady=10,
            padx=(0, 10)
        )

        self.profile_count_label = tk.Label(
            toolbar,
            text="0 Profiles",
            font=("Segoe UI", 10, "bold"),
            fg=TEXT_SECONDARY,
            bg=BG
        )
        self.profile_count_label.pack(
            side="right",
            padx=(20, 0)
        )

        # ----------------------------------------------------
        # SCROLLABLE PROFILE AREA
        # ----------------------------------------------------

        body = tk.Frame(main, bg=BG)
        body.pack(
            fill="both",
            expand=True
        )

        self.canvas = tk.Canvas(
            body,
            bg=BG,
            highlightthickness=0,
            borderwidth=0
        )

        scrollbar = tk.Scrollbar(
            body,
            orient="vertical",
            command=self.canvas.yview,
            relief="flat"
        )

        self.profile_frame = tk.Frame(
            self.canvas,
            bg=BG
        )

        self.profile_window = self.canvas.create_window(
            (0, 0),
            window=self.profile_frame,
            anchor="n"
        )

        self.profile_frame.bind(
            "<Configure>",
            lambda _event: self.canvas.configure(
                scrollregion=self.canvas.bbox("all")
            )
        )

        self.canvas.bind(
            "<Configure>",
            self.resize_profile_frame
        )

        self.canvas.configure(
            yscrollcommand=scrollbar.set
        )

        self.canvas.pack(
            side="left",
            fill="both",
            expand=True
        )

        scrollbar.pack(
            side="right",
            fill="y"
        )

        # Linux mouse wheel.
        self.canvas.bind_all(
            "<Button-4>",
            lambda _event: self.canvas.yview_scroll(-1, "units")
        )
        self.canvas.bind_all(
            "<Button-5>",
            lambda _event: self.canvas.yview_scroll(1, "units")
        )

        # Also supports mouse-wheel events on environments that emit them.
        self.canvas.bind_all(
            "<MouseWheel>",
            self.mousewheel
        )

    def resize_profile_frame(self, event):
        available_width = max(event.width - 24, 320)
        profile_width = min(available_width, MAX_PROFILE_WIDTH)

        self.canvas.itemconfigure(
            self.profile_window,
            width=profile_width
        )

        self.canvas.coords(
            self.profile_window,
            event.width / 2,
            0
        )

    def mousewheel(self, event):
        if event.delta:
            self.canvas.yview_scroll(
                int(-1 * (event.delta / 120)),
                "units"
            )

    # ========================================================
    # BUTTON HELPERS
    # ========================================================

    def make_button(
        self,
        parent,
        text,
        command,
        color,
        hover_color,
        width=None
    ):
        button = tk.Button(
            parent,
            text=text,
            command=command,
            bg=color,
            fg="white",
            activebackground=hover_color,
            activeforeground="white",
            relief="flat",
            borderwidth=0,
            cursor="hand2",
            font=("Segoe UI", 9, "bold"),
            padx=14,
            pady=8
        )

        if width:
            button.configure(width=width)

        button.bind(
            "<Enter>",
            lambda _event: button.configure(bg=hover_color)
        )

        button.bind(
            "<Leave>",
            lambda _event: button.configure(bg=color)
        )

        return button

    # ========================================================
    # PROFILE + FOLDER HELPERS
    # ========================================================

    def all_profiles(self):
        PROFILE_ROOT.mkdir(parents=True, exist_ok=True)

        return sorted(
            [
                folder
                for folder in PROFILE_ROOT.iterdir()
                if folder.is_dir()
            ],
            key=lambda profile: profile.name.casefold()
        )

    def folder_for_profile(self, profile):
        folder = self.state["assignments"].get(profile.name)

        if folder in self.state["folders"]:
            return folder

        return None

    def clean_state(self):
        """Remove assignments for deleted profiles or deleted folders."""
        profile_names = {
            profile.name
            for profile in self.all_profiles()
        }

        valid_folders = set(self.state["folders"])

        cleaned = {
            profile_name: folder
            for profile_name, folder in self.state["assignments"].items()
            if profile_name in profile_names and folder in valid_folders
        }

        if cleaned != self.state["assignments"]:
            self.state["assignments"] = cleaned
            self.save_state()

    def get_folder_count(self, folder_id):
        profiles = self.all_profiles()

        if folder_id == self.ALL_FOLDER:
            return len(profiles)

        if folder_id == self.UNFILED_FOLDER:
            return sum(
                1
                for profile in profiles
                if self.folder_for_profile(profile) is None
            )

        return sum(
            1
            for profile in profiles
            if self.folder_for_profile(profile) == folder_id
        )

    def current_folder_title(self):
        if self.current_folder == self.ALL_FOLDER:
            return "All Profiles"

        if self.current_folder == self.UNFILED_FOLDER:
            return "Unfiled"

        return self.current_folder

    # ========================================================
    # VIRTUAL FOLDER SIDEBAR
    # ========================================================

    def build_folder_sidebar(self):
        if not hasattr(self, "sidebar"):
            return

        for widget in self.sidebar.winfo_children():
            widget.destroy()

        tk.Label(
            self.sidebar,
            text="FOLDERS",
            bg=SIDEBAR_BG,
            fg=TEXT_SECONDARY,
            font=("Segoe UI", 9, "bold")
        ).pack(
            anchor="w",
            padx=16,
            pady=(18, 10)
        )

        self.create_folder_button(
            "All Profiles",
            self.ALL_FOLDER
        )

        self.create_folder_button(
            "Unfiled",
            self.UNFILED_FOLDER
        )

        if self.state["folders"]:
            tk.Frame(
                self.sidebar,
                bg=BORDER,
                height=1
            ).pack(
                fill="x",
                padx=12,
                pady=10
            )

        for folder in sorted(
            self.state["folders"],
            key=str.casefold
        ):
            self.create_folder_button(
                folder,
                folder
            )

        tk.Frame(
            self.sidebar,
            bg=SIDEBAR_BG
        ).pack(fill="both", expand=True)

        create_button = tk.Button(
            self.sidebar,
            text="+  New Folder",
            command=self.create_manager_folder,
            bg=SIDEBAR_BG,
            fg=BLUE,
            activebackground=CARD_BG,
            activeforeground=BLUE,
            relief="flat",
            borderwidth=0,
            cursor="hand2",
            anchor="w",
            font=("Segoe UI", 10, "bold"),
            padx=15,
            pady=11
        )
        create_button.pack(
            fill="x",
            padx=8,
            pady=(4, 10)
        )

    def create_folder_button(self, label, folder_id):
        selected = self.current_folder == folder_id

        if selected:
            bg = SELECTED_FOLDER_BG
            fg = TEXT
        else:
            bg = SIDEBAR_BG
            fg = TEXT_SECONDARY

        count = self.get_folder_count(folder_id)

        row = tk.Frame(
            self.sidebar,
            bg=bg
        )
        row.pack(
            fill="x",
            padx=8,
            pady=2
        )

        button = tk.Button(
            row,
            text=f"{label}",
            command=lambda value=folder_id: self.select_folder(value),
            bg=bg,
            fg=fg,
            activebackground=SELECTED_FOLDER_BG,
            activeforeground=TEXT,
            relief="flat",
            borderwidth=0,
            cursor="hand2",
            anchor="w",
            font=("Segoe UI", 10, "bold" if selected else "normal"),
            padx=10,
            pady=9
        )
        button.pack(
            side="left",
            fill="x",
            expand=True
        )

        count_label = tk.Label(
            row,
            text=str(count),
            bg=bg,
            fg=BLUE if selected else TEXT_SECONDARY,
            font=("Segoe UI", 9, "bold"),
            padx=8
        )
        count_label.pack(side="right")

        # Make the count area clickable too.
        count_label.bind(
            "<Button-1>",
            lambda _event, value=folder_id: self.select_folder(value)
        )

    def select_folder(self, folder_id):
        self.current_folder = folder_id
        self.build_folder_sidebar()
        self.scan_profiles()

    def create_manager_folder(self):
        name = simpledialog.askstring(
            "Create Folder",
            "Folder name:",
            parent=self.root
        )

        if name is None:
            return

        name = " ".join(name.strip().split())

        if not name:
            return

        reserved = {
            "all profiles",
            "unfiled"
        }

        if name.casefold() in reserved:
            messagebox.showinfo(
                "Reserved name",
                f'"{name}" is reserved by the profile manager.'
            )
            return

        if any(
            existing.casefold() == name.casefold()
            for existing in self.state["folders"]
        ):
            messagebox.showinfo(
                "Folder exists",
                f'A folder named "{name}" already exists.'
            )
            return

        self.state["folders"].append(name)
        self.state["folders"].sort(key=str.casefold)
        self.save_state()

        # Automatically open the newly created folder.
        self.current_folder = name
        self.build_folder_sidebar()
        self.scan_profiles()

    # ========================================================
    # MOVE PROFILES BETWEEN VIRTUAL FOLDERS
    # ========================================================

    def move_profile(self, profile, destination):
        if destination == self.UNFILED_FOLDER:
            self.state["assignments"].pop(
                profile.name,
                None
            )
        else:
            if destination not in self.state["folders"]:
                messagebox.showerror(
                    "Move failed",
                    "That folder no longer exists."
                )
                return

            self.state["assignments"][profile.name] = destination

        self.save_state()
        self.build_folder_sidebar()
        self.scan_profiles()

    def show_move_menu(self, profile, button):
        menu = tk.Menu(
            self.root,
            tearoff=0,
            bg=CARD_BG,
            fg=TEXT,
            activebackground=BLUE,
            activeforeground="white",
            relief="flat",
            borderwidth=1
        )

        current = self.folder_for_profile(profile)

        unfiled_label = (
            "✓  Unfiled"
            if current is None
            else "Unfiled"
        )

        menu.add_command(
            label=unfiled_label,
            command=lambda: self.move_profile(
                profile,
                self.UNFILED_FOLDER
            )
        )

        if self.state["folders"]:
            menu.add_separator()

        for folder in sorted(
            self.state["folders"],
            key=str.casefold
        ):
            label = (
                f"✓  {folder}"
                if current == folder
                else folder
            )

            menu.add_command(
                label=label,
                command=lambda destination=folder: self.move_profile(
                    profile,
                    destination
                )
            )

        try:
            menu.tk_popup(
                button.winfo_rootx(),
                button.winfo_rooty() + button.winfo_height()
            )
        finally:
            menu.grab_release()

    # ========================================================
    # PROFILE SCANNING
    # ========================================================

    def refresh_everything(self):
        self.clean_state()
        self.build_folder_sidebar()
        self.scan_profiles()

    def scan_profiles(self):
        PROFILE_ROOT.mkdir(
            parents=True,
            exist_ok=True
        )

        if not hasattr(self, "profile_frame"):
            return

        # Remove current UI rows.
        for widget in self.profile_frame.winfo_children():
            widget.destroy()

        self.rows = {}

        query = self.search_var.get().strip().casefold()

        profiles = self.all_profiles()

        # Folder filtering.
        if self.current_folder == self.UNFILED_FOLDER:
            profiles = [
                profile
                for profile in profiles
                if self.folder_for_profile(profile) is None
            ]

        elif self.current_folder != self.ALL_FOLDER:
            profiles = [
                profile
                for profile in profiles
                if self.folder_for_profile(profile) == self.current_folder
            ]

        # Search filtering.
        if query:
            profiles = [
                profile
                for profile in profiles
                if query in profile.name.casefold()
            ]

        folder_title = self.current_folder_title()
        count = len(profiles)

        if query:
            self.profile_count_label.configure(
                text=(
                    f"{count} result"
                    if count == 1
                    else f"{count} results"
                )
            )
        else:
            self.profile_count_label.configure(
                text=(
                    f"{folder_title}  ·  {count} Profile"
                    if count == 1
                    else f"{folder_title}  ·  {count} Profiles"
                )
            )

        if not profiles:
            empty = tk.Frame(
                self.profile_frame,
                bg=BG
            )
            empty.pack(
                fill="both",
                expand=True,
                pady=80
            )

            tk.Label(
                empty,
                text="No profiles here",
                bg=BG,
                fg=TEXT,
                font=("Segoe UI", 16, "bold")
            ).pack()

            if self.current_folder == self.ALL_FOLDER:
                detail = str(PROFILE_ROOT)
            elif self.current_folder == self.UNFILED_FOLDER:
                detail = "Profiles without a folder will appear here."
            else:
                detail = "Use Move on a profile to place it in this folder."

            tk.Label(
                empty,
                text=detail,
                bg=BG,
                fg=TEXT_SECONDARY,
                font=("Segoe UI", 10)
            ).pack(pady=(6, 0))

            return

        for profile in profiles:
            self.create_profile_row(profile)

    # ========================================================
    # PROFILE CARD
    # ========================================================

    def create_profile_row(self, profile):
        card = tk.Frame(
            self.profile_frame,
            bg=CARD_BG,
            highlightbackground=BORDER,
            highlightthickness=1
        )
        card.pack(
            fill="x",
            pady=4
        )

        # ----------------------------------------------------
        # PROFILE INFO
        # ----------------------------------------------------

        profile_area = tk.Frame(
            card,
            bg=CARD_BG
        )
        profile_area.pack(
            side="left",
            padx=20,
            pady=14,
            fill="x",
            expand=True
        )

        avatar = tk.Label(
            profile_area,
            text=profile.name[:1].upper() if profile.name else "?",
            width=3,
            height=1,
            bg=BLUE,
            fg="white",
            font=("Segoe UI", 12, "bold")
        )
        avatar.pack(
            side="left",
            padx=(0, 12)
        )

        name_area = tk.Frame(
            profile_area,
            bg=CARD_BG
        )
        name_area.pack(
            side="left"
        )

        tk.Label(
            name_area,
            text=profile.name,
            bg=CARD_BG,
            fg=TEXT,
            font=("Segoe UI", 11, "bold"),
            anchor="w"
        ).pack(anchor="w")

        assigned_folder = self.folder_for_profile(profile)

        secondary_text = (
            assigned_folder
            if assigned_folder
            else "Unfiled"
        )

        tk.Label(
            name_area,
            text=secondary_text,
            bg=CARD_BG,
            fg=TEXT_SECONDARY,
            font=("Segoe UI", 8),
            anchor="w"
        ).pack(
            anchor="w",
            pady=(3, 0)
        )

        # ----------------------------------------------------
        # STATUS
        # ----------------------------------------------------

        status_container = tk.Frame(
            card,
            bg=CARD_BG,
            width=140
        )
        status_container.pack(
            side="left",
            padx=12
        )

        status = tk.Label(
            status_container,
            text="●  STOPPED",
            bg=STOPPED_BG,
            fg=STOPPED_TEXT,
            font=("Segoe UI", 9, "bold"),
            padx=12,
            pady=6
        )
        status.pack()

        # ----------------------------------------------------
        # ACTIONS
        # ----------------------------------------------------

        actions = tk.Frame(
            card,
            bg=CARD_BG
        )
        actions.pack(
            side="right",
            padx=16
        )

        run_button = tk.Button(
            actions,
            text="▶  Run",
            width=8,
            relief="flat",
            borderwidth=0,
            cursor="hand2",
            font=("Segoe UI", 9, "bold"),
            padx=7,
            pady=7
        )

        run_button.configure(
            command=lambda selected_profile=profile:
            self.toggle_profile(selected_profile)
        )
        run_button.pack(
            side="left",
            padx=3
        )

        move_button = self.make_button(
            actions,
            "Move ▾",
            lambda selected_profile=profile: None,
            GRAY,
            GRAY_HOVER
        )
        move_button.configure(
            command=lambda selected_profile=profile, button=move_button:
            self.show_move_menu(selected_profile, button)
        )
        move_button.pack(
            side="left",
            padx=3
        )

        # This opens the REAL Linux Chrome profile directory.
        # It is separate from the virtual folder/group system.
        files_button = self.make_button(
            actions,
            "Files",
            lambda selected_profile=profile:
            self.open_folder(selected_profile),
            BLUE,
            BLUE_HOVER
        )
        files_button.pack(
            side="left",
            padx=3
        )

        self.rows[profile] = {
            "card": card,
            "status": status,
            "button": run_button
        }

        widgets = [
            card,
            profile_area,
            name_area,
            status_container,
            actions
        ]

        for widget in widgets:
            widget.bind(
                "<Enter>",
                lambda _event, selected_card=card:
                self.card_hover(selected_card, True)
            )

            widget.bind(
                "<Leave>",
                lambda _event, selected_card=card:
                self.card_hover(selected_card, False)
            )

        self.update_row(profile)

    def card_hover(self, card, entering):
        try:
            card.configure(
                highlightbackground="#3a4152" if entering else BORDER
            )
        except tk.TclError:
            pass

    # ========================================================
    # STATUS
    # ========================================================

    def is_running(self, profile):
        process = self.processes.get(profile)

        if process is None:
            return False

        return process.poll() is None

    def update_row(self, profile):
        row = self.rows.get(profile)

        if not row:
            return

        if self.is_running(profile):
            row["status"].configure(
                text="●  RUNNING",
                bg=GREEN_DARK,
                fg=GREEN
            )

            row["button"].configure(
                text="■  Stop",
                bg=RED,
                fg="white",
                activebackground=RED_HOVER,
                activeforeground="white"
            )

            row["button"].bind(
                "<Enter>",
                lambda _event, button=row["button"]:
                button.configure(bg=RED_HOVER)
            )

            row["button"].bind(
                "<Leave>",
                lambda _event, button=row["button"]:
                button.configure(bg=RED)
            )

        else:
            row["status"].configure(
                text="●  STOPPED",
                bg=STOPPED_BG,
                fg=STOPPED_TEXT
            )

            row["button"].configure(
                text="▶  Run",
                bg=GREEN,
                fg="white",
                activebackground=GREEN_HOVER,
                activeforeground="white"
            )

            row["button"].bind(
                "<Enter>",
                lambda _event, button=row["button"]:
                button.configure(bg=GREEN_HOVER)
            )

            row["button"].bind(
                "<Leave>",
                lambda _event, button=row["button"]:
                button.configure(bg=GREEN)
            )

    # ========================================================
    # RUN PROFILE
    # ========================================================

    def toggle_profile(self, profile):
        if self.is_running(profile):
            self.stop_profile(profile)
        else:
            self.run_profile(profile)

    def run_profile(self, profile):
        """
        Normal daily Chrome launch.

        IMPORTANT:
        - No remote debugging.
        - No extension installation.
        - No forced Google/start URL.
        - Restore the previous Chrome session/tabs.
        """
        if self.is_running(profile):
            return

        command = [
            CHROME,
            f"--user-data-dir={str(profile)}",
            "--restore-last-session",
            "--no-first-run",
            "--no-default-browser-check",
        ]

        try:
            process = subprocess.Popen(
                command,
                start_new_session=True
            )

            self.processes[profile] = process
            self.update_row(profile)

        except Exception as error:
            messagebox.showerror(
                "Launch failed",
                str(error)
            )

    # ========================================================
    # STOP PROFILE
    # ========================================================

    def stop_profile(self, profile):
        process = self.processes.get(profile)

        if not process:
            return

        if process.poll() is None:
            try:
                pgid = os.getpgid(process.pid)

                os.killpg(
                    pgid,
                    signal.SIGTERM
                )

                try:
                    process.wait(timeout=5)

                except subprocess.TimeoutExpired:
                    os.killpg(
                        pgid,
                        signal.SIGKILL
                    )

            except ProcessLookupError:
                pass

            except Exception as error:
                messagebox.showerror(
                    "Stop failed",
                    str(error)
                )

        self.processes.pop(
            profile,
            None
        )

        self.update_row(profile)

    # ========================================================
    # OPEN REAL PROFILE DIRECTORY
    # ========================================================

    def open_folder(self, profile):
        try:
            subprocess.Popen(
                [
                    "xdg-open",
                    str(profile)
                ]
            )

        except Exception as error:
            messagebox.showerror(
                "Could not open files",
                str(error)
            )

    # ========================================================
    # RUN / STOP ALL
    # ========================================================

    def run_all(self):
        # Run every profile on disk, regardless of the selected virtual folder.
        for profile in self.all_profiles():
            if not self.is_running(profile):
                self.run_profile(profile)

    def stop_all(self):
        for profile in list(
            self.processes.keys()
        ):
            self.stop_profile(profile)

    # ========================================================
    # PROCESS MONITOR
    # ========================================================

    def check_processes(self):
        for profile in list(
            self.processes.keys()
        ):
            process = self.processes[profile]

            if process.poll() is not None:
                self.processes.pop(
                    profile,
                    None
                )
                self.update_row(profile)

        self.root.after(
            1000,
            self.check_processes
        )


# ============================================================
# START
# ============================================================

if __name__ == "__main__":
    root = tk.Tk()
    app = ChromeProfileManager(root)
    root.mainloop()
