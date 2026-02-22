from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.v1.endpoints import greeting
from app.api.v1.endpoints import ingestion
from app.api.v1.endpoints import summarization

app = FastAPI()

origins = [
    "http://localhost:4200",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(greeting.router, prefix="/api/v1/greeting", tags=["greeting"])
app.include_router(ingestion.router, prefix="/api/v1/ingestion", tags=["ingestion"])
app.include_router(summarization.router, prefix="/api/v1/summarization", tags=["summarization"])

@app.get("/")
def read_root():
    return {"Hello": "World"}
