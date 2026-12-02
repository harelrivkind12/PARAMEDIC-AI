from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from openai import APIConnectionError, APITimeoutError, AuthenticationError, RateLimitError

from app.agents.triage_engine import TriageEngine
from app.core.config import get_settings
from app.core.logger import get_logger
from app.models.api_schemas import IncidentState
from app.models.report import FieldReport

logger = get_logger(__name__)

API_DESCRIPTION = """
Autonomous AI Triage Engine for Pre-Hospital Emergency Care with Real-Time Pharmacology Guardrails.

### How to test
1. Click **POST /api/v1/triage/analyze** below
2. Click **Try it out**
3. Click **Execute** — the example is pre-filled
4. Scroll down to **"Server response"** — the analysis appears under **Response body**
"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Build the engine once at startup instead of at import time, so importing
    # this module (e.g. in tests) does not create an OpenAI client.
    app.state.triage_engine = TriageEngine()
    yield


app = FastAPI(
    title="Tactical MICU & Triage Protocol Agent",
    description=API_DESCRIPTION,
    version="1.0.0",
    lifespan=lifespan,
)


def get_engine(request: Request) -> TriageEngine:
    """Dependency that returns the engine; tests override it with a fake."""
    return request.app.state.triage_engine


@app.get("/health", tags=["System"])
async def health_check():
    return {
        "status": "operational",
        "system": "Tactical MICU AI Engine",
        "engine_model": get_settings().model_name,
    }


@app.post("/api/v1/triage/analyze", response_model=FieldReport, tags=["Clinical Triage"])
async def analyze_incident(incident: IncidentState, engine: TriageEngine = Depends(get_engine)):
    """
    Analyze an incident and generate a field report.
     - **incident**: A structured JSON payload containing patient demographics, current vitals, baseline vitals (if available), administered treatments, and incident context.
     - **returns**: A comprehensive FieldReport detailing the AI's clinical assessment, recommended interventions, and rationale.
    """
    try:
        logger.info(f"Incoming request: Analyzing incident for patient age {incident.patient.age}")
        return await engine.process_incident(incident)

    except AuthenticationError:
        # 503: the service is misconfigured, not the client's fault
        raise HTTPException(
            status_code=503,
            detail="AI service authentication failed. Check the server's BA_OPENAI_API_KEY.",
        )
    except RateLimitError:
        # 429: Too Many Requests
        raise HTTPException(
            status_code=429,
            detail="AI service is currently overloaded. Please try again shortly.",
        )
    except APITimeoutError:
        # 504: Gateway Timeout
        raise HTTPException(
            status_code=504,
            detail="AI service timed out. Please try again.",
        )
    except APIConnectionError:
        # 503: Service Unavailable
        raise HTTPException(
            status_code=503,
            detail="Could not reach AI service. Please check your network connection.",
        )
    except Exception as e:
        # 500: Internal Server Error
        # We use exc_info=True here because we don't know what caused this error
        logger.error(f"Unexpected error in /analyze endpoint: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred during tactical analysis.",
        )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
