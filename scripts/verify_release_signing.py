#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path


CHECKSUM_FILE = "SHA256SUMS"
SIGNED_FILE = "SIGNED-SHA256SUMS.txt"


def _artifact_files(dist_dir: Path) -> list[Path]:
    excluded = {CHECKSUM_FILE, SIGNED_FILE}
    return sorted(
        path
        for path in dist_dir.iterdir()
        if path.is_file() and path.name not in excluded
    )


def _checksum_entries(checksum_path: Path) -> set[str]:
    entries = set()
    for line in checksum_path.read_text(encoding="utf-8").splitlines():
        parts = line.split(maxsplit=1)
        if len(parts) != 2:
            raise AssertionError(f"invalid checksum line: {line}")
        entries.add(Path(parts[1].lstrip("*")).name)
    return entries


def verify_release_signing(dist_dir: Path, release_tag: str) -> None:
    if not release_tag:
        raise AssertionError("release tag is required")
    if not dist_dir.is_dir():
        raise AssertionError(f"release artifact directory missing: {dist_dir}")

    artifacts = _artifact_files(dist_dir)
    if not artifacts:
        raise AssertionError("release signing requires at least one artifact")

    checksum_path = dist_dir / CHECKSUM_FILE
    signed_path = dist_dir / SIGNED_FILE
    if not checksum_path.is_file():
        raise AssertionError(f"missing checksum manifest: {checksum_path}")
    if not signed_path.is_file():
        raise AssertionError(f"missing signed manifest: {signed_path}")

    expected_names = {path.name for path in artifacts}
    checksum_names = _checksum_entries(checksum_path)
    if checksum_names != expected_names:
        raise AssertionError(
            "checksum manifest must cover exactly the release artifacts"
        )

    checksum_text = checksum_path.read_text(encoding="utf-8")
    signed_text = signed_path.read_text(encoding="utf-8")
    if f"release_tag={release_tag}" not in signed_text:
        raise AssertionError("signed manifest must include the release tag")
    if "signed_at=" not in signed_text:
        raise AssertionError("signed manifest must include signing time")
    if checksum_text.strip() not in signed_text:
        raise AssertionError(
            "signed manifest must include the checksum manifest contents"
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Verify release signing artifacts are complete."
    )
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--tag", required=True)
    args = parser.parse_args()
    verify_release_signing(args.dist, args.tag)
    print("release_signing_verification=passed")


if __name__ == "__main__":
    main()
