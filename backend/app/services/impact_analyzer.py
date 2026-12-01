"""Cypher-based Change Impact Analysis and Test Recommendation engine via GraphStore."""

from __future__ import annotations

import re
from typing import Any

from app.db.graph_store import (
    GraphStore,
    extract_node_labels,
    extract_node_props,
    get_graph_store,
)
from app.models.schemas import (
    ComponentOption,
    DependencyPathItem,
    ImpactAnalysisResponse,
    ImpactedItem,
    TestRecommendationItem,
    UntestedComponentItem,
)


def _node_label(labels: list[str]) -> str:
    for preferred in ("Function", "Class", "File", "Test", "Module", "Dependency"):
        if preferred in labels:
            return preferred
    return labels[0] if labels else "Node"


def _format_path_node(node: Any) -> dict[str, Any]:
    props = extract_node_props(node)
    labels = extract_node_labels(node)
    ntype = _node_label(labels)
    name = (
        props.get("path")
        if ntype == "File"
        else (
            f"{props['class_name']}.{props['name']}"
            if props.get("class_name")
            else props.get("name") or props.get("path") or props["id"]
        )
    )
    return {
        "id": props["id"],
        "node_type": ntype,
        "name": name,
        "file_path": props.get("path") or props.get("file_path") or "",
        "start_line": props.get("start_line"),
    }


def _compute_risk_level(
    direct_count: int,
    indirect_count: int,
    untested_count: int,
    proposed_change: str,
) -> tuple[str, str]:
    total = direct_count + indirect_count
    text = proposed_change.lower()
    breaking_keywords = (
        "remove",
        "delete",
        "rename",
        "signature",
        "schema",
        "return type",
        "breaking",
        "drop",
        "auth",
        "payment",
        "tax",
        "security",
    )
    matched_cues = [kw for kw in breaking_keywords if kw in text]
    has_breaking_cue = len(matched_cues) > 0

    if total >= 8 or (direct_count >= 4 and untested_count >= 3) or (has_breaking_cue and total >= 4):
        level = "critical"
    elif total >= 4 or (direct_count >= 2 and untested_count >= 2) or (has_breaking_cue and total >= 2):
        level = "high"
    elif total >= 1 or untested_count >= 1:
        level = "medium"
    else:
        level = "low"

    cue_note = (
        f" and change description cues ({', '.join(matched_cues[:3])})"
        if matched_cues
        else ""
    )
    explanation = (
        f"Heuristic {level.upper()} estimate derived from {direct_count} direct and "
        f"{indirect_count} indirect graph dependents, {untested_count} untested affected component(s)"
        f"{cue_note}. This indicates blast-radius exposure, not a guaranteed runtime failure."
    )
    return level, explanation


