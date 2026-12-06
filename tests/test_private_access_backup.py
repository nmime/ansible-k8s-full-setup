# @requirements REQ-ACCESS-003
"""Scheduled, encrypted off-host backups for the private-access hosts."""

import datetime
import importlib.util
import json
from pathlib import Path
import posixpath
import stat

import jinja2
import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles" / "private-access-backup"
RECIPIENT = "age1" + "q" * 58
NOW = datetime.datetime(2026, 12, 4, 2, 40, tzinfo=datetime.timezone.utc)
HEARTBEAT_PREFIX = "https://heartbeat.example.net/ingest/"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


backup = load("private_access_backup", ROLE / "files" / "private_access_backup.py")


def repo_defaults():
    return yaml.safe_load((ROOT / "defaults" / "main.yml").read_text())


def private(path, text):
    path.write_text(text)
    path.chmod(0o600)
    return path


def make_config(tmp_path, **overrides):
    config_dir = tmp_path / "etc"
    config_dir.mkdir(mode=0o700, exist_ok=True)
    script = tmp_path / "fake-backup-host.py"
    script.write_text(
        "import sys\n"
        "assert sys.argv[1:3] == ['--service', 'pangolin']\n"
        "assert sys.argv[3] == '--source-recipient'\n"
        "sys.stdout.buffer.write(b'age-encryption.org/v1\\n-> X25519 test\\n' + b'x' * 64)\n"
    )
    config = {
        "service": "pangolin",
        "host": "platform-access-pilot",
        "recipient": RECIPIENT,
        "endpoint": "https://objects.example.net",
        "bucket": "dr-bucket",
        "region": "eu-central",
        "prefix": "private-access",
        "forbidden_hosts": ["s3.internal.example.net"],
        "spool_dir": str(tmp_path / "spool" / "platform-private-access"),
        "local_keep": 2,
        "backup_script": str(script),
        "credentials_file": str(
            private(
                config_dir / "s3.env",
                "AWS_ACCESS_KEY_ID=AKID\nAWS_SECRET_ACCESS_KEY=SECRET/abc+1\n",
            )
        ),
        "heartbeat_url_file": str(
            private(
                config_dir / "pangolin.heartbeat-url",
                f"{HEARTBEAT_PREFIX}abc\n",
            )
        ),
        "heartbeat_prefix": HEARTBEAT_PREFIX,
    }
    config.update(overrides)
    path = config_dir / "pangolin.json"
    path.write_text(json.dumps(config))
    return path, config


class Response:
    def __init__(self, status=200):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_sigv4_matches_a_botocore_reference_vector():
    body = b"age-encryption.org/v1\nxyz"
    url = (
        "https://objects.example.net:8443/bucket-a/private-access/pangolin/"
        "platform-access-pilot/2026/12/04/pangolin-20261204T024000Z.tar.gz.age"
    )
    headers = backup.sign_v4(
        "PUT",
        url,
        {"content-type": "application/octet-stream"},
        backup.hashlib.sha256(body).hexdigest(),
        "AKID",
        "SECRET/abc+1",
        "eu-central",
        NOW,
    )
    assert headers["authorization"] == (
        "AWS4-HMAC-SHA256 Credential=AKID/20261204/eu-central/s3/aws4_request, "
        "SignedHeaders=content-type;host;x-amz-content-sha256;x-amz-date, "
        "Signature=86eca0c69977b5bda1314f584198828cd796ee62e47f2e29fd5555238d7f731f"
    )
    assert headers["x-amz-date"] == "20261204T024000Z"


@pytest.mark.parametrize(
    "override",
    [
        {"service": "gitlab"},
        {"recipient": "age1short"},
        {"endpoint": "http://objects.example.net"},
        {"endpoint": "https://objects.example.net/bucket"},
        {"endpoint": "https://seaweedfs-filer.storage.svc.cluster.local"},
        {"endpoint": "https://s3.internal.example.net"},
        {"host": "Platform Pilot"},
        {"bucket": "../escape"},
        {"local_keep": 0},
        {"heartbeat_prefix": "http://heartbeat.example.net"},
    ],
)
def test_configuration_rejects_unsafe_targets(tmp_path, override):
    path, _ = make_config(tmp_path, **override)
    with pytest.raises(ValueError):
        backup.load_config(path)


