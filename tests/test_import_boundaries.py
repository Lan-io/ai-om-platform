"""Import boundaries for ``aion`` (LAN-153).

The scan uses the stdlib ``ast`` module. It counts every ``import`` and
``from ... import``, including imports inside functions and inside
``if TYPE_CHECKING`` blocks. Those blocks are not exempt.

Package nodes are the first module under ``aion`` (``aion.profiles``,
``aion.config``, and so on). An allowlisted edge is one source module
importing one target package. The functions that import that target must
be exactly the names in ``_ALLOWED_SITES``. A missing name is a stale
exception. A module-level import is never an allowed site. Any other
function, and any module-level import, fails as
``unlisted site <source> -> <target>: <function or <module>>:<line>``.

Allowlisted edges are removed before the cycle search. That search must
find no cycle. The full package graph, with those edges kept, must have
exactly the strong components in ``_EXPECTED_COMPONENTS``. A component
that is new or larger fails and lists its packages.
"""

from __future__ import annotations

import ast
import unittest
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
_SRC = _REPO / "src"

# source module -> target package
_ALLOWED_EDGES: tuple[tuple[str, str], ...] = (
    # Long-term exception. Registry facade query, present since R1.
    # get_basic_commands and supports_basic_profile.
    ("aion.profiles.basic", "aion.vendors"),
    # Long-term exception. Registry facade query, present since R1.
    # get_standard_commands and supports_standard_profile.
    ("aion.profiles.standard", "aion.vendors"),
    # Long-term exception. Settings validation reuses threshold parsing
    # (_validate_settings). This ticket does not break that cycle.
    ("aion.config", "aion.thresholds"),
)

# Functions that import the target on this edge. The live set must equal
# this tuple. A missing name is a stale exception. Any other function, and
# any module-level import, is an unlisted site.
_ALLOWED_SITES: dict[tuple[str, str], tuple[str, ...]] = {
    ("aion.profiles.basic", "aion.vendors"): (
        "get_basic_commands",
        "supports_basic_profile",
    ),
    ("aion.profiles.standard", "aion.vendors"): (
        "get_standard_commands",
        "supports_standard_profile",
    ),
    ("aion.config", "aion.thresholds"): ("_validate_settings",),
}

# Strong components on the full package graph (allowlisted edges kept).
# The capabilities edge is gone (LAN-154). The basic and standard
# facades stay, so the profiles/vendors component stays.
_EXPECTED_COMPONENTS: frozenset[frozenset[str]] = frozenset(
    {
        frozenset({"aion.config", "aion.thresholds"}),
        frozenset({"aion.profiles", "aion.vendors"}),
    }
)

_PARSER_FORBIDDEN = frozenset(
    {
        "aion.profiles",
        "aion.vendors",
        "aion.collect",
        "aion.ssh",
    }
)


@dataclass(frozen=True)
class ImportRef:
    source_module: str
    target_module: str
    function: str | None
    lineno: int
    type_checking: bool


def _package_of(module: str, is_package: bool) -> str:
    if is_package:
        return module
    parent, sep, _name = module.rpartition(".")
    if not sep:
        return ""
    return parent


def _top_level(module: str) -> str | None:
    parts = module.split(".")
    if len(parts) < 2 or parts[0] != "aion":
        return None
    return "aion." + parts[1]


def _is_type_checking(test: ast.expr) -> bool:
    if isinstance(test, ast.Name):
        return test.id == "TYPE_CHECKING"
    if isinstance(test, ast.Attribute):
        return test.attr == "TYPE_CHECKING"
    return False


def _import_targets(
    node: ast.Import | ast.ImportFrom,
    package: str,
) -> list[str]:
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if node.level:
        parts = package.split(".") if package else []
        drop = node.level - 1
        if drop > len(parts):
            return []
        if drop:
            parts = parts[:-drop]
        if node.module:
            parts.extend(node.module.split("."))
            return [".".join(parts)]
        return [".".join([*parts, alias.name]) for alias in node.names]
    module = node.module or ""
    if module == "aion":
        return [f"aion.{alias.name}" for alias in node.names]
    if module.startswith("aion."):
        return [module]
    return []


