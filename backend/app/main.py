from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import categories, clients, imports, parser_profiles, transactions
from app.core.config import settings

app = FastAPI(title="ClientPortal API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(clients.router, prefix="/api")
app.include_router(categories.router, prefix="/api")
app.include_router(parser_profiles.router, prefix="/api")
app.include_router(imports.router, prefix="/api")
app.include_router(transactions.router, prefix="/api")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
