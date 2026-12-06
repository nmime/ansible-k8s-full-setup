#!/usr/bin/env python3
"""Block SCTP module autoloading only when SCTP is unused and modular."""

import argparse
import errno
import json
import os
from pathlib import Path
import socket
import stat
import subprocess
import tempfile


GUARD = "# Managed by ansible-k8s-full-setup: unused SCTP kernel attack surface.\ninstall sctp /bin/false\nblacklist sctp\n"


def install_guard(root=Path("/"), kernel=None):
    kernel = kernel or os.uname().release
    configuration = (root / "boot" / ("config-" + kernel)).read_text()
    if "# CONFIG_IP_SCTP is not set" in configuration.splitlines():
        return {"changed": False, "kernelSupportAbsent": True}
    if "CONFIG_IP_SCTP=m" not in configuration.splitlines():
        raise RuntimeError("SCTP is builtin or its kernel configuration is unknown")
    if (root / "sys/module/sctp").exists():
        raise RuntimeError("SCTP is already loaded; refusing to disturb existing users")
    directory = root / "etc/modprobe.d"
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / "platform-unused-sctp.conf"
    if target.is_symlink() or (target.exists() and target.read_text() != GUARD):
        raise RuntimeError("Existing SCTP policy differs; refusing to replace it")
    if target.exists() and (target.stat().st_uid != os.geteuid() or stat.S_IMODE(target.stat().st_mode) & 0o022):
        raise RuntimeError("Existing SCTP policy has unsafe ownership or permissions")
    changed = not target.exists()
    if changed:
        with tempfile.NamedTemporaryFile(mode="w", dir=directory, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(GUARD)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            temporary.chmod(0o644)
            try:
                os.link(temporary, target)
            except FileExistsError:
                raise RuntimeError("SCTP policy changed concurrently; refusing to replace it") from None
        finally:
            temporary.unlink(missing_ok=True)
    return {"changed": changed, "kernelSupportAbsent": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", required=True)
    parser.parse_args()
    if os.geteuid() != 0:
        raise RuntimeError("Root is required to install the module policy")
    result = install_guard()
    if not result["kernelSupportAbsent"]:
        dry_run = subprocess.check_output(["modprobe", "--dry-run", "--verbose", "sctp"], text=True)
        if dry_run.strip() != "install /bin/false":
            raise RuntimeError("Effective modprobe policy does not block SCTP")
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_SCTP):
            pass
    except OSError as error:
        if error.errno != errno.EPROTONOSUPPORT:
            raise
    else:
        raise RuntimeError("The running kernel still accepts SCTP sockets")
    if Path("/sys/module/sctp").exists():
        raise RuntimeError("SCTP became loaded during verification")
    print(json.dumps({**result, "sctpSocketRejected": True, "moduleUnloaded": True}))


if __name__ == "__main__":
    main()
