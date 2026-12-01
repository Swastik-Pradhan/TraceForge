"""Tree-sitter parser for JavaScript and TypeScript (.js, .jsx, .mjs, .cjs, .ts, .tsx)."""

from __future__ import annotations

from pathlib import Path

from tree_sitter import Language, Node, Parser
import tree_sitter_javascript as tsjs
import tree_sitter_typescript as tsts

from app.services.parser.base import (
    ParsedCall,
    ParsedClass,
    ParsedFile,
    ParsedFunction,
    ParsedImport,
    ParsedInstantiation,
    ParsedReExport,
    ParsedTest,
)


JS_LANGUAGE = Language(tsjs.language())
TS_LANGUAGE = Language(tsts.language_typescript())
TSX_LANGUAGE = Language(tsts.language_tsx())


def _language_for_extension(ext: str) -> tuple[Language, str]:
    ext = ext.lower()
    if ext == ".tsx":
        return TSX_LANGUAGE, "typescript"
    if ext in (".ts", ".mts", ".cts"):
        return TS_LANGUAGE, "typescript"
    return JS_LANGUAGE, "javascript"


def _is_js_ts_test_file(rel_path: str) -> bool:
    p = Path(rel_path)
    lower = p.name.lower()
    parts = [part.lower() for part in p.parts]
    return (
        ".test." in lower
        or ".spec." in lower
        or "__tests__" in parts
        or "tests" in parts
    )


def _node_text(node: Node | None, source_bytes: bytes) -> str:
    if node is None:
        return ""
    return source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _strip_quotes(raw: str) -> str:
    if len(raw) >= 2 and raw[0] in ("'", '"', "`") and raw[-1] == raw[0]:
        return raw[1:-1]
    return raw


