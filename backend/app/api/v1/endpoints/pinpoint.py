from fastapi import APIRouter

from app.core.auth import CurrentUser, authorize_project_admin
from app.schemas.pinpoint import PinpointGenerateRequest, PinpointGenerationResponse, PinpointQuestionResponse
from app.services.content_generation.pinpoint_service import generate_and_save_pinpoint_questions

router = APIRouter()


@router.post("/generate", response_model=PinpointGenerationResponse)
async def generate_pinpoint_questions(request: PinpointGenerateRequest, user: CurrentUser):
    project_id = str(request.project_id)
    await authorize_project_admin(user, project_id)

    saved_rows = generate_and_save_pinpoint_questions(
        project_id=project_id,
        question_count=request.question_count,
    )

    return PinpointGenerationResponse(
        project_id=project_id,
        question_count=len(saved_rows),
        questions=[PinpointQuestionResponse(**row) for row in saved_rows],
    )
