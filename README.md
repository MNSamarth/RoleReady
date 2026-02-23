# RoleReady

**AI-Powered Onboarding for the Modern Workforce**

RoleReady transforms company knowledge from GitHub repositories, Jira issues, Confluence pages, and internal documents into intelligent, interactive training content for new hires and employees. Built by team of 10 developers in USC CSCI 577A - Software Engineering (Spring 2026).

---

## 🎯 Project Overview

RoleReady is an intelligent onboarding platform that automatically converts organizational knowledge into structured training materials. Managers create training projects by linking data sources, and the system generates AI-powered content including summaries, mind maps, infographics, and video walkthroughs.

### Key Features

- **Automated Data Ingestion**: Extract knowledge from GitHub, Jira, Confluence, and documents
- **AI Content Generation**: Transform raw data into training materials using Google Gemini
- **Semantic Search**: Vector embeddings enable intelligent content retrieval
- **Role-Based Access**: Separate dashboards for Managers (creators) and Employees (learners)
- **Progress Tracking**: Monitor training completion and employee progress
- **Interactive Learning**: Video walkthroughs, mind maps, and infographics

---

## 🏗️ System Architecture

RoleReady is built on a four-layer architecture:

### Layer 1: Data Ingestion
Ingests raw company data from multiple sources and converts it into vector embeddings for semantic search:
- **GitHub**: Repository code, README files, documentation
- **Jira**: Issues, comments, descriptions (ADF to plaintext)
- **Confluence**: Pages, spaces (HTML to plaintext)
- **Documents**: PDF, DOCX, TXT files

### Layer 2: AI Processing
- **LangChain**: Orchestrates RAG (Retrieval-Augmented Generation) workflows
- **Vector Embeddings**: Ollama (local) or OpenAI for semantic search
- **LLMs**: Google Gemini for content generation (summaries, infographics, mind maps)

### Layer 3: Backend Services
- **FastAPI**: REST API with async support
- **Supabase**: PostgreSQL database with PGVector extension
- **Authentication**: JWT-based auth with organization-level access control
- **Job Tracking**: Background task monitoring for long-running operations

### Layer 4: Frontend
- **Angular 21**: Modern, reactive UI framework
- **Tailwind CSS**: Utility-first styling
- **Role-Specific Dashboards**: Employee (learning) and Manager (admin) views

---

## 🛠️ Tech Stack

| Category | Technologies |
|----------|-------------|
| **Frontend** | Angular 21, Tailwind CSS, TypeScript |
| **Backend** | FastAPI (Python 3.12+), Pydantic |
| **Database** | Supabase (PostgreSQL), PGVector extension |
| **AI/ML** | Google Gemini, Ollama, LangChain, OpenAI (optional) |
| **Data Sources** | GitHub API, Jira Cloud API, Confluence Cloud API |
| **Infrastructure** | Google Cloud Platform (GCP), Docker, GitHub Actions |
| **Libraries** | atlassian-python-api, html2text, langchain-text-splitters |

---

## 📋 Prerequisites

