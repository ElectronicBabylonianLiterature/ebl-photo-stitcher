import requests
import json
import re
import sys
import platform
from pathlib import Path
from urllib.parse import urlparse
import threading
from typing import Optional, Tuple
import tkinter as tk
from tkinter import ttk

def load_build_info():
    if not getattr(sys, "frozen", False):
        return {}
    try:
        return json.loads((Path(sys._MEIPASS) / "build-info.json").read_text())
    except (OSError, ValueError):
        return {}


BUILD_INFO = load_build_info()
SNAPSHOT = BUILD_INFO.get("channel") == "snapshot"
CURRENT_VERSION = (
    "build " + BUILD_INFO["sha"][:12] if SNAPSHOT
    else BUILD_INFO.get("version", "v1.0")
)


def newest_snapshot(releases, architecture):
    """Choose by main-branch build sequence, never publication time."""
    candidates = []
    for release in releases:
        tag = release.get("tag_name", "")
        if release.get("draft") or not release.get("prerelease"):
            continue
        if not re.fullmatch(r"macos-build-[0-9a-f]{40}", tag):
            continue
        match = re.search(r"^Build sequence: ([0-9]+)$", release.get("body") or "", re.M)
        if not match:
            continue
        assets = {asset["name"] for asset in release.get("assets", [])
                  if asset.get("state") == "uploaded" and asset.get("size", 0) > 0}
        if f"eBL_Photo_Stitcher_macOS_{architecture}.zip" in assets:
            candidates.append((int(match.group(1)), tag))
    return max(candidates, default=None)

GITHUB_API_URL = "https://api.github.com/repos/ElectronicBabylonianLiterature/ebl-photo-stitcher/releases/latest"
GITHUB_RELEASES_URL = "https://github.com/ElectronicBabylonianLiterature/ebl-photo-stitcher/releases/latest"

class VersionChecker:
    def __init__(self, callback=None):
        self.callback = callback
        self.latest_version = None
        self.is_newer_available = False
        self.check_completed = False
        
    def check_for_updates_async(self):
        """Check for updates in a background thread with timeout."""
        thread = threading.Thread(target=self._check_for_updates_with_timeout, daemon=True)
        thread.start()
        
    def _check_for_updates_with_timeout(self):
        """Check for updates with automatic timeout."""
        try:
            print("Starting version check...")

            session = requests.Session()
            session.timeout = 5

            headers = {
                'User-Agent': 'ebl-photo-stitcher/version-checker',
                'Accept': 'application/vnd.github.v3+json'
            }
            
            if SNAPSHOT:
                url = GITHUB_API_URL.removesuffix("/latest")
                releases = []
                while url:
                    response = session.get(url, headers=headers, timeout=5)
                    response.raise_for_status()
                    releases.extend(response.json())
                    url = response.links.get("next", {}).get("url")
                    # Only follow GitHub's own pagination links.
                    if url and (urlparse(url).scheme != "https" or urlparse(url).netloc != "api.github.com"):
                        raise ValueError("Unexpected pagination URL")
                latest = newest_snapshot(releases, platform.machine())
                if latest is None:
                    self._handle_check_failure("no_snapshot")
                    return
                sequence, self.latest_version = latest
                self.is_newer_available = (sequence > BUILD_INFO["sequence"]
                                           and self.latest_version != "macos-build-" + BUILD_INFO["sha"])
                self.check_completed = True
                if self.callback:
                    self.callback(self.latest_version, self.is_newer_available)
                return

            response = session.get(GITHUB_API_URL, headers=headers, timeout=5)
            response.raise_for_status()
            
            release_data = response.json()
            self.latest_version = release_data.get('tag_name', '').strip()
            
            current_clean = CURRENT_VERSION.lstrip('v')
            latest_clean = self.latest_version.lstrip('v')
            
            if self.latest_version and self._is_version_newer(latest_clean, current_clean):
                self.is_newer_available = True
            else:
                self.is_newer_available = False
                
            self.check_completed = True

            if self.callback:
                self.callback(self.latest_version, self.is_newer_available)
                
        except requests.exceptions.Timeout:
            print("Version check timed out after 5 seconds")
            self._handle_check_failure("timeout")
        except requests.exceptions.ConnectionError:
            print("Version check failed: No internet connection")
            self._handle_check_failure("no_connection")
        except requests.exceptions.RequestException as e:
            print(f"Version check failed: Network error - {e}")
            self._handle_check_failure("network_error")
        except Exception as e:
            print(f"Version check failed: Unexpected error - {e}")
            self._handle_check_failure("unexpected_error")
    
    def _is_version_newer(self, latest, current):
        """Compare version strings (e.g., '0.8' vs '0.7')."""
        try:
            latest_parts = [int(x) for x in latest.split('.')]
            current_parts = [int(x) for x in current.split('.')]

            max_len = max(len(latest_parts), len(current_parts))
            latest_parts.extend([0] * (max_len - len(latest_parts)))
            current_parts.extend([0] * (max_len - len(current_parts)))
            
            return latest_parts > current_parts
        except (ValueError, AttributeError):

            return latest > current
    
    def _handle_check_failure(self, reason):
        """Handle failed version check."""
        self.check_completed = True

        if self.callback:
            self.callback(None, False)
    
    def open_releases_page(self):
        """Open the GitHub releases page in default browser."""
        try:
            import webbrowser
            webbrowser.open(GITHUB_RELEASES_URL.removesuffix("/latest") + "/tag/" + self.latest_version
                            if SNAPSHOT and self.latest_version else GITHUB_RELEASES_URL)
        except Exception as e:
            print(f"Could not open releases page: {e}")

def get_current_version():
    """Get the current application version."""
    return CURRENT_VERSION