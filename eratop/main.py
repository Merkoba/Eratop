from __future__ import annotations

from datetime import datetime, timezone
from tkinter import ttk, messagebox
from typing import Any

import tkinter as tk
import subprocess
import os
import json
import git  # type: ignore
import tempfile
import threading
import queue
import signal

WIDTH: int = 640
HEIGHT: int = 680


class DirectoryBrowser:
    def __init__(
        self,
        parent: Any,
        title: str = "Select Directory",
        initial_dir: str | None = None,
    ) -> None:
        self.result: str | None = None
        self.selected_path: str = initial_dir or os.path.expanduser("~")
        self.width: int = 600
        self.height: int = 600

        # Create dialog window
        self.dialog: tk.Toplevel = tk.Toplevel(parent)
        self.dialog.title(title)
        self.dialog.geometry(f"{self.width}x{self.height}")
        self.dialog.minsize(self.width, self.height)
        self.dialog.grab_set()  # Make dialog modal
        self.dialog.transient(parent)

        # Center the dialog on the parent window, not the entire screen
        self.dialog.update_idletasks()
        parent_x: int = parent.winfo_x()
        parent_y: int = parent.winfo_y()
        parent_width: int = parent.winfo_width()
        parent_height: int = parent.winfo_height()

        # Calculate center position relative to parent
        x: int = parent_x + (parent_width // 2) - (self.width // 2)
        y: int = parent_y + (parent_height // 2) - (self.height // 2)

        # Ensure the dialog stays within screen bounds
        screen_width: int = self.dialog.winfo_screenwidth()
        screen_height: int = self.dialog.winfo_screenheight()

        x = max(0, min(x, screen_width - self.width))
        y = max(0, min(y, screen_height - self.height))

        self.dialog.geometry(f"{self.width}x{self.height}+{x}+{y}")

        # Track last key pressed for cycling
        self.last_key: str | None = None
        self.last_key_time: float = 0
        self.current_match_index: int = -1

        self.setup_ui()
        self.populate_tree(self.selected_path)

        # Set focus to tree after everything is set up
        self.tree.focus_set()

    def setup_ui(self) -> None:
        # Path display
        path_frame = ttk.Frame(self.dialog)
        path_frame.pack(fill="x", padx=10, pady=5)

        ttk.Label(path_frame, text="Path:").pack(side="left")
        self.path_var: tk.StringVar = tk.StringVar(value=self.selected_path)
        self.path_entry = ttk.Entry(path_frame, textvariable=self.path_var)
        self.path_entry.pack(side="left", fill="x", expand=True, padx=(5, 0))
        self.path_entry.bind("<Return>", self.on_path_entry_change)

        # Directory tree
        tree_frame = ttk.Frame(self.dialog)
        tree_frame.pack(fill="both", expand=True, padx=10, pady=5)

        self.tree = ttk.Treeview(tree_frame, show="tree")

        scrollbar = ttk.Scrollbar(
            tree_frame, orient="vertical", command=self.tree.yview
        )

        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Bind events
        self.tree.bind("<Button-1>", self.on_single_click)
        self.tree.bind("<Double-Button-1>", self.on_double_click)
        self.tree.bind("<KeyPress>", self.on_key_press)

        self.tree.bind("<Return>", self.on_double_click)
        self.tree.bind("<Shift-Return>", lambda e: self.ok_clicked())
        self.tree.bind("<Control-Return>", lambda e: self.ok_clicked())

        # Buttons
        button_frame = ttk.Frame(self.dialog)
        button_frame.pack(fill="x", padx=10, pady=5)

        ttk.Button(button_frame, text="OK", command=self.ok_clicked).pack(
            side="right", padx=(5, 0)
        )

        ttk.Button(button_frame, text="Close", command=self.cancel_clicked).pack(
            side="right"
        )

    def populate_tree(self, path: str) -> None:
        # Clear existing items
        for item in self.tree.get_children():
            self.tree.delete(item)

        try:
            # Add parent directory option (except for root)
            parent_dir = os.path.dirname(path)

            if parent_dir != path:  # Not root directory
                self.tree.insert(
                    "", "end", values=(parent_dir,), text="📁 ..", tags=("parent",)
                )

            # List directories in current path
            items: list[tuple[str, str, str]] = []

            for item in os.listdir(path):
                item_path = os.path.join(path, item)

                if os.path.isdir(item_path):
                    # Show hidden directories but mark them differently
                    if item.startswith("."):
                        items.append((item, item_path, "🔒"))  # Hidden folder icon
                    else:
                        items.append((item, item_path, "📁"))  # Regular folder icon

            # Sort items (hidden folders first, then regular)
            items.sort(key=lambda x: (not x[0].startswith("."), x[0].lower()))

            # Add directories to tree
            for item_name, item_path, icon in items:
                self.tree.insert(
                    "", "end", values=(item_path,), text=f"{icon} {item_name}"
                )

        except PermissionError:
            self.tree.insert("", "end", text="❌ Permission denied")
        except Exception as e:
            self.tree.insert("", "end", text=f"❌ Error: {str(e)}")

        # Select and focus the first available item
        children = self.tree.get_children()

        if children:
            first_item = children[0]
            self.tree.selection_set(first_item)
            self.tree.focus(first_item)
            self.tree.see(first_item)

    def on_single_click(self, event: Any) -> None:
        # Get the item that was clicked
        item = self.tree.identify("item", event.x, event.y)  # type: ignore

        if item:
            # Select the item
            self.tree.selection_set(item)
            values = self.tree.item(item, "values")

            if values:
                self.selected_path = values[0]
                self.path_var.set(self.selected_path)
                print(f"Debug: Selected path: {self.selected_path}")

    def on_double_click(self, event: Any) -> None:
        item = None

        if event.keysym == "Return":
            # For keyboard, use the item that currently has focus (from arrow navigation)
            item = self.tree.focus()
        else:
            # For mouse, use the coordinates to ensure we clicked ON an item
            item = self.tree.identify("item", event.x, event.y)

        if item:
            self.tree.selection_set(item)
            values = self.tree.item(item, "values")

            if values:
                new_path = values[0]
                self.selected_path = new_path
                self.path_var.set(self.selected_path)
                self.populate_tree(new_path)
                print(f"Debug: Navigated to: {new_path}")

    def ok_clicked(self) -> None:
        self.result = self.selected_path
        self.dialog.destroy()

    def cancel_clicked(self) -> None:
        self.result = None
        self.dialog.destroy()

    def show(self) -> str | None:
        self.dialog.wait_window()
        return self.result

    def on_path_entry_change(self, event: Any) -> None:
        new_path = self.path_var.get()

        if os.path.isdir(new_path):
            self.selected_path = new_path
            self.populate_tree(new_path)
        else:
            # Maybe show an error or just revert to the last valid path
            self.path_var.set(self.selected_path)

    def on_key_press(self, event: Any) -> None:
        import time

        char = event.char.lower()

        if not char.isalnum():
            return

        current_time = time.time()

        # Reset cycling if different key or timeout (1 second)
        if (char != self.last_key) or ((current_time - self.last_key_time) > 1.0):
            self.last_key = char
            self.current_match_index = -1

        self.last_key_time = current_time

        # Find all matching items
        matching_items: list[str] = []

        for item_id in self.tree.get_children():
            item_text = self.tree.item(item_id, "text")

            # Extract the name from "📁 name" or "🔒 name"
            if " " in item_text:
                name = item_text.split(" ", 1)[1]

                if name.lower().startswith(char):
                    matching_items.append(item_id)

        if not matching_items:
            return

        # Cycle through matches
        self.current_match_index = (self.current_match_index + 1) % len(matching_items)
        selected_item = matching_items[self.current_match_index]
        self.tree.selection_set(selected_item)
        self.tree.see(selected_item)

        # Update selected path for consistency (but not for "..")
        item_text = self.tree.item(selected_item, "text")

        if ".." not in item_text:
            values = self.tree.item(selected_item, "values")

            if values:
                self.selected_path = values[0]
                self.path_var.set(self.selected_path)


class EratopApp:
    def __init__(self) -> None:
        self.root: tk.Tk = tk.Tk()
        self.root.title("Eratop - Tag Explorer")
        self.root.geometry(f"{WIDTH}x{HEIGHT}")

        # Set the window icon
        icon_path = os.path.join(os.path.dirname(__file__), "icon.png")

        if os.path.exists(icon_path):
            try:
                self.root.iconphoto(False, tk.PhotoImage(file=icon_path))
            except Exception as e:
                print(f"Warning: Could not load icon: {e}")

        self.config_dir: str = os.path.expanduser("~/.config/eratop")
        self.config_file: str = os.path.join(self.config_dir, "data.json")
        self.repo: git.Repo | None = None
        self.repo_cache: dict[str, git.Repo] = {}
        self.tags_by_name: dict[str, git.TagReference] = {}

        # Threading and queue for async operations
        self.work_queue: queue.Queue[tuple[str, str]] = queue.Queue()
        self.result_queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.worker_thread = threading.Thread(target=self.worker, daemon=True)
        self.worker_thread.start()
        self.root.after(100, self.process_queue)

        # Sorting state
        self.sort_column: str = "age"  # Default to sorting by age
        self.sort_ascending: bool = False  # Default to descending (newest first)

        self.setup_config()
        self.setup_icons()
        self.setup_ui()
        self.load_previous_location()

        # Handle graceful shutdown
        signal.signal(signal.SIGINT, self.graceful_shutdown)
        self.root.protocol("WM_DELETE_WINDOW", self.graceful_shutdown)

    def setup_icons(self) -> None:
        """Setup icons for file tree"""
        # Create simple text-based icons for files and directories
        self.file_icon: str = "📄"
        self.folder_icon: str = "📁"
        self.folder_open_icon: str = "📂"

    def setup_config(self) -> None:
        """Create config directory and file if they don't exist"""
        if not os.path.exists(self.config_dir):
            os.makedirs(self.config_dir)

        if not os.path.exists(self.config_file):
            default_config = {"last_repo_path": ""}

            with open(self.config_file, "w") as f:
                json.dump(default_config, f)

    def save_config(self, repo_path: str) -> None:
        """Save the current repository path to config"""
        config = {"last_repo_path": repo_path}

        with open(self.config_file, "w") as f:
            json.dump(config, f)

    def load_config(self) -> Any:
        """Load configuration from file"""
        try:
            with open(self.config_file, "r") as f:
                return json.load(f)
        except Exception:
            return {"last_repo_path": ""}

    def setup_ui(self) -> None:
        # Repository selection section
        repo_frame = ttk.LabelFrame(self.root, text="Path to a Directory")
        repo_frame.pack(fill="x", padx=10, pady=5)

        # Path entry for repository
        self.repo_path_var: tk.StringVar = tk.StringVar()
        path_entry = ttk.Entry(repo_frame, textvariable=self.repo_path_var, width=30)
        path_entry.pack(side="left", padx=5, pady=5, expand=True, fill="x")

        # Bind Enter key to load repository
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

        # Create main container for tags and files
        main_container = ttk.PanedWindow(self.root, orient="vertical")
        main_container.pack(fill="both", expand=True, padx=10, pady=5)

        # Git tags list (top half)
        tags_frame = ttk.LabelFrame(main_container, text="Tags")
        main_container.add(tags_frame, weight=1)

        # Create treeview for tags with columns
        columns = ("tag", "age")

        self.tags_tree = ttk.Treeview(
            tags_frame, columns=columns, show="headings", height=10
        )

        # Configure columns
        self.tags_tree.heading(
            "tag", text="Name", command=lambda: self.sort_tags_by_column("tag")
        )

        self.tags_tree.heading(
            "age", text="Age", command=lambda: self.sort_tags_by_column("age")
        )

        self.tags_tree.column("tag", width=200)
        self.tags_tree.column("age", width=200)

        # Scrollbar for treeview
        scrollbar = ttk.Scrollbar(
            tags_frame, orient="vertical", command=self.tags_tree.yview
        )

        self.tags_tree.configure(yscrollcommand=scrollbar.set)

        # Pack treeview and scrollbar
        self.tags_tree.pack(side="left", fill="both", expand=True, padx=(5, 0), pady=5)
        scrollbar.pack(side="right", fill="y", pady=5)

        # File viewer section (bottom half)
        files_frame = ttk.LabelFrame(main_container, text="Files")
        main_container.add(files_frame, weight=1)

        # Create treeview for files
        self.files_tree = ttk.Treeview(files_frame, show="tree", height=10)

        # Scrollbar for files treeview
        files_scrollbar = ttk.Scrollbar(
            files_frame, orient="vertical", command=self.files_tree.yview
        )

        self.files_tree.configure(yscrollcommand=files_scrollbar.set)

        # Pack files treeview and scrollbar
        self.files_tree.pack(side="left", fill="both", expand=True, padx=(5, 0), pady=5)
        files_scrollbar.pack(side="right", fill="y", pady=5)

        # Bind single-click event for tags and files
        self.tags_tree.bind("<Button-1>", self.on_tag_click)
        self.files_tree.bind("<Double-Button-1>", self.on_file_click)
        self.files_tree.bind("<Return>", self.on_file_click)

    def browse_repository(self) -> None:
        """Browse for a git repository directory"""
        config = self.load_config()
        initial_dir = config.get("last_repo_path", "") or os.path.expanduser("~")

        # Make sure the initial directory exists, fallback to home if not
        if not os.path.exists(initial_dir):
            initial_dir = os.path.expanduser("~")

        # Use custom directory browser instead of system dialog
        browser = DirectoryBrowser(
            self.root, title="Select Repository Directory", initial_dir=initial_dir
        )

        directory = browser.show()

        # Debug: Print what was returned by the dialog
        print(f"Debug: Directory dialog returned: '{directory}'")

        # Handle different cases where directory might be empty or invalid
        if directory and directory.strip():
            directory = directory.strip()
            print(f"Debug: Using directory: '{directory}'")
            # Auto-detect git repository
            git_repo_path = self.find_git_repository(directory)
            # Update the path entry to show the detected git root
            self.repo_path_var.set(git_repo_path)
            self.load_repository(git_repo_path)
        else:
            print("Debug: No directory selected or directory is empty")
            self.status_var.set("No directory selected")

    def load_repository_action(self) -> None:
        directory = self.repo_path_var.get().strip()

        if directory:
            # Auto-detect git repository
            git_repo_path = self.find_git_repository(directory)
            # Update the path entry to show the detected git root (in case it changed)
            self.repo_path_var.set(git_repo_path)
            self.load_repository(git_repo_path)
        else:
            self.status_var.set("Please enter a directory path")

    def find_git_repository(self, directory: str) -> str:
        """Find the git repository by looking for .git directory in current or parent directories"""
        if (not directory) or (not os.path.exists(directory)):
            return directory

        current_dir = os.path.abspath(directory)
        print(f"Debug: Starting search from: {current_dir}")

        # First check if the selected directory itself is a git repo
        git_path = os.path.join(current_dir, ".git")
        print(f"Debug: Checking {git_path}")

        if os.path.exists(git_path):
            print(f"Debug: Found .git in {current_dir}")
            return current_dir

        # Then check parent directories
        while current_dir != os.path.dirname(current_dir):  # Stop at root
            parent_dir = os.path.dirname(current_dir)
            git_path = os.path.join(parent_dir, ".git")
            print(f"Debug: Checking parent {git_path}")

            if os.path.exists(git_path):
                print(f"Debug: Found .git in parent {parent_dir}")
                return parent_dir

            current_dir = parent_dir

        # If no .git found, return the original directory
        print(f"Debug: No .git found, returning original: {directory}")
        return directory

    def get_directory_stats(self, path: str) -> tuple[int, int, int]:
        """Calculate directory statistics: number of dirs, files, and total size"""
        num_dirs = 0
        num_files = 0
        total_size = 0

        try:
            for root, dirs, files in os.walk(path):
                # Filter out all dotfiles/dotdirectories (starting with '.')
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                files = [f for f in files if not f.startswith(".")]
                num_dirs += len(dirs)

                for file in files:
                    try:
                        file_path = os.path.join(root, file)

                        if os.path.exists(file_path) and not os.path.islink(file_path):
                            total_size += os.path.getsize(file_path)
                            num_files += 1
                    except (OSError, IOError):
                        # Skip files that can't be accessed
                        pass
        except (OSError, IOError):
            # If we can't walk the directory, return zeros
            pass

        return num_dirs, num_files, total_size

    def get_commit_stats(self, commit: git.Commit) -> tuple[int, int, int]:
        """Calculate directory statistics for a specific git commit"""
        num_dirs: set[str] = set()  # Use set to avoid counting duplicate directories
        num_files = 0
        total_size = 0

        try:
            # Iterate through all blobs (files) in the commit tree
            for item in commit.tree.traverse():
                if isinstance(item, git.Blob) and (item.type == "blob"):  # It's a file
                    # Skip dotfiles
                    if not item.name.startswith("."):
                        num_files += 1
                        total_size += item.size

                        # Add all parent directories to the set (excluding dotdirs)
                        path_parts = str(item.path).split("/")

                        for i in range(len(path_parts) - 1):  # Exclude the file itself
                            dir_path = "/".join(path_parts[: i + 1])

                            if not any(
                                part.startswith(".") for part in path_parts[: i + 1]
                            ):
                                num_dirs.add(dir_path)
        except Exception as e:
            # If we can't traverse the commit, return zeros
            print(f"Error getting commit stats: {e}")
            pass

        return len(num_dirs), num_files, total_size

    def format_size(self, size_bytes: int | float) -> str:
        """Format size in bytes to human-readable format"""
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        else:
            return f"{size_bytes / (1024 * 1024):.1f} MB"

    def format_number(self, number: int) -> str:
        """Format number with comma separators"""
        return f"{number:,}"

    def load_previous_location(self) -> None:
        """Load the previously used repository if it exists"""
        config = self.load_config()
        last_path = config.get("last_repo_path", "")

        if last_path and os.path.exists(last_path):
            self.load_repository(last_path)

    def load_repository(self, repo_path: str) -> None:
        """Load git repository and populate tags asynchronously"""
        self.tags_by_name = {}

        if repo_path in self.repo_cache:
            self.repo = self.repo_cache[repo_path]

            self.status_var.set(
                f"Repository loaded from cache: {os.path.basename(repo_path)}"
            )

            self.populate_tags()
            return

        self.status_var.set("Loading repository...")
        self.load_btn["state"] = "disabled"
        self.work_queue.put((repo_path, "load_repo"))

    def sort_tags_by_column(self, column: str) -> None:
        """Toggle sorting by the specified column (tag or age)"""
        # If clicking the same column, toggle direction; otherwise set to ascending
        if self.sort_column == column:
            self.sort_ascending = not self.sort_ascending
        else:
            self.sort_column = column
            self.sort_ascending = True

        # Refresh the tags list with new sorting
        self.populate_tags()

    def update_column_headers(self) -> None:
        """Update column headers to show sort direction indicators"""
        # Reset both headers to default text
        name_text = "Name"
        age_text = "Age"

        # Add sort indicator to the active column
        if self.sort_column == "tag":
            indicator = " ▲" if self.sort_ascending else " ▼"
            name_text += indicator
        elif self.sort_column == "age":
            indicator = " ▲" if self.sort_ascending else " ▼"
            age_text += indicator

        # Update the column headers while preserving the command
        self.tags_tree.heading(
            "tag", text=name_text, command=lambda: self.sort_tags_by_column("tag")
        )

        self.tags_tree.heading(
            "age", text=age_text, command=lambda: self.sort_tags_by_column("age")
        )

    def populate_tags(self) -> None:
        """Populate the tags treeview with git tags"""
        # Clear existing items
        for item in self.tags_tree.get_children():
            self.tags_tree.delete(item)

        if not self.repo:
            return

        try:
            tag_refs = list(self.repo.tags)
            self.tags_by_name = {tag.name: tag for tag in tag_refs}

            if not tag_refs:
                self.tags_tree.insert("", "end", values=("No tags found", ""))
                return

            # Sort tags based on current sort settings
            if self.sort_column == "tag":
                # Sort alphabetically by tag name
                sorted_tags = sorted(
                    tag_refs,
                    key=lambda t: t.name.lower(),
                    reverse=not self.sort_ascending,
                )
            else:  # sort_column == "age"
                # Sort by commit date (internal timestamp)
                sorted_tags = sorted(
                    tag_refs,
                    key=lambda t: t.commit.committed_date,
                    reverse=not self.sort_ascending,
                )

            for tag in sorted_tags:
                tag_name = tag.name
                age = self.calculate_age(tag.commit.committed_date)
                self.tags_tree.insert("", "end", values=(tag_name, age))

            # Auto-select the first tag and load its files
            if sorted_tags:
                first_item = self.tags_tree.get_children()[0]
                self.tags_tree.selection_set(first_item)
                self.tags_tree.focus(first_item)

                # Load files for the first tag
                first_tag = sorted_tags[0]

                try:
                    commit = first_tag.commit
                    self.populate_files_tree(commit)
                    self.update_status_for_tag(first_tag)
                except Exception as e:
                    messagebox.showerror(
                        "Error", f"Failed to load files for first tag: {str(e)}"
                    )

            # Update column headers to show current sort direction
            self.update_column_headers()

        except Exception as e:
            self.status_var.set("Error loading tags")
            messagebox.showerror("Error", f"Failed to load tags: {str(e)}")

    def clear_tags_tree(self) -> None:
        self.tags_tree.delete(*self.tags_tree.get_children())

    def get_tag_by_name(self, tag_name: str) -> git.TagReference | None:
        if not self.repo:
            return None

        name = str(tag_name)

        if name in self.tags_by_name:
            return self.tags_by_name[name]

        try:
            for tag in self.repo.tags:
                if tag.name == name:
                    self.tags_by_name[name] = tag
                    return tag
        except Exception as e:
            print(f"Error looking up tag {name}: {e}")

        return None

    def calculate_age(self, timestamp: int | float) -> str:
        """Calculate human-readable age from timestamp"""
        now = datetime.now(timezone.utc)
        commit_date = datetime.fromtimestamp(timestamp, timezone.utc)
        diff = now - commit_date

        # Calculate different time units
        seconds = diff.total_seconds()
        minutes = seconds / 60
        hours = minutes / 60
        days = hours / 24
        weeks = days / 7
        months = days / 30.44  # Average month length
        years = days / 365.25  # Account for leap years
        decades = years / 10
        centuries = years / 100
        millennia = years / 1000

        # Helper function for singular/plural
        def pluralize(value: float, singular: str, plural: str) -> str:
            rounded_value = round(value, 1)
            unit = singular if rounded_value == 1.0 else plural

            # Format number without decimal if it's a whole number
            if rounded_value == int(rounded_value):
                formatted_value = str(int(rounded_value))
            else:
                formatted_value = f"{rounded_value:.1f}"

            return f"{formatted_value} {unit} ago"

        # Return appropriate unit with 1 decimal place and proper singular/plural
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

    def update_status_for_tag(self, tag: git.TagReference) -> None:
        """Update status with statistics for a given tag"""
        try:
            if not self.repo:
                return

            commit = tag.commit
            tag_name = tag.name
            repo_name = os.path.basename(self.repo.working_dir)
            num_dirs, num_files, total_size = self.get_commit_stats(commit)
            size_str = self.format_size(total_size)
            dirs_str = self.format_number(num_dirs)
            files_str = self.format_number(num_files)

            self.status_var.set(
                f"Repo: {repo_name} | Tag: {tag_name} | {dirs_str} dirs | {files_str} files | {size_str}"
            )
        except Exception as e:
            self.status_var.set(f"Error getting stats for tag {tag.name}")
            print(f"Error in update_status_for_tag: {e}")

    def on_tag_click(self, event: Any) -> None:
        """Handle tag selection and populate file tree"""
        # Get the item that was clicked directly from the event
        clicked_item = self.tags_tree.identify_row(event.y)

        if not clicked_item:
            return

        # Select the clicked item
        self.tags_tree.selection_set(clicked_item)
        item = self.tags_tree.item(clicked_item)

        # Ensure the tag name is treated as a string, as the treeview might convert numeric strings to numbers
        tag_name = str(item["values"][0])

        if tag_name == "No tags found":
            return

        if not self.repo:
            return

        try:
            # Get the tag object and its commit
            tag = self.get_tag_by_name(tag_name)

            if not tag:
                messagebox.showerror("Error", f"Tag {tag_name} not found")
                return

            commit = tag.commit

            # Update status with statistics for this tag
            self.update_status_for_tag(tag)

            # Populate file tree with files from this commit
            self.populate_files_tree(commit)

        except Exception as e:
            messagebox.showerror(
                "Error", f"Failed to load files for tag {tag_name}: {str(e)}"
            )

    def on_file_click(self, event: Any) -> None:
        """Handle file selection and open file in editor"""
        selection = self.files_tree.selection()

        if not selection:
            return

        item_id = selection[0]
        item_data = self.files_tree.item(item_id)

        # Check if this is a file (not a directory)
        if item_data.get("tags") and ("file" in item_data["tags"]):
            file_path = item_data["tags"][1]  # Relative path stored in tags

            try:
                tag_selection = self.tags_tree.selection()

                if not tag_selection:
                    messagebox.showerror("Error", "No tag selected")
                    return

                tag_item = self.tags_tree.item(tag_selection[0])
                tag_name = str(tag_item["values"][0])

                if tag_name == "No tags found":
                    return

                tag = self.get_tag_by_name(tag_name)

                if not tag:
                    messagebox.showerror("Error", f"Tag {tag_name} not found")
                    return

                commit = tag.commit

                # Extract file content from the commit
                file_content = self.get_file_content_from_commit(commit, file_path)

                if file_content is None:
                    messagebox.showerror(
                        "Error", f"Could not read file content from tag {tag_name}"
                    )

                    return

                # Create temporary file
                temp_file = self.create_temp_file(file_path, file_content, tag_name)

                # Open temporary file in default editor
                subprocess.run(["xdg-open", temp_file], check=False)

            except Exception as e:
                messagebox.showerror("Error", f"Failed to open file: {str(e)}")

    def get_file_content_from_commit(self, commit: git.Commit, file_path: str) -> Any:
        """Extract file content from a specific commit"""
        try:
            # Get the blob object for the file
            blob = commit.tree[file_path]

            # Return the file content as bytes
            return blob.data_stream.read()

        except KeyError:
            # File doesn't exist in this commit
            return None
        except Exception as e:
            print(f"Error reading file {file_path} from commit: {e}")
            return None

    def create_temp_file(
        self, original_path: str, content: bytes | str, tag_name: str
    ) -> str:
        """Create a temporary file with the content from the specific tag"""
        # Get file extension for proper syntax highlighting
        _, ext = os.path.splitext(original_path)

        # Create a meaningful temp filename
        base_name = os.path.basename(original_path)
        name_without_ext = os.path.splitext(base_name)[0]
        temp_filename = f"{name_without_ext}__{tag_name}{ext}"

        # Create temp file in system temp directory
        temp_dir = tempfile.gettempdir()
        temp_file_path = os.path.join(temp_dir, "eratop_" + temp_filename)

        # Write content to temp file
        try:
            # Try to decode as text first
            if isinstance(content, bytes):
                try:
                    text_content = content.decode("utf-8")
                    with open(temp_file_path, "w", encoding="utf-8") as f:
                        f.write(text_content)
                except UnicodeDecodeError:
                    # If it's binary content, write as binary
                    with open(temp_file_path, "wb") as f:
                        f.write(content)
            else:
                with open(temp_file_path, "w", encoding="utf-8") as f:
                    f.write(content)

            return temp_file_path

        except Exception as e:
            raise Exception(f"Failed to create temporary file: {e}")

    def populate_files_tree(self, commit: git.Commit) -> None:
        """Populate the file tree with files from the given commit"""
        # Clear existing items
        for item in self.files_tree.get_children():
            self.files_tree.delete(item)

        try:
            repo_path = self.repo_path_var.get()

            # Get the tree object from the commit
            tree = commit.tree

            # Build directory structure
            self.build_tree_recursive("", tree, "", repo_path)
        except Exception as e:
            messagebox.showerror("Error", f"Failed to populate file tree: {str(e)}")

    def clear_files_tree(self) -> None:
        self.files_tree.delete(*self.files_tree.get_children())

    def build_tree_recursive(
        self, parent_id: str, tree_obj: Any, path_prefix: str, repo_path: str
    ) -> None:
        """Recursively build the file tree"""
        items: list[tuple[str, Any, bool]] = []

        # Collect all items and sort them (directories first, then files)
        for item in tree_obj:
            is_dir = item.type == "tree"
            items.append((item.name, item, is_dir))

        # Sort: directories first, then files, both alphabetically
        items.sort(key=lambda x: (not x[2], x[0].lower()))

        for name, item, is_dir in items:
            current_path = os.path.join(path_prefix, name) if path_prefix else name
            display_name = (
                f"{self.folder_icon} {name}" if is_dir else f"{self.file_icon} {name}"
            )

            if is_dir:
                # Create directory node
                dir_id = self.files_tree.insert(
                    parent_id,
                    "end",
                    text=display_name,
                    tags=("directory", current_path),
                )

                # Recursively add subdirectories and files
                self.build_tree_recursive(dir_id, item, current_path, repo_path)
            else:
                # Create file node with relative path for git operations
                self.files_tree.insert(
                    parent_id, "end", text=display_name, tags=("file", current_path)
                )

    def worker(self) -> None:
        while True:
            repo_path, task = self.work_queue.get()

            if task == "load_repo":
                try:
                    repo = git.Repo(repo_path)
                    self.result_queue.put(("repo_loaded", repo))
                except Exception as e:
                    self.result_queue.put(("repo_load_failed", e))
            self.work_queue.task_done()

    def process_queue(self) -> None:
        try:
            message, data = self.result_queue.get_nowait()
            self.repo = data

            if self.repo and (message == "repo_loaded"):
                self.repo_path_var.set(str(self.repo.working_dir))
                self.save_config(str(self.repo.working_dir))

                self.status_var.set(
                    f"Repository loaded: {os.path.basename(self.repo.working_dir)}"
                )

                self.tags_by_name = {}
                self.populate_tags()
                self.load_btn["state"] = "normal"
            elif message == "repo_load_failed":
                self.status_var.set("Error loading repository")
                self.clear_tags_tree()
                self.clear_files_tree()
                messagebox.showerror("Error", f"Failed to load repository: {data}")
                self.load_btn["state"] = "normal"
        except queue.Empty:
            pass

        self.root.after(100, self.process_queue)

    def run(self) -> None:
        self.root.mainloop()

    def graceful_shutdown(self, *args: Any) -> None:
        """Handle graceful shutdown of the application."""
        print("\nExiting Eratop...")
        self.root.destroy()


def main() -> None:
    app = EratopApp()
    app.run()


if __name__ == "__main__":
    main()
