"""Python AST parser for files, classes, functions, imports, instantiations, calls, and tests."""

from __future__ import annotations

import ast
from pathlib import Path

from app.services.parser.base import (
    ParsedCall,
    ParsedClass,
    ParsedFile,
    ParsedFunction,
    ParsedImport,
    ParsedInstantiation,
    ParsedTest,
)


def _is_python_test_file(rel_path: str) -> bool:
    p = Path(rel_path)
    name = p.name.lower()
    parts = [part.lower() for part in p.parts]
    return (
        name.startswith("test_")
        or name.endswith("_test.py")
        or "tests" in parts
        or "test" in parts
    )


def _extract_call_target(node: ast.Call) -> tuple[str | None, str | None]:
    """Return (receiver_name, callee_name) preserving self.<attr> chains when present."""
    func = node.func
    if isinstance(func, ast.Name):
        return None, func.id
    if isinstance(func, ast.Attribute):
        if isinstance(func.value, ast.Name):
            return func.value.id, func.attr
        if isinstance(func.value, ast.Attribute):
            if isinstance(func.value.value, ast.Name) and func.value.value.id in ("self", "cls"):
                return f"{func.value.value.id}.{func.value.attr}", func.attr
            return func.value.attr, func.attr
        return None, func.attr
    return None, None


def _extract_annotation_name(ann: ast.expr | None) -> str | None:
    if ann is None:
        return None
    if isinstance(ann, ast.Name):
        return ann.id
    if isinstance(ann, ast.Attribute):
        return ann.attr
    return None


def _extract_target_name(target: ast.expr) -> str | None:
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
        if target.value.id in ("self", "cls"):
            return f"{target.value.id}.{target.attr}"
    return None


