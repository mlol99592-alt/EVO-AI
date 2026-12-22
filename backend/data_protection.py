"""EVO AI local data protection lifecycle.

Personal data is encrypted on clean application exit and decrypted at startup.
Model weights are excluded because they are large and are not personal records.
While EVO AI is running, SQLite files are plaintext; full-disk encryption remains
recommended. A crash may leave plaintext, and the wipe operation is best-effort.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
from pathlib import Path

from backend.secure_data import decrypt_and_unpack, pack_and_encrypt, wipe_folder, is_linklike

ARCHIVE_NAME = "evo-ai-private-data.enc"
MARKER_NAME = ".evo-ai-encryption-pending"
TEMP_ARCHIVE_NAME = ".evo-ai-data.enc.tmp"
EXCLUDED_NAMES = {"models", ARCHIVE_NAME, MARKER_NAME, TEMP_ARCHIVE_NAME}


class DataProtectionError(RuntimeError):
    pass


def _fingerprint_payload(folder: Path) -> tuple[bool, str]:
    digest = hashlib.sha256()
    found = False
    for root, dirs, files in os.walk(folder, followlinks=False):
        root_path = Path(root)
        rel_root = root_path.relative_to(folder)
        for name in dirs:
            if rel_root == Path(".") and name in EXCLUDED_NAMES:
                continue
            if is_linklike(root_path / name):
                raise DataProtectionError("Symbolic links in the data folder cannot be encrypted safely.")
        dirs[:] = sorted(d for d in dirs if not (rel_root == Path(".") and d in EXCLUDED_NAMES))
        for name in sorted(files):
            path = root_path / name
            relative = path.relative_to(folder)
            if relative.parts and relative.parts[0] in EXCLUDED_NAMES:
                continue
            if is_linklike(path):
                raise DataProtectionError("Symbolic links in the data folder cannot be encrypted safely.")
            found = True
            digest.update(str(relative).encode("utf-8"))
            digest.update(b"\0")
            with path.open("rb") as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(block)
    return found, digest.hexdigest()


def _personal_children(folder: Path):
    return [child for child in folder.iterdir() if child.name not in EXCLUDED_NAMES]


def _reject_symlinks(folder: Path) -> None:
    for root, dirs, files in os.walk(folder, followlinks=False):
        for name in dirs + files:
            if is_linklike(Path(root) / name):
                raise DataProtectionError("Symbolic links in the data folder cannot be encrypted safely.")


def _write_marker(path: Path) -> None:
    path.write_text("Encryption is enabled; finish a clean close to seal the data.\n", encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass


class DataProtection:
    """Manage the encrypted archive and plaintext session state for a profile."""

    def __init__(self, profile_dir):
        self.profile_dir = Path(profile_dir).expanduser().resolve()
        self.archive_path = self.profile_dir / ARCHIVE_NAME
        self.marker_path = self.profile_dir / MARKER_NAME
        self.temp_archive_path = self.profile_dir / TEMP_ARCHIVE_NAME
        self.enabled = False
        self.password: str | None = None
        self.profile_dir.mkdir(parents=True, exist_ok=True)

    @property
    def interrupted(self) -> bool:
        return self.marker_path.exists() and not self.archive_path.exists()

    def _validate_password(self, password: str) -> None:
        if not isinstance(password, str) or len(password) < 12:
            raise DataProtectionError("Use a passphrase with at least 12 characters.")

    def enable(self, password: str) -> None:
        self._validate_password(password)
        try:
            _write_marker(self.marker_path)
        except OSError as exc:
            self.password = None
            self.enabled = False
            raise DataProtectionError(f"Could not create the encryption recovery marker: {exc}") from exc
        self.password = password
        self.enabled = True

    def disable(self) -> None:
        if self.archive_path.exists():
            raise DataProtectionError("Unlock encrypted data before disabling encryption.")
        try:
            self.marker_path.unlink()
        except FileNotFoundError:
            pass
        self.enabled = False
        self.password = None

    def unlock(self, password: str) -> None:
        if not self.archive_path.is_file():
            raise DataProtectionError("The encrypted data archive was not found.")
        with tempfile.TemporaryDirectory(prefix="evo-ai-unlock-") as temporary:
            staged = Path(temporary)
            try:
                decrypt_and_unpack(self.archive_path, staged, password)
            except ValueError as exc:
                raise DataProtectionError(str(exc)) from exc
            if (staged / "models").exists():
                raise DataProtectionError("The encrypted archive contains a model directory; refusing to merge it automatically.")
            existing = _personal_children(self.profile_dir)
            _, staged_hash = _fingerprint_payload(staged)
            if existing:
                _, existing_hash = _fingerprint_payload(self.profile_dir)
                if existing_hash != staged_hash:
                    raise DataProtectionError("Plaintext and encrypted data both exist and differ. Nothing was overwritten; preserve both copies and recover manually.")
                for child in existing:
                    wipe_folder(child)
                    if child.exists():
                        raise DataProtectionError(f"Could not remove interrupted plaintext copy: {child.name}")
            for child in list(staged.iterdir()):
                target = self.profile_dir / child.name
                if target.exists():
                    raise DataProtectionError(f"Refusing to overwrite existing path: {target.name}")
                shutil.move(str(child), str(target))
        self.enable(password)
        try:
            self.archive_path.unlink()
        except OSError as exc:
            raise DataProtectionError("Data was unlocked, but the encrypted archive could not be removed. Close the app and resolve the file-permission issue before continuing.") from exc

    def finish(self, delete_all: bool = False) -> str | None:
        """Seal data or delete the complete profile after every worker has stopped."""
        if delete_all:
            errors = wipe_folder(self.profile_dir)
            self.enabled = False
            self.password = None
            if self.profile_dir.exists():
                return "Some profile files are still locked or could not be removed. Close programs using the folder and remove the remaining files manually."
            if errors:
                return "The profile was removed, but one or more files could not be overwritten before deletion; SSD and filesystem limits also prevent a forensic-erasure guarantee."
            return None
        if not self.enabled:
            try:
                self.marker_path.unlink()
            except FileNotFoundError:
                pass
            return None
        if not self.password:
            return "Encryption is enabled, but this session has no password in memory; plaintext data was preserved."

        self.profile_dir.mkdir(parents=True, exist_ok=True)
        wipe_warnings = []
        try:
            with tempfile.TemporaryDirectory(prefix="evo-ai-seal-") as temporary:
                snapshot = Path(temporary) / "payload"
                snapshot.mkdir()
                for child in _personal_children(self.profile_dir):
                    target = snapshot / child.name
                    if is_linklike(child):
                        raise DataProtectionError("Symbolic links in the data folder cannot be encrypted safely.")
                    elif child.is_dir():
                        _reject_symlinks(child)
                        shutil.copytree(child, target)
                    elif child.is_file():
                        shutil.copy2(child, target)
                    else:
                        raise DataProtectionError(f"Unsupported file type in the data folder: {child.name}")
                pack_and_encrypt(snapshot, self.temp_archive_path, self.password)
            os.replace(self.temp_archive_path, self.archive_path)
            for child in _personal_children(self.profile_dir):
                wipe_warnings.extend(wipe_folder(child))
                if child.exists():
                    raise DataProtectionError(f"Could not remove plaintext data file: {child.name}")
            try:
                self.marker_path.unlink()
            except FileNotFoundError:
                pass
            self.enabled = False
            self.password = None
            if wipe_warnings:
                return "Data was encrypted and the plaintext copy was deleted, but one or more files could not be overwritten first; forensic erasure is not guaranteed."
            return None
        except Exception as exc:
            try:
                self.temp_archive_path.unlink()
            except OSError:
                pass
            return f"Could not seal private data; plaintext files were preserved for recovery: {exc}"
