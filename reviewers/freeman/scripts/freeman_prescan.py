"""Run the deterministic Freeman prescan over an extracted head tree.

The engine writes the head tree from git objects and passes its directory
here. The prescan parses files and never executes them. It returns three
context lists for REVIEW_TARGET:

- prescan: near-certain candidates on added test lines, plus existing skip
  markers and CI suppressions
- test_layers: the unit, integration, or e2e layer of each changed test file
- test_index: the tests that reach each changed source symbol

The model confirms or dismisses every candidate.
"""

from __future__ import annotations

import ast
import fnmatch
import functools
import heapq
import os
import re
import sys
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))

import parser_limits  # resolved through the path set above

# A file above this size skips every scan and goes to the unreviewed list.
MAX_FILE_BYTES = 1024 * 1024
# The index walk stops after this many test files.
MAX_INDEXED_TESTS = 2000
# A source tree under this top directory imports without the directory name.
SOURCE_LAYOUT_ROOT = "src"
LAYERS = ("unit", "integration", "e2e")
HUNK_HEADER = re.compile(r"^@@ -\d+(?:,\d+)? \+(?P<start>\d+)(?:,\d+)? @@")
PATCH_HEADER = "diff --git "
IDENTIFIER = re.compile(r"\w+")
TEST_SEGMENTS = frozenset({"tests", "__tests__"})
JS_SUFFIXES = (".js", ".ts", ".jsx", ".tsx")
JS_TEST_MARKERS = (".test.", ".spec.")
YAML_SUFFIXES = (".yml", ".yaml")
# Path segments in classifier order. contract tests run against real seams.
LAYER_SEGMENTS = (("e2e", "e2e"), ("integration", "integration"), ("contract", "integration"), ("unit", "unit"))
E2E_IMPORTS = ("@playwright/test", "from playwright", "cypress")
WEAK_JS_MATCHERS = (".toBeTruthy(", ".toBeDefined(", ".not.toBeNull(")
# A JS or TS test block opens with it( or test(, optionally with .only.
JS_TEST_BLOCK = re.compile(r"\s*(?:it|test)(?:\.only)?\s*\(")
JS_ASSERTION_TOKENS = ("expect(", "assert")
WEAK_ASSERT_CALLS = frozenset({"assertTrue", "assertIsNotNone"})
STRONG_HELPER_CALLS = frozenset({"raises", "fail"})
CLOCK_TOKENS = ("datetime.now(", "datetime.utcnow(", "time.time(", "Date.now(", "new Date(")
CLOCK_FREEZERS = ("freezegun", "time_machine", "useFakeTimers")
RANDOM_TOKENS = ("random.", "uuid4(", "Math.random(", "faker.", "Faker(")
SEED_CALL = "seed("
NUMERIC_WAIT_TOKENS = ("time.sleep(", "asyncio.sleep(", "cy.wait(")
ALWAYS_WAIT_TOKENS = ("setTimeout(", "Thread.sleep(")
SKIP_MARKERS = (
    "pytest.mark.skip",
    "unittest.skip",
    "xit(",
    "it.skip(",
    "describe.skip(",
    "test.skip(",
    "#[ignore]",
    "@Disabled",
    "@Ignore",
    "t.Skip(",
)
CI_SUPPRESSIONS = (
    "continue-on-error: true",
    "allow_failure: true",
    "|| true",
    "--passWithNoTests",
    "--deselect",
    '-k "not',
)
CONTROL_WHITESPACE = frozenset("\n\t")


def parse_added_lines(patch: str) -> set[int]:
    """Return head line numbers of added lines in one file patch.

    Git ends a patch line at a newline only. splitlines() also breaks at
    characters such as a form feed, so added text could pose as a hunk
    header. A file type change holds two patches, so a new patch header ends
    the hunk.
    """
    added: set[int] = set()
    line_number = 0
    in_hunk = False
    for line in patch.split("\n"):
        header = HUNK_HEADER.match(line)
        if line.startswith(PATCH_HEADER):
            in_hunk = False
        elif header:
            line_number = int(header.group("start"))
            in_hunk = True
        elif not in_hunk:
            # The ---/+++ file headers precede the first hunk.
            continue
        elif line.startswith("+"):
            added.add(line_number)
            line_number += 1
        elif line.startswith(" "):
            line_number += 1
    return added


