"""Compare an exported package with an independently retained SHA-256 digest."""
import argparse
from hashlib import file_digest
from hmac import compare_digest
from pathlib import Path
import re


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("trusted_digest")
    arguments = parser.parse_args()
    expected = arguments.trusted_digest.lower()
    if not re.fullmatch(r"[a-f0-9]{64}", expected):
        parser.error("Trusted digest must be 64 hexadecimal characters.")
    with arguments.package.open("rb") as package:
        actual = file_digest(package, "sha256").hexdigest()
    if not compare_digest(actual, expected):
        parser.exit(1, "The package bytes differ from the independently supplied digest.\n")
    print("The package bytes match the independently supplied digest.")


if __name__ == "__main__":
    main()
