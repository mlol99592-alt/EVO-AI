"""Password-based folder encryption and best-effort deletion.

Uses cryptography's AES-256-GCM and scrypt, never custom cryptography. Data is
plaintext while the application is running; disk encryption is the stronger
protection against an attacker with physical access. SSD wear-levelling, swap,
crash dumps, and malware can leave or read plaintext traces.
"""
import io
import os
import tarfile

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAGIC = b"EVOENC1"

def is_linklike(path) -> bool:
    """Windows directory junctions must not be traversed like ordinary folders."""
    return os.path.islink(path) or getattr(os.path, 'isjunction', lambda p: False)(path)


def _key(password: str, salt: bytes) -> bytes:
    return Scrypt(salt=salt, length=32, n=2**15, r=8, p=1).derive(password.encode("utf-8"))


def pack_and_encrypt(folder, out_file, password: str) -> None:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        archive.add(folder, arcname=".")
    salt, nonce = os.urandom(16), os.urandom(12)
    ciphertext = AESGCM(_key(password, salt)).encrypt(nonce, buffer.getvalue(), MAGIC)
    with open(out_file, "wb") as stream:
        stream.write(MAGIC + salt + nonce + ciphertext)
        stream.flush()
        os.fsync(stream.fileno())


def decrypt_and_unpack(enc_file, dest_folder, password: str) -> None:
    with open(enc_file, "rb") as stream:
        raw = stream.read()
    if raw[:len(MAGIC)] != MAGIC:
        raise ValueError("Not an EVO AI encrypted data file")
    salt_start = len(MAGIC)
    salt, nonce = raw[salt_start:salt_start + 16], raw[salt_start + 16:salt_start + 28]
    ciphertext = raw[salt_start + 28:]
    try:
        plaintext = AESGCM(_key(password, salt)).decrypt(nonce, ciphertext, MAGIC)
    except Exception as exc:
        raise ValueError("Wrong password or corrupted encrypted data") from exc
    os.makedirs(dest_folder, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(plaintext), mode="r:gz") as archive:
        archive.extractall(dest_folder, filter="data")


def wipe_path(path, passes: int = 1) -> list[str]:
    """Overwrite and remove one file/tree; best effort, never follows symlinks."""
    path = os.fspath(path)
    errors = []
    if is_linklike(path):
        try:
            if getattr(os.path, 'isjunction', lambda p: False)(path):
                os.rmdir(path)  # Remove the junction itself, preserving its target.
            else:
                os.unlink(path)
        except OSError as exc:
            errors.append(f"{path}: {exc}")
        return errors
    if os.path.isfile(path):
        try:
            size = os.path.getsize(path)
            with open(path, "r+b") as stream:
                for _ in range(max(1, int(passes))):
                    stream.seek(0)
                    remaining = size
                    while remaining:
                        block = os.urandom(min(1024 * 1024, remaining))
                        stream.write(block)
                        remaining -= len(block)
                    stream.flush()
                    os.fsync(stream.fileno())
        except OSError as exc:
            errors.append(f"{path}: overwrite failed: {exc}")
        try:
            os.unlink(path)
        except OSError as exc:
            errors.append(f"{path}: delete failed: {exc}")
        return errors
    if os.path.isdir(path):
        try:
            children = list(os.scandir(path))
        except OSError as exc:
            return [f"{path}: list failed: {exc}"]
        for child in children:
            errors.extend(wipe_path(child.path, passes))
        try:
            os.rmdir(path)
        except OSError as exc:
            errors.append(f"{path}: directory delete failed: {exc}")
    return errors


def wipe_folder(folder, passes: int = 1) -> list[str]:
    """Overwrite files and remove a folder; best effort, not forensic erasure."""
    return wipe_path(folder, passes)