def to_text_lines(source: str, added: set[int]) -> set[int]:
    """Return the text line numbers of git line numbers in one head file.

    The scans and the Python parser also end a line at a lone carriage
    return. Git does not, so such a file needs its numbers mapped.
    """
    if "\r" not in source.replace("\r\n", "\n"):
        return added
    numbers: set[int] = set()
    start = 1
    for git_line, line in enumerate(source.split("\n"), 1):
        end = start + line.removesuffix("\r").count("\r")
        if git_line in added:
            numbers.update(range(start, end + 1))
        start = end + 1
    return numbers


def parse_layout(value: str) -> list[tuple[str, str]]:
    """Return the (layer, glob) pairs of the test_layout option.

    Entries split on newlines and commas. Each entry reads <layer>=<glob>.
    """
    layout = []
    for raw in value.replace(",", "\n").split("\n"):
        entry = raw.strip()
        if not entry:
            continue
        layer, _, glob = entry.partition("=")
        if layer.strip() not in LAYERS or not glob.strip():
            raise ValueError(
                f"test_layout entry '{entry}' must read <layer>=<glob> with a layer in {', '.join(LAYERS)}."
            )
        layout.append((layer.strip(), glob.strip()))
    return layout


def check_flows(value: str) -> None:
    """Raise when the critical_flows option holds a control character."""
    if any(not character.isprintable() and character not in CONTROL_WHITESPACE for character in value):
        raise ValueError("critical_flows holds a control character. Use printable text lines.")


def _is_named_test(path: str) -> bool:
    """Return True for paths that follow a common test naming convention."""
    parts = PurePosixPath(path).parts
    name = parts[-1]
    if any(segment in TEST_SEGMENTS for segment in parts[:-1]):
        return True
    if name.endswith(".py"):
        return name.startswith("test_") or name.endswith("_test.py")
    if name.endswith(JS_SUFFIXES):
        return any(marker in name for marker in JS_TEST_MARKERS)
    return name.endswith("_test.go")


def is_test_path(path: str, layout: list[tuple[str, str]]) -> bool:
    """Return True for test paths by convention or by the test_layout option."""
    return _is_named_test(path) or any(fnmatch.fnmatch(path, glob) for _layer, glob in layout)


def classify_layer(path: str, text: str, layout: list[tuple[str, str]]) -> tuple[str, str]:
    """Return the layer of one test file and the source of that decision."""
    for layer, glob in layout:
        if fnmatch.fnmatch(path, glob):
            return layer, "test_layout"
    segments = {segment.lower() for segment in PurePosixPath(path).parts[:-1]}
    for segment, layer in LAYER_SEGMENTS:
        if segment in segments:
            return layer, "classifier"
    if any(token in text for token in E2E_IMPORTS):
        return "e2e", "classifier"
    return "unit", "classifier"


def read_head_file(head_dir: Path, path: str) -> tuple[str | None, bool]:
    """Return a head file text and whether the file belongs on the unreviewed list.

    A deleted file returns no text and stays off the list. The engine
    extraction writes no symlinks. A symlink or a path that resolves outside
    the head tree still returns no text and joins the list. No host file
    then reaches the model.
    """
    root = Path(head_dir).resolve()
    target = Path(head_dir) / path
    if target.is_symlink() or not target.resolve().is_relative_to(root):
        return None, True
    if not target.is_file():
        return None, False
    if target.stat().st_size > MAX_FILE_BYTES:
        return None, True
    try:
        return target.read_text(encoding="utf-8"), False
    except (OSError, UnicodeDecodeError):
        return None, True


def _is_none_check(node: ast.Compare) -> bool:
    """Return True for `x is not None` and `x != None`, which pin no value."""
    is_none = isinstance(node.comparators[0], ast.Constant) and node.comparators[0].value is None
    return len(node.ops) == 1 and isinstance(node.ops[0], (ast.IsNot, ast.NotEq)) and is_none


