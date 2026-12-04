from __future__ import annotations

import os
import time
import tkinter as tk
from tkinter import ttk
from typing import Any


class DirectoryBrowser:
    def __init__(
        self,
        parent: Any,
        title: str = "Select Directory",
        initial_dir: str | None = None,
    ) -> None:
        self.result: str | None = None
        start_dir = self.normalize_path(initial_dir or os.path.expanduser("~"))

        if not os.path.isdir(start_dir):
            start_dir = os.path.abspath(os.path.expanduser("~"))

        self.current_dir: str = start_dir
        self.selected_path: str = start_dir
        self.item_paths: dict[str, str] = {}
        self.width: int = 600
        self.height: int = 600

        # Create dialog window
        self.dialog: tk.Toplevel = tk.Toplevel(parent)
        self.dialog.title(title)
        self.dialog.geometry(f"{self.width}x{self.height}")
        self.dialog.minsize(self.width, self.height)
        self.dialog.transient(parent)

        # Center the dialog on the parent window while staying on screen
        self.dialog.update_idletasks()
        parent_x: int = parent.winfo_x()
        parent_y: int = parent.winfo_y()
        parent_width: int = parent.winfo_width()
        parent_height: int = parent.winfo_height()

        x: int = parent_x + (parent_width // 2) - (self.width // 2)
        y: int = parent_y + (parent_height // 2) - (self.height // 2)

        screen_width: int = self.dialog.winfo_screenwidth()
        screen_height: int = self.dialog.winfo_screenheight()
        x = max(0, min(x, screen_width - self.width))
        y = max(0, min(y, screen_height - self.height))
        self.dialog.geometry(f"{self.width}x{self.height}+{x}+{y}")

        # Track last key pressed for type-ahead cycling
        self.last_key: str | None = None
        self.last_key_time: float = 0.0
        self.current_match_index: int = -1

        self.setup_ui()
        self.populate_tree(self.current_dir)

        # Wait until viewable before grabbing focus to avoid Wayland/WM grab errors
        try:
            self.dialog.wait_visibility()
            self.dialog.grab_set()
        except tk.TclError:
            pass

        self.tree.focus_set()

    def normalize_path(self, path: str) -> str:
        """Expand user home shortcuts and strip trailing slashes safely."""
        expanded = os.path.expanduser(path.strip())
        return os.path.abspath(expanded)

    def setup_ui(self) -> None:
        """Build the directory browser dialog widgets and bindings."""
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

        # Bind navigation and selection events
        self.tree.bind("<<TreeviewSelect>>", self.on_tree_select)
        self.tree.bind("<Double-Button-1>", self.on_double_click)
        self.tree.bind("<KeyPress>", self.on_key_press)
        self.tree.bind("<Return>", self.on_double_click)
        self.tree.bind("<Shift-Return>", lambda e: self.ok_clicked())
        self.tree.bind("<Control-Return>", lambda e: self.ok_clicked())
        self.tree.bind("<BackSpace>", self.on_backspace)
        self.dialog.bind("<Escape>", lambda e: self.cancel_clicked())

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
        """Populate the treeview with subdirectories of path."""
        normalized_path = self.normalize_path(path)
        self.current_dir = normalized_path
        self.selected_path = normalized_path
        self.path_var.set(normalized_path)
        self.item_paths.clear()

        for item in self.tree.get_children():
            self.tree.delete(item)

        try:
            # Add parent directory entry except at filesystem root
            parent_dir = os.path.dirname(normalized_path)

            if parent_dir != normalized_path:
                parent_id = self.tree.insert(
                    "", "end", text="📁 ..", tags=("parent",)
                )

                self.item_paths[parent_id] = parent_dir

            # Collect subdirectories in the current path
            items: list[tuple[str, str, str]] = []

            for entry_name in os.listdir(normalized_path):
                item_path = os.path.join(normalized_path, entry_name)

                try:
                    is_dir = os.path.isdir(item_path)
                except OSError:
                    continue

                if is_dir:
                    icon = "🔒" if entry_name.startswith(".") else "📁"
                    items.append((entry_name, item_path, icon))

            # Sort hidden folders first, then regular folders alphabetically
            items.sort(key=lambda x: (not x[0].startswith("."), x[0].lower()))

            for item_name, item_path, icon in items:
                item_id = self.tree.insert(
                    "", "end", text=f"{icon} {item_name}", tags=("dir",)
                )

                self.item_paths[item_id] = item_path

        except PermissionError:
            self.tree.insert("", "end", text="❌ Permission denied", tags=("error",))
        except OSError as e:
            self.tree.insert("", "end", text=f"❌ Error: {e}", tags=("error",))

        # Select and focus the first available item
        children = self.tree.get_children()

        if children:
            first_item = children[0]
            self.tree.selection_set(first_item)
            self.tree.focus(first_item)
            self.tree.see(first_item)

    def on_tree_select(self, event: Any = None) -> None:
        """Sync selected_path and path bar with mouse or keyboard selection."""
        selection = self.tree.selection()

        if not selection:
            return

        item = selection[0]
        tags = self.tree.item(item, "tags")

        # Keep current_dir selected when highlighting ".." or an error row
        if ("parent" in tags) or ("error" in tags):
            self.selected_path = self.current_dir
            self.path_var.set(self.current_dir)
            return

        item_path = self.item_paths.get(item)

        if item_path:
            self.selected_path = item_path
            self.path_var.set(self.selected_path)

    def on_double_click(self, event: Any) -> None:
        """Navigate into the activated directory or up to the parent directory."""
        item: str = ""

        if event.keysym == "Return":
            item = self.tree.focus()
        else:
            item = str(self.tree.identify("item", event.x, event.y))  # type: ignore

        if not item:
            return

        new_path = self.item_paths.get(item)

        if new_path and os.path.isdir(new_path):
            self.populate_tree(new_path)

    def ok_clicked(self) -> None:
        """Confirm the currently selected or typed directory and close."""
        typed = self.path_var.get().strip()

        if typed:
            normalized_typed = self.normalize_path(typed)

            if os.path.isdir(normalized_typed):
                self.selected_path = normalized_typed

        self.result = self.selected_path
        self.dialog.destroy()

    def cancel_clicked(self) -> None:
        """Cancel directory selection and close the dialog."""
        self.result = None
        self.dialog.destroy()

    def show(self) -> str | None:
        """Block until the dialog closes and return the chosen path or None."""
        self.dialog.wait_window()
        return self.result

    def on_path_entry_change(self, event: Any) -> None:
        """Navigate to the path entered in the path text box."""
        raw_path = self.path_var.get().strip()

        if raw_path:
            new_path = self.normalize_path(raw_path)

            if os.path.isdir(new_path):
                self.populate_tree(new_path)
                self.tree.focus_set()
                return

        self.path_var.set(self.selected_path)

    def on_key_press(self, event: Any) -> None:
        """Jump to and cycle through folders starting with the pressed letter."""
        # Ignore shortcuts with Control or Alt modifiers
        if (event.state & 0x4) or (event.state & 0x8):
            return

        char = event.char.lower()

        if not char.isalnum():
            return

        current_time = time.time()

        # Reset cycling if a different key is pressed or 1 second has elapsed
        if (char != self.last_key) or ((current_time - self.last_key_time) > 1.0):
            self.last_key = char
            self.current_match_index = -1

        self.last_key_time = current_time
        matching_items: list[str] = []

        for item_id in self.tree.get_children():
            tags = self.tree.item(item_id, "tags")

            if ("parent" in tags) or ("error" in tags):
                continue

            item_text = self.tree.item(item_id, "text")

            # Extract folder name after the leading icon and space
            if " " in item_text:
                name = item_text.split(" ", 1)[1]

                if name.lower().startswith(char):
                    matching_items.append(item_id)

        if not matching_items:
            return

        self.current_match_index = (self.current_match_index + 1) % len(matching_items)
        selected_item = matching_items[self.current_match_index]
        self.tree.selection_set(selected_item)
        self.tree.focus(selected_item)
        self.tree.see(selected_item)

        item_path = self.item_paths.get(selected_item)

        if item_path:
            self.selected_path = item_path
            self.path_var.set(self.selected_path)

    def on_backspace(self, event: Any) -> None:
        """Navigate up to the parent directory."""
        parent_path = os.path.dirname(self.current_dir)

        if parent_path and (parent_path != self.current_dir):
            self.populate_tree(parent_path)
