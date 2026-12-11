"""NIEZ-32: magazyn kopii szyfrujący `age` kluczem odbiorcy PRZED zapisem.

Artefakt GitHub Actions w publicznym repo pobierze każdy zalogowany, więc na dysk
(i do uploadu) trafia wyłącznie szyfrogram. Jawny tar idzie do `age` przez stdin.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import shutil
import subprocess
import tarfile
from pathlib import Path
from typing import Any

import pytest

from src.infrastructure.adapters.age_archive import (
    AGE_HEADER,
    AgeEncryptedArchive,
    AgeEncryptionError,
    is_age_recipient,
)

# Prawdziwy klucz publiczny ML-KEM-768 + X25519 z `age-keygen` 1.4 (tożsamość wyrzucona).
RECIPIENT = (
    (Path(__file__).parents[1] / "fixtures" / "age" / "pq-recipient.txt").read_text().strip()
)
X25519_RECIPIENT = "age1" + "q" * 58
PQ_HEADER = AGE_HEADER + b"\n-> mlkem768x25519 c3RhbnphCg\nc3RhbnphCg\n--- mac\n"
FILES = {"prediction_logs.csv": b"id,symbol\np1,NVDA\n", "manifest.json": b"{}"}


class _FakeAge:
    def __init__(self, *, returncode: int = 0, stdout: bytes | None = None) -> None:
        self.calls: list[tuple[list[str], bytes]] = []
        self._returncode = returncode
        self._stdout = stdout

    def __call__(self, args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        self.calls.append((args, kwargs["input"]))
        stdout = self._stdout if self._stdout is not None else PQ_HEADER + b"ciphertext"
        return subprocess.CompletedProcess(args, self._returncode, stdout=stdout, stderr=b"")


def test_store_writes_only_the_ciphertext_and_reports_its_sha256(tmp_path: Path) -> None:
    fake = _FakeAge()
    archive = AgeEncryptedArchive(RECIPIENT, tmp_path, run=fake)

    receipt = archive.store("evidence-2026-W43", FILES)

    written = tmp_path / "evidence-2026-W43.tar.gz.age"
    assert [p.name for p in tmp_path.iterdir()] == [written.name]
    ciphertext = written.read_bytes()
    assert ciphertext.startswith(AGE_HEADER)
    assert receipt.path == str(written)
    assert receipt.sha256 == hashlib.sha256(ciphertext).hexdigest()
    assert receipt.size_bytes == len(ciphertext)


def test_age_gets_the_recipient_and_the_tarball_on_stdin(tmp_path: Path) -> None:
    fake = _FakeAge()

    AgeEncryptedArchive(RECIPIENT, tmp_path, run=fake).store("evidence-2026-W43", FILES)

    ((args, plaintext),) = fake.calls
    assert args == ["age", "--encrypt", "--recipient", RECIPIENT]
    with tarfile.open(fileobj=io.BytesIO(plaintext), mode="r:gz") as tar:
        assert sorted(tar.getnames()) == sorted(FILES)
        member = tar.extractfile("prediction_logs.csv")
        assert member is not None and member.read() == FILES["prediction_logs.csv"]


def test_failed_encryption_writes_nothing(tmp_path: Path) -> None:
    archive = AgeEncryptedArchive(RECIPIENT, tmp_path, run=_FakeAge(returncode=1))

    with pytest.raises(AgeEncryptionError):
        archive.store("evidence-2026-W43", FILES)

    assert list(tmp_path.iterdir()) == []


def test_output_that_is_not_an_age_file_is_never_written(tmp_path: Path) -> None:
    # Strażnik „nigdy nieszyfrowany upload”: bez nagłówka age nic nie trafia na dysk.
    archive = AgeEncryptedArchive(RECIPIENT, tmp_path, run=_FakeAge(stdout=b"id,symbol\n"))

    with pytest.raises(AgeEncryptionError):
        archive.store("evidence-2026-W43", FILES)

    assert list(tmp_path.iterdir()) == []


def test_output_without_a_post_quantum_stanza_is_never_written(tmp_path: Path) -> None:
    # HU-03: plik age z samym stanza X25519 to archiwum do odszyfrowania po CRQC — nie zapisujemy.
    classical = AGE_HEADER + b"\n-> X25519 c3RhbnphCg\nc3RhbnphCg\n--- mac\nciphertext"
    archive = AgeEncryptedArchive(RECIPIENT, tmp_path, run=_FakeAge(stdout=classical))

    with pytest.raises(AgeEncryptionError):
        archive.store("evidence-2026-W43", FILES)

    assert list(tmp_path.iterdir()) == []


def test_output_without_a_mac_line_is_never_written(tmp_path: Path) -> None:
    # Bez linii `---` nie da się wyznaczyć nagłówka, więc stanza nie jest sprawdzalna.
    headerless_mac = AGE_HEADER + b"\n-> mlkem768x25519 c3RhbnphCg\nc3RhbnphCg\nciphertext"
    archive = AgeEncryptedArchive(RECIPIENT, tmp_path, run=_FakeAge(stdout=headerless_mac))

    with pytest.raises(AgeEncryptionError):
        archive.store("evidence-2026-W43", FILES)

    assert list(tmp_path.iterdir()) == []


def test_post_quantum_stanza_after_the_mac_line_does_not_count(tmp_path: Path) -> None:
    # Stanza w treści szyfrogramu (po `---`) nie jest nagłówkiem: tylko klasyczny odbiorca.
    forged = AGE_HEADER + b"\n-> X25519 c3RhbnphCg\nc3RhbnphCg\n--- mac\n-> mlkem768x25519 x\n"
    archive = AgeEncryptedArchive(RECIPIENT, tmp_path, run=_FakeAge(stdout=forged))

    with pytest.raises(AgeEncryptionError):
        archive.store("evidence-2026-W43", FILES)

    assert list(tmp_path.iterdir()) == []


def test_recipient_with_surrounding_whitespace_reaches_age_trimmed(tmp_path: Path) -> None:
    # Sekret wklejony z końcowym newline'em nie może trafić do argv `age` z białymi znakami.
    fake = _FakeAge()

    AgeEncryptedArchive(f"  {RECIPIENT}\n", tmp_path, run=fake).store("evidence-2026-W43", FILES)

    ((args, _),) = fake.calls
    assert args[-1] == RECIPIENT


def test_missing_age_binary_writes_nothing(tmp_path: Path) -> None:
    def no_binary(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        raise FileNotFoundError(args[0])

    with pytest.raises(FileNotFoundError):
        AgeEncryptedArchive(RECIPIENT, tmp_path, run=no_binary).store("x", FILES)

    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (RECIPIENT, True),
        (f"  {RECIPIENT}\n", True),
        (RECIPIENT[:-1], False),
        (RECIPIENT.upper(), False),
        (X25519_RECIPIENT, False),
        ("ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIG", False),
        ("age1replace-with-your-age-public-key", False),
        ("", False),
        ("AGE-SECRET-KEY-1QQQ", False),
    ],
)
def test_recipient_shape(value: str, expected: bool) -> None:
    assert is_age_recipient(value) is expected


def test_invalid_recipient_is_rejected_before_any_work(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        AgeEncryptedArchive("AGE-SECRET-KEY-1QQQ", tmp_path, run=_FakeAge())


def _age_version() -> tuple[int, ...] | None:
    if shutil.which("age-keygen") is None or shutil.which("age") is None:
        return None
    raw = subprocess.run(["age", "--version"], check=True, capture_output=True, text=True).stdout
    match = re.match(r"v?(\d+)\.(\d+)", raw.strip())
    return tuple(int(part) for part in match.groups()) if match else None


@pytest.mark.skipif(
    (_age_version() or (0,)) < (1, 4) and os.environ.get("REQUIRE_AGE") != "1",
    reason="age >= 1.4 (odbiorcy post-kwantowi) niedostępny; REQUIRE_AGE=1 robi z tego porażkę",
)
def test_round_trip_with_the_real_age_binary(tmp_path: Path) -> None:
    identity = tmp_path / "key.txt"
    subprocess.run(["age-keygen", "-pq", "-o", str(identity)], check=True, capture_output=True)
    recipient = next(
        line.split(": ", 1)[1]
        for line in identity.read_text().splitlines()
        if line.startswith("# public key: ")
    )
    out = tmp_path / "out"

    receipt = AgeEncryptedArchive(recipient, out).store("evidence-2026-W43", FILES)

    assert b"\n-> mlkem768x25519 " in Path(receipt.path).read_bytes()[:256]

    plaintext = subprocess.run(
        ["age", "--decrypt", "-i", str(identity), receipt.path], check=True, capture_output=True
    ).stdout
    with tarfile.open(fileobj=io.BytesIO(plaintext), mode="r:gz") as tar:
        assert sorted(tar.getnames()) == sorted(FILES)