class _JsTsTreeWalker:
    def __init__(self, rel_path: str, source_bytes: bytes, is_test_file: bool) -> None:
        self.rel_path = rel_path
        self.source_bytes = source_bytes
        self.is_test_file = is_test_file
        self.classes: list[ParsedClass] = []
        self.functions: list[ParsedFunction] = []
        self.imports: list[ParsedImport] = []
        self.reexports: list[ParsedReExport] = []
        self.default_export_name: str | None = None
        self.instantiations: list[ParsedInstantiation] = []
        self.calls: list[ParsedCall] = []
        self.tests: list[ParsedTest] = []
        self._class_stack: list[str] = []
        self._func_stack: list[str] = []

    def _current_caller(self) -> str:
        return self._func_stack[-1] if self._func_stack else f"{self.rel_path}::<module>"

    def _current_class(self) -> str | None:
        return self._class_stack[-1] if self._class_stack else None

    def walk(self, node: Node) -> None:
        ntype = node.type

        if ntype == "import_statement":
            self._handle_import_statement(node)
            return

        if ntype == "export_statement":
            self._handle_export_statement(node)
            return

        if ntype == "class_declaration":
            self._handle_class(node)
            return

        if ntype in ("function_declaration", "generator_function_declaration"):
            self._handle_function_decl(node)
            return

        if ntype == "method_definition":
            self._handle_method_def(node)
            return

        if ntype in ("lexical_declaration", "variable_declaration"):
            if self._try_handle_var_decl(node):
                return

        if ntype == "assignment_expression":
            self._try_handle_assignment_instantiation(node)

        if ntype == "new_expression":
            self._handle_standalone_new(node)

        if ntype == "call_expression":
            self._handle_call_expression(node)

        for child in node.children:
            self.walk(child)

    def _handle_import_statement(self, node: Node) -> None:
        source_node = node.child_by_field_name("source")
        module_name = _strip_quotes(_node_text(source_node, self.source_bytes))
        if not module_name:
            return

        imported_names: list[str] = []
        aliases: dict[str, str] = {}
        for child in node.children:
            if child.type == "import_clause":
                text = _node_text(child, self.source_bytes)
                for spec in child.named_children:
                    if spec.type == "identifier":
                        name = _node_text(spec, self.source_bytes)
                        imported_names.append(name)
                        aliases[name] = f"{module_name}.default"
                    elif spec.type == "namespace_import":
                        for sub in spec.named_children:
                            if sub.type == "identifier":
                                alias = _node_text(sub, self.source_bytes)
                                imported_names.append(f"* as {alias}")
                                aliases[alias] = module_name
                    elif spec.type == "named_imports":
                        for item in spec.named_children:
                            if item.type == "import_specifier":
                                name_n = item.child_by_field_name("name")
                                alias_n = item.child_by_field_name("alias")
                                orig = _node_text(name_n, self.source_bytes)
                                local = _node_text(alias_n, self.source_bytes) or orig
                                if orig:
                                    imported_names.append(orig)
                                    aliases[local] = f"{module_name}.{orig}"
                if not imported_names and text:
                    imported_names.append(text.strip())

        self.imports.append(
            ParsedImport(
                raw_statement=_node_text(node, self.source_bytes).strip(),
                module_name=module_name,
                imported_names=imported_names or [module_name],
                file_path=self.rel_path,
                line=node.start_point[0] + 1,
                is_relative=module_name.startswith(".") or module_name.startswith("@/"),
                relative_level=1 if module_name.startswith("./") else (2 if module_name.startswith("../") else 0),
                aliases=aliases,
            )
        )

    def _handle_export_statement(self, node: Node) -> None:
        source_node = node.child_by_field_name("source")
        raw_stmt = _node_text(node, self.source_bytes).strip()

        if source_node is not None:
            module_name = _strip_quotes(_node_text(source_node, self.source_bytes))
            if not module_name:
                return

            exported_names: list[str] = []
            aliases: dict[str, str] = {}
            is_star = False

            for child in node.named_children:
                if child.type == "export_clause":
                    for spec in child.named_children:
                        if spec.type == "export_specifier":
                            orig_n = spec.child_by_field_name("name") or (
                                spec.named_children[0] if spec.named_children else None
                            )
                            alias_n = spec.child_by_field_name("alias") or (
                                spec.named_children[1] if len(spec.named_children) > 1 else None
                            )
                            orig = _node_text(orig_n, self.source_bytes)
                            exported = _node_text(alias_n, self.source_bytes) or orig
                            if orig:
                                exported_names.append(exported)
                                aliases[exported] = orig
                elif child.type == "namespace_export":
                    ns_ident = child.named_children[0] if child.named_children else None
                    ns_name = _node_text(ns_ident, self.source_bytes)
                    if ns_name:
                        exported_names.append(f"* as {ns_name}")
                        aliases[ns_name] = "*"
                    is_star = True

            if not exported_names and "*" in raw_stmt:
                is_star = True
                exported_names = ["*"]

            self.reexports.append(
                ParsedReExport(
                    raw_statement=raw_stmt,
                    module_name=module_name,
                    exported_names=exported_names or ["*"],
                    aliases=aliases,
                    file_path=self.rel_path,
                    line=node.start_point[0] + 1,
                    is_star=is_star,
                )
            )
            # Also record as an import dependency edge so barrel -> target shows in IMPORTS/DEPENDS_ON
            self.imports.append(
                ParsedImport(
                    raw_statement=raw_stmt,
                    module_name=module_name,
                    imported_names=exported_names or ["*"],
                    file_path=self.rel_path,
                    line=node.start_point[0] + 1,
                    is_relative=module_name.startswith("."),
                    relative_level=1 if module_name.startswith("./") else (2 if module_name.startswith("../") else 0),
                    aliases={k: f"{module_name}.{v}" for k, v in aliases.items()},
                )
            )
            return

        # Track `export default class Foo` / `export default function bar` / `export default Foo`
        is_default = any(child.type == "default" for child in node.children)
        if is_default:
            for child in node.named_children:
                if child.type in ("class_declaration", "function_declaration", "generator_function_declaration"):
                    name_n = child.child_by_field_name("name")
                    if name_n is not None:
                        self.default_export_name = _node_text(name_n, self.source_bytes)
                elif child.type == "identifier" and not self.default_export_name:
                    self.default_export_name = _node_text(child, self.source_bytes)

        for child in node.children:
            self.walk(child)

    def _handle_class(self, node: Node) -> None:
        name_node = node.child_by_field_name("name")
        name = _node_text(name_node, self.source_bytes) or "AnonymousClass"
        qualified = f"{self.rel_path}::{name}"
        self.classes.append(
            ParsedClass(
                name=name,
                qualified_name=qualified,
                file_path=self.rel_path,
                start_line=node.start_point[0] + 1,
                end_line=node.end_point[0] + 1,
            )
        )
        self._class_stack.append(name)
        for child in node.children:
            self.walk(child)
        self._class_stack.pop()

    def _extract_params(self, params_node: Node | None) -> tuple[list[str], dict[str, str]]:
        if params_node is None:
            return [], {}
        params: list[str] = []
        param_types: dict[str, str] = {}
        for child in params_node.named_children:
            if child.type in ("identifier", "required_parameter", "optional_parameter"):
                ident = child.child_by_field_name("pattern") or child
                raw_name = _node_text(ident, self.source_bytes).split(":")[0].strip()
                if raw_name:
                    params.append(raw_name)
                type_ann = child.child_by_field_name("type")
                if type_ann is not None:
                    type_text = _node_text(type_ann, self.source_bytes).lstrip(":").strip()
                    base_type = type_text.split("<")[0].split("|")[0].strip()
                    if base_type and base_type[0].isupper():
                        param_types[raw_name] = base_type.split(".")[-1]
        return params, param_types

    def _handle_function_decl(self, node: Node) -> None:
        name_node = node.child_by_field_name("name")
        name = _node_text(name_node, self.source_bytes) or "anonymous"
        qualified = f"{self.rel_path}::{name}"
        raw_header = _node_text(node, self.source_bytes)[:60]
        is_async = raw_header.lstrip().startswith("async ")
        params, param_types = self._extract_params(node.child_by_field_name("parameters"))

        self.functions.append(
            ParsedFunction(
                name=name,
                qualified_name=qualified,
                file_path=self.rel_path,
                start_line=node.start_point[0] + 1,
                end_line=node.end_point[0] + 1,
                is_async=is_async,
                is_method=False,
                class_name=None,
                is_test=False,
                parameters=params,
                param_types=param_types,
            )
        )
        self._func_stack.append(qualified)
        for child in node.children:
            self.walk(child)
        self._func_stack.pop()

    def _handle_method_def(self, node: Node) -> None:
        name_node = node.child_by_field_name("name")
        name = _node_text(name_node, self.source_bytes) or "method"
        current_class = self._current_class()
        qualified = (
            f"{self.rel_path}::{current_class}.{name}"
            if current_class
            else f"{self.rel_path}::{name}"
        )
        raw_header = _node_text(node, self.source_bytes)[:40]
        is_async = raw_header.lstrip().startswith("async ")
        params, param_types = self._extract_params(node.child_by_field_name("parameters"))

        self.functions.append(
            ParsedFunction(
                name=name,
                qualified_name=qualified,
                file_path=self.rel_path,
                start_line=node.start_point[0] + 1,
                end_line=node.end_point[0] + 1,
                is_async=is_async,
                is_method=current_class is not None,
                class_name=current_class,
                is_test=False,
                parameters=params,
                param_types=param_types,
            )
        )
        self._func_stack.append(qualified)
        for child in node.children:
            self.walk(child)
        self._func_stack.pop()

    def _extract_new_target(self, new_node: Node) -> tuple[str | None, str | None]:
        ctor = new_node.child_by_field_name("constructor")
        if ctor is None:
            return None, None
        if ctor.type in ("identifier", "type_identifier"):
            return None, _node_text(ctor, self.source_bytes)
        if ctor.type == "member_expression":
            obj = _node_text(ctor.child_by_field_name("object"), self.source_bytes) or None
            prop = _node_text(ctor.child_by_field_name("property"), self.source_bytes) or None
            return obj, prop
        return None, None

    def _try_handle_var_decl(self, node: Node) -> bool:
        handled_special = False
        for child in node.named_children:
            if child.type != "variable_declarator":
                continue
            name_node = child.child_by_field_name("name")
            value_node = child.child_by_field_name("value")
            if name_node is None or value_node is None:
                continue

            var_name = _node_text(name_node, self.source_bytes)
            if value_node.type in ("arrow_function", "function_expression"):
                handled_special = True
                qualified = f"{self.rel_path}::{var_name}"
                raw_val = _node_text(value_node, self.source_bytes)[:30]
                is_async = raw_val.lstrip().startswith("async ")
                params, param_types = self._extract_params(value_node.child_by_field_name("parameters"))
                self.functions.append(
                    ParsedFunction(
                        name=var_name,
                        qualified_name=qualified,
                        file_path=self.rel_path,
                        start_line=node.start_point[0] + 1,
                        end_line=node.end_point[0] + 1,
                        is_async=is_async,
                        is_method=False,
                        class_name=None,
                        is_test=False,
                        parameters=params,
                        param_types=param_types,
                    )
                )
                self._func_stack.append(qualified)
                self.walk(value_node)
                self._func_stack.pop()
            elif value_node.type == "new_expression":
                recv, cls_name = self._extract_new_target(value_node)
                if cls_name:
                    self.instantiations.append(
                        ParsedInstantiation(
                            caller_qualified_name=self._current_caller(),
                            class_name=cls_name,
                            receiver_expr=recv,
                            target_var=var_name,
                            enclosing_class=self._current_class(),
                            file_path=self.rel_path,
                            line=node.start_point[0] + 1,
                        )
                    )
            elif value_node.type == "call_expression":
                fn_node = value_node.child_by_field_name("function")
                if _node_text(fn_node, self.source_bytes) == "require":
                    args = value_node.child_by_field_name("arguments")
                    if args and args.named_child_count > 0:
                        mod = _strip_quotes(_node_text(args.named_children[0], self.source_bytes))
                        if mod:
                            handled_special = True
                            imported: list[str] = []
                            aliases: dict[str, str] = {}
                            if name_node.type == "object_pattern":
                                for prop in name_node.named_children:
                                    if prop.type == "shorthand_property_identifier_pattern":
                                        n = _node_text(prop, self.source_bytes)
                                        imported.append(n)
                                        aliases[n] = f"{mod}.{n}"
                                    elif prop.type == "pair_pattern":
                                        k = _node_text(prop.child_by_field_name("key"), self.source_bytes)
                                        v = _node_text(prop.child_by_field_name("value"), self.source_bytes)
                                        if k and v:
                                            imported.append(k)
                                            aliases[v] = f"{mod}.{k}"
                            else:
                                imported = [var_name]
                                aliases = {var_name: mod}
                            self.imports.append(
                                ParsedImport(
                                    raw_statement=_node_text(node, self.source_bytes).strip(),
                                    module_name=mod,
                                    imported_names=imported or [mod],
                                    file_path=self.rel_path,
                                    line=node.start_point[0] + 1,
                                    is_relative=mod.startswith("."),
                                    aliases=aliases,
                                )
                            )
        return handled_special

    def _try_handle_assignment_instantiation(self, node: Node) -> None:
        left = node.child_by_field_name("left")
        right = node.child_by_field_name("right")
        if left is None or right is None or right.type != "new_expression":
            return
        target_var = _node_text(left, self.source_bytes)
        recv, cls_name = self._extract_new_target(right)
        if cls_name and target_var:
            self.instantiations.append(
                ParsedInstantiation(
                    caller_qualified_name=self._current_caller(),
                    class_name=cls_name,
                    receiver_expr=recv,
                    target_var=target_var,
                    enclosing_class=self._current_class(),
                    file_path=self.rel_path,
                    line=node.start_point[0] + 1,
                )
            )

    def _handle_standalone_new(self, node: Node) -> None:
        parent = node.parent
        if parent is not None and parent.type in ("variable_declarator", "assignment_expression"):
            return
        recv, cls_name = self._extract_new_target(node)
        if cls_name:
            self.instantiations.append(
                ParsedInstantiation(
                    caller_qualified_name=self._current_caller(),
                    class_name=cls_name,
                    receiver_expr=recv,
                    target_var=None,
                    enclosing_class=self._current_class(),
                    file_path=self.rel_path,
                    line=node.start_point[0] + 1,
                )
            )

    def _handle_call_expression(self, node: Node) -> None:
        fn_node = node.child_by_field_name("function")
        if fn_node is None:
            return
        receiver: str | None = None
        callee: str | None = None

        if fn_node.type == "identifier":
            callee = _node_text(fn_node, self.source_bytes)
        elif fn_node.type == "member_expression":
            obj = fn_node.child_by_field_name("object")
            prop = fn_node.child_by_field_name("property")
            receiver = _node_text(obj, self.source_bytes) or None
            callee = _node_text(prop, self.source_bytes) or None

        if not callee:
            return

        caller = self._current_caller()
        self.calls.append(
            ParsedCall(
                caller_qualified_name=caller,
                callee_name=callee,
                receiver_name=receiver,
                file_path=self.rel_path,
                line=node.start_point[0] + 1,
                enclosing_class=self._current_class(),
            )
        )

        if self.is_test_file and callee in ("it", "test", "describe") and receiver is None:
            args = node.child_by_field_name("arguments")
            label = callee
            if args and args.named_child_count > 0:
                first_arg = _strip_quotes(_node_text(args.named_children[0], self.source_bytes))
                if first_arg:
                    label = f"{callee}: {first_arg[:80]}"
            self.tests.append(
                ParsedTest(
                    name=label,
                    kind="test_case",
                    file_path=self.rel_path,
                    start_line=node.start_point[0] + 1,
                    end_line=node.end_point[0] + 1,
                    framework="vitest/jest",
                )
            )


