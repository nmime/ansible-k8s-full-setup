# @requirements REQ-PLATFORM-001 REQ-PLATFORM-002 REQ-PLATFORM-003
"""Validate repository-wide OpenSpec structure, AGENTS adapters, and public boundary traceability."""

from pathlib import Path
import re

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
OPENSPEC = ROOT / "openspec"
SCHEMAS = OPENSPEC / "schemas"
SPECS = sorted((OPENSPEC / "specs").glob("*/spec.md"))
CHANGES = (
    sorted(p for p in (OPENSPEC / "changes").iterdir() if p.is_dir())
    if (OPENSPEC / "changes").is_dir()
    else []
)
OPENSPEC_DOCS = sorted(OPENSPEC.rglob("*.md"))

REPO_PATH = re.compile(
    r"`((?:openspec|roles|playbooks|scripts|tests|defaults|platform-orchestrator|docs)/[^`\s*<>]+)`"
)
SINGLE_FILE = re.compile(r"`((?:AGENTS|CLAUDE|CODEX)\.md|requirements\.(?:txt|yml))`")
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
REQ_HEADING = re.compile(r"^### Requirement:\s+\[(REQ-[A-Z0-9]+-\d{3})\]\s+.+$")
DELTA_HEADING = re.compile(r"^## (ADDED|MODIFIED|REMOVED|RENAMED) Requirements$")


def slug(heading: str) -> str:
    cleaned = re.sub(r"[`*_]", "", heading.strip().lower())
    return re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", cleaned))


def anchors(path: Path) -> set[str]:
    return {
        slug(line.lstrip("#"))
        for line in path.read_text(encoding="utf-8").splitlines()
        if re.match(r"#{1,6} ", line)
    }


def requirement_blocks(text: str) -> dict[str, str]:
    body = text.split("## Requirements\n", 1)[1] if "## Requirements\n" in text else text
    blocks = re.split(r"(?m)^(?=### Requirement: )", body)
    result: dict[str, str] = {}
    for block in blocks:
        if not block.startswith("### Requirement: "):
            continue
        first_line = block.splitlines()[0]
        match = REQ_HEADING.match(first_line)
        assert match, f"Malformed requirement heading: {first_line}"
        req_id = match.group(1)
        assert req_id not in result, f"Duplicate requirement ID {req_id}"
        result[req_id] = block.rstrip()
    return result


def test_openspec_config_and_schema_are_valid():
    config_path = OPENSPEC / "config.yaml"
    assert config_path.is_file()
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert isinstance(config, dict) and config.get("schema")

    schema_dir = SCHEMAS / config["schema"]
    schema_file = schema_dir / "schema.yaml"
    assert schema_file.is_file(), f"Missing schema file: {schema_file}"
    schema = yaml.safe_load(schema_file.read_text(encoding="utf-8"))
    for artifact in schema.get("artifacts", []):
        template_name = artifact.get("template")
        if template_name:
            assert (schema_dir / "templates" / template_name).is_file(), template_name


def test_specs_exist_have_valid_requirements_and_trace_to_tests():
    assert SPECS, "Expected at least one living spec under openspec/specs/*/spec.md"
    global_ids: set[str] = set()
    for spec_path in SPECS:
        text = spec_path.read_text(encoding="utf-8")
        blocks = requirement_blocks(text)
        assert blocks, f"{spec_path.relative_to(ROOT)} has no requirements"
        for req_id, block in blocks.items():
            assert req_id not in global_ids, f"Duplicate global requirement ID: {req_id}"
            global_ids.add(req_id)
            assert re.search(r"\b(SHALL|MUST)\b", block), f"{req_id} missing SHALL/MUST"
            assert "#### Scenario:" in block, f"{req_id} missing scenario"
            assert "**WHEN**" in block and "**THEN**" in block, f"{req_id} missing WHEN/THEN"

    covered_ids: set[str] = set()
    for test_file in (ROOT / "tests").rglob("test_*.py"):
        for line in test_file.read_text(encoding="utf-8").splitlines():
            if "@requirements" in line:
                covered_ids.update(re.findall(r"REQ-[A-Z0-9]+-\d{3}", line))
    missing = global_ids - covered_ids
    assert not missing, f"Requirements missing # @requirements test markers: {sorted(missing)}"