| Tool | Version | Purpose |
|------|---------|---------|
| Python | 3.12+ | Backend runtime |
| Node.js | 20+ | Frontend runtime |
| npm | 10+ | Frontend package manager |
| [Ollama](https://ollama.com/) | latest | Local embedding model (optional) |
| Git | latest | Version control |

---

## 🚀 Quick Start

### 1. Ollama Setup (Required for Data Ingestion)

Ollama provides local embeddings for data ingestion. Alternatively, you can use OpenAI embeddings.

**macOS/Linux:**
```bash
# Install Ollama
brew install ollama

# Start Ollama server (keep running in a separate terminal)
ollama serve

# Pull the embedding model
ollama pull nomic-embed-text
```

**Windows:**
```powershell
# Download and install from https://ollama.com/download
# Or use PowerShell (as Administrator):
irm https://ollama.com/install.ps1 | iex

# Pull the model
ollama pull nomic-embed-text
```

> **Note**: Ollama must be running (`ollama serve`) when using ingestion endpoints. Alternatively, set `OPENAI_API_KEY` in `.env` to use OpenAI embeddings.

---

### 2. Backend Setup

#### Step 1: Create Virtual Environment

```bash
cd backend
python3 -m venv venv

# Activate virtual environment
# macOS/Linux:
source venv/bin/activate
# Windows:
venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

#### Step 2: Configure Environment Variables

Create `backend/.env` with the following:

```env
# Database (Supabase) - REQUIRED
SUPABASE_URL=https://ueqlcznphzyeyzieqhpj.supabase.co
SUPABASE_PUBLISHABLE_KEY=<your-publishable-key>
SUPABASE_SECRET_KEY=<your-secret-key>

# AI Services - REQUIRED
GEMINI_API_KEY=<your-gemini-api-key>

# Embedding Model (choose one)
# Option 1: Use Ollama (local, free)
EMBEDDING_MODEL=nomic-embed-text

# Option 2: Use OpenAI (cloud, requires API key)
# OPENAI_API_KEY=<your-openai-api-key>

# CORS (optional, defaults to http://localhost:4200)
CORS_ORIGINS=http://localhost:4200

# Jira Configuration (optional, for Jira ingestion)
JIRA_URL=https://your-domain.atlassian.net
JIRA_EMAIL=your-email@example.com
JIRA_API_TOKEN=<your-jira-api-token>

# Confluence Configuration (optional, for Confluence ingestion)
CONFLUENCE_URL=https://your-domain.atlassian.net/wiki
CONFLUENCE_EMAIL=your-email@example.com
CONFLUENCE_API_TOKEN=<your-confluence-api-token>
```

**Where to get the keys:**
- **SUPABASE_PUBLISHABLE_KEY**: Supabase Dashboard → Project Settings → API → `anon public`
- **SUPABASE_SECRET_KEY**: Supabase Dashboard → Project Settings → API → `service_role`
- **GEMINI_API_KEY**: [Google AI Studio](https://aistudio.google.com/apikey)
- **JIRA/CONFLUENCE_API_TOKEN**: [Atlassian API Tokens](https://id.atlassian.com/manage-profile/security/api-tokens)
- If you don't have access to these, contact **Saiom** or **Ryuya** on Discord.

#### Step 3: Start the Backend Server

```bash
# From backend directory with venv activated
uvicorn app.main:app --reload
```

The API will be available at `http://localhost:8000`

#### Step 4: Verify Backend

```bash
# Health check (no auth required)
curl http://localhost:8000/health

# View API documentation
open http://localhost:8000/docs
```

---

### 3. Frontend Setup

```bash
cd frontend
npm install
npx ng serve
```

The app will be available at `http://localhost:4200`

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

### Rules

1. **Never commit directly to `main`**
2. Create feature branches from `dev`: `git checkout -b feature/my-feature dev`
3. Open a Pull Request (PR) to merge `feature/my-feature` into `dev`
4. Once `dev` is stable and ready for release, merge `dev` into `main`

---

## 📚 Additional Resources

### API Documentation
- [Jira Cloud REST API](https://developer.atlassian.com/cloud/jira/platform/rest/v3/intro/)
- [Confluence Cloud REST API](https://developer.atlassian.com/cloud/confluence/rest/v2/intro/)
- [LangChain Documentation](https://python.langchain.com/docs/integrations/)

### Libraries
- [atlassian-python-api](https://github.com/atlassian-api/atlassian-python-api)
- [Ollama](https://ollama.com/library/nomic-embed-text)
- [FastAPI](https://fastapi.tiangolo.com/)
- [Angular](https://angular.dev/)

---

## 👥 Team

**Team 2 · USC CSCI 577A · Spring 2026**

---

## 📄 License

This project is part of RoleReady organization. 