def parse_js_ts_file(rel_path: str, source: str) -> ParsedFile:
    """Parse a JS/TS/JSX/TSX file using tree-sitter."""
    p = Path(rel_path)
    ts_lang, lang_name = _language_for_extension(p.suffix)
    is_test = _is_js_ts_test_file(rel_path)
    lines = source.splitlines()
    source_bytes = source.encode("utf-8", errors="replace")

    parser = Parser(ts_lang)
    tree = parser.parse(source_bytes)

    walker = _JsTsTreeWalker(rel_path=rel_path, source_bytes=source_bytes, is_test_file=is_test)
    walker.walk(tree.root_node)

    tests = list(walker.tests)
    if is_test:
        tests.insert(
            0,
            ParsedTest(
                name=p.name,
                kind="test_file",
                file_path=rel_path,
                start_line=1,
                end_line=max(1, len(lines)),
                framework="vitest/jest",
            ),
        )

    parse_status = "error" if tree.root_node.has_error else "parsed"
    err_msg = (
        "Tree-sitter detected syntax error(s) in file; partial AST extracted."
        if tree.root_node.has_error
        else None
    )

    return ParsedFile(
        path=rel_path,
        name=p.name,
        extension=p.suffix.lower(),
        language=lang_name,
        loc=len(lines),
        is_test=is_test,
        parse_status=parse_status,
        error_message=err_msg,
        classes=walker.classes,
        functions=walker.functions,
        imports=walker.imports,
        reexports=walker.reexports,
        default_export_name=walker.default_export_name,
        instantiations=walker.instantiations,
        calls=walker.calls,
        tests=tests,
    )