def analyze_change_impact(
    repo_id: str,
    component_id: str,
    proposed_change: str,
    max_depth: int = 4,
    client: GraphStore | None = None,
    include_ai_assessment: bool = True,
) -> ImpactAnalysisResponse | None:
    """Traverse the Relate/Neo4j graph from a target component to determine direct, indirect, and test impacts."""
    db = client or get_graph_store()
    safe_depth = max(1, min(6, max_depth))
    engine_label = "Relate by Neo4j" if getattr(db, "backend_name", "relate") == "relate" else "Neo4j"

    target_rows = db.run_read(
        """
        MATCH (t {id: $component_id, repo_id: $repo_id})
        WHERE t:File OR t:Class OR t:Function
        OPTIONAL MATCH (parentFile:File {repo_id: $repo_id})-[:CONTAINS*1..2]->(t)
        OPTIONAL MATCH (r:Repository {id: $repo_id})
        RETURN t, labels(t) AS labels, parentFile.id AS parent_file_id, parentFile.path AS parent_file_path,
               r.local_path AS repo_local_path
        LIMIT 1
        """,
        {"component_id": component_id, "repo_id": repo_id},
    )
    if not target_rows:
        return None

    repo_local_path = target_rows[0].get("repo_local_path")

    t_props = extract_node_props(target_rows[0]["t"])
    t_labels = target_rows[0]["labels"]
    t_type = _node_label(t_labels)
    parent_file_id = target_rows[0].get("parent_file_id")
    parent_file_path = (
        target_rows[0].get("parent_file_path")
        or t_props.get("path")
        or t_props.get("file_path")
        or ""
    )

    target_option = ComponentOption(
        id=t_props["id"],
        node_type=t_type,  # type: ignore[arg-type]
        label=(
            t_props.get("path", t_props["name"])
            if t_type == "File"
            else (
                f"{t_props['class_name']}.{t_props['name']}"
                if t_props.get("class_name")
                else t_props["name"]
            )
        ),
        qualified_name=t_props.get("qualified_name") or t_props.get("path") or t_props["name"],
        file_path=parent_file_path,
        start_line=t_props.get("start_line"),
        end_line=t_props.get("end_line"),
        language=t_props.get("language"),
    )

    seed_ids = [component_id]
    if t_type in ("Class", "Function") and parent_file_id:
        seed_ids.append(parent_file_id)

    impact_rows = db.run_read(
        f"""
        MATCH (seed)
        WHERE seed.id IN $seed_ids AND seed.repo_id = $repo_id
        MATCH path = (affected)-[rels:IMPORTS|CALLS|DEPENDS_ON|INSTANTIATES*1..{safe_depth}]->(seed)
        WHERE affected.repo_id = $repo_id
          AND (affected:File OR affected:Class OR affected:Function)
          AND affected.id <> $component_id
          AND NOT affected.id IN $seed_ids
          AND coalesce(affected.is_test, false) = false
        WITH affected, labels(affected) AS lbls, path,
             length(path) AS hops,
             [r IN relationships(path) | type(r)] AS rel_types,
             nodes(path) AS path_nodes
        ORDER BY hops ASC
        WITH affected, lbls,
             collect({{hops: hops, rel_types: rel_types, path_nodes: path_nodes}})[0] AS best
        RETURN affected, lbls, best.hops AS hops, best.rel_types AS rel_types, best.path_nodes AS path_nodes
        ORDER BY hops ASC, coalesce(affected.file_path, affected.path, affected.name) ASC
        LIMIT 120
        """,
        {"seed_ids": seed_ids, "repo_id": repo_id, "component_id": component_id},
    )

    direct_impacts: list[ImpactedItem] = []
    indirect_impacts: list[ImpactedItem] = []
    dependency_paths: list[DependencyPathItem] = []
    seen_impact_ids: set[str] = set()

    if t_type in ("Class", "Function") and parent_file_id and parent_file_id != component_id:
        seen_impact_ids.add(parent_file_id)
        direct_impacts.append(
            ImpactedItem(
                id=parent_file_id,
                name=parent_file_path,
                node_type="File",
                file_path=parent_file_path,
                start_line=1,
                hop_distance=1,
                impact_kind="direct",
                confidence="confirmed_graph",
                relationship_chain=["CONTAINS"],
                evidence_path=[
                    {"id": parent_file_id, "node_type": "File", "name": parent_file_path, "file_path": parent_file_path},
                    {"id": component_id, "node_type": t_type, "name": target_option.label, "file_path": parent_file_path},
                ],
                reason=f"Enclosing module {parent_file_path} defines and exports {target_option.label}.",
            )
        )

    for row in impact_rows:
        props = extract_node_props(row["affected"])
        aid = props["id"]
        if aid in seen_impact_ids:
            continue
        seen_impact_ids.add(aid)

        ntype = _node_label(row["lbls"])
        hops = int(row["hops"])
        rel_types = list(row["rel_types"])
        p_nodes = [_format_path_node(n) for n in row["path_nodes"]]

        display_name = (
            props.get("path", props["name"])
            if ntype == "File"
            else (
                f"{props['class_name']}.{props['name']}"
                if props.get("class_name")
                else props["name"]
            )
        )
        fpath = props.get("path") or props.get("file_path") or ""
        impact_kind = "direct" if hops == 1 else "indirect"

        chain_str = " -> ".join(rel_types)
        reason = (
            f"Confirmed {hops}-hop {engine_label} dependency ({chain_str}) reaching {target_option.label}."
        )

        item = ImpactedItem(
            id=aid,
            name=display_name,
            node_type=ntype,
            file_path=fpath,
            start_line=props.get("start_line"),
            hop_distance=hops,
            impact_kind=impact_kind,  # type: ignore[arg-type]
            confidence="confirmed_graph",
            relationship_chain=rel_types,
            evidence_path=p_nodes,
            reason=reason,
        )
        if impact_kind == "direct":
            direct_impacts.append(item)
        else:
            indirect_impacts.append(item)

        dependency_paths.append(
            DependencyPathItem(
                nodes=p_nodes,
                relationships=rel_types,
                hop_count=hops,
            )
        )

    if t_type == "File":
        contained_rows = db.run_read(
            """
            MATCH (f:File {id: $component_id, repo_id: $repo_id})-[:CONTAINS]->(sym)
            WHERE sym:Class OR sym:Function
            RETURN sym, labels(sym) AS lbls
            ORDER BY coalesce(sym.start_line, 0) ASC
            LIMIT 40
            """,
            {"component_id": component_id, "repo_id": repo_id},
        )
        for row in contained_rows:
            props = extract_node_props(row["sym"])
            sid = props["id"]
            if sid in seen_impact_ids:
                continue
            seen_impact_ids.add(sid)
            ntype = _node_label(row["lbls"])
            sname = (
                f"{props['class_name']}.{props['name']}"
                if props.get("class_name")
                else props["name"]
            )
            direct_impacts.append(
                ImpactedItem(
                    id=sid,
                    name=sname,
                    node_type=ntype,
                    file_path=props.get("file_path", parent_file_path),
                    start_line=props.get("start_line"),
                    hop_distance=1,
                    impact_kind="direct",
                    confidence="confirmed_graph",
                    relationship_chain=["CONTAINS"],
                    evidence_path=[
                        {"id": component_id, "node_type": "File", "name": parent_file_path, "file_path": parent_file_path},
                        {"id": sid, "node_type": ntype, "name": sname, "file_path": props.get("file_path", parent_file_path)},
                    ],
                    reason=f"Defined inside modified file {parent_file_path}.",
                )
            )

    affected_ids_all = [
        component_id,
        *seed_ids,
        *[i.id for i in direct_impacts],
        *[i.id for i in indirect_impacts],
    ]
    test_rows = db.run_read(
        """
        MATCH (t:Test {repo_id: $repo_id})-[rel:TESTS]->(target)
        WHERE target.id IN $affected_ids
        RETURN DISTINCT t, target.id AS target_id,
               coalesce(target.path, target.name, target.id) AS target_name,
               rel.reason AS reason
        UNION
        MATCH (tf:File {repo_id: $repo_id, is_test: true})-[imp:IMPORTS|DEPENDS_ON*1..2]->(target)
        WHERE target.id IN $affected_ids
        MATCH (tf)-[:CONTAINS]->(t:Test {repo_id: $repo_id})
        RETURN DISTINCT t, target.id AS target_id,
               coalesce(target.path, target.name, target.id) AS target_name,
               'Test file transitively imports/depends on ' + coalesce(target.path, target.name) AS reason
        """,
        {"repo_id": repo_id, "affected_ids": affected_ids_all},
    )

    existing_tests: list[TestRecommendationItem] = []
    seen_test_keys: set[str] = set()

    for row in test_rows:
        t_node = extract_node_props(row["t"])
        tid = t_node["id"]
        if tid in seen_test_keys:
            continue
        seen_test_keys.add(tid)
        existing_tests.append(
            TestRecommendationItem(
                id=tid,
                name=t_node["name"],
                file_path=t_node["file_path"],
                kind="existing_test",
                framework=t_node.get("framework"),
                confidence="confirmed_graph",
                target_component=row["target_name"],
                reason=row["reason"] or f"Linked via {engine_label} TESTS/IMPORTS traversal",
                path_summary=f"{t_node['file_path']} -> {row['target_name']}",
            )
        )

    all_check_items = [
        ImpactedItem(
            id=component_id,
            name=target_option.label,
            node_type=t_type,
            file_path=parent_file_path,
            start_line=target_option.start_line,
            hop_distance=0,
            impact_kind="direct",
            confidence="confirmed_graph",
            reason="Target component",
        ),
        *direct_impacts,
        *indirect_impacts,
    ]
    check_ids = [c.id for c in all_check_items]
    cov_rows = db.run_read(
        """
        MATCH (target {repo_id: $repo_id})
        WHERE target.id IN $check_ids
        OPTIONAL MATCH (t1:Test {repo_id: $repo_id})-[:TESTS]->(target)
        OPTIONAL MATCH (f:File {repo_id: $repo_id})-[:CONTAINS*1..2]->(target)
        OPTIONAL MATCH (t2:Test {repo_id: $repo_id})-[:TESTS]->(f)
        OPTIONAL MATCH (tf:File {repo_id: $repo_id, is_test: true})-[:IMPORTS]->(f)
        RETURN target.id AS id,
               count(DISTINCT t1) + count(DISTINCT t2) + count(DISTINCT tf) AS test_links
        """,
        {"repo_id": repo_id, "check_ids": check_ids},
    )
    coverage_map = {r["id"]: int(r["test_links"]) for r in cov_rows}

    untested_components: list[UntestedComponentItem] = []
    suggested_tests: list[TestRecommendationItem] = []

    for item in all_check_items:
        if coverage_map.get(item.id, 0) == 0:
            untested_components.append(
                UntestedComponentItem(
                    id=item.id,
                    name=item.name,
                    node_type=item.node_type,
                    file_path=item.file_path,
                    impact_kind=item.impact_kind,
                    reason=f"No incoming :TESTS edges or importing test files detected in {engine_label}.",
                )
            )
            if len(suggested_tests) < 6:
                suggested_tests.append(
                    _build_heuristic_test_suggestion(item, target_option, proposed_change)
                )

    if not suggested_tests:
        suggested_tests.append(
            _build_heuristic_test_suggestion(all_check_items[0], target_option, proposed_change)
        )

    risk_level, risk_explanation = _compute_risk_level(
        direct_count=len(direct_impacts),
        indirect_count=len(indirect_impacts),
        untested_count=len(untested_components),
        proposed_change=proposed_change,
    )

    summary = (
        f"Modifying {target_option.node_type} '{target_option.label}' affects "
        f"{len(direct_impacts)} direct and {len(indirect_impacts)} indirect components across the {engine_label} dependency graph. "
        f"Found {len(existing_tests)} confirmed test(s) and {len(untested_components)} affected component(s) without identifiable test coverage."
    )

    report = ImpactAnalysisResponse(
        repo_id=repo_id,
        target_component=target_option,
        proposed_change=proposed_change,
        risk_level=risk_level,  # type: ignore[arg-type]
        risk_explanation=risk_explanation,
        summary=summary,
        confirmed_notice=(
            f"Confirmed impacts and existing tests are derived deterministically from {engine_label} Cypher "
            "traversal across CONTAINS, IMPORTS, CALLS, DEPENDS_ON, and TESTS relationships."
        ),
        estimate_notice=(
            "Risk level and suggested tests are heuristic/analytical estimates based on graph topology "
            "and your proposed change description."
        ),
        metrics={
            "direct_affected": len(direct_impacts),
            "indirect_affected": len(indirect_impacts),
            "existing_tests": len(existing_tests),
            "suggested_tests": len(suggested_tests),
            "untested_components": len(untested_components),
            "dependency_paths": len(dependency_paths),
        },
        direct_impacts=direct_impacts,
        indirect_impacts=indirect_impacts,
        existing_tests=existing_tests,
        suggested_tests=suggested_tests,
        untested_components=untested_components,
        dependency_paths=dependency_paths[:30],
        ai_change_assessment=None,
        ai_assessment=None,
    )

    if include_ai_assessment:
        from app.services.ai_investigator import generate_ai_change_assessment

        assessment = generate_ai_change_assessment(
            report,
            repo_local_path=repo_local_path,
            engine_label=engine_label,
        )
        report.ai_assessment = assessment
        report.ai_change_assessment = assessment.summary

    return report


