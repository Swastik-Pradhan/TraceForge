"""Idempotent Cypher graph construction and lifecycle persistence via GraphStore (Relate / Neo4j)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from app.core.logging import logger
from app.db.graph_store import GraphStore, extract_node_props, get_graph_store
from app.models.schemas import RepositorySummary
from app.services.parser.analyzer import make_node_id
from app.services.parser.base import RepoAnalysisResult


def _chunk(items: list[dict[str, Any]], size: int = 500) -> list[list[dict[str, Any]]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def delete_repository_graph(repo_id: str, client: GraphStore | None = None) -> None:
    """Remove all graph nodes and relationships belonging to a repository."""
    db = client or get_graph_store()
    db.run_write_batch(
        [
            ("MATCH (n {repo_id: $repo_id}) DETACH DELETE n", {"repo_id": repo_id}),
            ("MATCH (r:Repository {id: $repo_id}) DETACH DELETE r", {"repo_id": repo_id}),
        ]
    )


def persist_analysis_to_graph(
    analysis: RepoAnalysisResult,
    client: GraphStore | None = None,
) -> RepositorySummary:
    """Persist parsed repository entities and relationships into Relate (or Neo4j) atomically."""
    db = client or get_graph_store()
    db.ensure_schema()

    repo_id = analysis.repo_id
    logger.info(
        "Persisting repository %s (%d files) via %s backend",
        repo_id,
        len(analysis.files),
        db.backend_name,
    )
    analyzed_at = datetime.now(timezone.utc).isoformat()

    file_rows: list[dict[str, Any]] = []
    class_rows: list[dict[str, Any]] = []
    func_rows: list[dict[str, Any]] = []
    method_class_links: list[dict[str, Any]] = []
    import_rows: list[dict[str, Any]] = []
    module_rows_map: dict[str, dict[str, Any]] = {}
    dep_rows_map: dict[str, dict[str, Any]] = {}
    file_imports_file: list[dict[str, Any]] = []
    file_imports_module: list[dict[str, Any]] = []
    import_depends_file: list[dict[str, Any]] = []
    import_depends_module: list[dict[str, Any]] = []
    file_depends_file: dict[tuple[str, str], dict[str, Any]] = {}
    file_depends_dep: dict[tuple[str, str], dict[str, Any]] = {}
    test_rows: list[dict[str, Any]] = []

    for pf in analysis.files:
        file_id = make_node_id(repo_id, "File", pf.path)
        file_rows.append(
            {
                "id": file_id,
                "repo_id": repo_id,
                "path": pf.path,
                "name": pf.name,
                "extension": pf.extension,
                "language": pf.language,
                "loc": pf.loc,
                "is_test": pf.is_test,
                "parse_status": pf.parse_status,
                "error_message": pf.error_message or "",
            }
        )

        for cls in pf.classes:
            cls_id = make_node_id(repo_id, "Class", cls.qualified_name)
            class_rows.append(
                {
                    "id": cls_id,
                    "repo_id": repo_id,
                    "file_id": file_id,
                    "name": cls.name,
                    "qualified_name": cls.qualified_name,
                    "file_path": cls.file_path,
                    "start_line": cls.start_line,
                    "end_line": cls.end_line,
                    "docstring": cls.docstring,
                }
            )

        for fn in pf.functions:
            fn_id = make_node_id(repo_id, "Function", fn.qualified_name)
            func_rows.append(
                {
                    "id": fn_id,
                    "repo_id": repo_id,
                    "file_id": file_id,
                    "name": fn.name,
                    "qualified_name": fn.qualified_name,
                    "file_path": fn.file_path,
                    "start_line": fn.start_line,
                    "end_line": fn.end_line,
                    "is_async": fn.is_async,
                    "is_method": fn.is_method,
                    "class_name": fn.class_name or "",
                    "is_test": fn.is_test,
                    "parameters": ", ".join(fn.parameters),
                }
            )
            if fn.is_method and fn.class_name:
                cls_id = make_node_id(repo_id, "Class", f"{pf.path}::{fn.class_name}")
                method_class_links.append({"class_id": cls_id, "func_id": fn_id})

        for idx, imp in enumerate(pf.imports):
            imp_id = make_node_id(repo_id, "Import", f"{pf.path}:{imp.line}:{idx}")
            import_rows.append(
                {
                    "id": imp_id,
                    "repo_id": repo_id,
                    "file_id": file_id,
                    "raw_statement": imp.raw_statement[:240],
                    "module_name": imp.module_name,
                    "imported_names": ", ".join(imp.imported_names)[:240],
                    "file_path": imp.file_path,
                    "line": imp.line,
                    "is_relative": imp.is_relative,
                    "resolved_file_path": imp.resolved_file_path or "",
                }
            )

            if imp.resolved_file_path:
                target_file_id = make_node_id(repo_id, "File", imp.resolved_file_path)
                file_imports_file.append(
                    {
                        "source_id": file_id,
                        "target_id": target_file_id,
                        "line": imp.line,
                        "statement": imp.raw_statement[:180],
                    }
                )
                import_depends_file.append({"import_id": imp_id, "target_id": target_file_id})
                file_depends_file[(file_id, target_file_id)] = {
                    "source_id": file_id,
                    "target_id": target_file_id,
                    "kind": "internal_import",
                }
            else:
                pkg_name = (imp.module_name or "relative").split(".")[0].split("/")[0]
                if not imp.is_relative and pkg_name:
                    mod_key = imp.module_name
                    mod_id = make_node_id(repo_id, "Module", mod_key)
                    module_rows_map[mod_id] = {
                        "id": mod_id,
                        "repo_id": repo_id,
                        "name": imp.module_name,
                        "source_type": "external",
                        "package_name": pkg_name,
                    }
                    file_imports_module.append(
                        {"source_id": file_id, "module_id": mod_id, "line": imp.line}
                    )
                    import_depends_module.append({"import_id": imp_id, "module_id": mod_id})

                    dep_id = make_node_id(repo_id, "Dependency", pkg_name)
                    dep_rows_map[dep_id] = {
                        "id": dep_id,
                        "repo_id": repo_id,
                        "name": pkg_name,
                        "kind": "external_package",
                        "target_path": pkg_name,
                    }
                    file_depends_dep[(file_id, dep_id)] = {
                        "source_id": file_id,
                        "dep_id": dep_id,
                        "kind": "external_package",
                    }

        for t in pf.tests:
            key = (
                f"{pf.path}::{t.kind}::{t.name}"
                if t.kind == "test_file"
                else f"{pf.path}::{t.kind}::{t.name}:{t.start_line}"
            )
            test_id = make_node_id(repo_id, "Test", key)
            test_rows.append(
                {
                    "id": test_id,
                    "repo_id": repo_id,
                    "file_id": file_id,
                    "name": t.name,
                    "kind": t.kind,
                    "file_path": t.file_path,
                    "start_line": t.start_line,
                    "end_line": t.end_line,
                    "framework": t.framework,
                }
            )

    ops: list[tuple[str, dict[str, Any] | None]] = [
        # Clear any stale graph entities for clean re-analysis
        ("MATCH (n {repo_id: $repo_id}) DETACH DELETE n", {"repo_id": repo_id}),
        (
            """
            MERGE (r:Repository {id: $id})
            SET r.name = $name,
                r.owner = $owner,
                r.url = $url,
                r.branch = $branch,
                r.status = 'completed',
                r.is_sample = $is_sample,
                r.local_path = $local_path,
                r.analyzed_at = $analyzed_at,
                r.languages_json = $languages_json,
                r.unsupported_files = $unsupported_files,
                r.parse_errors = $parse_errors,
                r.warnings_json = $warnings_json
            """,
            {
                "id": repo_id,
                "name": analysis.name,
                "owner": analysis.owner,
                "url": analysis.url,
                "branch": analysis.branch,
                "is_sample": analysis.is_sample,
                "local_path": analysis.local_path,
                "analyzed_at": analyzed_at,
                "languages_json": json.dumps(analysis.languages),
                "unsupported_files": analysis.unsupported_files,
                "parse_errors": analysis.parse_errors,
                "warnings_json": json.dumps(analysis.warnings),
            },
        ),
    ]

    for batch in _chunk(file_rows):
        ops.append(
            (
                """
                MATCH (r:Repository {id: $repo_id})
                UNWIND $rows AS row
                MERGE (f:File {id: row.id})
                SET f.repo_id = row.repo_id,
                    f.path = row.path,
                    f.name = row.name,
                    f.extension = row.extension,
                    f.language = row.language,
                    f.loc = row.loc,
                    f.is_test = row.is_test,
                    f.parse_status = row.parse_status,
                    f.error_message = row.error_message
                MERGE (r)-[:CONTAINS]->(f)
                """,
                {"repo_id": repo_id, "rows": batch},
            )
        )

    for batch in _chunk(class_rows):
        ops.append(
            (
                """
                UNWIND $rows AS row
                MATCH (f:File {id: row.file_id})
                MERGE (c:Class {id: row.id})
                SET c.repo_id = row.repo_id,
                    c.name = row.name,
                    c.qualified_name = row.qualified_name,
                    c.file_path = row.file_path,
                    c.start_line = row.start_line,
                    c.end_line = row.end_line,
                    c.docstring = row.docstring
                MERGE (f)-[:CONTAINS]->(c)
                """,
                {"rows": batch},
            )
        )

    for batch in _chunk(func_rows):
        ops.append(
            (
                """
                UNWIND $rows AS row
                MATCH (f:File {id: row.file_id})
                MERGE (fn:Function {id: row.id})
                SET fn.repo_id = row.repo_id,
                    fn.name = row.name,
                    fn.qualified_name = row.qualified_name,
                    fn.file_path = row.file_path,
                    fn.start_line = row.start_line,
                    fn.end_line = row.end_line,
                    fn.is_async = row.is_async,
                    fn.is_method = row.is_method,
                    fn.class_name = row.class_name,
                    fn.is_test = row.is_test,
                    fn.parameters = row.parameters
                MERGE (f)-[:CONTAINS]->(fn)
                """,
                {"rows": batch},
            )
        )

    for batch in _chunk(method_class_links):
        ops.append(
            (
                """
                UNWIND $rows AS row
                MATCH (c:Class {id: row.class_id}), (fn:Function {id: row.func_id})
                MERGE (c)-[:CONTAINS]->(fn)
                """,
                {"rows": batch},
            )
        )

    for batch in _chunk(import_rows):
        ops.append(
            (
                """
                UNWIND $rows AS row
                MATCH (f:File {id: row.file_id})
                MERGE (i:Import {id: row.id})
                SET i.repo_id = row.repo_id,
                    i.raw_statement = row.raw_statement,
                    i.module_name = row.module_name,
                    i.imported_names = row.imported_names,
                    i.file_path = row.file_path,
                    i.line = row.line,
                    i.is_relative = row.is_relative,
                    i.resolved_file_path = row.resolved_file_path
                MERGE (f)-[:CONTAINS]->(i)
                """,
                {"rows": batch},
            )
        )

    for batch in _chunk(list(module_rows_map.values())):
        ops.append(
            (
                """
                UNWIND $rows AS row
                MERGE (m:Module {id: row.id})
                SET m.repo_id = row.repo_id,
                    m.name = row.name,
                    m.source_type = row.source_type,
                    m.package_name = row.package_name
                """,
                {"rows": batch},
            )
        )

    for batch in _chunk(list(dep_rows_map.values())):
        ops.append(
            (
                """
                UNWIND $rows AS row
                MERGE (d:Dependency {id: row.id})
                SET d.repo_id = row.repo_id,
                    d.name = row.name,
                    d.kind = row.kind,
                    d.target_path = row.target_path
                """,
                {"rows": batch},
            )
        )

    for batch in _chunk(file_imports_file):
        ops.append(
            (
                """
                UNWIND $rows AS row
                MATCH (src:File {id: row.source_id}), (dst:File {id: row.target_id})
                MERGE (src)-[rel:IMPORTS {line: row.line}]->(dst)
                SET rel.statement = row.statement
                """,
                {"rows": batch},
            )
        )

    for batch in _chunk(file_imports_module):
        ops.append(
            (
                """
                UNWIND $rows AS row
                MATCH (src:File {id: row.source_id}), (m:Module {id: row.module_id})
                MERGE (src)-[:IMPORTS {line: row.line}]->(m)
                """,
                {"rows": batch},
            )
        )

    for batch in _chunk(import_depends_file):
        ops.append(
            (
                """
                UNWIND $rows AS row
                MATCH (i:Import {id: row.import_id}), (f:File {id: row.target_id})
                MERGE (i)-[:DEPENDS_ON]->(f)
                """,
                {"rows": batch},
            )
        )

    for batch in _chunk(import_depends_module):
        ops.append(
            (
                """
                UNWIND $rows AS row
                MATCH (i:Import {id: row.import_id}), (m:Module {id: row.module_id})
                MERGE (i)-[:DEPENDS_ON]->(m)
                """,
                {"rows": batch},
            )
        )

    for batch in _chunk(list(file_depends_file.values())):
        ops.append(
            (
                """
                UNWIND $rows AS row
                MATCH (src:File {id: row.source_id}), (dst:File {id: row.target_id})
                MERGE (src)-[:DEPENDS_ON {kind: row.kind}]->(dst)
                """,
                {"rows": batch},
            )
        )

    for batch in _chunk(list(file_depends_dep.values())):
        ops.append(
            (
                """
                UNWIND $rows AS row
                MATCH (src:File {id: row.source_id}), (d:Dependency {id: row.dep_id})
                MERGE (src)-[:DEPENDS_ON {kind: row.kind}]->(d)
                """,
                {"rows": batch},
            )
        )

    call_rows = [
        {
            "caller_id": c.caller_id,
            "callee_id": c.callee_id,
            "file_path": c.file_path,
            "line": c.line,
        }
        for c in analysis.resolved_calls
    ]
    for batch in _chunk(call_rows):
        ops.append(
            (
                """
                UNWIND $rows AS row
                MATCH (caller:Function {id: row.caller_id}), (callee:Function {id: row.callee_id})
                MERGE (caller)-[:CALLS {file_path: row.file_path, line: row.line}]->(callee)
                """,
                {"rows": batch},
            )
        )

    inst_fn_rows = [
        {
            "caller_id": ie.caller_id,
            "class_id": ie.class_id,
            "file_path": ie.file_path,
            "line": ie.line,
        }
        for ie in analysis.resolved_instantiations
        if ie.caller_label == "Function"
    ]
    for batch in _chunk(inst_fn_rows):
        ops.append(
            (
                """
                UNWIND $rows AS row
                MATCH (caller:Function {id: row.caller_id}), (cls:Class {id: row.class_id})
                MERGE (caller)-[:INSTANTIATES {file_path: row.file_path, line: row.line}]->(cls)
                """,
                {"rows": batch},
            )
        )

    inst_file_rows = [
        {
            "caller_id": ie.caller_id,
            "class_id": ie.class_id,
            "file_path": ie.file_path,
            "line": ie.line,
        }
        for ie in analysis.resolved_instantiations
        if ie.caller_label == "File"
    ]
    for batch in _chunk(inst_file_rows):
        ops.append(
            (
                """
                UNWIND $rows AS row
                MATCH (caller:File {id: row.caller_id}), (cls:Class {id: row.class_id})
                MERGE (caller)-[:INSTANTIATES {file_path: row.file_path, line: row.line}]->(cls)
                """,
                {"rows": batch},
            )
        )

    for batch in _chunk(test_rows):
        ops.append(
            (
                """
                MATCH (r:Repository {id: $repo_id})
                UNWIND $rows AS row
                MATCH (f:File {id: row.file_id})
                MERGE (t:Test {id: row.id})
                SET t.repo_id = row.repo_id,
                    t.name = row.name,
                    t.kind = row.kind,
                    t.file_path = row.file_path,
                    t.start_line = row.start_line,
                    t.end_line = row.end_line,
                    t.framework = row.framework
                MERGE (r)-[:CONTAINS]->(t)
                MERGE (f)-[:CONTAINS]->(t)
                """,
                {"repo_id": repo_id, "rows": batch},
            )
        )

    test_edge_rows = [
        {
            "test_id": te.test_id,
            "target_id": te.target_id,
            "reason": te.reason,
        }
        for te in analysis.resolved_tests
    ]
    for batch in _chunk(test_edge_rows):
        ops.append(
            (
                """
                UNWIND $rows AS row
                MATCH (t:Test {id: row.test_id}), (target {id: row.target_id})
                MERGE (t)-[:TESTS {reason: row.reason}]->(target)
                """,
                {"rows": batch},
            )
        )

    # Final query in transaction: compute & cache repository counts directly via Cypher
    ops.append(
        (
            """
            MATCH (r:Repository {id: $repo_id})
            OPTIONAL MATCH (r)-[:CONTAINS]->(f:File)
            WITH r, count(DISTINCT f) AS file_count
            OPTIONAL MATCH (c:Class {repo_id: $repo_id})
            WITH r, file_count, count(DISTINCT c) AS class_count
            OPTIONAL MATCH (fn:Function {repo_id: $repo_id})
            WITH r, file_count, class_count, count(DISTINCT fn) AS function_count
            OPTIONAL MATCH (t:Test {repo_id: $repo_id})
            WITH r, file_count, class_count, function_count, count(DISTINCT t) AS test_count
            OPTIONAL MATCH (src:File {repo_id: $repo_id})-[dep:IMPORTS|DEPENDS_ON]->()
            WITH r, file_count, class_count, function_count, test_count, count(dep) AS dependency_count
            OPTIONAL MATCH (n {repo_id: $repo_id})-[rel]->()
            WITH r, file_count, class_count, function_count, test_count, dependency_count, count(rel) AS edge_count
            SET r.file_count = file_count,
                r.class_count = class_count,
                r.function_count = function_count,
                r.symbol_count = class_count + function_count,
                r.dependency_count = dependency_count,
                r.test_count = test_count,
                r.edge_count = edge_count
            RETURN r
            """,
            {"repo_id": repo_id},
        )
    )

    batch_results = db.run_write_batch(ops)
    stats_records = batch_results[-1]
    r_props = extract_node_props(stats_records[0]["r"])
    return record_to_repository_summary(r_props)


# Backward-compatible alias
persist_analysis_to_neo4j = persist_analysis_to_graph


def record_to_repository_summary(r_props: dict[str, Any]) -> RepositorySummary:
    """Convert a Repository node property map into RepositorySummary."""
    try:
        languages = json.loads(r_props.get("languages_json") or "{}")
    except json.JSONDecodeError:
        languages = {}
    try:
        warnings = json.loads(r_props.get("warnings_json") or "[]")
    except json.JSONDecodeError:
        warnings = []

    return RepositorySummary(
        id=r_props["id"],
        name=r_props.get("name", ""),
        owner=r_props.get("owner", ""),
        url=r_props.get("url", ""),
        branch=r_props.get("branch", "main"),
        status=r_props.get("status", "completed"),
        is_sample=bool(r_props.get("is_sample", False)),
        analyzed_at=r_props.get("analyzed_at", ""),
        file_count=int(r_props.get("file_count", 0)),
        class_count=int(r_props.get("class_count", 0)),
        function_count=int(r_props.get("function_count", 0)),
        symbol_count=int(r_props.get("symbol_count", 0)),
        dependency_count=int(r_props.get("dependency_count", 0)),
        test_count=int(r_props.get("test_count", 0)),
        edge_count=int(r_props.get("edge_count", 0)),
        languages=languages,
        unsupported_files=int(r_props.get("unsupported_files", 0)),
        parse_errors=int(r_props.get("parse_errors", 0)),
        warnings=warnings,
    )