def test_changes_follow_infra_verifiable_layout_and_delta_rules():
    assert CHANGES, "Expected at least one change directory under openspec/changes/"
    main_blocks: dict[str, dict[str, str]] = {
        path.parent.name: requirement_blocks(path.read_text(encoding="utf-8"))
        for path in SPECS
    }
    for change_dir in CHANGES:
        for required in ("proposal.md", "discovery.md", "design.md", "verification.md", "tasks.md"):
            assert (change_dir / required).is_file(), f"{change_dir.name} missing {required}"

        tasks_text = (change_dir / "tasks.md").read_text(encoding="utf-8")
        assert "## Cross-repository and live operator follow-ups" in tasks_text

        delta_specs = sorted((change_dir / "specs").glob("*/spec.md"))
        assert delta_specs, f"{change_dir.name} missing delta specs"
        for delta_path in delta_specs:
            capability = delta_path.parent.name
            delta_text = delta_path.read_text(encoding="utf-8")
            sections = re.split(r"(?m)^(?=## )", delta_text)
            found_delta_section = False
            for section in sections:
                if not section.strip():
                    continue
                first = section.splitlines()[0].strip()
                m = DELTA_HEADING.match(first)
                if not m:
                    continue
                found_delta_section = True
                kind = m.group(1)
                blocks = requirement_blocks(section)
                assert blocks, f"{delta_path.relative_to(ROOT)} section {first} has no requirements"
                for req_id, block in blocks.items():
                    assert re.search(r"\b(SHALL|MUST)\b", block), f"{req_id} missing SHALL/MUST"
                    assert "#### Scenario:" in block, f"{req_id} missing scenario"
                    if kind == "MODIFIED":
                        assert capability in main_blocks and req_id in main_blocks[capability], (
                            f"{delta_path.name}: MODIFIED {req_id} missing in main spec {capability}"
                        )
                        assert block == main_blocks[capability][req_id], (
                            f"{delta_path.name}: MODIFIED {req_id} differs from openspec/specs/{capability}/spec.md"
                        )
            assert found_delta_section, f"{delta_path.relative_to(ROOT)} has no delta Requirements header"


@pytest.mark.parametrize(
    "doc_path",
    [p for p in OPENSPEC_DOCS if "templates" not in p.parts],
    ids=lambda p: str(p.relative_to(ROOT)),
)
def test_openspec_paths_and_links_resolve(doc_path: Path):
    text = doc_path.read_text(encoding="utf-8")
    for match in REPO_PATH.findall(text):
        cleaned = match.rstrip(".,:;")
        if cleaned.endswith("/"):
            assert (ROOT / cleaned.rstrip("/")).is_dir(), f"{doc_path.relative_to(ROOT)} missing dir {cleaned}"
        else:
            assert (ROOT / cleaned).exists(), f"{doc_path.relative_to(ROOT)} missing path {cleaned}"
    for match in SINGLE_FILE.findall(text):
        assert (ROOT / match).is_file(), f"{doc_path.relative_to(ROOT)} missing file {match}"
    for target in LINK.findall(text):
        if re.match(r"[a-z]+:", target) or target.startswith("#"):
            continue
        file_part, _, anchor = target.partition("#")
        resolved = (doc_path.parent / file_part).resolve()
        assert resolved.exists(), f"{doc_path.relative_to(ROOT)} broken link {target}"
        if anchor and resolved.suffix == ".md":
            assert anchor in anchors(resolved), f"{doc_path.relative_to(ROOT)} missing anchor {target}"


def test_agents_md_and_redirect_adapters():
    agents = ROOT / "AGENTS.md"
    assert agents.is_file()
    agents_text = agents.read_text(encoding="utf-8")
    assert "openspec/config.yaml" in agents_text
    assert "tests/test_public_repository_boundary.py" in agents_text
    for adapter_name in ("CLAUDE.md", "CODEX.md"):
        adapter = ROOT / adapter_name
        assert adapter.is_file(), f"Missing {adapter_name}"
        lines = adapter.read_text(encoding="utf-8").splitlines()
        assert len(lines) <= 15, f"{adapter_name} must remain a concise redirect adapter"
        assert "AGENTS.md" in "\n".join(lines), f"{adapter_name} must point to AGENTS.md"
