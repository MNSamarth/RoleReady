import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.v1.endpoints import greeting
from app.api.v1.endpoints import ingestion
from app.api.v1.endpoints import infographics
from app.api.v1.endpoints import jobs

app = FastAPI()

_default_origins = "http://localhost:4200"
origins = os.getenv("CORS_ORIGINS", _default_origins).split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in origins],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(greeting.router, prefix="/api/v1/greeting", tags=["greeting"])
app.include_router(ingestion.router, prefix="/api/v1/ingestion", tags=["ingestion"])
app.include_router(infographics.router, prefix="/api/v1/infographics", tags=["infographics"])
app.include_router(jobs.router, prefix="/api/v1/jobs", tags=["jobs"])

@app.get("/")
def read_root():
    return {"Hello": "World"}
