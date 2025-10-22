import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import subprocess
import os
import json
import git
from datetime import datetime, timezone
import tempfile

class EratopApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Eratop - Tag Explorer")
        self.root.geometry("800x600")

        self.config_dir = os.path.expanduser("~/.config/eratop")
        self.config_file = os.path.join(self.config_dir, "data.json")
        self.repo = None

        self.setup_config()
        self.setup_icons()
        self.setup_ui()
        self.load_previous_location()

    def setup_icons(self):
        """Setup icons for file tree"""
        # Create simple text-based icons for files and directories
        self.file_icon = "📄"
        self.folder_icon = "📁"
        self.folder_open_icon = "📂"

    def setup_config(self):
        """Create config directory and file if they don't exist"""
        if not os.path.exists(self.config_dir):
            os.makedirs(self.config_dir)

        if not os.path.exists(self.config_file):
            default_config = {"last_repo_path": ""}
            with open(self.config_file, 'w') as f:
                json.dump(default_config, f)

    def save_config(self, repo_path):
        """Save the current repository path to config"""
        config = {"last_repo_path": repo_path}
        with open(self.config_file, 'w') as f:
            json.dump(config, f)

    def load_config(self):
        """Load configuration from file"""
        try:
            with open(self.config_file, 'r') as f:
                return json.load(f)
        except:
            return {"last_repo_path": ""}

    def setup_ui(self):
        # Repository selection section
        repo_frame = ttk.LabelFrame(self.root, text="Repository Path")
        repo_frame.pack(fill="x", padx=10, pady=5)

        # Path entry for repository
        self.repo_path_var = tk.StringVar()
        path_entry = ttk.Entry(repo_frame, textvariable=self.repo_path_var, width=60)
        path_entry.pack(side="left", padx=5, pady=5, expand=True, fill="x")

        # Browse button
        browse_btn = ttk.Button(repo_frame, text="Browse", command=self.browse_repository)
        browse_btn.pack(side="right", padx=5, pady=5)

        # Load button
        load_btn = ttk.Button(repo_frame, text="Load", command=self.load_repository_action)
        load_btn.pack(side="right", padx=5, pady=5)

        # Status label
        self.status_var = tk.StringVar(value="No repository selected")
        status_label = ttk.Label(self.root, textvariable=self.status_var, foreground="gray")
        status_label.pack(padx=10, pady=(0, 5))

        # Create main container for tags and files
        main_container = ttk.PanedWindow(self.root, orient="vertical")
        main_container.pack(fill="both", expand=True, padx=10, pady=5)

        # Git tags list (top half)
        tags_frame = ttk.LabelFrame(main_container, text="Tags")
        main_container.add(tags_frame, weight=1)

        # Create treeview for tags with columns
        columns = ("tag", "age")
        self.tags_tree = ttk.Treeview(tags_frame, columns=columns, show="headings", height=10)

        # Configure columns
        self.tags_tree.heading("tag", text="Name")
        self.tags_tree.heading("age", text="Age")
        self.tags_tree.column("tag", width=400)
        self.tags_tree.column("age", width=200)

        # Scrollbar for treeview
        scrollbar = ttk.Scrollbar(tags_frame, orient="vertical", command=self.tags_tree.yview)
        self.tags_tree.configure(yscrollcommand=scrollbar.set)

        # Pack treeview and scrollbar
        self.tags_tree.pack(side="left", fill="both", expand=True, padx=(5, 0), pady=5)
        scrollbar.pack(side="right", fill="y", pady=5)

        # File viewer section (bottom half)
        files_frame = ttk.LabelFrame(main_container, text="Repository Files")
        main_container.add(files_frame, weight=1)

        # Create treeview for files
        self.files_tree = ttk.Treeview(files_frame, show="tree", height=10)

        # Scrollbar for files treeview
        files_scrollbar = ttk.Scrollbar(files_frame, orient="vertical", command=self.files_tree.yview)
        self.files_tree.configure(yscrollcommand=files_scrollbar.set)

        # Pack files treeview and scrollbar
        self.files_tree.pack(side="left", fill="both", expand=True, padx=(5, 0), pady=5)
        files_scrollbar.pack(side="right", fill="y", pady=5)

        # Bind single-click event for tags and files
        self.tags_tree.bind("<Button-1>", self.on_tag_click)
        self.files_tree.bind("<Double-Button-1>", self.on_file_click)

    def browse_repository(self):
        """Browse for a git repository directory"""
        config = self.load_config()
        initial_dir = config.get("last_repo_path", "") or os.path.expanduser("~")

        directory = filedialog.askdirectory(
            title="Select Repository Directory",
            initialdir=initial_dir
        )

        if directory:
            self.load_repository(directory)

    def load_repository_action(self):
        directory = self.repo_path_var.get().strip()

        if directory:
            self.load_repository(directory)

    def load_previous_location(self):
        """Load the previously used repository if it exists"""
        config = self.load_config()
        last_path = config.get("last_repo_path", "")

        if last_path and os.path.exists(last_path):
            self.load_repository(last_path)

    def load_repository(self, repo_path):
        """Load git repository and populate tags"""
        try:
            # Check if directory contains a .git folder
            git_dir = os.path.join(repo_path, ".git")
            if not os.path.exists(git_dir):
                self.status_var.set("Selected directory is not a git repository")
                return

            # Initialize git repository object
            self.repo = git.Repo(repo_path)
            self.repo_path_var.set(repo_path)

            # Save this location
            self.save_config(repo_path)

            # Update status
            repo_name = os.path.basename(repo_path)
            self.status_var.set(f"Loaded: {repo_name}")

            # Populate tags
            self.populate_tags()

        except git.exc.InvalidGitRepositoryError:
            self.status_var.set("Invalid git repository")
            messagebox.showerror("Error", "The selected directory is not a valid git repository")
        except Exception as e:
            self.status_var.set("Error loading repository")
            messagebox.showerror("Error", f"Failed to load repository: {str(e)}")

    def populate_tags(self):
        """Populate the tags treeview with git tags"""
        # Clear existing items
        for item in self.tags_tree.get_children():
            self.tags_tree.delete(item)

        if not self.repo:
            return

        try:
            tags = self.repo.tags

            if not tags:
                self.tags_tree.insert("", "end", values=("No tags found", ""))
                return

            # Sort tags by creation date (newest first)
            sorted_tags = sorted(tags, key=lambda t: t.commit.committed_date, reverse=True)

            for tag in sorted_tags:
                tag_name = tag.name
                age = self.calculate_age(tag.commit.committed_date)

                self.tags_tree.insert("", "end", values=(tag_name, age))

        except Exception as e:
            self.status_var.set("Error loading tags")
            messagebox.showerror("Error", f"Failed to load tags: {str(e)}")

    def calculate_age(self, timestamp):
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
        def pluralize(value, singular, plural):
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

    def on_tag_click(self, event):
        """Handle tag selection and populate file tree"""
        # Get the item that was clicked directly from the event
        clicked_item = self.tags_tree.identify_row(event.y)
        if not clicked_item:
            return

        # Select the clicked item
        self.tags_tree.selection_set(clicked_item)

        item = self.tags_tree.item(clicked_item)
        tag_name = item["values"][0]

        if tag_name == "No tags found":
            return

        if not self.repo:
            return

        try:
            # Get the tag object and its commit
            tag = self.repo.tags[tag_name]
            commit = tag.commit

            # Populate file tree with files from this commit
            self.populate_file_tree(commit)

        except Exception as e:
            messagebox.showerror("Error", f"Failed to load files for tag {tag_name}: {str(e)}")

    def on_file_click(self, event):
        """Handle file selection and open file in editor"""
        selection = self.files_tree.selection()
        if not selection:
            return

        item_id = selection[0]
        item_data = self.files_tree.item(item_id)

        # Check if this is a file (not a directory)
        if item_data.get("tags") and "file" in item_data["tags"]:
            file_path = item_data["tags"][1]  # Relative path stored in tags

            try:
                # Get the currently selected tag
                tag_selection = self.tags_tree.selection()
                if not tag_selection:
                    messagebox.showerror("Error", "No tag selected")
                    return

                tag_item = self.tags_tree.item(tag_selection[0])
                tag_name = tag_item["values"][0]

                if tag_name == "No tags found":
                    return

                # Get the commit for this tag
                tag = self.repo.tags[tag_name]
                commit = tag.commit

                # Extract file content from the commit
                file_content = self._get_file_content_from_commit(commit, file_path)

                if file_content is None:
                    messagebox.showerror("Error", f"Could not read file content from tag {tag_name}")
                    return

                # Create temporary file
                temp_file = self._create_temp_file(file_path, file_content, tag_name)

                # Open temporary file in default editor
                subprocess.run(["xdg-open", temp_file], check=False)

            except Exception as e:
                messagebox.showerror("Error", f"Failed to open file: {str(e)}")

    def _get_file_content_from_commit(self, commit, file_path):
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

    def _create_temp_file(self, original_path, content, tag_name):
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
                    text_content = content.decode('utf-8')
                    with open(temp_file_path, 'w', encoding='utf-8') as f:
                        f.write(text_content)
                except UnicodeDecodeError:
                    # If it's binary content, write as binary
                    with open(temp_file_path, 'wb') as f:
                        f.write(content)
            else:
                with open(temp_file_path, 'w', encoding='utf-8') as f:
                    f.write(content)

            return temp_file_path

        except Exception as e:
            raise Exception(f"Failed to create temporary file: {e}")

    def populate_file_tree(self, commit):
        """Populate the file tree with files from the given commit"""
        # Clear existing items
        for item in self.files_tree.get_children():
            self.files_tree.delete(item)

        try:
            repo_path = self.repo_path_var.get()

            # Get the tree object from the commit
            tree = commit.tree

            # Build directory structure
            self._build_tree_recursive("", tree, "", repo_path)

        except Exception as e:
            messagebox.showerror("Error", f"Failed to populate file tree: {str(e)}")

    def _build_tree_recursive(self, parent_id, tree_obj, path_prefix, repo_path):
        """Recursively build the file tree"""
        items = []

        # Collect all items and sort them (directories first, then files)
        for item in tree_obj:
            is_dir = item.type == "tree"
            items.append((item.name, item, is_dir))

        # Sort: directories first, then files, both alphabetically
        items.sort(key=lambda x: (not x[2], x[0].lower()))

        for name, item, is_dir in items:
            current_path = os.path.join(path_prefix, name) if path_prefix else name
            display_name = f"{self.folder_icon} {name}" if is_dir else f"{self.file_icon} {name}"

            if is_dir:
                # Create directory node
                dir_id = self.files_tree.insert(parent_id, "end", text=display_name,
                                               tags=("directory", current_path))

                # Recursively add subdirectories and files
                self._build_tree_recursive(dir_id, item, current_path, repo_path)
            else:
                # Create file node with relative path for git operations
                self.files_tree.insert(parent_id, "end", text=display_name,
                                     tags=("file", current_path))

    def run(self):
        self.root.mainloop()

if __name__ == "__main__":
    app = EratopApp()
    app.run()