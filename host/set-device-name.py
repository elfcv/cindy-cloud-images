#!/usr/bin/env python3
"""Store the provisioned Host name before enabling cindy-cloud-host.service."""

import argparse
import os
from pathlib import Path
import tempfile
import unicodedata


DEVICE_NAME_FILE = Path("/etc/cindy-cloud-host/device-name.env")
MAX_UTF16_UNITS = 64  # Agent-Net enrollment currently slices the name to 64 JS code units.


def normalize_name(raw):
    def unsafe(char):
        point = ord(char)
        # systemd rejects Unicode noncharacters even though Python can encode them.
        return (
            char.isspace()
            or unicodedata.category(char) in {"Cc", "Cf", "Cs"}
            or 0xFDD0 <= point <= 0xFDEF
            or point & 0xFFFE == 0xFFFE
        )

    cleaned = "".join(
        " " if unsafe(char) else char
        for char in raw
    )
    cleaned = " ".join(cleaned.split())
    kept, units = [], 0
    for char in cleaned:
        width = 2 if ord(char) > 0xFFFF else 1
        if units + width > MAX_UTF16_UNITS:
            break
        kept.append(char)
        units += width
    return "".join(kept).rstrip()


def write_device_name(raw, destination=DEVICE_NAME_FILE):
    name = normalize_name(raw)
    if not name:
        return False  # An absent optional EnvironmentFile preserves Host's hostname fallback.
    parent = destination.parent
    if parent.is_symlink() or destination.is_symlink():
        raise ValueError("Device name path must not be a symlink")
    parent.mkdir(mode=0o755, parents=True, exist_ok=True)
    if not parent.is_dir():
        raise ValueError("Device name parent must be a directory")
    parent.chmod(0o755)  # A restrictive bootstrap umask must not hide the file from the user unit.
    # EnvironmentFile uses systemd's double-quoted syntax, not shell expansion.
    escaped = name.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$")
    content = f'CINDY_HOST_DEVICE_NAME="{escaped}"\n'.encode("utf-8")
    descriptor, staged = tempfile.mkstemp(prefix=".device-name.", dir=parent)
    try:
        with os.fdopen(descriptor, "wb") as output:
            os.fchmod(output.fileno(), 0o644)  # The user service manager must be able to read it.
            output.write(content)
            output.flush()
            os.fsync(output.fileno())
        os.replace(staged, destination)
        directory = os.open(parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(staged):
            os.unlink(staged)
    return True


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True, help="The name chosen when provisioning this machine")
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = parse_args()
    write_device_name(args.name)