def _walk_imports(
    node: ast.AST,
    *,
    source_module: str,
    package: str,
    functions: list[str],
    type_checking: int,
    found: list[ImportRef],
) -> None:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        functions.append(node.name)
        for child in node.body:
            _walk_imports(
                child,
                source_module=source_module,
                package=package,
                functions=functions,
                type_checking=type_checking,
                found=found,
            )
        functions.pop()
        return
    if isinstance(node, ast.If) and _is_type_checking(node.test):
        for child in node.body:
            _walk_imports(
                child,
                source_module=source_module,
                package=package,
                functions=functions,
                type_checking=type_checking + 1,
                found=found,
            )
        for child in node.orelse:
            _walk_imports(
                child,
                source_module=source_module,
                package=package,
                functions=functions,
                type_checking=type_checking,
                found=found,
            )
        return
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        function = functions[-1] if functions else None
        for target in _import_targets(node, package):
            if not target.startswith("aion."):
                continue
            found.append(
                ImportRef(
                    source_module=source_module,
                    target_module=target,
                    function=function,
                    lineno=node.lineno,
                    type_checking=type_checking > 0,
                )
            )
        return
    for child in ast.iter_child_nodes(node):
        _walk_imports(
            child,
            source_module=source_module,
            package=package,
            functions=functions,
            type_checking=type_checking,
            found=found,
        )


def imports_in_source(source_module: str, source: str, *, is_package: bool) -> list[ImportRef]:
    tree = ast.parse(source)
    found: list[ImportRef] = []
    _walk_imports(
        tree,
        source_module=source_module,
        package=_package_of(source_module, is_package),
        functions=[],
        type_checking=0,
        found=found,
    )
    return found


def _module_name(path: Path) -> tuple[str, bool]:
    rel = path.relative_to(_SRC)
    is_package = path.name == "__init__.py"
    parts = list(rel.with_suffix("").parts)
    if is_package:
        parts = parts[:-1]
    return ".".join(parts), is_package


def scan_aion() -> list[ImportRef]:
    refs: list[ImportRef] = []
    for path in sorted((_SRC / "aion").rglob("*.py")):
        module, is_package = _module_name(path)
        text = path.read_text(encoding="utf-8")
        refs.extend(imports_in_source(module, text, is_package=is_package))
    return refs


def root_package_violations(refs: Iterable[ImportRef]) -> list[str]:
    """The ``aion`` package module must not import any ``aion.*`` module."""
    problems: list[str] = []
    for ref in refs:
        if ref.source_module != "aion":
            continue
        where = ref.function or "<module>"
        problems.append(
            f"aion:{ref.lineno} ({where}) imports {ref.target_module}; "
            "the root package must not import aion.*"
        )
    return problems


def parser_violations(refs: Iterable[ImportRef]) -> list[str]:
    problems: list[str] = []
    for ref in refs:
        source = _top_level(ref.source_module)
        target = _top_level(ref.target_module)
        if source != "aion.parsers" or target not in _PARSER_FORBIDDEN:
            continue
        where = ref.function or "<module>"
        problems.append(
            f"{ref.source_module}:{ref.lineno} ({where}) imports {ref.target_module} "
            f"({target}); parsers must not import {target}"
        )
    return problems


def stale_exceptions(refs: Iterable[ImportRef]) -> list[str]:
    problems: list[str] = []
    if set(_ALLOWED_SITES) != set(_ALLOWED_EDGES):
        problems.append("allowlist sites do not match allowlist edges")
    if len(_ALLOWED_EDGES) != len(set(_ALLOWED_EDGES)):
        problems.append("allowlist has a duplicate edge")
    by_edge: dict[tuple[str, str], list[ImportRef]] = {}
    for ref in refs:
        target = _top_level(ref.target_module)
        if target is None:
            continue
        by_edge.setdefault((ref.source_module, target), []).append(ref)
    for edge in _ALLOWED_EDGES:
        hits = by_edge.get(edge, [])
        source, target = edge
        if not hits:
            problems.append(f"stale exception {source} -> {target}: import not found")
            continue
        allowed = set(_ALLOWED_SITES[edge])
        seen: set[str] = set()
        for ref in hits:
            if ref.function is None or ref.function not in allowed:
                where = ref.function or "<module>"
                problems.append(f"unlisted site {source} -> {target}: {where}:{ref.lineno}")
                continue
            seen.add(ref.function)
        for site in _ALLOWED_SITES[edge]:
            if site in seen:
                continue
            problems.append(
                f"stale exception {source} -> {target}: {site} no longer imports {target}"
            )
    return problems


