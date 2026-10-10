from dataclasses import dataclass
from pathlib import Path

REQUIRED_HEADERS = ("From", "To", "Subject", "Date")


@dataclass(frozen=True)
class Email:
    path: Path
    sender: str
    recipient: str
    subject: str
    date: str
    body: str


def read_email(path: str | Path) -> Email:
    path = Path(path)
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    head, separator, body = text.partition("\n\n")
    if not separator:
        raise ValueError(f"{path.name}: no blank line after the headers")

    headers = {}
    for line in head.splitlines():
        name, colon, value = line.partition(":")
        if not colon:
            raise ValueError(f"{path.name}: invalid header line {line!r}")
        headers[name.strip()] = value.strip()

    missing = [name for name in REQUIRED_HEADERS if not headers.get(name)]
    if missing:
        raise ValueError(f"{path.name}: missing headers {', '.join(missing)}")
    if not body.strip():
        raise ValueError(f"{path.name}: empty body")

    return Email(
        path=path,
        sender=headers["From"],
        recipient=headers["To"],
        subject=headers["Subject"],
        date=headers["Date"],
        body=body.strip(),
    )
