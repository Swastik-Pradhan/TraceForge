"""Repository scanner, multi-language parser orchestrator, and conservative relationship resolver."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from app.core.config import Settings, get_settings
from app.services.parser.base import (
    ParsedFile,
    RepoAnalysisResult,
    ResolvedCallEdge,
    ResolvedInstantiationEdge,
    ResolvedTestEdge,
)
from app.services.parser.js_ts_parser import parse_js_ts_file
from app.services.parser.python_parser import parse_python_file


IGNORED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        ".venv",
        "venv",
        "env",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        "dist",
        "build",
        ".next",
        ".nuxt",
        "coverage",
        ".turbo",
        "target",
    }
)

PYTHON_EXTS = {".py"}
JS_TS_EXTS = {".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts"}
AMBIGUOUS = "__AMBIGUOUS__"


@dataclass
class TsPathConfig:
    base_url: str = ""
    paths: dict[str, list[str]] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.paths is None:
            self.paths = {}


def make_node_id(repo_id: str, kind: str, key: str) -> str:
    return f"{repo_id}::{kind}::{key}"


def _strip_jsonc(raw: str) -> str:
    """Strip // and /* */ comments and trailing commas from tsconfig/jsconfig JSONC."""
    # Remove block comments and line comments outside string literals
    pattern = re.compile(r'("(?:\\.|[^"\\])*")|(/\*[\s\S]*?\*/|//[^\n\r]*)')
    no_comments = pattern.sub(lambda m: m.group(1) if m.group(1) else "", raw)
    # Remove trailing commas before } or ]
    return re.sub(r",(\s*[}\]])", r"\1", no_comments)


def _load_ts_path_configs(root_path: Path) -> list[tuple[str, TsPathConfig]]:
    """Load baseUrl and compilerOptions.paths from tsconfig/jsconfig files if present."""
    configs: list[tuple[str, TsPathConfig]] = []
    for name in ("tsconfig.json", "tsconfig.app.json", "jsconfig.json"):
        for candidate in root_path.rglob(name):
            if any(part in IGNORED_DIRS for part in candidate.parts):
                continue
            try:
                rel_dir = candidate.parent.relative_to(root_path).as_posix()
                if rel_dir == ".":
                    rel_dir = ""
                parsed = json.loads(_strip_jsonc(candidate.read_text(encoding="utf-8", errors="replace")))
            except (OSError, json.JSONDecodeError):
                continue
            compiler = parsed.get("compilerOptions") or {}
            base_url = str(compiler.get("baseUrl") or "").strip().strip("./")
            raw_paths = compiler.get("paths") or {}
            if not isinstance(raw_paths, dict):
                raw_paths = {}
            clean_paths: dict[str, list[str]] = {}
            for alias_pat, targets in raw_paths.items():
                if isinstance(alias_pat, str) and isinstance(targets, list):
                    clean_paths[alias_pat] = [str(t) for t in targets if isinstance(t, str)]
            if base_url or clean_paths:
                configs.append((rel_dir, TsPathConfig(base_url=base_url, paths=clean_paths)))
    return configs


def _resolve_python_import(
    file_path: str,
    module_name: str,
    imported_names: list[str],
    is_relative: bool,
    relative_level: int,
    known_files: set[str],
    source_roots: list[str],
) -> str | None:
    current_dir = PurePosixPath(file_path).parent

    if is_relative:
        base = current_dir
        for _ in range(max(0, relative_level - 1)):
            base = base.parent
        mod_parts = [p for p in module_name.split(".") if p]
        candidate_base = base.joinpath(*mod_parts) if mod_parts else base
        candidates = [
            f"{candidate_base.as_posix()}.py",
            f"{candidate_base.joinpath('__init__.py').as_posix()}",
        ]
        if not module_name and imported_names:
            for name in imported_names:
                sub = base.joinpath(name)
                candidates.append(f"{sub.as_posix()}.py")
                candidates.append(f"{sub.joinpath('__init__.py').as_posix()}")
        for cand in candidates:
            cleaned = cand.lstrip("./")
            if cleaned in known_files:
                return cleaned
        return None

    mod_parts = [p for p in module_name.split(".") if p]
    if not mod_parts:
        return None

    rel_mod = "/".join(mod_parts)
    candidates = [f"{rel_mod}.py", f"{rel_mod}/__init__.py"]
    for root in source_roots:
        if root:
            candidates.append(f"{root}/{rel_mod}.py")
            candidates.append(f"{root}/{rel_mod}/__init__.py")
    for cand in candidates:
        if cand in known_files:
            return cand
    return None