def test_backup_uploads_an_encrypted_archive_and_keeps_a_bounded_spool(
    tmp_path, monkeypatch
):
    path, _ = make_config(tmp_path)
    config = backup.load_config(path)
    sent = []

    def fake_urlopen(request, timeout):
        sent.append(request)
        return Response(200)

    monkeypatch.setattr(backup.urllib.request, "urlopen", fake_urlopen)
    results = [
        backup.run(config, NOW + datetime.timedelta(days=day)) for day in range(3)
    ]
    spool = Path(config["spool_dir"])
    archives = sorted(p.name for p in spool.iterdir())
    assert archives == [
        "pangolin-20261205T024000Z.tar.gz.age",
        "pangolin-20261206T024000Z.tar.gz.age",
    ]
    assert stat.S_IMODE(spool.stat().st_mode) == 0o700
    assert all(stat.S_IMODE((spool / name).stat().st_mode) == 0o600 for name in archives)
    assert (
        results[0]["object"]
        == "private-access/pangolin/platform-access-pilot/2026/12/04/pangolin-20261204T024000Z.tar.gz.age"
    )
    request = sent[0]
    assert request.get_method() == "PUT"
    assert request.full_url == (
        "https://objects.example.net/dr-bucket/private-access/pangolin/"
        "platform-access-pilot/2026/12/04/pangolin-20261204T024000Z.tar.gz.age"
    )
    assert request.data.startswith(b"age-encryption.org/v1\n")
    assert request.get_header("Authorization").startswith(
        "AWS4-HMAC-SHA256 Credential=AKID/20261204/eu-central/s3/"
    )
    assert "SECRET" not in json.dumps(results)


def test_plaintext_output_is_never_uploaded(tmp_path, monkeypatch):
    path, config = make_config(tmp_path)
    Path(config["backup_script"]).write_text("import sys\nsys.stdout.write('plain tar')\n")
    monkeypatch.setattr(backup.urllib.request, "urlopen", lambda *a, **k: pytest.fail("uploaded"))
    with pytest.raises(ValueError):
        backup.run(backup.load_config(path), NOW)
    assert list(Path(config["spool_dir"]).iterdir()) == []


def test_credentials_must_be_owner_only(tmp_path):
    path, config = make_config(tmp_path)
    Path(config["credentials_file"]).chmod(0o644)
    with pytest.raises(PermissionError):
        backup.read_credentials(config["credentials_file"])


def test_failure_heartbeat_hides_details(tmp_path, monkeypatch, capsys):
    path, config = make_config(tmp_path)
    Path(config["backup_script"]).write_text("import sys\nsys.exit(3)\n")
    posted = []

    def fake_urlopen(request, timeout):
        posted.append(request)
        return Response(200)

    monkeypatch.setattr(backup.urllib.request, "urlopen", fake_urlopen)
    assert backup.main(["--config", str(path)]) == 1
    body = posted[-1].data.decode()
    assert json.loads(body) == {
        "status": "error",
        "service": "pangolin",
        "host": "platform-access-pilot",
        "reason": "CalledProcessError",
    }
    assert HEARTBEAT_PREFIX not in capsys.readouterr().out


def test_heartbeat_refuses_an_unexpected_destination(tmp_path):
    path, config = make_config(tmp_path)
    private(Path(config["heartbeat_url_file"]), "https://attacker.example/collect\n")
    with pytest.raises(ValueError):
        backup.heartbeat(backup.load_config(path), {"status": "ok"})


def test_shared_convention_is_defined_once_in_repository_defaults():
    defaults = repo_defaults()
    assert defaults["private_access_backup_object_prefix"] == "private-access"
    assert isinstance(defaults["private_access_backup_forbidden_hosts"], list)
    assert 1 <= defaults["private_access_backup_local_keep"] <= 30
    # A daily timer with a randomized delay must not trip the freshness monitor.
    assert defaults["private_access_backup_silence_minutes"] > 24 * 60 + 20


