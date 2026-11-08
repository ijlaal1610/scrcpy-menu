"""Cross-platform binary manager for bundling, discovering, and downloading scrcpy and adb."""

import os
import sys
import shutil
import tarfile
import zipfile
import platform
import urllib.request
import json
from pathlib import Path
from typing import Optional, Dict, Tuple, Callable


def get_platform_key() -> str:
    """Return platform key string corresponding to bundled subdirectories."""
    if sys.platform == "win32":
        return "windows"
    elif sys.platform == "darwin":
        machine = platform.machine().lower()
        if machine in ("arm64", "aarch64"):
            return "macos-arm64"
        return "macos-x64"
    else:
        return "linux"


def get_bundled_bin_dir() -> Optional[Path]:
    """Find bundled binary directory for the current operating system."""
    key = get_platform_key()

    candidate_bases = []

    # 1. PyInstaller frozen application bundle
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidate_bases.append(Path(sys._MEIPASS) / "bin")
        candidate_bases.append(Path(sys._MEIPASS) / "scrcpy_menu" / "bin")

    # 2. Local source / repository root
    try:
        repo_root = Path(__file__).resolve().parents[2]
        candidate_bases.append(repo_root / "bin")
    except Exception:
        pass

    # 3. User data directory (~/.local/share/scrcpy-menu/bin or %LOCALAPPDATA%\scrcpy-menu\bin)
    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA", "")
        if local_app_data:
            candidate_bases.append(Path(local_app_data) / "scrcpy-menu" / "bin")
    elif sys.platform == "darwin":
        candidate_bases.append(Path.home() / "Library" / "Application Support" / "scrcpy-menu" / "bin")
    else:
        candidate_bases.append(Path.home() / ".local" / "share" / "scrcpy-menu" / "bin")

    for base in candidate_bases:
        target = base / key
        scrcpy_name = "scrcpy.exe" if sys.platform == "win32" else "scrcpy"
        if (target / scrcpy_name).is_file():
            return target

    return None


def setup_bundled_environment() -> Dict[str, Optional[str]]:
    """Configure PATH and SCRCPY_SERVER_PATH using bundled binaries if present."""
    bin_dir = get_bundled_bin_dir()
    if bin_dir and bin_dir.is_dir():
        # Ensure execute permissions on Unix-like systems
        if sys.platform != "win32":
            for fname in ("scrcpy", "adb"):
                fpath = bin_dir / fname
                if fpath.exists():
                    try:
                        fpath.chmod(fpath.stat().st_mode | 0o755)
                    except Exception:
                        pass

        # Prepend to PATH so subprocess calls automatically use bundled versions
        current_path = os.environ.get("PATH", "")
        bin_dir_str = str(bin_dir)
        if bin_dir_str not in current_path:
            os.environ["PATH"] = bin_dir_str + os.pathsep + current_path

        # If custom scrcpy-server is present in resources, prefer it for virtual display support
        try:
            repo_root = Path(__file__).resolve().parents[2]
            custom_server = repo_root / "scrcpy_menu" / "resources" / "scrcpy-server"
            if custom_server.is_file():
                os.environ["SCRCPY_SERVER_PATH"] = str(custom_server)
            else:
                bundled_server = bin_dir / "scrcpy-server"
                if bundled_server.is_file():
                    os.environ["SCRCPY_SERVER_PATH"] = str(bundled_server)
        except Exception:
            pass

    scrcpy_exec = shutil.which("scrcpy")
    adb_exec = shutil.which("adb")

    return {
        "bin_dir": str(bin_dir) if bin_dir else None,
        "scrcpy": scrcpy_exec,
        "adb": adb_exec,
        "is_bundled": bool(bin_dir),
    }


def download_official_scrcpy(
    target_dir: Optional[Path] = None,
    progress_callback: Optional[Callable[[int, int, str], None]] = None,
) -> Tuple[bool, str]:
    """Download and extract official standalone scrcpy release from GitHub."""
    key = get_platform_key()

    if target_dir is None:
        if sys.platform == "win32":
            base = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "scrcpy-menu" / "bin"
        elif sys.platform == "darwin":
            base = Path.home() / "Library" / "Application Support" / "scrcpy-menu" / "bin"
        else:
            base = Path.home() / ".local" / "share" / "scrcpy-menu" / "bin"
        target_dir = base / key

    target_dir.mkdir(parents=True, exist_ok=True)

    # Map platform key to release asset name pattern
    asset_patterns = {
        "windows": "scrcpy-win64-",
        "linux": "scrcpy-linux-x86_64-",
        "macos-arm64": "scrcpy-macos-aarch64-",
        "macos-x64": "scrcpy-macos-x86_64-",
    }
    pattern = asset_patterns.get(key, "scrcpy-linux-x86_64-")

    try:
        # Fetch latest release info from GitHub API
        req = urllib.request.Request(
            "https://api.github.com/repos/Genymobile/scrcpy/releases/latest",
            headers={"User-Agent": "scrcpy-menu/1.0"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        download_url = None
        asset_name = None
        for asset in data.get("assets", []):
            name = asset.get("name", "")
            if name.startswith(pattern) and (name.endswith(".zip") or name.endswith(".tar.gz")):
                download_url = asset.get("browser_download_url")
                asset_name = name
                break

        if not download_url:
            return False, f"No matching release asset found for {key}."

        temp_archive = target_dir / asset_name

        def _reporthook(block_num, block_size, total_size):
            if progress_callback:
                downloaded = block_num * block_size
                progress_callback(downloaded, total_size, f"Downloading {asset_name}...")

        urllib.request.urlretrieve(download_url, temp_archive, reporthook=_reporthook)

        # Extract archive
        if asset_name.endswith(".zip"):
            with zipfile.ZipFile(temp_archive, "r") as zf:
                # Strip root directory if zipped inside a single folder
                for member in zf.namelist():
                    filename = os.path.basename(member)
                    if not filename:
                        continue
                    source = zf.open(member)
                    target_file = target_dir / filename
                    with open(target_file, "wb") as f_out:
                        shutil.copyfileobj(source, f_out)
        elif asset_name.endswith(".tar.gz"):
            with tarfile.open(temp_archive, "r:gz") as tf:
                for member in tf.getmembers():
                    if member.isfile():
                        filename = os.path.basename(member.name)
                        source = tf.extractfile(member)
                        if source:
                            target_file = target_dir / filename
                            with open(target_file, "wb") as f_out:
                                shutil.copyfileobj(source, f_out)
                            if sys.platform != "win32":
                                target_file.chmod(target_file.stat().st_mode | 0o755)

        try:
            temp_archive.unlink(missing_ok=True)
        except Exception:
            pass

        setup_bundled_environment()
        return True, f"Successfully installed scrcpy to {target_dir}"

    except Exception as e:
        return False, f"Failed to download scrcpy: {e}"