def _candidate_js_paths(base_rel: str) -> list[str]:
    norm = os.path.normpath(base_rel).replace("\\", "/")
    if norm.startswith("./"):
        norm = norm[2:]
    exts = ("", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts")
    index_exts = ("/index.ts", "/index.tsx", "/index.js", "/index.jsx")
    out = [f"{norm}{ext}" for ext in exts]
    out.extend(f"{norm}{idx}" for idx in index_exts)
    return out


def _resolve_js_ts_import(
    file_path: str,
    module_name: str,
    known_files: set[str],
    source_roots: list[str],
    ts_configs: list[tuple[str, TsPathConfig]],
) -> str | None:
    spec = module_name.strip()
    if not spec:
        return None

    candidates: list[str] = []
    if spec.startswith("."):
        base = PurePosixPath(file_path).parent
        joined = (base / spec).as_posix()
        candidates.extend(_candidate_js_paths(joined))
    else:
        # 1. Check tsconfig.json / jsconfig.json compilerOptions.paths
        for cfg_dir, cfg in ts_configs:
            if cfg_dir and not file_path.startswith(f"{cfg_dir}/"):
                continue
            prefix_root = "/".join(p for p in (cfg_dir, cfg.base_url) if p)
            for alias_pat, targets in cfg.paths.items():
                if "*" in alias_pat:
                    pre, post = alias_pat.split("*", 1)
                    if spec.startswith(pre) and spec.endswith(post):
                        wildcard_val = spec[len(pre) : len(spec) - len(post) if post else None]
                        for target_pat in targets:
                            mapped = target_pat.replace("*", wildcard_val).lstrip("./")
                            full = f"{prefix_root}/{mapped}" if prefix_root else mapped
                            candidates.extend(_candidate_js_paths(full))
                elif spec == alias_pat:
                    for target_pat in targets:
                        mapped = target_pat.lstrip("./")
                        full = f"{prefix_root}/{mapped}" if prefix_root else mapped
                        candidates.extend(_candidate_js_paths(full))
            if cfg.base_url:
                full = f"{prefix_root}/{spec}" if prefix_root else spec
                candidates.extend(_candidate_js_paths(full))

        # 2. Fallback @/ -> src/ convention
        if spec.startswith("@/"):
            stripped = spec[2:]
            for root in ["src", "frontend/src", *source_roots]:
                prefix = f"{root}/{stripped}" if root else stripped
                candidates.extend(_candidate_js_paths(prefix))

    for cand in candidates:
        if cand in known_files:
            return cand
    return None


def _resolve_symbol_in_file(
    target_path: str,
    symbol_name: str,
    file_by_path: dict[str, ParsedFile],
    funcs_by_file_and_name: dict[tuple[str, str], str],
    classes_by_file_and_name: dict[tuple[str, str], str],
    visited: set[tuple[str, str]] | None = None,
) -> tuple[str, str] | None:
    """Resolve a symbol defined in target_path or transitively re-exported via barrel files."""
    if visited is None:
        visited = set()
    state = (target_path, symbol_name)
    if state in visited or len(visited) > 6:
        return None
    visited.add(state)

    pf = file_by_path.get(target_path)
    if pf is None:
        return None

    lookup_name = symbol_name
    if lookup_name == "default" and pf.default_export_name:
        lookup_name = pf.default_export_name

    if (target_path, lookup_name) in funcs_by_file_and_name or (target_path, lookup_name) in classes_by_file_and_name:
        return (target_path, lookup_name)

    matches: list[tuple[str, str]] = []
    for reexp in pf.reexports:
        if not reexp.resolved_file_path:
            continue
        if lookup_name in reexp.aliases:
            orig_name = reexp.aliases[lookup_name]
            res = _resolve_symbol_in_file(
                reexp.resolved_file_path,
                orig_name,
                file_by_path,
                funcs_by_file_and_name,
                classes_by_file_and_name,
                visited.copy(),
            )
            if res:
                matches.append(res)
        elif reexp.is_star:
            res = _resolve_symbol_in_file(
                reexp.resolved_file_path,
                lookup_name,
                file_by_path,
                funcs_by_file_and_name,
                classes_by_file_and_name,
                visited.copy(),
            )
            if res:
                matches.append(res)

    unique = list(dict.fromkeys(matches))
    if len(unique) == 1:
        return unique[0]
    return None


def analyze_repository(
    repo_meta: dict[str, str],
    is_sample: bool = False,
    settings: Settings | None = None,
) -> RepoAnalysisResult:
    """Scan local repository directory, parse supported code files, and resolve edges."""
    cfg = settings or get_settings()
    root_path = Path(repo_meta["local_path"]).resolve()
    repo_id = repo_meta["repo_id"]

    ts_configs = _load_ts_path_configs(root_path)

    parsed_files: list[ParsedFile] = []
    languages: dict[str, int] = {}
    unsupported_files = 0
    parse_errors = 0
    warnings: list[str] = []
    scanned_count = 0

    for dirpath, dirnames, filenames in os.walk(root_path, followlinks=False):
        dirnames[:] = sorted(
            d for d in dirnames if d not in IGNORED_DIRS and not d.startswith(".git")
        )
        for fname in sorted(filenames):
            fpath = Path(dirpath) / fname
            if fpath.is_symlink():
                continue
            try:
                resolved = fpath.resolve()
                resolved.relative_to(root_path)
            except (ValueError, OSError):
                continue

            scanned_count += 1
            if scanned_count > cfg.max_files_per_repo:
                warnings.append(
                    f"File scan capped at {cfg.max_files_per_repo} files (MAX_FILES_PER_REPO)."
                )
                break

            rel_path = fpath.relative_to(root_path).as_posix()
            ext = fpath.suffix.lower()

            try:
                size = fpath.stat().st_size
            except OSError:
                continue

            if size > cfg.max_file_bytes:
                unsupported_files += 1
                warnings.append(f"Skipped oversized file (> {cfg.max_file_bytes} bytes): {rel_path}")
                continue

            if ext not in PYTHON_EXTS and ext not in JS_TS_EXTS:
                unsupported_files += 1
                continue

            try:
                source = fpath.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                parse_errors += 1
                parsed_files.append(
                    ParsedFile(
                        path=rel_path,
                        name=fname,
                        extension=ext,
                        language="unknown",
                        loc=0,
                        is_test=False,
                        parse_status="error",
                        error_message=str(exc),
                    )
                )
                continue

            if ext in PYTHON_EXTS:
                pf = parse_python_file(rel_path, source)
            else:
                pf = parse_js_ts_file(rel_path, source)

            parsed_files.append(pf)
            languages[pf.language] = languages.get(pf.language, 0) + 1
            if pf.parse_status == "error":
                parse_errors += 1
                if pf.error_message:
                    warnings.append(f"{rel_path}: {pf.error_message}")
        else:
            continue
        break

    known_files = {pf.path for pf in parsed_files}
    top_dirs = sorted({pf.path.split("/")[0] for pf in parsed_files if "/" in pf.path})
    source_roots = ["", "src", "app", "lib", *top_dirs]

    file_by_path: dict[str, ParsedFile] = {pf.path: pf for pf in parsed_files}

    # Resolve imports & barrel re-exports
    for pf in parsed_files:
        for imp in pf.imports:
            if pf.language == "python":
                imp.resolved_file_path = _resolve_python_import(
                    imp.file_path,
                    imp.module_name,
                    imp.imported_names,
                    imp.is_relative,
                    imp.relative_level,
                    known_files,
                    source_roots,
                )
            else:
                imp.resolved_file_path = _resolve_js_ts_import(
                    imp.file_path,
                    imp.module_name,
                    known_files,
                    source_roots,
                    ts_configs,
                )
        for reexp in pf.reexports:
            reexp.resolved_file_path = _resolve_js_ts_import(
                reexp.file_path,
                reexp.module_name,
                known_files,
                source_roots,
                ts_configs,
            )

    # Index symbols by file and class
    funcs_by_file_and_name: dict[tuple[str, str], str] = {}
    funcs_by_qualified: dict[str, str] = {}
    classes_by_file_and_name: dict[tuple[str, str], str] = {}
    methods_by_class_key: dict[tuple[str, str], dict[str, str]] = {}

    for pf in parsed_files:
        for cls in pf.classes:
            cls_id = make_node_id(repo_id, "Class", cls.qualified_name)
            classes_by_file_and_name[(pf.path, cls.name)] = cls_id
            methods_by_class_key.setdefault((pf.path, cls.name), {})
        for fn in pf.functions:
            fn_id = make_node_id(repo_id, "Function", fn.qualified_name)
            funcs_by_qualified[fn.qualified_name] = fn_id
            funcs_by_file_and_name[(pf.path, fn.name)] = fn_id
            if fn.is_method and fn.class_name:
                methods_by_class_key.setdefault((pf.path, fn.class_name), {})[fn.name] = fn_id

    # Build per-file import maps (including barrel re-export resolution)
    file_imported_symbols: dict[str, dict[str, tuple[str, str]]] = {}
    file_imported_modules: dict[str, dict[str, str]] = {}

    for pf in parsed_files:
        sym_map: dict[str, tuple[str, str]] = {}
        mod_map: dict[str, str] = {}
        for imp in pf.imports:
            if not imp.resolved_file_path:
                continue
            target_path = imp.resolved_file_path
            for local_alias, full_sym in imp.aliases.items():
                sym_name = full_sym.split(".")[-1]
                resolved_sym = _resolve_symbol_in_file(
                    target_path,
                    sym_name,
                    file_by_path,
                    funcs_by_file_and_name,
                    classes_by_file_and_name,
                )
                if resolved_sym:
                    sym_map[local_alias] = resolved_sym
                else:
                    sym_map[local_alias] = (target_path, sym_name)
            mod_tail = imp.module_name.split(".")[-1].split("/")[-1]
            if mod_tail:
                mod_map[mod_tail] = target_path
            # Also map explicit namespace alias (`* as ns`)
            for local_alias, full_sym in imp.aliases.items():
                if full_sym == imp.module_name:
                    mod_map[local_alias] = target_path
        file_imported_symbols[pf.path] = sym_map
        file_imported_modules[pf.path] = mod_map

    def _resolve_class_ref(
        file_path: str,
        class_name: str,
        receiver_expr: str | None = None,
    ) -> tuple[str, str] | None:
        sym_map = file_imported_symbols.get(file_path, {})
        mod_map = file_imported_modules.get(file_path, {})

        if receiver_expr is not None:
            if receiver_expr in mod_map:
                t_path = mod_map[receiver_expr]
                if (t_path, class_name) in classes_by_file_and_name:
                    return (t_path, class_name)
            return None

        # Local class in same file takes precedence
        if (file_path, class_name) in classes_by_file_and_name:
            return (file_path, class_name)
        if class_name in sym_map:
            t_path, t_name = sym_map[class_name]
            if (t_path, t_name) in classes_by_file_and_name:
                return (t_path, t_name)
        return None

    # Resolve unambiguous single-repo base classes for self.method() inheritance resolution
    single_base_by_class: dict[tuple[str, str], tuple[str, str]] = {}
    for pf in parsed_files:
        for cls in pf.classes:
            resolved_bases: list[tuple[str, str]] = []
            for base_expr in cls.bases:
                base_name = base_expr.split(".")[-1].split("[")[0].strip()
                base_recv = base_expr.rsplit(".", 1)[0].strip() if "." in base_expr else None
                b_ref = _resolve_class_ref(pf.path, base_name, base_recv)
                if b_ref:
                    resolved_bases.append(b_ref)
            if len(resolved_bases) == 1:
                single_base_by_class[(pf.path, cls.name)] = resolved_bases[0]

    def _resolve_method_on_class(cls_key: tuple[str, str], method_name: str) -> str | None:
        visited: set[tuple[str, str]] = set()
        cur: tuple[str, str] | None = cls_key
        while cur and cur not in visited:
            visited.add(cur)
            m_map = methods_by_class_key.get(cur, {})
            if method_name in m_map:
                return m_map[method_name]
            cur = single_base_by_class.get(cur)
        return None

    # Track conservative local variable & class attribute bindings + INSTANTIATES edges
    var_bindings: dict[tuple[str, str], tuple[str, str] | str] = {}
    attr_bindings: dict[tuple[str, str, str], tuple[str, str] | str] = {}
    resolved_instantiations: list[ResolvedInstantiationEdge] = []
    seen_instantiations: set[tuple[str, str]] = set()

    def _bind_var(scope_qname: str, var_name: str, cls_key: tuple[str, str]) -> None:
        key = (scope_qname, var_name)
        existing = var_bindings.get(key)
        if existing is None:
            var_bindings[key] = cls_key
        elif existing != cls_key:
            var_bindings[key] = AMBIGUOUS

    def _bind_attr(file_path: str, owner_cls: str, attr_name: str, cls_key: tuple[str, str]) -> None:
        key = (file_path, owner_cls, attr_name)
        existing = attr_bindings.get(key)
        if existing is None:
            attr_bindings[key] = cls_key
        elif existing != cls_key:
            attr_bindings[key] = AMBIGUOUS

    for pf in parsed_files:
        # 1. Seed parameter type annotations conservatively
        for fn in pf.functions:
            for p_name, p_type in fn.param_types.items():
                c_ref = _resolve_class_ref(pf.path, p_type)
                if c_ref:
                    _bind_var(fn.qualified_name, p_name, c_ref)

        # 2. Record class instantiations & attribute/variable bindings
        for inst in pf.instantiations:
            cls_key = _resolve_class_ref(pf.path, inst.class_name, inst.receiver_expr)
            if not cls_key:
                continue
            cls_id = classes_by_file_and_name[cls_key]

            if inst.target_var:
                if inst.target_var.startswith(("self.", "this.", "cls.")) and inst.enclosing_class:
                    attr_name = inst.target_var.split(".", 1)[1]
                    _bind_attr(pf.path, inst.enclosing_class, attr_name, cls_key)
                else:
                    _bind_var(inst.caller_qualified_name, inst.target_var, cls_key)

            caller_fn_id = funcs_by_qualified.get(inst.caller_qualified_name)
            if caller_fn_id:
                edge_key = (caller_fn_id, cls_id)
                if edge_key not in seen_instantiations:
                    seen_instantiations.add(edge_key)
                    resolved_instantiations.append(
                        ResolvedInstantiationEdge(
                            caller_id=caller_fn_id,
                            caller_label="Function",
                            class_id=cls_id,
                            file_path=pf.path,
                            line=inst.line,
                        )
                    )
            else:
                file_id = make_node_id(repo_id, "File", pf.path)
                edge_key = (file_id, cls_id)
                if edge_key not in seen_instantiations:
                    seen_instantiations.add(edge_key)
                    resolved_instantiations.append(
                        ResolvedInstantiationEdge(
                            caller_id=file_id,
                            caller_label="File",
                            class_id=cls_id,
                            file_path=pf.path,
                            line=inst.line,
                        )
                    )

    # Resolve CALLS edges conservatively
    resolved_calls: list[ResolvedCallEdge] = []
    seen_calls: set[tuple[str, str]] = set()

    for pf in parsed_files:
        imported_symbol_file = file_imported_symbols.get(pf.path, {})
        imported_module_file = file_imported_modules.get(pf.path, {})

        for call in pf.calls:
            caller_id = funcs_by_qualified.get(call.caller_qualified_name)
            if not caller_id:
                continue

            callee_id: str | None = None
            recv = call.receiver_name

            if recv is None:
                # 1) Direct intra-file function call
                callee_id = funcs_by_file_and_name.get((pf.path, call.callee_name))
                # 2) Imported symbol call (including barrel re-exports)
                if callee_id is None and call.callee_name in imported_symbol_file:
                    target_path, sym_name = imported_symbol_file[call.callee_name]
                    callee_id = funcs_by_file_and_name.get((target_path, sym_name))
            elif recv in ("self", "this", "cls"):
                if call.enclosing_class:
                    callee_id = _resolve_method_on_class((pf.path, call.enclosing_class), call.callee_name)
                if callee_id is None:
                    callee_id = funcs_by_file_and_name.get((pf.path, call.callee_name))
            elif recv.startswith(("self.", "this.", "cls.")) and call.enclosing_class:
                attr_name = recv.split(".", 1)[1]
                bound_cls = attr_bindings.get((pf.path, call.enclosing_class, attr_name))
                if isinstance(bound_cls, tuple):
                    callee_id = _resolve_method_on_class(bound_cls, call.callee_name)
            else:
                # 3) Local variable / parameter instance method call (only if unambiguous)
                bound_cls = var_bindings.get((call.caller_qualified_name, recv))
                if isinstance(bound_cls, tuple):
                    callee_id = _resolve_method_on_class(bound_cls, call.callee_name)
                elif bound_cls != AMBIGUOUS:
                    # 4) Module-qualified call (`mod.func()`) or imported class static method (`Cls.method()`)
                    if recv in imported_module_file:
                        target_path = imported_module_file[recv]
                        resolved = _resolve_symbol_in_file(
                            target_path,
                            call.callee_name,
                            file_by_path,
                            funcs_by_file_and_name,
                            classes_by_file_and_name,
                        )
                        if resolved:
                            callee_id = funcs_by_file_and_name.get(resolved)
                        else:
                            callee_id = funcs_by_file_and_name.get((target_path, call.callee_name))
                    elif recv in imported_symbol_file:
                        target_path, sym_name = imported_symbol_file[recv]
                        if (target_path, sym_name) in classes_by_file_and_name:
                            callee_id = _resolve_method_on_class((target_path, sym_name), call.callee_name)
                        else:
                            callee_id = funcs_by_file_and_name.get((target_path, call.callee_name))

            if callee_id and callee_id != caller_id and (caller_id, callee_id) not in seen_calls:
                seen_calls.add((caller_id, callee_id))
                resolved_calls.append(
                    ResolvedCallEdge(
                        caller_id=caller_id,
                        callee_id=callee_id,
                        file_path=pf.path,
                        line=call.line,
                    )
                )

    # Resolve TESTS edges: Test -> File / Class / Function
    resolved_tests: list[ResolvedTestEdge] = []
    seen_tests: set[tuple[str, str]] = set()

    for pf in parsed_files:
        if not pf.is_test or not pf.tests:
            continue

        file_test_node = next((t for t in pf.tests if t.kind == "test_file"), pf.tests[0])
        file_test_id = make_node_id(repo_id, "Test", f"{pf.path}::{file_test_node.kind}::{file_test_node.name}")

        for imp in pf.imports:
            if not imp.resolved_file_path:
                continue
            target_pf = file_by_path.get(imp.resolved_file_path)
            if target_pf and not target_pf.is_test:
                target_file_id = make_node_id(repo_id, "File", target_pf.path)
                if (file_test_id, target_file_id) not in seen_tests:
                    seen_tests.add((file_test_id, target_file_id))
                    resolved_tests.append(
                        ResolvedTestEdge(
                            test_id=file_test_id,
                            target_id=target_file_id,
                            target_label="File",
                            reason=f"Test file imports {target_pf.path}",
                        )
                    )
                sym_map = file_imported_symbols.get(pf.path, {})
                for local_alias, full_sym in imp.aliases.items():
                    sym_name = full_sym.split(".")[-1]
                    resolved_sym = sym_map.get(local_alias, (target_pf.path, sym_name))
                    fn_id = funcs_by_file_and_name.get(resolved_sym)
                    if fn_id and (file_test_id, fn_id) not in seen_tests:
                        seen_tests.add((file_test_id, fn_id))
                        resolved_tests.append(
                            ResolvedTestEdge(
                                test_id=file_test_id,
                                target_id=fn_id,
                                target_label="Function",
                                reason=f"Test imports function {resolved_sym[1]}",
                            )
                        )
                    cls_id = classes_by_file_and_name.get(resolved_sym)
                    if cls_id and (file_test_id, cls_id) not in seen_tests:
                        seen_tests.add((file_test_id, cls_id))
                        resolved_tests.append(
                            ResolvedTestEdge(
                                test_id=file_test_id,
                                target_id=cls_id,
                                target_label="Class",
                                reason=f"Test imports class {resolved_sym[1]}",
                            )
                        )

        test_case_by_name = {
            t.name: make_node_id(repo_id, "Test", f"{pf.path}::{t.kind}::{t.name}:{t.start_line}")
            for t in pf.tests
            if t.kind == "test_case"
        }
        for edge in resolved_calls:
            for fn in pf.functions:
                fn_id = funcs_by_qualified.get(fn.qualified_name)
                if fn_id == edge.caller_id and fn.name in test_case_by_name:
                    t_id = test_case_by_name[fn.name]
                    if (t_id, edge.callee_id) not in seen_tests:
                        seen_tests.add((t_id, edge.callee_id))
                        resolved_tests.append(
                            ResolvedTestEdge(
                                test_id=t_id,
                                target_id=edge.callee_id,
                                target_label="Function",
                                reason=f"Test case {fn.name} calls target function",
                            )
                        )

        for inst_edge in resolved_instantiations:
            for fn in pf.functions:
                fn_id = funcs_by_qualified.get(fn.qualified_name)
                if fn_id == inst_edge.caller_id and fn.name in test_case_by_name:
                    t_id = test_case_by_name[fn.name]
                    if (t_id, inst_edge.class_id) not in seen_tests:
                        seen_tests.add((t_id, inst_edge.class_id))
                        resolved_tests.append(
                            ResolvedTestEdge(
                                test_id=t_id,
                                target_id=inst_edge.class_id,
                                target_label="Class",
                                reason=f"Test case {fn.name} instantiates target class",
                            )
                        )

    return RepoAnalysisResult(
        repo_id=repo_id,
        name=repo_meta["name"],
        owner=repo_meta["owner"],
        url=repo_meta["url"],
        branch=repo_meta["branch"],
        is_sample=is_sample,
        local_path=repo_meta["local_path"],
        files=parsed_files,
        resolved_calls=resolved_calls,
        resolved_instantiations=resolved_instantiations,
        resolved_tests=resolved_tests,
        languages=languages,
        unsupported_files=unsupported_files,
        parse_errors=parse_errors,
        warnings=warnings[:50],
    )
