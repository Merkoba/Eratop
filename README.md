# Eratop

![Eratop screenshot](screenshot.png)

**A lightweight desktop GUI for exploring files across Git tags — built with Python, Tkinter, and GitPython.**

Eratop lets you inspect how a repository looked at any historical tag without checking out commits, stashing changes, or touching your working tree. Select a tag, browse its directory tree, and double-click any file to open a snapshot in your default editor or viewer for quick reference.

---

## Features

- **Read-Only Tag Exploration** — Browse the full file tree of any Git tag without running `git checkout` or disturbing uncommitted work.
- **Sortable Tag List** — Displays every commit tag alongside its human-readable age. Click the **Name** or **Age** column headers to sort ascending or descending.
- **Instant Snapshot Viewing** — Double-click (or press `Enter` on) any file to extract it to a temporary file with the original extension intact (for syntax highlighting) and open it detached in your default system application.
- **Tag Statistics** — The status bar shows the active repository, tag name, directory count, file count, and total size at a glance.
- **Custom Keyboard-Friendly Directory Browser** — Built-in folder picker with type-ahead letter cycling, parent navigation, and direct path input.
- **Git Root Auto-Detection & Persistence** — Point Eratop at any subdirectory inside a repository to automatically resolve its Git root, and resume from your last opened repository on startup.

---

## Controls & Shortcuts

### Main Window

| Area | Action | Effect |
| :--- | :--- | :--- |
| **Path entry** | `Enter` / **Load** | Auto-detect Git root (supports `~`) and load tags |
| **Browse** button | Click | Open the custom directory browser |
| **Tags** header | Click **Name** / **Age** | Sort tags by name or commit age (toggle ascending/descending) |
| **Tags** list | Click or `Up` / `Down` | Select a tag and load its file tree and statistics |
| **Files** tree | Double-click or `Enter` | Open the selected file in your default editor/viewer |

### Directory Browser

| Action | Effect |
| :--- | :--- |
| `Up` / `Down` or click | Highlight a directory |
| Letter / number keys | Jump to and cycle through folders starting with that character |
| Double-click or `Enter` | Enter the focused directory (or go up on `..`) |
| `BackSpace` | Go to the parent directory |
| `Shift+Enter` / `Ctrl+Enter` / **OK** | Confirm the selected directory |
| `Escape` / **Close** | Cancel and close the browser |

---

## Installation & Running

### With Nix Flakes

Run directly without installing:

```sh
nix run github:madprops/eratop
```

Install into your profile:

```sh
nix profile install github:madprops/eratop
```

Or run from a local clone using the Nix development shell (which includes Python, Tkinter, GitPython, `git`, `ruff`, `mypy`, and `pyright`):

```sh
git clone https://github.com/madprops/eratop.git
cd eratop
./run_nix.sh
```

### With `pipx`

Make sure `git` and Python's Tkinter (`python3-tk` on Debian/Ubuntu, `tk` on Arch Linux) are installed on your system, then run:

```sh
pipx install git+https://github.com/madprops/eratop --force
```

### From Source (Virtual Environment)

```sh
git clone https://github.com/madprops/eratop.git
cd eratop
./run.sh
```

`run.sh` creates a local `venv`, installs `requirements.txt`, and launches `eratop`.

---

## Command-Line Usage

```sh
# Open Eratop and restore the last visited repository
eratop

# Open a specific repository (or any subdirectory inside one)
eratop /path/to/repo

# Print the installed version
eratop --version
```

Both `./run_nix.sh` and `./run.sh` forward any arguments directly to Eratop (for example, `./run_nix.sh /path/to/repo`).

---

## Configuration & Temporary Files

- **Config:** `~/.config/eratop/data.json` stores the last opened repository path (`last_repo_path`).
- **Temporary snapshots:** Opened files are written to the system temporary directory with the pattern `eratop_<filename>__<tag>_<random><ext>` so your editor stays detached even after closing Eratop.

---

## License

See [LICENSE.md](LICENSE.md).
