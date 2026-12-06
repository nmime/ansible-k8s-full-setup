#!/usr/bin/env python3
"""Scheduled, encrypted off-host backup of one private-access host.

The host runs the configured backup archive script (`backup_script`), which
encrypts the archive to an age recipient before it touches disk. The host never
holds the private identity, so it can write recovery archives but cannot read
them. This wrapper keeps a few local copies, uploads each archive with a
write-only S3 credential, and reports the result to an HTTPS heartbeat endpoint.
Nothing secret is printed: errors are reported by exception type only.
"""

import argparse
import datetime
import fcntl
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import socket
import stat
import subprocess
import sys
import urllib.parse
import urllib.request


AGE_HEADER = b"age-encryption.org/v1\n"
SERVICES = ("pangolin", "headscale")
RECIPIENT = re.compile(r"age1[023456789acdefghjklmnpqrstuvwxyz]{58}")
SEGMENT = re.compile(r"[a-z0-9][a-z0-9.-]{0,62}")
MAX_ARCHIVE_BYTES = 512 * 1024 * 1024


def private_file(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise PermissionError("Protected file is unavailable")
    mode = path.stat()
    if stat.S_IMODE(mode.st_mode) & 0o077 or mode.st_uid != os.geteuid():
        raise PermissionError("Protected file must be owner-only")
    return path.read_text()


def load_config(path):
    config = json.loads(Path(path).read_text())
    if config.get("service") not in SERVICES:
        raise ValueError("Unknown backup service")
    if not RECIPIENT.fullmatch(config.get("recipient", "")):
        raise ValueError("Expected one age X25519 recipient")
    endpoint = urllib.parse.urlsplit(config.get("endpoint", ""))
    if endpoint.scheme != "https" or not endpoint.hostname or endpoint.path not in ("", "/"):
        raise ValueError("The off-host endpoint must be an HTTPS origin")
    if endpoint.hostname.endswith(".svc.cluster.local") or endpoint.hostname in config.get("forbidden_hosts", []):
        raise ValueError("Private-access backups must leave the cluster they help recover")
    for key in ("bucket", "prefix", "host"):
        if not all(SEGMENT.fullmatch(part) for part in str(config.get(key, "")).split("/")):
            raise ValueError(f"Invalid {key}")
    if not 1 <= int(config.get("local_keep", 0)) <= 30:
        raise ValueError("local_keep must be between 1 and 30")
    if not str(config.get("heartbeat_prefix", "")).startswith("https://"):
        raise ValueError("The heartbeat prefix must be HTTPS")
    return config


def read_credentials(path):
    values = {}
    for line in private_file(path).splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip().strip('"')
    access, secret = values.get("AWS_ACCESS_KEY_ID", ""), values.get("AWS_SECRET_ACCESS_KEY", "")
    if not access or not secret:
        raise ValueError("Write-only S3 credentials are incomplete")
    return access, secret


def sign_v4(method, url, headers, payload_hash, access, secret, region, now, service="s3"):
    """Return an Authorization header for AWS Signature Version 4."""
    parts = urllib.parse.urlsplit(url)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    day = amz_date[:8]
    canonical_headers = {k.lower().strip(): " ".join(str(v).split()) for k, v in headers.items()}
    canonical_headers["host"] = parts.netloc
    canonical_headers["x-amz-date"] = amz_date
    canonical_headers["x-amz-content-sha256"] = payload_hash
    names = sorted(canonical_headers)
    query = "&".join(
        f"{urllib.parse.quote(k, safe='-_.~')}={urllib.parse.quote(v, safe='-_.~')}"
        for k, v in sorted(urllib.parse.parse_qsl(parts.query, keep_blank_values=True))
    )
    canonical = "\n".join([
        method,
        urllib.parse.quote(parts.path or "/", safe="/-_.~"),
        query,
        "".join(f"{name}:{canonical_headers[name]}\n" for name in names),
        ";".join(names),
        payload_hash,
    ])
    scope = f"{day}/{region}/{service}/aws4_request"
    to_sign = "\n".join([
        "AWS4-HMAC-SHA256", amz_date, scope, hashlib.sha256(canonical.encode()).hexdigest(),
    ])
    key = f"AWS4{secret}".encode()
    for part in (day, region, service, "aws4_request"):
        key = hmac.new(key, part.encode(), hashlib.sha256).digest()
    signature = hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest()
    signed = dict(canonical_headers)
    signed["authorization"] = (
        f"AWS4-HMAC-SHA256 Credential={access}/{scope}, "
        f"SignedHeaders={';'.join(names)}, Signature={signature}"
    )
    return signed


def object_key(config, now):
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    return (f"{config['prefix']}/{config['service']}/{config['host']}/"
            f"{now:%Y/%m/%d}/{config['service']}-{stamp}.tar.gz.age")


def upload(config, key, body, now):
    access, secret = read_credentials(config["credentials_file"])
    url = config["endpoint"].rstrip("/") + "/" + urllib.parse.quote(f"{config['bucket']}/{key}", safe="/-_.~")
    digest = hashlib.sha256(body).hexdigest()
    headers = sign_v4("PUT", url, {"content-type": "application/octet-stream"}, digest,
                      access, secret, config["region"], now)
    headers.pop("host")
    request = urllib.request.Request(url, data=body, headers=headers, method="PUT")
    with urllib.request.urlopen(request, timeout=120) as response:
        if response.status not in (200, 201):
            raise RuntimeError("Off-host upload was not accepted")
    return digest


def capture(config, spool):
    spool.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(spool, 0o700)
    partial = spool / f".{config['service']}.partial"
    partial.unlink(missing_ok=True)
    fd = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as output:
        subprocess.run(
            [sys.executable, config["backup_script"], "--service", config["service"],
             "--source-recipient", config["recipient"]],
            stdout=output, stderr=subprocess.DEVNULL, check=True, timeout=600,
        )
        output.flush()
        os.fsync(output.fileno())
    body = partial.read_bytes()
    if not body.startswith(AGE_HEADER) or not len(AGE_HEADER) < len(body) <= MAX_ARCHIVE_BYTES:
        partial.unlink(missing_ok=True)
        raise ValueError("The source did not produce an age-encrypted archive")
    return partial, body


def prune(spool, service, keep):
    archives = sorted(spool.glob(f"{service}-*.tar.gz.age"))
    for old in archives[:-keep]:
        old.unlink()


def heartbeat(config, payload):
    url = private_file(config["heartbeat_url_file"]).strip()
    if not url.startswith(config["heartbeat_prefix"]):
        raise ValueError("Unexpected heartbeat destination")
    request = urllib.request.Request(
        url, data=json.dumps(payload, separators=(",", ":")).encode(),
        headers={"Content-Type": "application/json"}, method="POST",
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        if response.status != 200:
            raise RuntimeError("Heartbeat rejected")


def run(config, now=None):
    now = now or datetime.datetime.now(datetime.timezone.utc)
    spool = Path(config["spool_dir"])
    partial, body = capture(config, spool)
    key = object_key(config, now)
    digest = upload(config, key, body, now)
    final = spool / Path(key).name
    os.replace(partial, final)
    prune(spool, config["service"], int(config["local_keep"]))
    return {"status": "ok", "service": config["service"], "host": config["host"], "object": key,
            "bytes": len(body), "sha256": digest, "completedAt": now.strftime("%Y-%m-%dT%H:%M:%SZ")}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--no-heartbeat", action="store_true")
    args = parser.parse_args(argv)
    config = load_config(args.config)
    Path(config["spool_dir"]).mkdir(mode=0o700, parents=True, exist_ok=True)
    lock_path = Path(config["spool_dir"]).parent / f".platform-private-access-backup-{config['service']}.lock"
    with lock_path.open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            result = run(config)
        except Exception as error:  # noqa: BLE001 - report the type only; messages may hold URLs.
            result = {"status": "error", "service": config["service"], "host": config["host"],
                      "reason": type(error).__name__}
        if not args.no_heartbeat:
            try:
                heartbeat(config, result)
            except Exception as error:  # noqa: BLE001
                print(json.dumps({"status": "heartbeat_failed", "reason": type(error).__name__}), flush=True)
                if result["status"] == "ok":
                    result = {**result, "status": "error", "reason": "HeartbeatFailed"}
        print(json.dumps(result, sort_keys=True), flush=True)
        return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:  # noqa: BLE001
        print(json.dumps({"status": "error", "reason": type(error).__name__}), flush=True)
        raise SystemExit(1)
