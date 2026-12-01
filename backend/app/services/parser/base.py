"""Common AST/CST parsed structures for TRACEFORGE."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ParsedClass:
    name: str
    qualified_name: str
    file_path: str
    start_line: int
    end_line: int
    docstring: str = ""
    bases: list[str] = field(default_factory=list)


@dataclass
class ParsedFunction:
    name: str
    qualified_name: str
    file_path: str
    start_line: int
    end_line: int
    is_async: bool = False
    is_method: bool = False
    class_name: str | None = None
    is_test: bool = False
    parameters: list[str] = field(default_factory=list)
    param_types: dict[str, str] = field(default_factory=dict)


@dataclass
class ParsedImport:
    raw_statement: str
    module_name: str
    imported_names: list[str]
    file_path: str
    line: int
    is_relative: bool = False
    relative_level: int = 0
    resolved_file_path: str | None = None
    aliases: dict[str, str] = field(default_factory=dict)


@dataclass
class ParsedReExport:
    raw_statement: str
    module_name: str
    exported_names: list[str]  # e.g. ["*"] or ["foo", "bar"]
    aliases: dict[str, str]  # exported_name -> original_name_in_source ("*" for star)
    file_path: str
    line: int
    is_star: bool = False
    resolved_file_path: str | None = None


@dataclass
class ParsedInstantiation:
    caller_qualified_name: str
    class_name: str
    receiver_expr: str | None  # e.g. "PricingEngine" or module alias
    target_var: str | None  # e.g. "service" or "self.engine"
    enclosing_class: str | None
    file_path: str
    line: int


@dataclass
class ParsedCall:
    caller_qualified_name: str
    callee_name: str
    receiver_name: str | None
    file_path: str
    line: int
    enclosing_class: str | None = None


@dataclass
class ParsedTest:
    name: str
    kind: str  # "test_file" | "test_case"
    file_path: str
    start_line: int
    end_line: int
    framework: str


@dataclass
class ParsedFile:
    path: str
    name: str
    extension: str
    language: str
    loc: int
    is_test: bool
    parse_status: str  # "parsed" | "unsupported" | "error"
    error_message: str | None = None
    classes: list[ParsedClass] = field(default_factory=list)
    functions: list[ParsedFunction] = field(default_factory=list)
    imports: list[ParsedImport] = field(default_factory=list)
    reexports: list[ParsedReExport] = field(default_factory=list)
    default_export_name: str | None = None
    instantiations: list[ParsedInstantiation] = field(default_factory=list)
    calls: list[ParsedCall] = field(default_factory=list)
    tests: list[ParsedTest] = field(default_factory=list)


@dataclass
class ResolvedCallEdge:
    caller_id: str
    callee_id: str
    file_path: str
    line: int


@dataclass
class ResolvedInstantiationEdge:
    caller_id: str
    caller_label: str  # "Function" | "File"
    class_id: str
    file_path: str
    line: int


@dataclass
class ResolvedTestEdge:
    test_id: str
    target_id: str
    target_label: str  # "File" | "Class" | "Function"
    reason: str


@dataclass
class RepoAnalysisResult:
    repo_id: str
    name: str
    owner: str
    url: str
    branch: str
    is_sample: bool
    local_path: str
    files: list[ParsedFile]
    resolved_calls: list[ResolvedCallEdge]
    resolved_instantiations: list[ResolvedInstantiationEdge]
    resolved_tests: list[ResolvedTestEdge]
    languages: dict[str, int]
    unsupported_files: int
    parse_errors: int
    warnings: list[str]
