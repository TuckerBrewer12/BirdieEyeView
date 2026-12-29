#!/usr/bin/env python3
from __future__ import annotations

import ast
import re
import sys
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCAN_DIRS = ["api", "services", "database", "analytics", "models"]

HOLE_COUNTS = {9, 18}
CONSTANT_HINT = (
    "use HOLES_PER_ROUND / HOLES_PER_NINE from models.hole and make sure 9-hole "
    "rounds still work (PR #284)"
)

HOLE_RANGES = {
    (0, 9), (1, 10), (9, 18), (10, 19),
    (0, 18), (1, 19),
}

HISTORY_OWNER = "analytics/player_history.py"
HANDICAP_HOME = "analytics/handicap.py"
PLAYER_HANDICAP_ENTRY_POINTS = {"player_index_window", "player_handicap_trend", "player_handicap_index"}
ROUND_ORDERING = {"reversed", "chronological"}

ENV_HELPERS = {"env_str", "env_bool", "env_int", "env_float"}
ROUTE_METHODS = {"get", "post", "put", "patch", "delete", "api_route"}
SCHEMA_MODULES = {
    "api/request_models.py",
    "api/schemas.py",
    "api/achievement_schemas.py",
    "api/analytics_schemas.py",
    "api/auth_schemas.py",
    "api/course_schemas.py",
    "api/round_schemas.py",
    "api/scan_report_schemas.py",
    "api/scan_schemas.py",
    "api/stats_schemas.py",
    "api/user_schemas.py",
}
FIGURE_DIRS = ("analytics/", "models/")
COLLECTED_LOG_LEVELS = {"info", "warning", "error", "exception", "critical"}
TEXT_FUNCTIONS = {"str", "repr", "format", "list", "tuple", "sorted"}
TEXT_METHODS = {
    "format", "format_map", "join", "lower", "upper", "casefold", "title", "capitalize", "strip", "lstrip", "rstrip",
    "removeprefix", "removesuffix", "replace", "split", "splitlines", "encode", "decode",
}
PRIVATE_LOG_NAME = re.compile(
    r"(?:^|_)(?:filename|email|user_context|player_name|golfer_name|course_name|markdown|markdown_text|ocr_text|cells)$",
    re.IGNORECASE,
)
SESSION_STATE_SQL = re.compile(
    r"(?:^|;)\s*(?:SET\s+(?:SESSION\s+)?(?:ROLE\b|AUTHORIZATION\b|TIME\s+ZONE\b|(?!LOCAL\b)[\w.]+\s*(?:=|TO\b))"
    r"|LISTEN\s|DECLARE\s+\w+[^;]*\bWITH\s+HOLD\b)"
    r"|\bpg_(?:try_)?advisory_lock(?:_shared)?\s*\("
    r"|\bset_config\s*\((?![^)]*,\s*true\s*\))",
    re.IGNORECASE | re.DOTALL,
)
LAYER_IMPORTS = {
    "models": set(),
    "analytics": {"models"},
    "database": {"models"},
    "services": {"models", "database", "analytics"},
}

Finding = tuple[int, str]


def _is_http_exception(call: ast.Call) -> bool:
    func = call.func
    if isinstance(func, ast.Name):
        return func.id == "HTTPException"
    return isinstance(func, ast.Attribute) and func.attr == "HTTPException"


def _detail_arg(call: ast.Call) -> ast.expr | None:
    for kw in call.keywords:
        if kw.arg == "detail":
            return kw.value
    return call.args[1] if len(call.args) >= 2 else None


def _root_name(expr: ast.expr) -> str | None:
    while isinstance(expr, (ast.Attribute, ast.Subscript)):
        expr = expr.value
    return expr.id if isinstance(expr, ast.Name) else None


def _references(expr: ast.expr, names: set[str]) -> bool:
    return any(isinstance(n, ast.Name) and n.id in names for n in ast.walk(expr))


def _leaks_exception(detail: ast.expr, exc_names: set[str]) -> bool:
    for node in ast.walk(detail):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {"str", "repr"}
            and len(node.args) == 1
            and _root_name(node.args[0]) in exc_names
        ):
            return True
        if isinstance(node, ast.FormattedValue) and _references(node.value, exc_names):
            return True
    return False