def _build_heuristic_test_suggestion(
    item: ImpactedItem,
    target: ComponentOption,
    proposed_change: str,
) -> TestRecommendationItem:
    clean_name = re.sub(r"[^a-zA-Z0-9_]+", "_", item.name).strip("_").lower()
    is_ts = item.file_path.endswith((".ts", ".tsx", ".js", ".jsx"))
    if is_ts:
        test_file = re.sub(r"\.(tsx?|jsx?)$", ".test.\\1", item.file_path)
        suggested_name = f"describe('{item.name}', () => it('handles updated {target.label} contract'))"
        framework = "vitest/jest"
    else:
        base = item.file_path.rsplit("/", 1)[-1].replace(".py", "")
        test_file = f"tests/test_{base}.py"
        suggested_name = f"test_{clean_name}_impact_after_{re.sub(r'[^a-z0-9_]+', '_', target.label.lower()).strip('_')}_change"
        framework = "pytest"

    return TestRecommendationItem(
        id=None,
        name=suggested_name[:120],
        file_path=test_file,
        kind="suggested_test",
        framework=framework,
        confidence="heuristic_estimate",
        target_component=item.name,
        reason=(
            f"Recommended because '{item.name}' is a {item.impact_kind} dependent of '{target.label}' "
            f"with no confirmed test coverage for change: \"{proposed_change[:90]}\"."
        ),
    )
