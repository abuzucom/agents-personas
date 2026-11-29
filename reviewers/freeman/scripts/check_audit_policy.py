#!/usr/bin/env python3
"""Check the Freeman hub and its family detail files.

The hub is AUDIT.md. Each family has one docs/checks/T<f>.md file. The
checker validates encoding, line endings, width, prose dashes, the hub size
cap, the required sections and tokens, the class headings and tiers, the
detail pointers, and duplicate headings.
"""

import argparse
import re
import sys
from pathlib import Path

PERSONA_DIR = Path(__file__).resolve().parent.parent
HUB_NAME = "AUDIT.md"
CHECKS_DIRECTORY = Path("docs") / "checks"
# The hub joins every bundle. The cap matches the euler and generay prompts.
MAX_HUB_BYTES = 32 * 1024
MAX_PROSE_WIDTH = 120
TIERS = frozenset({"Blocking", "Escalate", "Graded", "Advisory"})
FAMILY_TITLES = {
    "T1": "Assertion reliability",
    "T2": "End-to-end flows",
    "T3": "Edge inputs",
    "T4": "Failure and recovery",
    "T5": "Integration",
    "T6": "Determinism",
    "T7": "Maintainability and efficiency",
    "T8": "Unit coverage",
    "T9": "Performance and resilience suites",
}
CLASS_TIERS = {
    "T1.1": "Graded",
    "T1.2": "Blocking",
    "T1.3": "Escalate",
    "T1.4": "Graded",
    "T2.1": "Escalate",
    "T2.2": "Graded",
    "T3.1": "Graded",
    "T4.1": "Graded",
    "T4.2": "Graded",
    "T4.3": "Graded",
    "T4.4": "Advisory",
    "T5.1": "Graded",
    "T6.1": "Graded",
    "T6.2": "Graded",
    "T6.3": "Graded",
    "T7.1": "Graded",
    "T7.2": "Advisory",
    "T7.3": "Advisory",
    "T7.4": "Advisory",
    "T7.5": "Graded",
    "T7.6": "Graded",
    "T8.1": "Graded",
    "T8.2": "Graded",
    "T8.3": "Graded",
    "T9.1": "Advisory",
}
REQUIRED_SECTIONS = (
    "## 0. Review Modes",
    "## 1. Review Principles",
    "## 2. Classes",
    "## 3. Review Workflow",
    "## 4. Shared Exemptions",
    "## 5. Precedence",
    "## 6. Routing",
    "## 7. Reporting Format",
    "## 8. Prohibitions",
    "## 9. Zero-Finding Review",
)
REQUIRED_TOKENS = (
    "VERDICT: APPROVE | BLOCK | NEEDS-HUMAN",
    "VERDICT_JSON:",
    "RISK:",
    "RISK (partial):",
    "CONTRACT:",
    "FAILURE:",
    "Scope:",
    "Unseen:",
)
CLASS_HEADING = re.compile(r"^### (T\d\.\d+) ([^()]+) \(([A-Za-z]+)\)$")
CLASS_PREFIX = "### T"
DETAIL_POINTER = re.compile(r"^Detail in `docs/checks/(T\d)\.md`\.$")
FAMILY_CLASS_HEADING = re.compile(r"^## (T\d\.\d+) ")
SUB_CHECK_HEADING = re.compile(r"^### (T\d\.\d+)([a-z]) ")
HEADING = re.compile(r"^#{1,6} ")
CODE_SPAN = re.compile(r"`[^`]*`")
PROSE_DASH = re.compile(r"\s--?-?\s")
WIDE_LINE_PREFIXES = ("|", "VERDICT_JSON:")
FENCE = "```"


def family_of(class_id: str) -> str:
    """Return the family prefix of a class ID, for example T1 for T1.4."""
    return class_id.split(".", 1)[0]


def _encoding_findings(label: str, raw: bytes) -> list[str]:
    """Return findings for carriage returns and non-ASCII bytes."""
    findings = []
    if b"\r" in raw:
        findings.append(f"{label}: contains CR line endings. Save the file with LF endings.")
    try:
        raw.decode("ascii")
    except UnicodeDecodeError as error:
        findings.append(f"{label}: byte {error.start} is not ASCII. Name the character by code point instead.")
    return findings


def _prose_findings(label: str, text: str) -> list[str]:
    """Return width and dash findings outside fenced blocks."""
    findings = []
    fenced = False
    for number, line in enumerate(text.split("\n"), 1):
        if line.startswith(FENCE):
            fenced = not fenced
            continue
        if fenced:
            continue
        if len(line) > MAX_PROSE_WIDTH and not line.startswith(WIDE_LINE_PREFIXES):
            findings.append(f"{label}:{number}: line exceeds {MAX_PROSE_WIDTH} characters. Wrap the line.")
        if PROSE_DASH.search(CODE_SPAN.sub("", line)):
            findings.append(f"{label}:{number}: prose dash. Split the sentence.")
    return findings


def _duplicate_findings(label: str, text: str) -> list[str]:
    """Return findings for repeated heading lines outside fenced blocks."""
    seen: set[str] = set()
    findings = []
    fenced = False
    for line in text.split("\n"):
        if line.startswith(FENCE):
            fenced = not fenced
        if fenced or not HEADING.match(line):
            continue
        if line in seen:
            findings.append(f"{label}: duplicate heading '{line}'. Rename or merge the section.")
        seen.add(line)
    return findings


def parse_classes(hub: str) -> dict[str, str]:
    """Return the class IDs and tiers the hub headings declare."""
    classes = {}
    for line in hub.split("\n"):
        match = CLASS_HEADING.match(line)
        if match and match.group(3) in TIERS:
            classes[match.group(1)] = match.group(3)
    return classes