def _call_name(node: ast.Call) -> str:
    """Return the attribute or function name a call names."""
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    if isinstance(node.func, ast.Name):
        return node.func.id
    return ""


def _assertion_strength(node: ast.AST) -> bool | None:
    """Return whether an assertion is strong, or None when the node is no assertion."""
    if isinstance(node, ast.Assert):
        return isinstance(node.test, ast.Compare) and not _is_none_check(node.test)
    if not isinstance(node, ast.Call):
        return None
    name = _call_name(node)
    if name.startswith("assert"):
        return name not in WEAK_ASSERT_CALLS
    return True if name in STRONG_HELPER_CALLS else None


def _test_strengths(tree: ast.AST) -> dict[ast.FunctionDef | ast.AsyncFunctionDef, set[bool]]:
    """Return the assertion strengths inside each test function, nested functions included.

    One walk assigns each node to its innermost test function. Each test
    then hands its strengths to the test around it. A walk per test would
    read nested functions again at every level.
    """
    strengths: dict[ast.FunctionDef | ast.AsyncFunctionDef, set[bool]] = {}
    owners: dict[ast.AST, ast.FunctionDef | ast.AsyncFunctionDef] = {}
    # ast.walk() yields a parent before its children.
    for node in ast.walk(tree):
        owner = owners.get(node)
        strength = _assertion_strength(node)
        if owner is not None and strength is not None:
            strengths[owner].add(strength)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
            strengths[node] = set()
            owners.update(dict.fromkeys(ast.iter_child_nodes(node), node))
        elif owner is not None:
            owners.update(dict.fromkeys(ast.iter_child_nodes(node), owner))
    for function in reversed(strengths):
        outer = owners.get(function)
        if outer is not None:
            strengths[outer] |= strengths[function]
    return strengths


def _touches_added(node: ast.FunctionDef | ast.AsyncFunctionDef, added: set[int]) -> bool:
    """Return True when the diff adds any line inside the node."""
    end = node.end_lineno or node.lineno
    return any(number in added for number in range(node.lineno, end + 1))


def scan_python_tests(tree: ast.AST, added: set[int]) -> list[tuple[int, str, str]]:
    """Return T1.2 and T1.1a candidates for test functions the diff adds or edits.

    An edit can weaken an existing test, so any added line in the body puts
    the function in scope.
    """
    found = []
    for node, strengths in _test_strengths(tree).items():
        if not _touches_added(node, added):
            continue
        if not strengths:
            found.append((node.lineno, "T1.2", f"{node.name} holds no assertion that can fail."))
        elif not any(strengths):
            found.append((node.lineno, "T1.1a", f"{node.name} asserts only truthy or not-None values."))
    return found


def scan_javascript_tests(lines: list[str], added: set[int]) -> list[tuple[int, str, str]]:
    """Return T1.2 and T1.1a candidates on added JS and TS test lines."""
    found = []
    weak = []
    strong = False
    for number, line in enumerate(lines, 1):
        stripped = line.strip()
        if number not in added or "expect(" not in stripped:
            continue
        if stripped.startswith("expect(") and ")." not in stripped:
            found.append((number, "T1.2", "expect() has no matcher, so the line cannot fail."))
        elif any(token in stripped for token in WEAK_JS_MATCHERS):
            weak.append(number)
        else:
            strong = True
    if not strong:
        found += [(number, "T1.1a", "The file asserts only truthy, defined, or not-null values.") for number in weak]
    return found + _scan_empty_js_blocks(lines, added)