def render(template, context):
    environment = jinja2.Environment(
        undefined=jinja2.StrictUndefined, keep_trailing_newline=True
    )
    environment.filters["dirname"] = posixpath.dirname
    environment.filters["to_nice_json"] = lambda value: json.dumps(
        value, indent=4, sort_keys=True
    )
    environment.filters["trim"] = str.strip
    return environment.from_string(template).render(**context)


def role_context(service="pangolin"):
    context = {
        **yaml.safe_load((ROLE / "defaults" / "main.yml").read_text()),
        **repo_defaults(),
    }
    context.update(
        {
            "private_access_backup_service": service,
            "private_access_backup_host": "platform-access-pilot",
            "private_access_backup_age_recipient": RECIPIENT,
            "private_access_backup_s3_endpoint": "https://objects.example.net",
            "private_access_backup_s3_bucket": "dr-bucket",
            "private_access_backup_s3_region": "eu-central",
            "private_access_backup_heartbeat_prefix": HEARTBEAT_PREFIX,
        }
    )
    return context


def test_systemd_units_run_the_wrapper_daily_with_catch_up():
    context = role_context()
    service = render(
        (ROLE / "templates" / "platform-private-access-backup@.service.j2").read_text(),
        context,
    )
    timer = render(
        (ROLE / "templates" / "platform-private-access-backup@.timer.j2").read_text(),
        context,
    )
    assert (
        "ExecStart=/usr/bin/python3 /usr/local/lib/platform-private-access-backup/private_access_backup.py "
        "--config /etc/platform-private-access-backup/%i.json"
    ) in service
    assert "ReadWritePaths=/var/backups\n" in service
    assert "UMask=0077" in service and "NoNewPrivileges=yes" in service
    assert "OnCalendar=*-*-* 02:40:00 UTC" in timer and "Persistent=true" in timer
    assert "Unit=platform-private-access-backup@%i.service" in timer


def test_rendered_instance_configuration_is_accepted_by_the_wrapper(tmp_path):
    tasks = yaml.safe_load((ROLE / "tasks" / "main.yml").read_text())
    task = next(
        t for t in tasks if t["name"].endswith("non-secret instance configuration")
    )
    context = role_context("headscale")
    config = {
        key: render(str(value), context) if isinstance(value, str) else value
        for key, value in task["vars"]["_config"].items()
    }
    config["forbidden_hosts"] = context["private_access_backup_forbidden_hosts"]
    config["local_keep"] = int(config["local_keep"])
    path = tmp_path / "headscale.json"
    path.write_text(json.dumps(config))
    loaded = backup.load_config(path)
    assert (
        loaded["heartbeat_url_file"]
        == "/etc/platform-private-access-backup/headscale.heartbeat-url"
    )
    assert backup.object_key(loaded, NOW).startswith(
        "private-access/headscale/platform-access-pilot/2026/12/04/"
    )


def test_secret_bearing_tasks_are_never_logged():
    tasks = yaml.safe_load((ROLE / "tasks" / "main.yml").read_text())
    for task in tasks:
        text = json.dumps(task)
        if "s3_secret_key" in text or "heartbeat_url }}" in text:
            assert task.get("no_log") is True, task["name"]


def test_headscale_bastion_playbook_schedules_the_headscale_instance():
    plays = yaml.safe_load((ROOT / "playbooks" / "headscale_backup.yml").read_text())
    assert [play["hosts"] for play in plays] == ["headscale_bastion"]
    play = plays[0]
    assert play["become"] is True and play["gather_facts"] is True
    assert play["vars_files"] == ["../defaults/main.yml"]
    include = [task for task in play["tasks"] if "ansible.builtin.include_role" in task]
    assert len(include) == 1
    assert include[0]["ansible.builtin.include_role"]["name"] == "private-access-backup"
    assert include[0]["vars"]["private_access_backup_service"] == "headscale"
