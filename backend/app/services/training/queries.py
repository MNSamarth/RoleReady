from collections import defaultdict
from typing import Any


def build_training_summaries(
    client: Any,
    trainings: list[dict[str, Any]],
    viewer_user_id: str,
) -> list[dict[str, Any]]:
    if not trainings:
        return []

    training_ids = [training["id"] for training in trainings]
    modules = _fetch_modules(client, training_ids)
    assignments = _fetch_assignments(client, training_ids)
    assignment_ids = [assignment["id"] for assignment in assignments]
    progress_rows = _fetch_progress_rows(client, assignment_ids)

    assignment_progress_by_id = compute_assignment_progresses(
        modules=modules,
        assignments=assignments,
        progress_rows=progress_rows,
    )
    modules_by_training_id = group_rows_by_key(modules, "training_id")
    assignments_by_training_id = group_rows_by_key(assignments, "training_id")

    summaries: list[dict[str, Any]] = []
    for training in trainings:
        training_id = training["id"]
        training_assignments = assignments_by_training_id.get(training_id, [])
        viewer_assignment = next(
            (
                assignment
                for assignment in training_assignments
                if assignment["user_id"] == viewer_user_id
            ),
            None,
        )
        assignment_progress_values = [
            assignment_progress_by_id[assignment["id"]]
            for assignment in training_assignments
        ]

        summaries.append(
            {
                **training,
                "module_count": len(modules_by_training_id.get(training_id, [])),
                "assignment_count": len(training_assignments),
                "average_progress_pct": average_percent(assignment_progress_values),
                "viewer_assignment_id": viewer_assignment["id"] if viewer_assignment else None,
                "viewer_assignment_status": viewer_assignment["status"] if viewer_assignment else None,
                "viewer_progress_pct": (
                    assignment_progress_by_id.get(viewer_assignment["id"])
                    if viewer_assignment
                    else None
                ),
            }
        )

    return summaries


def build_training_overview(
    client: Any,
    training: dict[str, Any],
    viewer_user_id: str,
    is_admin: bool,
) -> dict[str, Any]:
    training_id = training["id"]
    modules = _fetch_modules(client, [training_id])

    assignments = (
        _fetch_assignments(client, [training_id])
        if is_admin
        else []
    )
    viewer_assignment = next(
        (
            assignment
            for assignment in assignments
            if assignment["user_id"] == viewer_user_id
        ),
        None,
    )

    if viewer_assignment is None:
        viewer_response = (
            client.schema("RoleReady")
            .table("training_assignment")
            .select("*")
            .eq("training_id", training_id)
            .eq("user_id", viewer_user_id)
            .limit(1)
            .execute()
        )
        viewer_assignment = viewer_response.data[0] if viewer_response.data else None

    progress_assignment_ids = [
        assignment["id"] for assignment in assignments
    ]
    if viewer_assignment and viewer_assignment["id"] not in progress_assignment_ids:
        progress_assignment_ids.append(viewer_assignment["id"])

    progress_rows = _fetch_progress_rows(client, progress_assignment_ids)
    assignment_progress_by_id = compute_assignment_progresses(
        modules=modules,
        assignments=assignments + ([viewer_assignment] if viewer_assignment else []),
        progress_rows=progress_rows,
    )

    viewer_progress_rows = [
        row
        for row in progress_rows
        if viewer_assignment and row["assignment_id"] == viewer_assignment["id"]
    ]

    detailed_assignments = [
        {
            **assignment,
            "progress_pct": assignment_progress_by_id.get(assignment["id"], 0),
        }
        for assignment in assignments
    ]

    detailed_viewer_assignment = (
        {
            **viewer_assignment,
            "progress_pct": assignment_progress_by_id.get(viewer_assignment["id"], 0),
        }
        if viewer_assignment
        else None
    )

    return {
        "training": training,
        "modules": sorted(modules, key=lambda row: row["sort_order"]),
        "viewer_assignment": detailed_viewer_assignment,
        "viewer_progress": viewer_progress_rows,
        "assignments": detailed_assignments,
    }


def compute_assignment_progresses(
    *,
    modules: list[dict[str, Any]],
    assignments: list[dict[str, Any]],
    progress_rows: list[dict[str, Any]],
) -> dict[str, int]:
    required_module_ids_by_training_id: dict[str, set[str]] = defaultdict(set)
    module_count_by_training_id: dict[str, int] = defaultdict(int)

    for module in modules:
        training_id = module["training_id"]
        module_count_by_training_id[training_id] += 1
        if module["is_required"]:
            required_module_ids_by_training_id[training_id].add(module["id"])

    progress_rows_by_assignment_id = group_rows_by_key(progress_rows, "assignment_id")

    progress_by_assignment_id: dict[str, int] = {}
    for assignment in assignments:
        training_id = assignment["training_id"]
        required_module_ids = required_module_ids_by_training_id.get(training_id, set())
        total_module_count = module_count_by_training_id.get(training_id, 0)

        if not required_module_ids:
            progress_by_assignment_id[assignment["id"]] = 100 if total_module_count > 0 else 0
            continue

        completed_required_module_ids = {
            progress_row["module_id"]
            for progress_row in progress_rows_by_assignment_id.get(assignment["id"], [])
            if progress_row["status"] == "completed"
            and progress_row["module_id"] in required_module_ids
        }

        progress_by_assignment_id[assignment["id"]] = round(
            len(completed_required_module_ids) / len(required_module_ids) * 100
        )

    return progress_by_assignment_id


def average_percent(values: list[int]) -> int:
    if not values:
        return 0
    return round(sum(values) / len(values))


def group_rows_by_key(
    rows: list[dict[str, Any]],
    key: str,
) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[row[key]].append(row)
    return grouped


def _fetch_modules(client: Any, training_ids: list[str]) -> list[dict[str, Any]]:
    if not training_ids:
        return []

    response = (
        client.schema("RoleReady")
        .table("training_module")
        .select("*")
        .in_("training_id", training_ids)
        .order("sort_order")
        .execute()
    )
    return response.data or []


def _fetch_assignments(client: Any, training_ids: list[str]) -> list[dict[str, Any]]:
    if not training_ids:
        return []

    response = (
        client.schema("RoleReady")
        .table("training_assignment")
        .select("*")
        .in_("training_id", training_ids)
        .order("created_at", desc=True)
        .execute()
    )
    return response.data or []


def _fetch_progress_rows(client: Any, assignment_ids: list[str]) -> list[dict[str, Any]]:
    if not assignment_ids:
        return []

    response = (
        client.schema("RoleReady")
        .table("module_progress")
        .select("*")
        .in_("assignment_id", assignment_ids)
        .execute()
    )
    return response.data or []