class _LeakVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.exc_names: list[str] = []
        self.findings: list[Finding] = []

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if node.name:
            self.exc_names.append(node.name)
        self.generic_visit(node)
        if node.name:
            self.exc_names.pop()

    def visit_Call(self, node: ast.Call) -> None:
        if self.exc_names and _is_http_exception(node):
            detail = _detail_arg(node)
            if detail is not None and _leaks_exception(detail, set(self.exc_names)):
                self.findings.append((
                    node.lineno,
                    "HTTPException detail includes the caught exception's text, which leaks "
                    "internals to the client (f2092b9, #147). Use a fixed user-facing message "
                    "and log the exception instead.",
                ))
        self.generic_visit(node)


def _int_const(expr: ast.expr) -> int | None:
    if isinstance(expr, ast.Constant) and type(expr.value) is int:
        return expr.value
    return None


def _mentions_hole(expr: ast.expr) -> bool:
    if isinstance(expr, ast.Name):
        return "hole" in expr.id.lower()
    if isinstance(expr, ast.Attribute):
        return "hole" in expr.attr.lower() or _mentions_hole(expr.value)
    if isinstance(expr, ast.Call):
        func = expr.func
        return (isinstance(func, ast.Name) and func.id == "len") or _mentions_hole(func)
    return False


def _hole_count_findings(tree: ast.AST) -> Iterator[Finding]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            operands = [node.left, *node.comparators]
            counts = [_int_const(op) for op in operands]
            if any(c in HOLE_COUNTS for c in counts) and any(
                c is None and _mentions_hole(op) for c, op in zip(counts, operands, strict=True)
            ):
                literal = next(c for c in counts if c in HOLE_COUNTS)
                yield node.lineno, f"comparison against hard-coded hole count {literal}; {CONSTANT_HINT}."

        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            value = _int_const(node.value) if node.value is not None else None
            if value in HOLE_COUNTS and any(
                isinstance(t, ast.Name) and "hole" in t.id.lower() and not t.id.isupper() for t in targets
            ):
                yield node.lineno, f"hole count hard-coded as {value}; {CONSTANT_HINT}."

        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "range"
            and not node.keywords
        ):
            args = [_int_const(a) for a in node.args]
            if None in args:
                continue
            if (len(args) == 1 and args[0] in HOLE_COUNTS) or (len(args) == 2 and tuple(args) in HOLE_RANGES):
                shown = ", ".join(str(a) for a in args)
                yield node.lineno, f"range({shown}) walks a hard-coded set of holes; {CONSTANT_HINT}."


def _called_name(call: ast.Call) -> str | None:
    func = call.func
    if isinstance(func, ast.Name):
        return func.id
    return func.attr if isinstance(func, ast.Attribute) else None


def _player_history_findings(tree: ast.AST, filename: str) -> Iterator[Finding]:
    if filename == HISTORY_OWNER:
        return
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = _called_name(node)
        if name in {"get_rounds_for_user", "get_rounds_for_users"}:
            yield node.lineno, (
                "a golfer's rounds are loaded by PlayerHistory through histories.load(user) (Depends(get_histories)); "
                "take history.rounds or history.window(...) instead."
            )
        elif name in PLAYER_HANDICAP_ENTRY_POINTS and filename != HANDICAP_HOME:
            yield node.lineno, (
                f"{name} is PlayerHistory's to call; read history.handicap_index, "
                "history.index_window or history.handicap_rows(rounds)."
            )
        elif name in ROUND_ORDERING and filename.startswith("api/"):
            yield node.lineno, (
                "PlayerHistory decides round order; use history.rounds or a window's "
                ".rounds (oldest first) or .newest_first."
            )


def _docstring_findings(tree: ast.Module) -> Iterator[Finding]:
    holders = [tree, *(n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)))]
    for node in holders:
        if ast.get_docstring(node, clean=False) is not None:
            yield node.body[0].lineno, "no docstrings in production code (#773): name things so they explain themselves."


def _status_code(call: ast.Call) -> ast.expr | None:
    for kw in call.keywords:
        if kw.arg == "status_code":
            return kw.value
    return call.args[0] if call.args else None


