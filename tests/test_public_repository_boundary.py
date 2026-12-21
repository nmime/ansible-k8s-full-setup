from __future__ import annotations

import base64
import binascii
import os
import re
import subprocess
from collections.abc import Mapping
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]

# The deployment identifiers this guard rejects (site domains, tenant names,
# live public addresses and retired default credentials) are private. They are
# never stored in this repository, not even as hashes: short names and IPv4
# addresses can be recovered from an unkeyed digest by brute force. The private
# GitLab project supplies them at run time as a masked, hidden CI/CD variable
# holding base64 of newline-separated values. Public runs (GitHub Actions,
# local checkouts) skip the identifier check; the GitLab pipeline must not.
DENYLIST_VARIABLE = "PUBLIC_BOUNDARY_DENYLIST_B64"
IPV4 = re.compile(r"\d{1,3}(?:\.\d{1,3}){3}")

SECRET_ASSIGNMENT = re.compile(
    r"(?m)^\s*(?:HCLOUD_TOKEN|VAULT_TOKEN|GITLAB_TOKEN|TELEGRAM_BOT_TOKEN)"
    r"\s*=\s*(?P<value>[^\s#]*)"
)
PRIVATE_KEY = re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")


def tracked_files() -> list[Path]:
    output = subprocess.check_output(
        ["git", "ls-files", "-z"], cwd=ROOT, text=False
    )
    return [ROOT / item.decode() for item in output.rstrip(b"\0").split(b"\0")]


def load_denylist(env: Mapping[str, str] = os.environ) -> tuple[str, ...]:
    encoded = env.get(DENYLIST_VARIABLE, "").strip()
    if not encoded:
        return ()
    try:
        decoded = base64.b64decode(encoded, validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError) as error:
        raise AssertionError(f"{DENYLIST_VARIABLE} is not base64 UTF-8 text") from error
    return tuple(
        sorted({line.strip().lower() for line in decoded.splitlines() if line.strip()})
    )


def denylist_patterns(values: tuple[str, ...]) -> list[re.Pattern[str]]:
    patterns = []
    for value in values:
        escaped = re.escape(value)
        if IPV4.fullmatch(value):
            # An address must not match inside a longer address.
            patterns.append(re.compile(rf"(?<![\d.]){escaped}(?![\d])"))
        else:
            # Names match anywhere, including inside longer words.
            patterns.append(re.compile(escaped))
    return patterns


def forbidden_matches(content: str, patterns: list[re.Pattern[str]]) -> int:
    lowered = content.lower()
    return sum(1 for pattern in patterns if pattern.search(lowered))


def test_denylist_matcher_finds_embedded_values() -> None:
    probe = base64.b64encode(b"boundary-probe\n198.51.100.7\n").decode()
    patterns = denylist_patterns(load_denylist({DENYLIST_VARIABLE: probe}))
    assert forbidden_matches("host: api.Boundary-Probe.example", patterns) == 1
    assert forbidden_matches("prefix_boundary-probe_suffix", patterns) == 1
    assert forbidden_matches("xboundary-probey", patterns) == 1
    assert forbidden_matches("ssh root@198.51.100.7:22", patterns) == 1
    assert forbidden_matches("198.51.100.70 and 1198.51.100.7", patterns) == 0
    assert forbidden_matches("boundary probe", patterns) == 0
    assert load_denylist({}) == ()


def test_private_pipeline_supplies_the_denylist() -> None:
    if os.environ.get("GITLAB_CI") == "true":
        assert load_denylist(), (
            f"{DENYLIST_VARIABLE} must be set as a masked, hidden CI/CD "
            "variable on the private GitLab project"
        )
    elif not load_denylist():
        pytest.skip(f"{DENYLIST_VARIABLE} is only available in the private GitLab pipeline")


def test_public_tree_contains_no_cluster_identity_or_secret_material() -> None:
    patterns = denylist_patterns(load_denylist())
    failures: list[str] = []
    for path in tracked_files():
        if path == Path(__file__) or not path.is_file():
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue

        if forbidden_matches(content, patterns):
            failures.append(f"{path.relative_to(ROOT)}: forbidden deployment identifier")
        for match in SECRET_ASSIGNMENT.finditer(content):
            value = match.group("value").strip("'\"")
            if value and not value.startswith(("$", "...", "<", "example", "replace", "changeme")):
                failures.append(
                    f"{path.relative_to(ROOT)}: populated secret assignment"
                )
        if PRIVATE_KEY.search(content):
            failures.append(f"{path.relative_to(ROOT)}: private key material")

    assert not failures, "\n".join(failures)