def _js_block_ends(lines: list[str]) -> dict[int, int]:
    """Return the 1-based last line of each JS test block that closes, keyed by its first line.

    One pass finds every end, so nested or unclosed blocks add no rescans.
    A block closes on the first line where a brace has opened since the block
    start and the depth is back at its starting value. The count also
    includes braces inside strings. The output stays a candidate for the
    model.
    """
    ends: dict[int, int] = {}
    waiting: list[tuple[int, int]] = []
    # The heap holds (negated starting depth, start), so the deepest block is first.
    opened: list[tuple[int, int]] = []
    depth = 0
    for number, line in enumerate(lines, 1):
        if JS_TEST_BLOCK.match(line):
            waiting.append((-depth, number))
        opening = line.count("{")
        depth += opening - line.count("}")
        if opening:
            for block in waiting:
                heapq.heappush(opened, block)
            waiting.clear()
        while opened and -opened[0][0] >= depth:
            _, start = heapq.heappop(opened)
            ends[start] = number
    # An unclosed block ends at the last line of the file.
    ends.update((start, len(lines)) for _, start in waiting + opened)
    return ends


def _scan_empty_js_blocks(lines: list[str], added: set[int]) -> list[tuple[int, str, str]]:
    """Return T1.2 candidates for added JS and TS test blocks with no assertion call."""
    # Entry n counts the matching lines among the first n lines.
    added_counts = [0]
    assertion_counts = [0]
    for number, line in enumerate(lines, 1):
        added_counts.append(added_counts[-1] + (number in added))
        assertion_counts.append(assertion_counts[-1] + any(token in line for token in JS_ASSERTION_TOKENS))
    found = []
    for start, end in sorted(_js_block_ends(lines).items()):
        has_added_line = added_counts[end] > added_counts[start - 1]
        has_assertion = assertion_counts[end] > assertion_counts[start - 1]
        if has_added_line and not has_assertion:
            found.append((start, "T1.2", "The test block calls no expect() or assert, so it cannot fail."))
    return found


def _numeric_argument(line: str, token: str) -> float | None:
    """Return the literal number after a call token, or None when the argument is not a literal."""
    start = line.find(token) + len(token)
    argument = line[start:].split(")", 1)[0].strip()
    try:
        return float(argument)
    except ValueError:
        return None


def _wait_found(line: str) -> bool:
    """Return True when a line waits a fixed time."""
    if any(token in line for token in ALWAYS_WAIT_TOKENS):
        return True
    for token in NUMERIC_WAIT_TOKENS:
        if token in line:
            seconds = _numeric_argument(line, token)
            if seconds is not None and seconds > 0:
                return True
    return False


def scan_determinism(text: str, lines: list[str], added: set[int]) -> list[tuple[int, str, str]]:
    """Return T6.1a, T6.1b, and T6.2a candidates on added test lines."""
    frozen = any(token in text for token in CLOCK_FREEZERS)
    seeded = SEED_CALL in text
    found = []
    for number in sorted(added):
        if number > len(lines):
            continue
        line = lines[number - 1]
        if not frozen and any(token in line for token in CLOCK_TOKENS):
            found.append((number, "T6.1a", "The test reads the live clock with no frozen or injected clock."))
        if not seeded and any(token in line for token in RANDOM_TOKENS):
            found.append((number, "T6.1b", "The test uses randomness with no fixed seed."))
        if _wait_found(line):
            found.append((number, "T6.2a", "The test waits a fixed time for asynchronous work."))
    return found


def scan_stale_markers(path: str, lines: list[str], added: set[int], is_test: bool) -> list[tuple[int, str, str]]:
    """Return T7.5 candidates on lines the diff did not add.

    euler C2 and M13 own markers and suppressions that the diff adds.
    """
    tokens: tuple[str, ...]
    if is_test:
        tokens = SKIP_MARKERS
        message = "An existing skip marker keeps this test out of the run."
    elif path.endswith(YAML_SUFFIXES):
        tokens = CI_SUPPRESSIONS
        message = "An existing CI setting hides test failures or skips tests."
    else:
        return []
    return [
        (number, "T7.5", message)
        for number, line in enumerate(lines, 1)
        if number not in added and any(token in line for token in tokens)
    ]


def scan_test_file(path: str, text: str, added: set[int]) -> list[tuple[int, str, str]]:
    """Return every candidate in one changed test file.

    A Python file that fails to parse raises SyntaxError for the caller.
    """
    lines = text.split("\n")
    found = scan_determinism(text, lines, added) + scan_stale_markers(path, lines, added, True)
    if path.endswith(".py"):
        found += scan_python_tests(ast.parse(text), added)
    elif path.endswith(JS_SUFFIXES):
        found += scan_javascript_tests(lines, added)
    return found


