from dotenv import load_dotenv
load_dotenv()
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from database import init_db
from routes.search import router as search_router
from routes.generate import router as generate_router
from routes.feedback import router as feedback_router

app = FastAPI(
    title="CatalystAI Platform",
    description="AI-powered catalyst discovery for sustainable fuel production",
    version="0.1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup():
    init_db()

app.include_router(search_router, prefix="/api", tags=["Search"])
app.include_router(generate_router, prefix="/api", tags=["Generate"])
app.include_router(feedback_router, prefix="/api", tags=["Feedback"])

@app.get("/")
def root():
    return {
        "platform": "CatalystAI",
        "status": "running"
    }