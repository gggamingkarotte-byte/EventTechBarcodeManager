import hashlib
import hmac
import json
import platform
import re
import sys
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


REPOSITORY = "gggamingkarotte-byte/EventTechBarcodeManager"
RELEASES_API_URL = f"https://api.github.com/repos/{REPOSITORY}/releases?per_page=100"
RELEASES_PAGE_URL = f"https://github.com/{REPOSITORY}/releases"
MAX_RELEASES_RESPONSE_SIZE = 2 * 1024 * 1024
MAX_UPDATE_SIZE = 300 * 1024 * 1024
DOWNLOAD_CHUNK_SIZE = 1024 * 1024


@dataclass(frozen=True)
class UpdateCandidate:
    version: str
    release_url: str
    asset_name: str | None = None
    download_url: str | None = None
    sha256: str | None = None
    size: int | None = None

    @property
    def can_install(self) -> bool:
        return bool(
            self.asset_name
            and self.download_url
            and self.sha256
            and self.size > 0
            and self.size <= MAX_UPDATE_SIZE
        )


def _version_parts(value: str) -> tuple[int, int, int] | None:
    match = re.fullmatch(
        r"v?(\d+)\.(\d+)\.(\d+)(?:[-+][A-Za-z0-9.-]+)?",
        str(value).strip(),
        re.IGNORECASE,
    )
    if not match:
        return None
    return tuple(int(part) for part in match.groups())


def _platform_asset_name(version: str, operating_system: str, machine: str) -> str | None:
    if operating_system == "win32":
        return f"EventTechBarcodeManager-Setup-{version}.exe"
    if operating_system.startswith("linux"):
        architectures = {
            "x86_64": "amd64",
            "amd64": "amd64",
            "aarch64": "arm64",
            "arm64": "arm64",
        }
        architecture = architectures.get(machine.lower())
        if architecture:
            return f"eventtech-barcode-manager_{version}_{architecture}.deb"
    return None


def _trusted_release_url(value: object) -> str:
    url = str(value or "")
    if not url.startswith(RELEASES_PAGE_URL + "/tag/"):
        raise ValueError("GitHub hat eine ungültige Release-Adresse zurückgegeben.")
    return url


def fetch_releases() -> list[dict]:
    request = urllib.request.Request(
        RELEASES_API_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "EventTechBarcodeManager-Updater",
        },
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        if not response.geturl().startswith("https://"):
            raise ValueError("Die Update-Verbindung wurde auf eine unsichere Adresse umgeleitet.")
        payload = response.read(MAX_RELEASES_RESPONSE_SIZE + 1)
    if len(payload) > MAX_RELEASES_RESPONSE_SIZE:
        raise ValueError("Die GitHub-Release-Liste ist unerwartet groß.")
    releases = json.loads(payload)
    if not isinstance(releases, list):
        raise ValueError("GitHub hat eine ungültige Release-Liste zurückgegeben.")
    return releases


def latest_update(
    current_version: str,
    releases: list[dict] | None = None,
    operating_system: str | None = None,
    machine: str | None = None,
) -> UpdateCandidate | None:
    current_parts = _version_parts(current_version)
    if current_parts is None:
        raise ValueError(f"Installierte Versionsnummer ist ungültig: {current_version}")

    releases = fetch_releases() if releases is None else releases
    operating_system = sys.platform if operating_system is None else operating_system
    machine = platform.machine() if machine is None else machine
    parsed_releases = []
    for release in releases:
        if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
            continue
        version = str(release.get("tag_name") or "")
        parts = _version_parts(version)
        if parts and parts > current_parts:
            parsed_releases.append((parts, version, release))
    if not parsed_releases:
        return None

    newest_parts = max(item[0] for item in parsed_releases)
    newest_releases = [item for item in parsed_releases if item[0] == newest_parts]
    fallback = None
    for _, version, release in newest_releases:
        release_url = _trusted_release_url(release.get("html_url"))
        version_label = ".".join(str(part) for part in newest_parts)
        if fallback is None:
            fallback = UpdateCandidate(version=version_label, release_url=release_url)
        asset_name = _platform_asset_name(version.split("-", 1)[0].removeprefix("v"), operating_system, machine)
        assets = release.get("assets", [])
        if asset_name and isinstance(assets, list):
            for asset in assets:
                if not isinstance(asset, dict) or asset.get("name") != asset_name:
                    continue
                digest = str(asset.get("digest") or "")
                size = asset.get("size")
                download_url = str(asset.get("browser_download_url") or "")
                if not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest):
                    continue
                if not isinstance(size, int) or size <= 0 or size > MAX_UPDATE_SIZE:
                    continue
                if not download_url.startswith(
                    f"https://github.com/{REPOSITORY}/releases/download/"
                ):
                    continue
                return UpdateCandidate(
                    version=version_label,
                    release_url=release_url,
                    asset_name=asset_name,
                    download_url=download_url,
                    sha256=digest.split(":", 1)[1].lower(),
                    size=size,
                )
    return fallback


def download_update(
    candidate: UpdateCandidate,
    progress: Callable[[int], None] | None = None,
) -> Path:
    asset_name = candidate.asset_name
    download_url = candidate.download_url
    expected_size = candidate.size
    expected_digest = candidate.sha256
    if (
        not asset_name
        or not download_url
        or expected_size is None
        or expected_size <= 0
        or not expected_digest
    ):
        raise ValueError("Für dieses Update ist kein verifizierbares Installationspaket verfügbar.")
    if expected_size > MAX_UPDATE_SIZE:
        raise ValueError("Das Installationspaket überschreitet die erlaubte Größe.")
    if not download_url.startswith(
        f"https://github.com/{REPOSITORY}/releases/download/"
    ):
        raise ValueError("Der Download-Link verweist nicht auf das offizielle GitHub-Release.")
    if not re.fullmatch(r"[0-9a-f]{64}", expected_digest):
        raise ValueError("Für das Installationspaket fehlt ein gültiger SHA-256-Prüfwert.")

    request = urllib.request.Request(
        download_url,
        headers={"User-Agent": "EventTechBarcodeManager-Updater"},
    )
    with tempfile.NamedTemporaryFile(
        prefix="eventtech-update-",
        suffix=Path(asset_name).suffix,
        delete=False,
    ) as output:
        destination = Path(output.name)

    try:
        digest = hashlib.sha256()
        downloaded = 0
        with urllib.request.urlopen(request, timeout=60) as response, destination.open("wb") as output:
            if not response.geturl().startswith("https://"):
                raise ValueError("Der Download wurde auf eine unsichere Adresse umgeleitet.")
            while True:
                chunk = response.read(DOWNLOAD_CHUNK_SIZE)
                if not chunk:
                    break
                downloaded += len(chunk)
                if downloaded > expected_size or downloaded > MAX_UPDATE_SIZE:
                    raise ValueError("Das heruntergeladene Installationspaket ist größer als erwartet.")
                output.write(chunk)
                digest.update(chunk)
                if progress:
                    progress(min(100, downloaded * 100 // expected_size))

        if downloaded != expected_size:
            raise ValueError(
                f"Download unvollständig: erwartet {expected_size} Bytes, erhalten {downloaded}."
            )
        if not hmac.compare_digest(digest.hexdigest(), expected_digest):
            raise ValueError("SHA-256-Prüfung fehlgeschlagen; das Update wurde nicht gestartet.")
        if progress:
            progress(100)
        return destination
    except Exception:
        destination.unlink(missing_ok=True)
        raise