def _walk_test_files(head_dir: Path, layout: list[tuple[str, str]], limit: int) -> tuple[list[str], int]:
    """Return the first limit Python and JS test paths in walk order and the total count.

    Paths past the limit are counted, not kept. The count marks the index
    incomplete.
    """
    found: list[str] = []
    total = 0
    root = Path(head_dir)
    for directory, subdirectories, names in os.walk(root):
        subdirectories[:] = sorted(name for name in subdirectories if name != ".git")
        for name in sorted(names):
            path = (Path(directory) / name).relative_to(root).as_posix()
            if not (path.endswith((".py", *JS_SUFFIXES)) and is_test_path(path, layout)):
                continue
            total += 1
            if len(found) < limit:
                found.append(path)
    return found, total


def collect_test_files(head_dir: Path, layout: list[tuple[str, str]]) -> list[str]:
    """Return up to MAX_INDEXED_TESTS Python and JS test paths under the head tree."""
    return _walk_test_files(head_dir, layout, MAX_INDEXED_TESTS)[0]


@functools.lru_cache(maxsize=MAX_INDEXED_TESTS)
def _imported_python_names(text: str) -> frozenset[str]:
    """Return the dotted names that the import statements of one test file bind.

    `from billing import fees` yields `billing.fees`. A file that does not
    parse yields the dotted operands of its import lines. Every changed
    source reads the same tests, so the cache holds one entry per indexed
    test.
    """
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return frozenset(
            token.strip(",")
            for line in text.splitlines()
            if line.lstrip().startswith(("import ", "from "))
            for token in line.split()[1:]
        )
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return frozenset(names)


def _imports_python_module(text: str, modules: tuple[str, ...]) -> bool:
    """Return True when an import statement binds one of the dotted modules or a name inside it."""
    names = _imported_python_names(text)
    return any(name == module or name.startswith(f"{module}.") for module in modules for name in names)


def _python_module_names(path: str) -> tuple[str, ...]:
    """Return the dotted import names of one source path.

    A `src/` layout imports the package without the `src` segment. Both names
    count.
    """
    module = path[: -len(".py")].replace("/", ".")
    root = f"{SOURCE_LAYOUT_ROOT}."
    if module.startswith(root):
        return (module, module[len(root) :])
    return (module,)


@functools.lru_cache(maxsize=MAX_INDEXED_TESTS)
def _named_identifiers(text: str) -> frozenset[str]:
    """Return every whole identifier in one test file.

    Every changed source reads the same tests, so the cache holds one entry
    per indexed test. One search per symbol would read each test again for
    every function of a large source file.
    """
    return frozenset(IDENTIFIER.findall(text))


def _imports_js_module(text: str, stem: str) -> bool:
    """Return True when an import or require line names the module file stem."""
    endings = (f"/{stem}'", f'/{stem}"', f"/{stem}.")
    return any(
        ("import" in line or "require(" in line) and any(ending in line for ending in endings)
        for line in text.splitlines()
    )


def index_source_file(path: str, text: str, tests: dict[str, str]) -> list[dict]:
    """Return the test_index items of one changed source file."""
    if path.endswith(JS_SUFFIXES):
        stem = PurePosixPath(path).name.split(".", 1)[0]
        # A dotfile has no stem, and an empty one would match nearly any relative import.
        reached = [test for test, body in tests.items() if stem and _imports_js_module(body, stem)]
        return [{"file": path, "symbol": None, "tests": reached}]
    if not path.endswith(".py"):
        return []
    modules = _python_module_names(path)
    symbols = [
        node.name
        for node in ast.parse(text).body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    ]
    named: dict[str, list[str]] = {symbol: [] for symbol in symbols}
    for test, body in tests.items():
        if not _imports_python_module(body, modules):
            continue
        # A module import alone covers no symbol. The test must also name it.
        for symbol in named.keys() & _named_identifiers(body):
            named[symbol].append(test)
    return [{"file": path, "symbol": symbol, "tests": list(named[symbol])} for symbol in symbols]


