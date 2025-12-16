from __future__ import annotations

from datetime import datetime, timezone
from tkinter import ttk, messagebox
from typing import Any

import tkinter as tk
import subprocess
import os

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
        self.tree.bind("<BackSpace>", self.on_backspace)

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

    def on_backspace(self, event: Any) -> None:
        # Iterate through tree items to find the parent link ("..")
        parent_path: str | None = None

        for child_id in self.tree.get_children():
            # Check if this item has the "parent" tag set in populate_tree
            item_tags = self.tree.item(child_id, "tags")

            if "parent" in item_tags:
                values = self.tree.item(child_id, "values")

                if values:
                    parent_path = values[0]

                break

        # If a parent path was found, navigate to it
        if parent_path:
            self.selected_path = parent_path
            self.path_var.set(self.selected_path)
            self.populate_tree(self.selected_path)
            print(f"Debug: Backspaced to: {self.selected_path}")