def _is_status(expr: ast.expr | None, code: int) -> bool:
    if isinstance(expr, ast.Constant):
        return expr.value == code
    name = expr.attr if isinstance(expr, ast.Attribute) else expr.id if isinstance(expr, ast.Name) else ""
    return f"_{code}_" in name


def _router_500_findings(tree: ast.AST, filename: str) -> Iterator[Finding]:
    if not filename.startswith("api/routers/"):
        return
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _is_http_exception(node) and _is_status(_status_code(node), 500):
            yield node.lineno, (
                "a router doesn't raise a 500: let the error reach the app-wide handler, "
                "which logs it, reports it to Sentry and answers with a generic message."
            )


def _env_read_findings(tree: ast.AST) -> Iterator[Finding]:
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Attribute)
            and node.attr in {"environ", "getenv"}
            and isinstance(node.value, ast.Name)
            and node.value.id == "os"
        ) or (
            isinstance(node, ast.ImportFrom)
            and node.module == "os"
            and any(alias.name in {"environ", "getenv"} for alias in node.names)
        ):
            yield node.lineno, "read settings through config.py (env_str, env_bool, env_int, env_float)."
        elif (
            isinstance(node, ast.Call)
            and _called_name(node) in ENV_HELPERS
            and not (node.args and isinstance(node.args[0], ast.Constant))
        ):
            yield node.lineno, (
                "name the setting in the call (env_str(\"NAME\")) so check_env_example.py "
                "sees it in .env.example."
            )


def _keyword(call: ast.Call, name: str) -> ast.expr | None:
    return next((kw.value for kw in call.keywords if kw.arg == name), None)


def _constant(expr: ast.expr | None, value: object) -> bool:
    return isinstance(expr, ast.Constant) and expr.value == value


def _route_model_findings(tree: ast.AST) -> Iterator[Finding]:
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if not (
                isinstance(decorator, ast.Call)
                and isinstance(decorator.func, ast.Attribute)
                and decorator.func.attr in ROUTE_METHODS
                and isinstance(decorator.func.value, ast.Name)
                and decorator.func.value.id in {"router", "app"}
            ):
                continue
            model = _keyword(decorator, "response_model")
            if (
                (model is None or _constant(model, None))
                and not _is_status(_keyword(decorator, "status_code"), 204)
                and not _constant(_keyword(decorator, "include_in_schema"), False)
            ):
                yield decorator.lineno, (
                    f"route {node.name} declares no response_model: give it its response class "
                    "so the OpenAPI schema and the frontend's generated types describe the reply."
                )


def _schema_class_findings(tree: ast.AST, filename: str) -> Iterator[Finding]:
    if filename in SCHEMA_MODULES:
        return
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        is_model = any(ast.unparse(base) in {"BaseModel", "pydantic.BaseModel"} for base in node.bases)
        if node.name.endswith(("Request", "Response")) or (is_model and filename.startswith("api/")):
            yield node.lineno, (
                f"{node.name} belongs in a schema module ({', '.join(sorted(SCHEMA_MODULES))})."
            )


def _or_zero_findings(tree: ast.AST, filename: str) -> Iterator[Finding]:
    if not filename.startswith(FIGURE_DIRS):
        return
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.BoolOp)
            and isinstance(node.op, ast.Or)
            and isinstance(node.values[-1], ast.Constant)
            and type(node.values[-1].value) in (int, float)
            and node.values[-1].value == 0
        ):
            yield node.lineno, (
                "`or 0` turns an unknown figure into a real zero; test `is not None` and decide "
                "what an unknown value means."
            )


def _logged_values(expr: ast.expr) -> Iterator[ast.expr]:
    if isinstance(expr, ast.Call):
        func = expr.func
        parts = [*expr.args, *(kw.value for kw in expr.keywords)]
        if isinstance(func, ast.Attribute) and func.attr in TEXT_METHODS:
            parts.append(func.value)
        elif not (isinstance(func, ast.Name) and func.id in TEXT_FUNCTIONS):
            return
        for part in parts:
            yield from _logged_values(part)
        return
    if isinstance(expr, (ast.Name, ast.Attribute)):
        yield expr
        return
    for child in ast.iter_child_nodes(expr):
        if isinstance(child, ast.expr):
            yield from _logged_values(child)