def _read_tests(head_dir: Path, test_paths: list[str]) -> dict[str, str]:
    """Return the readable test file texts keyed by path, without files that exhaust the parser."""
    texts = {}
    for path in test_paths:
        text, _skipped = read_head_file(head_dir, path)
        if text is not None:
            texts[path] = text
    limited = find_limited(head_dir, list(texts))
    return {path: text for path, text in texts.items() if path not in limited}


def find_limited(head_dir: Path, paths: list[str]) -> set[str]:
    """Return the Python paths whose parse exhausts the parser. Pass readable head files only."""
    targets = {Path(head_dir) / path: path for path in paths if path.endswith(".py")}
    return {targets[target] for target in parser_limits.find_parser_limit_files(list(targets))}


def index_sources(head_dir: Path, sources: dict[str, str], layout: list[tuple[str, str]]) -> list[dict]:
    """Return the test_index items of every changed source file.

    The walk reads test files only when a changed source file exists. Test
    files past the cap or unreadable leave the index partial. Each item then
    carries incomplete and skipped_tests, so an empty test list never reads
    as proof that no test exists.
    """
    if not sources:
        return []
    indexed, total = _walk_test_files(head_dir, layout, MAX_INDEXED_TESTS)
    tests = _read_tests(head_dir, indexed)
    skipped = total - len(tests)
    items = [item for path, text in sources.items() for item in index_source_file(path, text, tests)]
    if skipped:
        for item in items:
            item.update({"incomplete": True, "skipped_tests": skipped})
    return items


def _number_items(found: list[tuple[str, int, str, str]]) -> list[dict]:
    """Return prescan items with sequential identifiers."""
    return [
        {"id": f"P{index}", "file": path, "line": line, "check": check, "message": message}
        for index, (path, line, check, message) in enumerate(found, 1)
    ]


def scan_changed_file(path: str, text: str, added: set[int], layout: list[tuple[str, str]]) -> tuple[list, dict | None]:
    """Return the candidates and the layer item of one changed file.

    A source file returns no layer item. A Python file that fails to parse
    raises SyntaxError for the caller.
    """
    if is_test_path(path, layout):
        layer, source = classify_layer(path, text, layout)
        found = sorted(scan_test_file(path, text, added))
        return [(path, *item) for item in found], {"file": path, "layer": layer, "source": source}
    if path.endswith(".py"):
        ast.parse(text)
    found = sorted(scan_stale_markers(path, text.split("\n"), added, False))
    return [(path, *item) for item in found], None


def build_prescan(head_dir: Path, changed: list[str], patches: dict[str, str], options: dict) -> tuple[dict, list[str]]:
    """Return the Freeman context lists and the changed files the prescan could not read."""
    layout = parse_layout(options.get("test_layout", ""))
    check_flows(options.get("critical_flows", ""))
    found: list[tuple[str, int, str, str]] = []
    layers: list[dict] = []
    sources: dict[str, str] = {}
    unreviewed: list[str] = []
    texts: dict[str, str] = {}
    for path in changed:
        text, skipped = read_head_file(head_dir, path)
        if text is not None:
            texts[path] = text
        elif skipped:
            unreviewed.append(path)
    limited = find_limited(head_dir, list(texts))
    unreviewed += sorted(limited)
    for path, text in texts.items():
        if path in limited:
            continue
        source = (Path(head_dir) / path).read_bytes().decode("utf-8", errors="replace")
        added = to_text_lines(source, parse_added_lines(patches.get(path, "")))
        try:
            items, layer = scan_changed_file(path, text, added, layout)
        except SyntaxError:
            unreviewed.append(path)
            continue
        found += items
        if layer is None:
            sources[path] = text
        else:
            layers.append(layer)
    return {
        "prescan": _number_items(found),
        "test_layers": layers,
        "test_index": index_sources(head_dir, sources, layout),
    }, sorted(unreviewed)
