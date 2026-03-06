# Role-Ready

Monorepo for Role-Ready application.

## Structure

- **frontend/**: Angular application (Nx workspace)
- **backend/**: FastAPI application
- **frontend/supabase/**: Database migrations

---

## Prerequisites

| Tool | Version | Notes |
|------|---------|-------|
| Python | 3.12+ | Backend runtime |
| Node.js | 20+ | Frontend runtime |
| npm | 10+ | Frontend package manager |
| [Ollama](https://ollama.com/) | latest | Local embedding model for data ingestion |
| Git | latest | |

### Ollama setup

Ollama is required for generating text embeddings during data ingestion (GitHub repo / document processing).

```bash
# Install Ollama (macOS)
brew install ollama

# Start Ollama server (keep running in a separate terminal)
ollama serve

# Pull the embedding model used by this project
ollama pull nomic-embed-text
```

> Ollama must be running (`ollama serve`) whenever you use the ingestion endpoints.

---

## Backend Setup

### 1. Create virtual environment

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure environment variables

Create `backend/.env`:

```env
# Supabase (required)
SUPABASE_URL=https://ueqlcznphzyeyzieqhpj.supabase.co
SUPABASE_PUBLISHABLE_KEY=<publishable-key>
SUPABASE_SECRET_KEY=<secret-key>

# Gemini (required for infographic generation)
GEMINI_API_KEY=<your-gemini-api-key>

# CORS (optional, defaults to http://localhost:4200)
CORS_ORIGINS=http://localhost:4200
```

**Where to get the keys:**
- **SUPABASE_PUBLISHABLE_KEY**: Supabase Dashboard > Project Settings > API Keys > Publishable key (`sb_publishable_...`)
- **SUPABASE_SECRET_KEY**: Supabase Dashboard > Project Settings > API Keys > Secret key (`sb_secret_...`)
- **GEMINI_API_KEY**: [Google AI Studio](https://aistudio.google.com/apikey)
- If you don't have access to these, ask **Saiom** or **Ryuya** on Discord.

### 3. Start the server

```bash
uvicorn app.main:app --reload
```

### 4. Verify

```bash
# Health check (no auth required)
curl http://localhost:8000/health

# All /api/v1/* endpoints require a Bearer token
```

---

## Frontend Setup

```bash
cd frontend
npm install
npx ng serve
```

The app will be available at `http://localhost:4200`.

---

## API Overview

| Route | Auth | Description |
|-------|------|-------------|
| `GET /health` | No | Health check |
| `POST /api/v1/projects/` | Yes | Create project + trigger pipeline |
| `GET /api/v1/projects/` | Yes | List projects for organization |
| `GET /api/v1/projects/{project_id}` | Yes | Get single project |
| `PUT /api/v1/projects/{project_id}` | Yes | Update project |
| `DELETE /api/v1/projects/{project_id}` | Yes | Delete project |
| `POST /api/v1/projects/{project_id}/documents` | Yes | Upload single document |
| `POST /api/v1/projects/{project_id}/documents/bulk` | Yes | Upload multiple documents |
| `GET /api/v1/projects/{project_id}/documents` | Yes | List documents for project |
| `POST /api/v1/ingestion/github` | Yes | Trigger GitHub repo ingestion |
| `POST /api/v1/ingestion/documents` | Yes | Trigger Document ingestion |
| `POST /api/v1/ingestion/jira` | Yes | Trigger Jira ingestion |
| `POST /api/v1/ingestion/confluence` | Yes | Trigger Confluence ingestion |
| `GET /api/v1/infographics/{project_id}` | Yes | Get infographic for project |
| `POST /api/v1/infographics/generate` | Yes | Generate infographic (admin) |
| `GET /api/v1/jobs/{project_id}` | Yes | List jobs for project |
| `GET /api/v1/mindmap/{project_id}` | Yes | Get mindmap for project |
| `POST /api/v1/mindmap/generate` | Yes | Generate mindmap (admin) |
| `GET /api/v1/prompts/defaults` | Yes | Get default prompts |
| `GET /api/v1/prompts/{project_id}` | Yes | Get prompts for project |
| `PUT /api/v1/prompts/` | Yes | Create or update prompt (admin) |
| `DELETE /api/v1/prompts/{project_id}/{prompt_type}` | Yes | Delete prompt override (admin) |
| `POST /api/v1/summarization/generate` | Yes | Generate project summary from embeddings |
| `GET /api/v1/summarization/{project_id}` | Yes | Retrieve existing project summary |
| `GET /api/v1/tts/{project_id}` | Yes | Get audio for project |
| `POST /api/v1/tts/generate` | Yes | Generate TTS audio (admin) |

All authenticated endpoints require: `Authorization: Bearer <supabase-access-token>`

---

## Branches

- **main**: Production branch. Deployable code only.
- **dev**: Development branch. Integration point for features.
- **feature/***: Feature branches. Created from `dev`, merged back into `dev`.

## Rules

1. **Never commit directly to `main`**.
2. Create feature branches from `dev`: `git checkout -b feature/my-feature dev`.
3. Open a Pull Request (PR) to merge `feature/my-feature` into `dev`.
4. Once `dev` is stable and ready for release, merge `dev` into `main`.

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| `SUPABASE_URL` / `SUPABASE_PUBLISHABLE_KEY` validation error on startup | Make sure `backend/.env` exists and all required vars are set |
| Embedding fails: "Is the Ollama model running?" | Run `ollama serve` in another terminal, then `ollama pull nomic-embed-text` |
| `ModuleNotFoundError: pydantic_settings` | Run `pip install -r requirements.txt` (pydantic-settings was added recently) |
| CORS errors in browser | Check `CORS_ORIGINS` in `.env` matches your frontend URL |

---

## Questions?

Reach out to **Saiom** or **Ryuya** on Discord.