def _is_private(value: ast.expr, exc_names: set[str]) -> bool:
    if isinstance(value, ast.Name):
        return value.id in exc_names or PRIVATE_LOG_NAME.search(value.id) is not None
    if not isinstance(value, ast.Attribute):
        return False
    if value.attr == "name":
        return _root_name(value) != "path"
    return PRIVATE_LOG_NAME.search(value.attr) is not None


def _is_logger(expr: ast.expr) -> bool:
    if isinstance(expr, ast.Call):
        return _called_name(expr) == "getLogger"
    return _root_name(expr) in {"logger", "logging"}


class _PrivateLogVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.exc_names: list[str] = []
        self.findings: list[Finding] = []

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if node.name:
            self.exc_names.append(node.name)
        self.generic_visit(node)
        if node.name:
            self.exc_names.pop()

    def visit_Call(self, node: ast.Call) -> None:
        func = node.func
        if (
            isinstance(func, ast.Attribute)
            and func.attr in COLLECTED_LOG_LEVELS
            and _is_logger(func.value)
        ):
            logged = [*node.args, *(kw.value for kw in node.keywords if kw.arg != "exc_info")]
            for value in (value for arg in logged for value in _logged_values(arg)):
                if _is_private(value, set(self.exc_names)):
                    self.findings.append((
                        value.lineno,
                        f"logging `{ast.unparse(value)}` can put a golfer's name, email or card in the logs. "
                        "Log a count, an ID or the error type (type(exc).__name__) instead.",
                    ))
        self.generic_visit(node)


def _private_log_findings(tree: ast.AST) -> Iterator[Finding]:
    visitor = _PrivateLogVisitor()
    visitor.visit(tree)
    yield from visitor.findings


def _session_state_findings(tree: ast.AST) -> Iterator[Finding]:
    for node in ast.walk(tree):
        is_sql = isinstance(node, ast.Constant) and isinstance(node.value, str)
        is_listener = isinstance(node, ast.Attribute) and node.attr == "add_listener"
        if (is_sql and SESSION_STATE_SQL.search(node.value)) or is_listener:
            yield node.lineno, (
                "Session state outlives the request: pooled connections skip asyncpg's reset query "
                "(database/connection.py). Use SET LOCAL, pg_advisory_xact_lock or set_config(..., true) "
                "inside a transaction."
            )


def _imported_packages(tree: ast.AST) -> Iterator[tuple[int, str]]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.lineno, node.module.split(".")[0]


def _layer_findings(tree: ast.AST, filename: str) -> Iterator[Finding]:
    layer = Path(filename).parts[0] if Path(filename).parts else ""
    if layer not in LAYER_IMPORTS:
        return
    allowed = LAYER_IMPORTS[layer] | {layer}
    for lineno, package in _imported_packages(tree):
        if package in SCAN_DIRS and package not in allowed:
            yield lineno, (
                f"`{layer}/` imports `{package}`: {layer} may import only "
                f"{', '.join(sorted(LAYER_IMPORTS[layer])) or 'nothing else in the backend'}. "
                "Move the shared piece down a layer or pass it in."
            )


def check_source(source: str, filename: str = "<string>") -> list[Finding]:
    tree = ast.parse(source, filename=filename)
    leaks = _LeakVisitor()
    leaks.visit(tree)
    return sorted(
        leaks.findings
        + list(_hole_count_findings(tree))
        + list(_player_history_findings(tree, filename))
        + list(_docstring_findings(tree))
        + list(_router_500_findings(tree, filename))
        + list(_env_read_findings(tree))
        + list(_route_model_findings(tree))
        + list(_schema_class_findings(tree, filename))
        + list(_or_zero_findings(tree, filename))
        + list(_private_log_findings(tree))
        + list(_session_state_findings(tree))
        + list(_layer_findings(tree, filename))
    )


def main() -> int:
    total = 0
    for directory in SCAN_DIRS:
        for path in sorted((ROOT / directory).rglob("*.py")):
            rel = path.relative_to(ROOT)
            try:
                findings = check_source(path.read_text(), filename=str(rel))
            except SyntaxError:
                continue
            for lineno, message in findings:
                print(f"{rel}:{lineno}: {message}")
            total += len(findings)

    if total:
        print(f"\n{total} backend convention violation(s).", file=sys.stderr)
        return 1

    print("OK: backend conventions hold.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
