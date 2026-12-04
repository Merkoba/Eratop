from __future__ import annotations

import argparse
import json
import os
import queue
import re
import signal
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
import traceback
from datetime import UTC, datetime
from tkinter import messagebox, ttk
from typing import Any

import git

from .browser import DirectoryBrowser

WIDTH: int = 640
HEIGHT: int = 680


def load_app_version() -> str:
    """Read the application version from manifest.json."""
    manifest_path = os.path.join(os.path.dirname(__file__), "manifest.json")

    try:
        with open(manifest_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        if isinstance(data, dict):
            version = data.get("version")

            if isinstance(version, str):
                return version
    except (OSError, json.JSONDecodeError) as e:
        print(f"Warning: Could not read manifest version: {e}")

    return "unknown"


class EratopApp:
    def __init__(self, initial_path: str | None = None) -> None:
        self.root: tk.Tk = tk.Tk(className="eratop")
        self.root.title("Eratop - Tag Explorer")
        self.root.geometry(f"{WIDTH}x{HEIGHT}")

        # Set the window icon
        icon_path = os.path.join(os.path.dirname(__file__), "icon.png")

        if os.path.exists(icon_path):
            try:
                self.icon_photo = tk.PhotoImage(file=icon_path)
                self.root.iconphoto(False, self.icon_photo)
            except (tk.TclError, OSError) as e:
                print(f"Warning: Could not load icon: {e}")

        self.config_dir: str = os.path.expanduser("~/.config/eratop")
        self.config_file: str = os.path.join(self.config_dir, "data.json")
        self.repo: git.Repo | None = None
        self.tags_by_name: dict[str, git.TagReference] = {}
        self.tag_item_names: dict[str, str] = {}
        self.file_items: dict[str, tuple[str, str]] = {}
        self.current_tag_name: str | None = None

        # Threading and queue state for async repository loading
        self.work_queue: queue.Queue[tuple[int, str, str]] = queue.Queue()
        self.result_queue: queue.Queue[tuple[int, str, Any]] = queue.Queue()
        self.load_request_id: int = 0
        self.shutdown_requested: bool = False
        self.is_destroyed: bool = False
        self.queue_after_id: str | None = None
        self.worker_thread = threading.Thread(target=self.worker, daemon=True)
        self.worker_thread.start()
        self.queue_after_id = self.root.after(100, self.process_queue)

        # Sorting state
        self.sort_column: str = "age"
        self.sort_ascending: bool = False

        self.setup_config()
        self.setup_icons()
        self.setup_ui()

        if initial_path:
            self.load_directory_path(initial_path)
        else:
            self.load_previous_location()

        # Handle graceful shutdown safely without invoking Tk from a signal context
        signal.signal(signal.SIGINT, self.handle_sigint)
        self.root.protocol("WM_DELETE_WINDOW", self.graceful_shutdown)

    def setup_icons(self) -> None:
        """Setup icons for the file tree."""
        self.file_icon: str = "📄"
        self.folder_icon: str = "📁"
        self.folder_open_icon: str = "📂"

    def setup_config(self) -> None:
        """Create config directory and file if they don't exist."""
        try:
            os.makedirs(self.config_dir, exist_ok=True)

            if not os.path.exists(self.config_file):
                default_config = {"last_repo_path": ""}

                with open(self.config_file, "w", encoding="utf-8") as f:
                    json.dump(default_config, f)
        except OSError as e:
            print(f"Warning: Could not initialize config: {e}")

    def save_config(self, repo_path: str) -> None:
        """Save the current repository path to config."""
        config = {"last_repo_path": repo_path}

        try:
            os.makedirs(self.config_dir, exist_ok=True)

            with open(self.config_file, "w", encoding="utf-8") as f:
                json.dump(config, f)
        except OSError as e:
            print(f"Warning: Could not save config: {e}")

    def load_config(self) -> dict[str, Any]:
        """Load configuration from file."""
        try:
            with open(self.config_file, "r", encoding="utf-8") as f:
                data = json.load(f)

            if isinstance(data, dict):
                return data
        except (OSError, json.JSONDecodeError) as e:
            print(f"Warning: Could not load config: {e}")

        return {"last_repo_path": ""}

    def setup_ui(self) -> None:
        """Build the main Tkinter layout and bind widget events."""
        # Repository selection section
        repo_frame = ttk.LabelFrame(self.root, text="Path to a Directory")
        repo_frame.pack(fill="x", padx=10, pady=5)

        # Path entry for repository
        self.repo_path_var: tk.StringVar = tk.StringVar()
        path_entry = ttk.Entry(repo_frame, textvariable=self.repo_path_var, width=30)
        path_entry.pack(side="left", padx=5, pady=5, expand=True, fill="x")
        path_entry.bind("<Return>", lambda event: self.load_repository_action())

        # Browse button
        browse_btn = ttk.Button(
            repo_frame, text="Browse", command=self.browse_repository
        )

        browse_btn.pack(side="right", padx=5, pady=5)

        # Load button
        self.load_btn = ttk.Button(
            repo_frame, text="Load", command=self.load_repository_action
        )

        self.load_btn.pack(side="right", padx=5, pady=5)

        # Status label
        self.status_var: tk.StringVar = tk.StringVar(value="No repository selected")
        status_label = ttk.Label(self.root, textvariable=self.status_var)
        status_label.pack(padx=10, pady=(0, 5))

        # Main container for tags and files
        main_container = ttk.PanedWindow(self.root, orient="vertical")
        main_container.pack(fill="both", expand=True, padx=10, pady=5)

        # Git tags list (top half)
        tags_frame = ttk.LabelFrame(main_container, text="Tags")
        main_container.add(tags_frame, weight=1)

        columns = ("tag", "age")

        self.tags_tree = ttk.Treeview(
            tags_frame, columns=columns, show="headings", height=10
        )

        self.tags_tree.heading(
            "tag", text="Name", command=lambda: self.sort_tags_by_column("tag")
        )

        self.tags_tree.heading(
            "age", text="Age", command=lambda: self.sort_tags_by_column("age")
        )

        self.tags_tree.column("tag", width=200)
        self.tags_tree.column("age", width=200)

        scrollbar = ttk.Scrollbar(
            tags_frame, orient="vertical", command=self.tags_tree.yview
        )

        self.tags_tree.configure(yscrollcommand=scrollbar.set)
        self.tags_tree.pack(side="left", fill="both", expand=True, padx=(5, 0), pady=5)
        scrollbar.pack(side="right", fill="y", pady=5)

        # File viewer section (bottom half)
        files_frame = ttk.LabelFrame(main_container, text="Files")
        main_container.add(files_frame, weight=1)

        self.files_tree = ttk.Treeview(files_frame, show="tree", height=10)

        files_scrollbar = ttk.Scrollbar(
            files_frame, orient="vertical", command=self.files_tree.yview
        )

        self.files_tree.configure(yscrollcommand=files_scrollbar.set)

        self.files_tree.pack(
            side="left", fill="both", expand=True, padx=(5, 0), pady=5
        )

        files_scrollbar.pack(side="right", fill="y", pady=5)

        # Bind selection and activation events for mouse and keyboard navigation
        self.tags_tree.bind("<<TreeviewSelect>>", self.on_tag_select)
        self.files_tree.bind("<Double-Button-1>", self.file_action)
        self.files_tree.bind("<Return>", self.file_action)

    def normalize_directory_path(self, directory: str) -> str:
        """Expand ~ and normalize a user-supplied directory path."""
        expanded = os.path.expanduser(directory.strip())
        return os.path.abspath(expanded) if expanded else ""

    def load_directory_path(self, directory: str) -> None:
        """Normalize a directory path, detect its git root, and load it."""
        normalized = self.normalize_directory_path(directory)

        if not normalized:
            self.status_var.set("Please enter a directory path")
            return

        git_repo_path = self.find_git_repository(normalized)
        self.repo_path_var.set(git_repo_path)
        self.load_repository(git_repo_path)

    def browse_repository(self) -> None:
        """Browse for a git repository directory."""
        config = self.load_config()
        raw_initial = config.get("last_repo_path", "")
        initial_dir = (
            self.normalize_directory_path(raw_initial)
            if isinstance(raw_initial, str) and raw_initial.strip()
            else os.path.expanduser("~")
        )

        if not os.path.isdir(initial_dir):
            initial_dir = os.path.expanduser("~")

        browser = DirectoryBrowser(
            self.root, title="Select Repository Directory", initial_dir=initial_dir
        )

        directory = browser.show()

        if directory and directory.strip():
            self.load_directory_path(directory)
        else:
            self.status_var.set("No directory selected")

    def load_repository_action(self) -> None:
        """Load the repository path currently entered in the path input."""
        directory = self.repo_path_var.get().strip()

        if directory:
            self.load_directory_path(directory)
        else:
            self.status_var.set("Please enter a directory path")

    def find_git_repository(self, directory: str) -> str:
        """Find the git repository root by walking up for .git from directory."""
        if (not directory) or (not os.path.exists(directory)):
            return directory

        current_dir = os.path.abspath(directory)

        if os.path.isfile(current_dir):
            current_dir = os.path.dirname(current_dir)

        while True:
            git_path = os.path.join(current_dir, ".git")

            if os.path.exists(git_path):
                return current_dir

            parent_dir = os.path.dirname(current_dir)

            if parent_dir == current_dir:
                return directory

            current_dir = parent_dir

    def get_repo_root_path(self, repo: git.Repo) -> str:
        """Return a displayable root path for both normal and bare repositories."""
        raw_path = repo.working_dir or repo.git_dir
        return os.path.abspath(str(raw_path))

    def get_repo_display_name(self, repo: git.Repo) -> str:
        """Return the basename of the repository directory."""
        root_path = self.get_repo_root_path(repo).rstrip(os.sep)
        return os.path.basename(root_path) or root_path

    def close_repo(self, repo: git.Repo | None) -> None:
        """Safely release file descriptors held by a GitPython Repo instance."""
        if repo is None:
            return

        try:
            repo.close()
        except (OSError, git.GitError) as e:
            print(f"Warning: Could not close repository: {e}")

    def resolve_tag_commit(self, tag: git.TagReference) -> git.Commit | None:
        """Resolve a tag reference to a commit, returning None for non-commit tags."""
        try:
            commit: Any = tag.commit

            if isinstance(commit, git.Commit):
                return commit
        except (ValueError, TypeError, AttributeError, git.GitError):
            return None

        return None

    def get_commit_stats(self, commit: git.Commit) -> tuple[int, int, int]:
        """Calculate directory, file, and total byte statistics for a git commit."""
        num_dirs = 0
        num_files = 0
        total_size = 0

        def walk_tree(tree_obj: Any) -> None:
            nonlocal num_dirs, num_files, total_size

            for item in tree_obj:
                # Skip submodules without accessing .name to avoid GitPython crashes
                if (item.type == "submodule") or (item.mode == 0o160000):
                    continue

                if item.name.startswith("."):
                    continue

                if item.type == "tree":
                    num_dirs += 1
                    walk_tree(item)
                elif item.type == "blob":
                    num_files += 1
                    total_size += item.size

        try:
            walk_tree(commit.tree)
        except (OSError, ValueError, AttributeError, git.GitError) as e:
            print(f"Error getting commit stats: {e}")

        return num_dirs, num_files, total_size

    def format_size(self, size_bytes: float) -> str:
        """Format size in bytes to human-readable format."""
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        else:
            return f"{size_bytes / (1024 * 1024):.1f} MB"

    def format_number(self, number: int) -> str:
        """Format integer with comma separators."""
        return f"{number:,}"

    def load_previous_location(self) -> None:
        """Load the previously used repository if it still exists."""
        config = self.load_config()
        last_path = config.get("last_repo_path", "")

        if isinstance(last_path, str) and last_path.strip():
            normalized = self.normalize_directory_path(last_path)

            if os.path.exists(normalized):
                self.load_directory_path(normalized)

    def load_repository(self, repo_path: str) -> None:
        """Load git repository and populate tags asynchronously."""
        self.tags_by_name = {}
        self.current_tag_name = None
        self.load_request_id += 1
        request_id = self.load_request_id
        self.status_var.set("Loading repository...")
        self.load_btn["state"] = "disabled"
        self.work_queue.put((request_id, repo_path, "load_repo"))

    def sort_tags_by_column(self, column: str) -> None:
        """Toggle sorting by the specified column (tag or age)."""
        if self.sort_column == column:
            self.sort_ascending = not self.sort_ascending
        else:
            self.sort_column = column
            self.sort_ascending = True

        self.populate_tags()

    def update_column_headers(self) -> None:
        """Update column headers to show sort direction indicators."""
        name_text = "Name"
        age_text = "Age"

        if self.sort_column == "tag":
            indicator = " ▲" if self.sort_ascending else " ▼"
            name_text += indicator
        elif self.sort_column == "age":
            indicator = " ▲" if self.sort_ascending else " ▼"
            age_text += indicator

        self.tags_tree.heading(
            "tag", text=name_text, command=lambda: self.sort_tags_by_column("tag")
        )

        self.tags_tree.heading(
            "age", text=age_text, command=lambda: self.sort_tags_by_column("age")
        )

    def populate_tags(self) -> None:
        """Populate the tags treeview with git tags."""
        self.clear_tags_tree()
        self.clear_files_tree()
        self.current_tag_name = None

        if not self.repo:
            return

        try:
            tag_refs = list(self.repo.tags)
            resolved_tags: list[tuple[git.TagReference, git.Commit]] = []

            for tag in tag_refs:
                commit = self.resolve_tag_commit(tag)

                if commit is not None:
                    resolved_tags.append((tag, commit))

            self.tags_by_name = {tag.name: tag for tag, _ in resolved_tags}

            if not resolved_tags:
                self.tags_tree.insert("", "end", values=("No tags found", ""))
                self.update_column_headers()
                repo_name = self.get_repo_display_name(self.repo)
                self.status_var.set(f"Repo: {repo_name} | No tags found")
                return

            if self.sort_column == "tag":
                sorted_tags = sorted(
                    resolved_tags,
                    key=lambda pair: pair[0].name.lower(),
                    reverse=not self.sort_ascending,
                )
            else:
                sorted_tags = sorted(
                    resolved_tags,
                    key=lambda pair: pair[1].committed_date,
                    reverse=not self.sort_ascending,
                )

            for tag, commit in sorted_tags:
                age = self.calculate_age(commit.committed_date)
                item_id = self.tags_tree.insert("", "end", values=(tag.name, age))
                self.tag_item_names[item_id] = tag.name

            # Auto-select the first tag and load its files
            children = self.tags_tree.get_children()

            if children:
                first_item = children[0]
                self.tags_tree.selection_set(first_item)
                self.tags_tree.focus(first_item)
                self.on_tag_select()

            self.update_column_headers()

        except (OSError, ValueError, tk.TclError, git.GitError) as e:
            self.status_var.set("Error loading tags")
            messagebox.showerror("Error", f"Failed to load tags: {e}")

    def clear_tags_tree(self) -> None:
        """Remove all rows from the tags treeview and reset its item mapping."""
        self.tag_item_names.clear()
        self.tags_tree.delete(*self.tags_tree.get_children())

    def get_tag_by_name(self, tag_name: str) -> git.TagReference | None:
        """Look up a tag reference by exact name."""
        if not self.repo:
            return None

        if tag_name in self.tags_by_name:
            return self.tags_by_name[tag_name]

        try:
            for tag in self.repo.tags:
                if tag.name == tag_name:
                    self.tags_by_name[tag_name] = tag
                    return tag
        except (OSError, ValueError, git.GitError) as e:
            print(f"Error looking up tag {tag_name}: {e}")

        return None

    def calculate_age(self, timestamp: float) -> str:
        """Calculate human-readable age from a POSIX timestamp."""
        now = datetime.now(UTC)
        commit_date = datetime.fromtimestamp(timestamp, UTC)
        diff = now - commit_date
        seconds = diff.total_seconds()

        if seconds < 0:
            return "in the future"

        minutes = seconds / 60
        hours = minutes / 60
        days = hours / 24
        weeks = days / 7
        months = days / 30.44
        years = days / 365.25
        decades = years / 10
        centuries = years / 100
        millennia = years / 1000

        def pluralize(value: float, singular: str, plural: str) -> str:
            rounded_value = round(value, 1)
            unit = singular if rounded_value == 1.0 else plural

            if rounded_value == int(rounded_value):
                formatted_value = str(int(rounded_value))
            else:
                formatted_value = f"{rounded_value:.1f}"

            return f"{formatted_value} {unit} ago"

        if millennia >= 1:
            return pluralize(millennia, "millennium", "millennia")
        elif centuries >= 1:
            return pluralize(centuries, "century", "centuries")
        elif decades >= 1:
            return pluralize(decades, "decade", "decades")
        elif years >= 1:
            return pluralize(years, "year", "years")
        elif months >= 1:
            return pluralize(months, "month", "months")
        elif weeks >= 1:
            return pluralize(weeks, "week", "weeks")
        elif days >= 1:
            return pluralize(days, "day", "days")
        elif hours >= 1:
            return pluralize(hours, "hour", "hours")
        elif minutes >= 1:
            return pluralize(minutes, "minute", "minutes")
        else:
            return pluralize(seconds, "second", "seconds")

    def update_status_for_tag(
        self, tag: git.TagReference, commit: git.Commit | None = None
    ) -> None:
        """Update status bar with statistics for a given tag."""
        try:
            if not self.repo:
                return

            resolved_commit = commit or self.resolve_tag_commit(tag)

            if resolved_commit is None:
                self.status_var.set(f"Tag {tag.name} does not point to a commit")
                return

            repo_name = self.get_repo_display_name(self.repo)
            num_dirs, num_files, total_size = self.get_commit_stats(resolved_commit)
            size_str = self.format_size(total_size)
            dirs_str = self.format_number(num_dirs)
            files_str = self.format_number(num_files)

            self.status_var.set(
                f"Repo: {repo_name} | Tag: {tag.name} | {dirs_str} dirs | {files_str} files | {size_str}"
            )
        except (OSError, ValueError, AttributeError, git.GitError) as e:
            self.status_var.set(f"Error getting stats for tag {tag.name}")
            print(f"Error in update_status_for_tag: {e}")

    def on_tag_select(self, event: Any = None) -> None:
        """Handle tag selection via mouse or keyboard and populate the file tree."""
        selection = self.tags_tree.selection()

        if (not selection) or (not self.repo):
            return

        item_id = selection[0]
        tag_name = self.tag_item_names.get(item_id)

        if (tag_name is None) or (tag_name == self.current_tag_name):
            return

        try:
            tag = self.get_tag_by_name(tag_name)

            if not tag:
                messagebox.showerror("Error", f"Tag {tag_name} not found")
                return

            commit = self.resolve_tag_commit(tag)

            if commit is None:
                messagebox.showerror(
                    "Error", f"Tag {tag_name} does not point to a commit"
                )

                return

            self.current_tag_name = tag_name
            self.update_status_for_tag(tag, commit)
            self.populate_files_tree(commit)

        except (OSError, ValueError, tk.TclError, git.GitError) as e:
            messagebox.showerror(
                "Error", f"Failed to load files for tag {tag_name}: {e}"
            )

    def open_file_detached(self, file_path: str) -> None:
        """Open a file with the OS default viewer without blocking Eratop."""
        try:
            if sys.platform == "darwin":
                subprocess.Popen(
                    ["open", file_path],
                    start_new_session=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    stdin=subprocess.DEVNULL,
                )
            elif sys.platform == "win32":
                os.startfile(file_path)  # type: ignore[attr-defined]
            else:
                subprocess.Popen(
                    ["xdg-open", file_path],
                    start_new_session=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    stdin=subprocess.DEVNULL,
                )
        except OSError as e:
            messagebox.showerror(
                "Error", f"Failed to open file with default application: {e}"
            )

    def file_action(self, event: Any) -> None:
        """Handle file activation and open the extracted file in the default editor."""
        selection = self.files_tree.selection()

        if not selection:
            return

        item_info = self.file_items.get(selection[0])

        if (not item_info) or (item_info[0] != "file"):
            return

        file_path = item_info[1]

        try:
            tag_selection = self.tags_tree.selection()

            if not tag_selection:
                messagebox.showerror("Error", "No tag selected")
                return

            tag_name = self.tag_item_names.get(tag_selection[0])

            if tag_name is None:
                return

            tag = self.get_tag_by_name(tag_name)

            if not tag:
                messagebox.showerror("Error", f"Tag {tag_name} not found")
                return

            commit = self.resolve_tag_commit(tag)

            if commit is None:
                messagebox.showerror(
                    "Error", f"Tag {tag_name} does not point to a commit"
                )

                return

            file_content = self.get_file_content_from_commit(commit, file_path)

            if file_content is None:
                messagebox.showerror(
                    "Error", f"Could not read file content from tag {tag_name}"
                )

                return

            temp_file = self.create_temp_file(file_path, file_content, tag_name)
            self.open_file_detached(temp_file)

        except (OSError, ValueError, tk.TclError, git.GitError) as e:
            messagebox.showerror("Error", f"Failed to open file: {e}")

    def get_file_content_from_commit(
        self, commit: git.Commit, file_path: str
    ) -> bytes | None:
        """Extract raw file bytes from a specific git commit."""
        try:
            entry: Any = commit.tree[file_path]

            if not isinstance(entry, git.Blob):
                return None

            content: bytes = entry.data_stream.read()
            return content

        except KeyError:
            return None
        except (OSError, ValueError, git.GitError) as e:
            print(f"Error reading file {file_path} from commit: {e}")
            return None

    def sanitize_filename_component(self, value: str) -> str:
        """Sanitize a string so it is safe to embed in a temporary filename."""
        cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value)

        while ".." in cleaned:
            cleaned = cleaned.replace("..", "_")

        cleaned = cleaned.strip("._")
        return cleaned or "item"

    def create_temp_file(
        self, original_path: str, content: bytes | str, tag_name: str
    ) -> str:
        """Create a safe temporary file holding the content from the selected tag."""
        base_name = os.path.basename(original_path)
        name_without_ext, ext = os.path.splitext(base_name)
        safe_name = self.sanitize_filename_component(name_without_ext)
        safe_tag = self.sanitize_filename_component(tag_name)
        safe_ext = re.sub(r"[^A-Za-z0-9._-]+", "", ext)

        # Keep extension intact for syntax highlighting while avoiding path collisions
        prefix = f"eratop_{safe_name}__{safe_tag}_"

        try:
            if isinstance(content, bytes):
                with tempfile.NamedTemporaryFile(
                    mode="wb", prefix=prefix, suffix=safe_ext, delete=False
                ) as f:
                    f.write(content)
                    return f.name
            else:
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    encoding="utf-8",
                    prefix=prefix,
                    suffix=safe_ext,
                    delete=False,
                ) as f:
                    f.write(content)
                    return f.name

        except OSError as e:
            msg = f"Failed to create temporary file: {e}"
            raise OSError(msg) from e

    def populate_files_tree(self, commit: git.Commit) -> None:
        """Populate the file tree with files from the given commit."""
        self.clear_files_tree()

        try:
            self.build_tree_recursive("", commit.tree, "")
        except (OSError, ValueError, tk.TclError, git.GitError) as e:
            traceback.print_exc()
            messagebox.showerror("Error", f"Failed to populate file tree: {e}")

    def clear_files_tree(self) -> None:
        """Remove all rows from the files treeview and reset its item mapping."""
        self.file_items.clear()
        self.files_tree.delete(*self.files_tree.get_children())

    def build_tree_recursive(
        self, parent_id: str, tree_obj: Any, path_prefix: str
    ) -> None:
        """Recursively populate the files treeview from a git tree object."""
        items: list[tuple[str, Any, bool]] = []

        for item in tree_obj:
            # Skip submodules without accessing .name to avoid GitPython crashes
            if (item.type == "submodule") or (item.mode == 0o160000):
                continue

            is_dir = item.type == "tree"
            items.append((item.name, item, is_dir))

        # Sort directories first, then files, both alphabetically
        items.sort(key=lambda x: (not x[2], x[0].lower()))

        for name, item, is_dir in items:
            # Git tree lookups always use POSIX forward slashes
            current_path = f"{path_prefix}/{name}" if path_prefix else name

            display_name = (
                f"{self.folder_icon} {name}" if is_dir else f"{self.file_icon} {name}"
            )

            if is_dir:
                dir_id = self.files_tree.insert(
                    parent_id, "end", text=display_name, tags=("directory",)
                )

                self.file_items[dir_id] = ("directory", current_path)
                self.build_tree_recursive(dir_id, item, current_path)
            else:
                file_id = self.files_tree.insert(
                    parent_id, "end", text=display_name, tags=("file",)
                )

                self.file_items[file_id] = ("file", current_path)

    def worker(self) -> None:
        """Background worker thread for opening git repositories."""
        while True:
            request_id, repo_path, task = self.work_queue.get()

            if task == "load_repo":
                try:
                    repo = git.Repo(repo_path)
                    self.result_queue.put((request_id, "repo_loaded", repo))
                except (OSError, ValueError, git.GitError) as e:
                    self.result_queue.put((request_id, "repo_load_failed", e))

            self.work_queue.task_done()

    def process_queue(self) -> None:
        """Poll worker results and handle deferred shutdown on the Tk main thread."""
        if self.shutdown_requested:
            self.graceful_shutdown()
            return

        while True:
            try:
                request_id, message, data = self.result_queue.get_nowait()
            except queue.Empty:
                break

            # Discard stale results superseded by a newer repository load request
            if request_id != self.load_request_id:
                if (message == "repo_loaded") and isinstance(data, git.Repo):
                    self.close_repo(data)

                continue

            if (message == "repo_loaded") and isinstance(data, git.Repo):
                self.close_repo(self.repo)
                self.repo = data
                repo_root = self.get_repo_root_path(self.repo)
                repo_name = self.get_repo_display_name(self.repo)
                self.repo_path_var.set(repo_root)
                self.save_config(repo_root)
                self.status_var.set(f"Repository loaded: {repo_name}")
                self.tags_by_name = {}
                self.populate_tags()
                self.load_btn["state"] = "normal"
            elif message == "repo_load_failed":
                self.close_repo(self.repo)
                self.repo = None
                self.tags_by_name = {}
                self.current_tag_name = None
                self.status_var.set("Error loading repository")
                self.clear_tags_tree()
                self.clear_files_tree()
                self.load_btn["state"] = "normal"
                messagebox.showerror("Error", f"Failed to load repository: {data}")

        if not self.is_destroyed:
            self.queue_after_id = self.root.after(100, self.process_queue)

    def handle_sigint(self, signum: int, frame: Any) -> None:
        """Defer shutdown to the Tk main thread when interrupted with Ctrl+C."""
        self.shutdown_requested = True

    def run(self) -> None:
        """Start the Tkinter event loop."""
        self.root.mainloop()

    def graceful_shutdown(self, *args: Any) -> None:
        """Cleanly cancel timers, close git handles, and destroy the window."""
        if self.is_destroyed:
            return

        self.is_destroyed = True
        print("\nExiting Eratop...")

        if self.queue_after_id is not None:
            try:
                self.root.after_cancel(self.queue_after_id)
            except tk.TclError:
                pass

            self.queue_after_id = None

        self.close_repo(self.repo)
        self.repo = None

        try:
            self.root.destroy()
        except tk.TclError:
            pass


def main() -> None:
    """Parse CLI arguments and launch the Eratop application."""
    parser = argparse.ArgumentParser(
        prog="eratop",
        description="Explore files across git tags in a repository.",
    )

    parser.add_argument(
        "path",
        nargs="?",
        help="Optional path to a git repository (or subdirectory inside one)",
    )

    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"Eratop {load_app_version()}",
    )

    args = parser.parse_args()
    app = EratopApp(initial_path=args.path)
    app.run()


if __name__ == "__main__":
    main()
