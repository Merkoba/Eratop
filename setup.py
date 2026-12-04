import json
import os
import platform
import shutil
from pathlib import Path

from setuptools import find_packages, setup

BASE_DIR = Path(__file__).resolve().parent

with open(BASE_DIR / "eratop" / "manifest.json", "r", encoding="utf-8") as file:
    manifest = json.load(file)

title = manifest["title"]
program = manifest["program"]
version = manifest["version"]


def copy_icon_file() -> None:
    """Copy the application icon to the user's local icons directory."""
    source = BASE_DIR / "eratop" / "icon.png"

    if source.exists():
        destination = Path(f"~/.local/share/icons/{program}.png").expanduser().resolve()
        shutil.copy2(source, destination)


def create_desktop_file() -> None:
    """Create a freedesktop .desktop launcher entry for pipx/user installs."""
    exec_path = Path(f"~/.local/bin/{program}").expanduser().resolve()
    icon_path = Path(f"~/.local/share/icons/{program}.png").expanduser().resolve()

    content = f"""[Desktop Entry]
Version=1.0
Name={title}
Exec={exec_path}
Icon={icon_path}
Terminal=false
Type=Application
Categories=Utility;Development;
StartupWMClass={program}
"""

    file_path = (
        Path(f"~/.local/share/applications/{program}.desktop").expanduser().resolve()
    )

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(content)


def post_install() -> None:
    """Install desktop icon and launcher on Linux unless skipped by packaging."""
    if os.environ.get("ERATOP_SKIP_POST_INSTALL"):
        return

    if platform.system() == "Linux":
        try:
            icon_dir = Path("~/.local/share/icons").expanduser()
            app_dir = Path("~/.local/share/applications").expanduser()
            icon_dir.mkdir(parents=True, exist_ok=True)
            app_dir.mkdir(parents=True, exist_ok=True)
            copy_icon_file()
            create_desktop_file()
        except OSError as e:
            print(f"Error during post install: {e}")


with open(BASE_DIR / "requirements.txt", "r", encoding="utf-8") as f:
    requirements = [line.strip() for line in f if line.strip()]

setup(
    name=title,
    version=version,
    install_requires=requirements,
    packages=find_packages(),
    include_package_data=True,
    package_data={
        "": ["*.png", "*.jpg", "*.json"],
    },
    entry_points={
        "console_scripts": [
            f"{program}={program}.main:main",
        ],
    },
)

post_install()