class _PythonAstVisitor(ast.NodeVisitor):
    def __init__(self, rel_path: str, is_test_file: bool, lines: list[str]) -> None:
        self.rel_path = rel_path
        self.is_test_file = is_test_file
        self.lines = lines
        self.classes: list[ParsedClass] = []
        self.functions: list[ParsedFunction] = []
        self.imports: list[ParsedImport] = []
        self.instantiations: list[ParsedInstantiation] = []
        self.calls: list[ParsedCall] = []
        self.tests: list[ParsedTest] = []
        self._class_stack: list[str] = []
        self._func_stack: list[str] = []

    def _raw_line(self, lineno: int) -> str:
        if 1 <= lineno <= len(self.lines):
            return self.lines[lineno - 1].strip()
        return ""

    def visit_Import(self, node: ast.Import) -> None:
        aliases: dict[str, str] = {}
        for alias in node.names:
            local = alias.asname or alias.name.split(".")[0]
            aliases[local] = alias.name
        for alias in node.names:
            self.imports.append(
                ParsedImport(
                    raw_statement=self._raw_line(node.lineno) or f"import {alias.name}",
                    module_name=alias.name,
                    imported_names=[alias.name],
                    file_path=self.rel_path,
                    line=node.lineno,
                    is_relative=False,
                    relative_level=0,
                    aliases=aliases,
                )
            )
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        module = node.module or ""
        imported = [alias.name for alias in node.names]
        aliases: dict[str, str] = {}
        for alias in node.names:
            local = alias.asname or alias.name
            aliases[local] = f"{module}.{alias.name}" if module else alias.name

        self.imports.append(
            ParsedImport(
                raw_statement=self._raw_line(node.lineno)
                or f"from {'.' * node.level}{module} import {', '.join(imported)}",
                module_name=module,
                imported_names=imported,
                file_path=self.rel_path,
                line=node.lineno,
                is_relative=node.level > 0,
                relative_level=node.level,
                aliases=aliases,
            )
        )
        self.generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        bases = [ast.unparse(b) for b in node.bases] if hasattr(ast, "unparse") else []
        qualified = f"{self.rel_path}::{node.name}"
        doc = (ast.get_docstring(node) or "").splitlines()[0][:200] if ast.get_docstring(node) else ""
        self.classes.append(
            ParsedClass(
                name=node.name,
                qualified_name=qualified,
                file_path=self.rel_path,
                start_line=node.lineno,
                end_line=node.end_lineno or node.lineno,
                docstring=doc,
                bases=bases,
            )
        )
        if self.is_test_file and (node.name.startswith("Test") or any("TestCase" in b for b in bases)):
            self.tests.append(
                ParsedTest(
                    name=node.name,
                    kind="test_case",
                    file_path=self.rel_path,
                    start_line=node.lineno,
                    end_line=node.end_lineno or node.lineno,
                    framework="unittest/pytest",
                )
            )
        self._class_stack.append(node.name)
        self.generic_visit(node)
        self._class_stack.pop()

    def _visit_func(self, node: ast.FunctionDef | ast.AsyncFunctionDef, is_async: bool) -> None:
        current_class = self._class_stack[-1] if self._class_stack else None
        is_method = current_class is not None
        if current_class:
            qualified = f"{self.rel_path}::{current_class}.{node.name}"
        else:
            qualified = f"{self.rel_path}::{node.name}"

        params: list[str] = []
        param_types: dict[str, str] = {}
        for arg in node.args.args:
            if arg.arg in ("self", "cls"):
                continue
            params.append(arg.arg)
            ann_name = _extract_annotation_name(arg.annotation)
            if ann_name:
                param_types[arg.arg] = ann_name

        is_test_fn = self.is_test_file and node.name.startswith("test_")

        self.functions.append(
            ParsedFunction(
                name=node.name,
                qualified_name=qualified,
                file_path=self.rel_path,
                start_line=node.lineno,
                end_line=node.end_lineno or node.lineno,
                is_async=is_async,
                is_method=is_method,
                class_name=current_class,
                is_test=is_test_fn,
                parameters=params,
                param_types=param_types,
            )
        )

        if is_test_fn:
            self.tests.append(
                ParsedTest(
                    name=node.name,
                    kind="test_case",
                    file_path=self.rel_path,
                    start_line=node.lineno,
                    end_line=node.end_lineno or node.lineno,
                    framework="pytest",
                )
            )

        self._func_stack.append(qualified)
        self.generic_visit(node)
        self._func_stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_func(node, is_async=False)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_func(node, is_async=True)

    def _record_assignment_binding(self, target_name: str | None, value: ast.expr | None, lineno: int, ann_name: str | None = None) -> None:
        if not target_name or value is None:
            return
        caller = self._func_stack[-1] if self._func_stack else f"{self.rel_path}::<module>"
        current_class = self._class_stack[-1] if self._class_stack else None

        if isinstance(value, ast.Call):
            receiver, callee = _extract_call_target(value)
            if callee:
                self.instantiations.append(
                    ParsedInstantiation(
                        caller_qualified_name=caller,
                        class_name=callee,
                        receiver_expr=receiver,
                        target_var=target_name,
                        enclosing_class=current_class,
                        file_path=self.rel_path,
                        line=lineno,
                    )
                )
        elif ann_name:
            self.instantiations.append(
                ParsedInstantiation(
                    caller_qualified_name=caller,
                    class_name=ann_name,
                    receiver_expr=None,
                    target_var=target_name,
                    enclosing_class=current_class,
                    file_path=self.rel_path,
                    line=lineno,
                )
            )

    def visit_Assign(self, node: ast.Assign) -> None:
        if len(node.targets) == 1:
            target_name = _extract_target_name(node.targets[0])
            self._record_assignment_binding(target_name, node.value, node.lineno)
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        target_name = _extract_target_name(node.target)
        ann_name = _extract_annotation_name(node.annotation)
        self._record_assignment_binding(target_name, node.value, node.lineno, ann_name=ann_name)
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        receiver, callee = _extract_call_target(node)
        if callee:
            caller = self._func_stack[-1] if self._func_stack else f"{self.rel_path}::<module>"
            current_class = self._class_stack[-1] if self._class_stack else None
            self.calls.append(
                ParsedCall(
                    caller_qualified_name=caller,
                    callee_name=callee,
                    receiver_name=receiver,
                    file_path=self.rel_path,
                    line=node.lineno,
                    enclosing_class=current_class,
                )
            )
            # Also record un-assigned class instantiation calls (e.g. PricingEngine().calculate_total())
            if receiver is None and callee[:1].isupper():
                self.instantiations.append(
                    ParsedInstantiation(
                        caller_qualified_name=caller,
                        class_name=callee,
                        receiver_expr=None,
                        target_var=None,
                        enclosing_class=current_class,
                        file_path=self.rel_path,
                        line=node.lineno,
                    )
                )
        self.generic_visit(node)


def parse_python_file(rel_path: str, source: str) -> ParsedFile:
    """Parse a Python source file using the standard library AST."""
    lines = source.splitlines()
    is_test = _is_python_test_file(rel_path)
    p = Path(rel_path)

    try:
        tree = ast.parse(source, filename=rel_path)
    except SyntaxError as exc:
        return ParsedFile(
            path=rel_path,
            name=p.name,
            extension=p.suffix.lower(),
            language="python",
            loc=len(lines),
            is_test=is_test,
            parse_status="error",
            error_message=f"SyntaxError at line {exc.lineno}: {exc.msg}",
        )

    visitor = _PythonAstVisitor(rel_path=rel_path, is_test_file=is_test, lines=lines)
    visitor.visit(tree)

    tests = list(visitor.tests)
    if is_test:
        tests.insert(
            0,
            ParsedTest(
                name=p.name,
                kind="test_file",
                file_path=rel_path,
                start_line=1,
                end_line=max(1, len(lines)),
                framework="pytest",
            ),
        )

    return ParsedFile(
        path=rel_path,
        name=p.name,
        extension=p.suffix.lower(),
        language="python",
        loc=len(lines),
        is_test=is_test,
        parse_status="parsed",
        classes=visitor.classes,
        functions=visitor.functions,
        imports=visitor.imports,
        instantiations=visitor.instantiations,
        calls=visitor.calls,
        tests=tests,
    )