def package_edges(
    refs: Iterable[ImportRef],
    *,
    keep_allowed: bool = False,
) -> dict[str, set[str]]:
    allowed = set(_ALLOWED_EDGES)
    graph: dict[str, set[str]] = {}
    for ref in refs:
        source = _top_level(ref.source_module)
        target = _top_level(ref.target_module)
        if source is None or target is None or source == target:
            continue
        graph.setdefault(source, set())
        graph.setdefault(target, set())
        if not keep_allowed and (ref.source_module, target) in allowed:
            continue
        graph[source].add(target)
    return graph


def _rotate(cycle: list[str]) -> tuple[str, ...]:
    body = cycle[:-1]
    start = min(range(len(body)), key=lambda index: body[index])
    rotated = body[start:] + body[:start]
    return tuple([*rotated, rotated[0]])


def package_cycles(graph: dict[str, set[str]]) -> list[tuple[str, ...]]:
    color = {node: 0 for node in graph}
    path: list[str] = []
    found: list[tuple[str, ...]] = []

    def visit(node: str) -> None:
        color[node] = 1
        path.append(node)
        for nxt in sorted(graph.get(node, ())):
            if color[nxt] == 1:
                start = path.index(nxt)
                found.append(_rotate(path[start:] + [nxt]))
            elif color[nxt] == 0:
                visit(nxt)
        path.pop()
        color[node] = 2

    for node in sorted(color):
        if color[node] == 0:
            visit(node)
    return sorted(set(found))


def package_components(graph: dict[str, set[str]]) -> set[frozenset[str]]:
    """Strong components with more than one package."""
    index = 0
    stack: list[str] = []
    on_stack: set[str] = set()
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    found: set[frozenset[str]] = set()

    def strongconnect(node: str) -> None:
        nonlocal index
        indices[node] = index
        lowlink[node] = index
        index += 1
        stack.append(node)
        on_stack.add(node)
        for nxt in graph.get(node, ()):
            if nxt not in indices:
                strongconnect(nxt)
                lowlink[node] = min(lowlink[node], lowlink[nxt])
            elif nxt in on_stack:
                lowlink[node] = min(lowlink[node], indices[nxt])
        if lowlink[node] == indices[node]:
            member: list[str] = []
            while True:
                item = stack.pop()
                on_stack.remove(item)
                member.append(item)
                if item == node:
                    break
            if len(member) > 1:
                found.add(frozenset(member))

    for node in sorted(graph):
        if node not in indices:
            strongconnect(node)
    return found


def component_violations(graph: dict[str, set[str]]) -> list[str]:
    actual = package_components(graph)
    problems: list[str] = []
    extra = actual - _EXPECTED_COMPONENTS
    missing = _EXPECTED_COMPONENTS - actual
    for component in sorted(extra, key=lambda item: sorted(item)):
        names = ", ".join(sorted(component))
        problems.append(f"unexpected component: {names}")
    for component in sorted(missing, key=lambda item: sorted(item)):
        names = ", ".join(sorted(component))
        problems.append(f"missing component: {names}")
    return problems


