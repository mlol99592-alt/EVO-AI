from pathlib import Path

import pytest

from backend.data_protection import DataProtection, DataProtectionError


def test_encrypt_unlock_and_reseal_excludes_model_weights(tmp_path):
    root = tmp_path / "profile"
    root.mkdir()
    (root / "evo_ai.sqlite3").write_bytes(b"private chat data")
    (root / "models").mkdir()
    (root / "models" / "weights.bin").write_bytes(b"large model data")

    protection = DataProtection(root)
    protection.enable("correct horse battery staple")
    assert protection.finish() is None
    assert protection.archive_path.is_file()
    assert not (root / "evo_ai.sqlite3").exists()
    assert (root / "models" / "weights.bin").read_bytes() == b"large model data"

    reopened = DataProtection(root)
    reopened.unlock("correct horse battery staple")
    assert (root / "evo_ai.sqlite3").read_bytes() == b"private chat data"
    assert not reopened.archive_path.exists()
    assert reopened.enabled
    assert reopened.finish() is None
    assert reopened.archive_path.is_file()
    assert not (root / "evo_ai.sqlite3").exists()
    assert (root / "models" / "weights.bin").exists()


def test_wrong_password_does_not_create_plaintext_or_delete_archive(tmp_path):
    root = tmp_path / "profile"
    root.mkdir()
    (root / "chat.db").write_text("secret", encoding="utf-8")
    protection = DataProtection(root)
    protection.enable("correct horse battery staple")
    assert protection.finish() is None

    reopened = DataProtection(root)
    with pytest.raises(DataProtectionError, match="Wrong password"):
        reopened.unlock("wrong password")
    assert reopened.archive_path.is_file()
    assert not (root / "chat.db").exists()


def test_minimum_password_length_and_disable_mode(tmp_path):
    root = tmp_path / "profile"
    root.mkdir()
    (root / "chat.db").write_text("local", encoding="utf-8")
    protection = DataProtection(root)
    with pytest.raises(DataProtectionError, match="12 characters"):
        protection.enable("short")
    protection.enable("long enough passphrase")
    protection.disable()
    assert protection.finish() is None
    assert (root / "chat.db").read_text(encoding="utf-8") == "local"
    assert not protection.archive_path.exists()


def test_interrupted_encryption_is_visible_and_can_resume(tmp_path):
    root = tmp_path / "profile"
    root.mkdir()
    protection = DataProtection(root)
    protection.enable("correct horse battery staple")
    assert protection.interrupted
    protection.password = "correct horse battery staple"
    assert protection.finish() is None
    reopened = DataProtection(root)
    assert not reopened.interrupted
    reopened.unlock("correct horse battery staple")
    assert reopened.enabled


def test_delete_all_wipes_profile_including_models_and_ciphertext(tmp_path):
    root = tmp_path / "profile"
    root.mkdir()
    (root / "chat.db").write_text("private", encoding="utf-8")
    (root / "models").mkdir()
    (root / "models" / "weights.bin").write_bytes(b"model")
    protection = DataProtection(root)
    protection.enable("correct horse battery staple")
    assert protection.finish() is None
    assert protection.archive_path.exists()
    assert protection.finish(delete_all=True) is None
    assert not root.exists()


def test_encryption_refuses_symlink_in_personal_data_without_following(tmp_path):
    root = tmp_path / "profile"
    root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("must not be copied", encoding="utf-8")
    try:
        (root / "linked.txt").symlink_to(outside)
    except OSError as exc:
        pytest.skip(f"symlink creation is unavailable: {exc}")
    protection = DataProtection(root)
    protection.enable("correct horse battery staple")
    result = protection.finish()
    assert result and "Symbolic links" in result
    assert outside.read_text(encoding="utf-8") == "must not be copied"
    assert (root / "linked.txt").is_symlink()
    assert not protection.archive_path.exists()


def test_delete_all_removes_model_symlink_without_touching_external_target(tmp_path):
    root = tmp_path / "profile"
    root.mkdir()
    external_models = tmp_path / "external-models"
    external_models.mkdir()
    (external_models / "weight.bin").write_bytes(b"preserve external service data")
    try:
        (root / "models").symlink_to(external_models, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"symlink creation is unavailable: {exc}")
    protection = DataProtection(root)
    assert protection.finish(delete_all=True) is None
    assert not root.exists()
    assert (external_models / "weight.bin").exists()
