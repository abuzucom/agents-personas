"""Restore the import state after a test file loads repository modules.

A test file loads engine and persona modules by path and registers each
name in sys.modules. Modules inside one block share that registration.
run_review then imports the same sandbox module that a test patches. When
the block ends, the helper drops every repository module it registered and
restores sys.path. The next test file loads fresh copies. Standard library
modules stay registered. A second copy of one would split class identity,
for example urllib.error.HTTPError.
"""

from __future__ import annotations

import contextlib
import importlib.util
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parent.parent


def is_repository_module(module: object) -> bool:
    """Return whether a module object was loaded from a file in this repository."""
    file_name = getattr(module, "__file__", None)
    if not isinstance(file_name, str):
        return False
    return Path(file_name).resolve().is_relative_to(REPO_ROOT)


def _restore_modules(saved_modules: dict[str, ModuleType]) -> None:
    """Put back every saved module and drop each repository module the block added.

    A saved name the block deleted or replaced gets its saved module back. A
    new name stays only when it names a module outside the repository.
    """
    for name, module in saved_modules.items():
        if sys.modules.get(name) is not module:
            sys.modules[name] = module
    added = [name for name in list(sys.modules) if name not in saved_modules]
    for name in added:
        if is_repository_module(sys.modules[name]):
            del sys.modules[name]


@contextlib.contextmanager
def isolated_imports() -> Iterator[None]:
    """Share module registrations inside the block and restore them after it."""
    saved_modules = dict(sys.modules)
    saved_path = list(sys.path)
    try:
        yield
    finally:
        _restore_modules(saved_modules)
        sys.path[:] = saved_path


def load_module(name: str, path: Path) -> ModuleType:
    """Load one module by path under name and register it for sibling imports."""
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {name} from {path}. Check that the file exists.")
    module = importlib.util.module_from_spec(spec)
    previous = sys.modules.get(name)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        # A partly executed module must not stay visible to later imports.
        if previous is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = previous
        raise
    return module
