# Implementation Notes

## Current Architecture

### Backend (FastAPI + Supabase)
- `POST /api/v1/projects/` - Create project (no auto-trigger)
- `POST /api/v1/ingestion/github` - Manual GitHub ingestion (background task)
- `POST /api/v1/ingestion/documents` - Manual document ingestion (background task)
- `POST /api/v1/summarization/generate` - Manual summarization (uses Ollama)
- `POST /api/v1/infographics/generate` - Manual infographic generation (uses Gemini)
- `POST /api/v1/mindmap/generate` - Manual mindmap generation (uses Gemini)
- `GET /api/v1/jobs/{project_id}` - List jobs for project

### Key Services
- `github_embeddings.process_github_repo(project_id, repo_url)` - Ingests GitHub repo
- `document_embeddings.process_documents_for_project(project_id, document_ids)` - Ingests documents
- `summarization.summarize_embeddings(project_id)` - Generates summary from embeddings
- `generate_infographics.generate_infographic(project_id)` - Generates infographic
- `mindmap.generate_mindmap(query, project_id)` - Generates mindmap

### Database Tables (Supabase, schema "RoleReady")
- `project` - id, title, description, organization_id, github_link, jira_link, confluence_link, created_at, updated_at
- `document` - id, project_id, filename, content, chunk_index, metadata, processed
- `embedding` - id, vectors, chunk_index, metadata, project_id, document_id, source, content
- `project_summary` - project_id, content, status
- `project_infographic` - id, project_id, image_url, is_processed
- `job` - id, project_id, user_id, job_type, status, error_message

### Frontend (Angular)
- ProjectService: Currently uses Supabase direct (not backend API)
- ProjectFacade: State management with signals
- ApiClient: HTTP client with auth headers for backend API calls
- Pages: ProjectsPage, ProjectDetailPage, ProjectSettingsPage, ProjectGeneratePage

## Changes Needed

### Backend Changes
1. Add `status` field to project schema and DB operations
2. Create `ProjectPipelineService` that orchestrates:
   - Create Project → status: "created"
   - Auto-trigger Data Ingestion → status: "ingesting"
   - On ingestion complete → status: "ingestion_completed"
   - Auto-trigger AI services → status: "generating_assets"
   - On all AI complete → status: "completed"
   - On failure → status: "failed"
3. Modify `POST /projects` to trigger pipeline in background
4. All services coordinate via `project_id`

### Frontend Changes
1. Rewrite ProjectService to use backend API (GET/POST/PUT/DELETE) instead of Supabase direct
2. Add `status` to Project type
3. Update ProjectFacade with delete capability
4. Update ProjectsPage create form (add repo link, documents)
5. Update ProjectDetailPage to show status and generated content
6. Update ProjectSettingsPage for edit
7. Add delete functionality
