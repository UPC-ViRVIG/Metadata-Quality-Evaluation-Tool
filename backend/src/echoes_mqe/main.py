"""
main.py
-------
FastAPI application entry point.

Creates the application instance and mounts the evaluation router, which
exposes every endpoint used by the Dash frontend and by any external
client. Every endpoint requires the shared API token when one is
configured (api/service_token.py).

Start the server from the backend directory with:

    uvicorn echoes_mqe.main:app --reload
"""

from fastapi import Depends, FastAPI
from echoes_mqe.api.evaluation_controller import router as evaluation_router
from echoes_mqe.api.service_token import require_api_token

app = FastAPI(
    title="Metadata Quality Evaluation API"
)

app.include_router(evaluation_router, dependencies=[Depends(require_api_token)])