def _class_sections(hub: str) -> dict[str, list[str]]:
    """Return the body lines under each class heading."""
    sections: dict[str, list[str]] = {}
    current: list[str] | None = None
    for line in hub.split("\n"):
        match = CLASS_HEADING.match(line)
        if match:
            current = sections.setdefault(match.group(1), [])
            continue
        if HEADING.match(line):
            current = None
        elif current is not None:
            current.append(line)
    return sections


def _class_findings(hub: str) -> list[str]:
    """Return findings for class headings, tiers, and detail pointers."""
    findings = []
    for line in hub.split("\n"):
        match = CLASS_HEADING.match(line)
        if line.startswith(CLASS_PREFIX) and (not match or match.group(3) not in TIERS):
            findings.append(f"{HUB_NAME}: '{line}' needs a known tier in {sorted(TIERS)}.")
    declared = parse_classes(hub)
    for class_id, tier in CLASS_TIERS.items():
        if class_id not in declared:
            findings.append(f"{HUB_NAME}: class {class_id} is missing. Add its heading.")
        elif declared[class_id] != tier:
            findings.append(f"{HUB_NAME}: class {class_id} tier {declared[class_id]}, expected {tier}.")
    findings += [f"{HUB_NAME}: class {class_id} is unknown." for class_id in sorted(set(declared) - set(CLASS_TIERS))]
    for class_id, body in _class_sections(hub).items():
        families = [match.group(1) for match in map(DETAIL_POINTER.match, body) if match]
        if families != [family_of(class_id)]:
            pointer = f"Detail in `docs/checks/{family_of(class_id)}.md`."
            findings.append(f"{HUB_NAME}: class {class_id} needs one '{pointer}' line.")
    return findings


def _hub_findings(hub: str, size: int) -> list[str]:
    """Return findings for the hub size, sections, tokens, and classes."""
    findings = []
    if size > MAX_HUB_BYTES:
        findings.append(f"{HUB_NAME}: {size} bytes exceeds {MAX_HUB_BYTES} bytes. Move detail into docs/checks/.")
    lines = set(hub.split("\n"))
    findings += [f"{HUB_NAME}: missing section '{section}'." for section in REQUIRED_SECTIONS if section not in lines]
    findings += [f"{HUB_NAME}: missing required text '{token}'." for token in REQUIRED_TOKENS if token not in hub]
    return findings + _class_findings(hub)


def _family_findings(family: str, text: str) -> list[str]:
    """Return findings for one family file heading and its class sections."""
    label = f"{CHECKS_DIRECTORY.as_posix()}/{family}.md"
    findings = []
    title = f"# {family} {FAMILY_TITLES[family]}"
    if text.split("\n", 1)[0] != title:
        findings.append(f"{label}: first line must read '{title}'.")
    present = {match.group(1) for match in map(FAMILY_CLASS_HEADING.match, text.split("\n")) if match}
    for class_id in CLASS_TIERS:
        if family_of(class_id) == family and class_id not in present:
            findings.append(f"{label}: section for class {class_id} is missing. Add '## {class_id} <title>'.")
    return findings


def _read(path: Path, label: str) -> tuple[str | None, list[str]]:
    """Return a prompt file text and its encoding findings."""
    try:
        raw = path.read_bytes()
    except OSError as error:
        return None, [f"{label}: cannot read ({error}). Restore the file."]
    findings = _encoding_findings(label, raw)
    return raw.decode("ascii", errors="replace"), findings


def _file_findings(label: str, text: str) -> list[str]:
    """Return the prose and heading findings shared by every prompt file."""
    return _prose_findings(label, text) + _duplicate_findings(label, text)


def check_persona(persona_dir: Path) -> list[str]:
    """Return every policy finding for one Freeman persona directory."""
    persona_dir = Path(persona_dir)
    hub_path = persona_dir / HUB_NAME
    hub, findings = _read(hub_path, HUB_NAME)
    if hub is None:
        return findings
    findings += _file_findings(HUB_NAME, hub) + _hub_findings(hub, hub_path.stat().st_size)
    for family in FAMILY_TITLES:
        label = f"{CHECKS_DIRECTORY.as_posix()}/{family}.md"
        path = persona_dir / CHECKS_DIRECTORY / f"{family}.md"
        if not path.is_file():
            findings.append(f"{label}: missing. Add the family detail file.")
            continue
        text, file_findings = _read(path, label)
        findings += file_findings
        if text is not None:
            findings += _file_findings(label, text) + _family_findings(family, text)
    return findings


def parse_checks(persona_dir: Path) -> list[str]:
    """Return every check ID in order.

    A class with lettered sub-check headings contributes one ID per letter.
    A class without them contributes its own ID.
    """
    letters: dict[str, list[str]] = {class_id: [] for class_id in CLASS_TIERS}
    for family in FAMILY_TITLES:
        path = Path(persona_dir) / CHECKS_DIRECTORY / f"{family}.md"
        if not path.is_file():
            continue
        for line in path.read_text(encoding="ascii", errors="replace").split("\n"):
            match = SUB_CHECK_HEADING.match(line)
            if match and match.group(1) in letters:
                letters[match.group(1)].append(match.group(1) + match.group(2))
    return [check for class_id, found in letters.items() for check in (found or [class_id])]


def main(argv: list[str] | None = None) -> int:
    """Print findings and return 1 when the persona prompt breaks policy."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("root", nargs="?", default=str(PERSONA_DIR), help="Freeman persona directory")
    arguments = parser.parse_args(argv)
    findings = check_persona(Path(arguments.root))
    for finding in findings:
        print(f"error: {finding}", file=sys.stderr)
    if findings:
        print("Fix each finding above, then rerun this check.", file=sys.stderr)
        return 1
    print(f"Freeman policy clean: {len(CLASS_TIERS)} classes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
