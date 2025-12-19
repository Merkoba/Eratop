from setuptools import setup, find_packages
from pathlib import Path
import shutil
import json
import platform
import os

# Load manifest
with open("eratop/manifest.json", "r") as file:
    manifest = json.load(file)

title = manifest["title"]
program = manifest["program"]
version = manifest["version"]

def _post_install():
    # Note: This runs during the egg_info/build stage.
    # For pipx, it's better to handle desktop files inside the app on first run,
    # but here is the fix for your current logic:
    system = platform.system()

    if system == "Linux":
        try:
            # Ensure directories exist
            icon_dir = Path("~/.local/share/icons").expanduser()
            app_dir = Path("~/.local/share/applications").expanduser()
            icon_dir.mkdir(parents=True, exist_ok=True)
            app_dir.mkdir(parents=True, exist_ok=True)

            _copy_icon_file()
            _create_desktop_file()
        except Exception as e:
            print(f"Error during post install: {e}")

def _copy_icon_file():
    # Use relative path from the setup.py location
    source = Path(f"eratop/icon.png").resolve()
    if source.exists():
        destination = Path(f"~/.local/share/icons/{program}.png").expanduser().resolve()
        shutil.copy2(source, destination)

def _create_desktop_file():
    # pipx usually installs to ~/.local/bin, but it's safer to use the 'which' path
    # or assume the standard pipx path.
    exec_path = Path(f"~/.local/bin/{program}").expanduser().resolve()
    icon_path = Path(f"~/.local/share/icons/{program}.png").expanduser().resolve()

    content = f"""[Desktop Entry]
Version=1.0
Name={title}
Exec={exec_path}
Icon={icon_path}
Terminal=false
Type=Application
Categories=Utility;
"""
    file_path = Path(f"~/.local/share/applications/{program}.desktop").expanduser().resolve()
    with open(file_path, 'w') as f:
        f.write(content)

with open("requirements.txt") as f:
    requirements = f.read().splitlines()

setup(
    name=title,
    version=version,
    install_requires=requirements,
    # find_packages will now find 'eratop' because of the __init__.py
    packages=find_packages(),
    include_package_data=True,
    package_data={
        # This ensures ALL files in the package directory are included
        "": ["*.png", "*.jpg", "*.json"],
    },
    entry_points={
        "console_scripts": [
            f"{program}={program}.main:main",
        ],
    },
)

# Call post_install
_post_install()