from fastapi import FastAPI
from .database import engine, Base
from .routers import router
from .config import settings

app = FastAPI(title=settings.app_title)

# Include modular routes
app.include_router(router)