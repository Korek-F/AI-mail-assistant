from pathlib import Path

import pytest

from agent_project.mail import read_email


def write_email(folder: Path, attachment: str) -> Path:
    path = folder / "mail.txt"
    path.write_text(
        "From: a@example.com\nTo: b@example.com\nSubject: Mug\nDate: 2026-09-28\n"
        f"Attachment: {attachment}\n\nSee the photo.\n",
        encoding="utf-8",
    )
    return path


def test_attachment_is_a_file_name_in_the_email_folder(tmp_path) -> None:
    (tmp_path / "photo.webp").write_bytes(b"image")
    email = read_email(write_email(tmp_path, "../photo.webp"))
    assert email.attachment == tmp_path / "photo.webp"


def test_missing_attachment_is_an_error(tmp_path) -> None:
    with pytest.raises(ValueError, match="photo.webp not found"):
        read_email(write_email(tmp_path, "photo.webp"))
