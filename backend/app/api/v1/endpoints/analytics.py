"""Manager analytics API endpoints.

Authorization rules:
- Dashboard: org admins only.
"""

from fastapi import APIRouter

from app.core.auth import OrganizationAdminAccess
from app.repositories.factory import (
    build_gamification_repository,
    build_training_repository,
)
from app.schemas.analytics import (
    LearnerAnalytics,
    ManagerDashboardResponse,
    TrainingAnalytics,
)
from app.services.training.queries import compute_assignment_progresses

router = APIRouter()


@router.get("/dashboard", response_model=ManagerDashboardResponse)
async def get_manager_dashboard(access: OrganizationAdminAccess):
    training_repo = build_training_repository()
    gamification_repo = build_gamification_repository()

    trainings = training_repo.list_trainings(
        project_id=None,
        organization_id=access.organization_id,
        limit=500,
        offset=0,
    )

    training_ids = [t["id"] for t in trainings]
    all_assignments = training_repo.list_assignments(training_ids) if training_ids else []
    all_modules = training_repo.list_modules(training_ids) if training_ids else []
    all_progress = (
        training_repo.list_progress([a["id"] for a in all_assignments])
        if all_assignments else []
    )

    # Compute real assignment progress
    progress_by_assignment = compute_assignment_progresses(
        modules=all_modules,
        assignments=all_assignments,
        progress_rows=all_progress,
    )

    # Build training stats with real averages
    training_stats: list[dict] = []
    for t in trainings:
        t_assignments = [a for a in all_assignments if a["training_id"] == t["id"]]
        started = sum(1 for a in t_assignments if a["status"] in ("in_progress", "completed"))
        completed = sum(1 for a in t_assignments if a["status"] == "completed")
        progress_values = [progress_by_assignment.get(a["id"], 0) for a in t_assignments]
        avg_pct = round(sum(progress_values) / len(progress_values)) if progress_values else 0

        training_stats.append({
            "training_id": t["id"],
            "title": t["title"],
            "total_assigned": len(t_assignments),
            "total_started": started,
            "total_completed": completed,
            "average_progress_pct": avg_pct,
            "average_completion_days": None,
        })

    # Unique learners
    unique_user_ids = list({a["user_id"] for a in all_assignments})
    total_learners = len(unique_user_ids)

    # Active learners
    active_user_ids = {a["user_id"] for a in all_assignments if a["status"] == "in_progress"}

    # Top performers from gamification profiles
    top_performers: list[dict] = []
    display_profiles = training_repo.list_profiles(unique_user_ids) if unique_user_ids else {}
    gam_profiles = gamification_repo.list_profiles(user_ids=unique_user_ids)
    for uid in unique_user_ids:
        gam_profile = gam_profiles.get(uid)
        display_profile = display_profiles.get(uid, {})

        total_xp = gam_profile.get("total_xp", 0) if gam_profile else 0
        quiz_score = gam_profile.get("quiz_total_score", 0) if gam_profile else 0
        quiz_max = gam_profile.get("quiz_total_max_score", 0) if gam_profile else 0
        quiz_acc = round(quiz_score / quiz_max * 100) if quiz_max > 0 else 0

        top_performers.append({
            "user_id": uid,
            "display_name": display_profile.get("display_name"),
            "avatar_url": display_profile.get("avatar_url"),
            "total_xp": total_xp,
            "level": gam_profile.get("level", 1) if gam_profile else 1,
            "streak_days": gam_profile.get("current_streak_days", 0) if gam_profile else 0,
            "trainings_completed": sum(
                1 for a in all_assignments
                if a["user_id"] == uid and a["status"] == "completed"
            ),
            "lessons_completed": gam_profile.get("total_lessons_completed", 0) if gam_profile else 0,
            "quiz_accuracy_pct": quiz_acc,
        })

    top_performers.sort(
        key=lambda performer: (
            performer["total_xp"],
            performer["lessons_completed"],
            performer["trainings_completed"],
        ),
        reverse=True,
    )

    # Overall average completion across all trainings
    all_avg_values = [s["average_progress_pct"] for s in training_stats if s["total_assigned"] > 0]
    avg_completion = round(sum(all_avg_values) / len(all_avg_values)) if all_avg_values else 0

    return ManagerDashboardResponse(
        organization_id=access.organization_id,
        total_learners=total_learners,
        active_learners_7d=len(active_user_ids),
        total_trainings=len(trainings),
        average_completion_pct=avg_completion,
        top_performers=[LearnerAnalytics(**p) for p in top_performers[:10]],
        training_stats=[TrainingAnalytics(**s) for s in training_stats],
        bottlenecks=[],
    )