class TestImportBoundaries(unittest.TestCase):
    def test_parsers_do_not_import_forbidden_packages(self) -> None:
        problems = parser_violations(scan_aion())
        self.assertEqual(problems, [], "\n".join(problems))

    def test_allowlist_entries_are_not_stale(self) -> None:
        problems = stale_exceptions(scan_aion())
        self.assertEqual(problems, [], "\n".join(problems))

    def test_package_graph_has_no_unlisted_cycles(self) -> None:
        cycles = package_cycles(package_edges(scan_aion()))
        rendered = [" -> ".join(cycle) for cycle in cycles]
        self.assertEqual(rendered, [], "\n".join(rendered))

    def test_full_package_components_match_the_known_set(self) -> None:
        problems = component_violations(package_edges(scan_aion(), keep_allowed=True))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_cycle_closed_by_an_allowlisted_edge_is_rejected(self) -> None:
        # thresholds -> paths -> config closes through config -> thresholds.
        # Dropping that edge, and the profiles -> vendors facade edges, leaves
        # no cycle. The full graph grows the config/thresholds component.
        full = {
            "aion.thresholds": {"aion.paths", "aion.config"},
            "aion.paths": {"aion.config"},
            "aion.config": {"aion.thresholds"},
            "aion.profiles": {"aion.vendors"},
            "aion.vendors": {"aion.profiles"},
        }
        opened = {node: set(targets) for node, targets in full.items()}
        opened["aion.config"].discard("aion.thresholds")
        opened["aion.profiles"].discard("aion.vendors")
        self.assertEqual(package_cycles(opened), [])
        self.assertEqual(
            component_violations(full),
            [
                "unexpected component: aion.config, aion.paths, aion.thresholds",
                "missing component: aion.config, aion.thresholds",
            ],
        )

    def test_type_checking_imports_are_edges(self) -> None:
        source = (
            "from typing import TYPE_CHECKING\n"
            "if TYPE_CHECKING:\n"
            "    from aion.profiles import standard\n"
            "    def inner() -> None:\n"
            "        import aion.vendors\n"
        )
        refs = imports_in_source("aion.parsers.h3c_basic", source, is_package=False)
        self.assertTrue(all(ref.type_checking for ref in refs))
        problems = parser_violations(refs)
        self.assertEqual(len(problems), 2, problems)
        targets = {ref.target_module for ref in refs}
        self.assertEqual(targets, {"aion.profiles", "aion.vendors"})

    def test_capabilities_does_not_import_vendors(self) -> None:
        hits = [
            ref
            for ref in scan_aion()
            if ref.source_module == "aion.profiles.capabilities"
            and _top_level(ref.target_module) == "aion.vendors"
        ]
        self.assertEqual(hits, [])

    def test_root_package_does_not_import_aion(self) -> None:
        problems = root_package_violations(scan_aion())
        self.assertEqual(problems, [])

    def test_root_package_import_is_reported(self) -> None:
        refs = imports_in_source("aion", "import aion.vendors\n", is_package=True)
        self.assertEqual(
            root_package_violations(refs),
            [
                "aion:1 (<module>) imports aion.vendors; "
                "the root package must not import aion.*"
            ],
        )

    def test_unlisted_import_sites_fail_the_allowlist(self) -> None:
        # The capabilities exception was the example until LAN-154 deleted it.
        # basic -> vendors is the remaining facade edge with two allowed sites.
        source = (
            "import aion.vendors\n"
            "def get_basic_commands() -> None:\n"
            "    from aion.vendors import get_plugin\n"
            "def supports_basic_profile() -> None:\n"
            "    from aion.vendors import get_plugin\n"
            "def extra_site() -> None:\n"
            "    from aion.vendors import get_plugin\n"
        )
        refs = imports_in_source("aion.profiles.basic", source, is_package=False)
        unlisted = [
            item
            for item in stale_exceptions(refs)
            if item.startswith("unlisted site aion.profiles.basic -> ")
        ]
        self.assertEqual(
            unlisted,
            [
                "unlisted site aion.profiles.basic -> aion.vendors: <module>:1",
                "unlisted site aion.profiles.basic -> aion.vendors: extra_site:7",
            ],
        )

    def test_import_and_from_import_resolve_to_packages(self) -> None:
        source = (
            "import aion.vendors\n"
            "from aion.thresholds import get_thresholds\n"
            "from aion import config\n"
        )
        refs = imports_in_source("aion.parsers._common", source, is_package=False)
        self.assertEqual(
            {ref.target_module for ref in refs},
            {"aion.vendors", "aion.thresholds", "aion.config"},
        )
        self.assertEqual(
            {ref.function for ref in refs},
            {None},
        )


if __name__ == "__main__":
    unittest.main()
