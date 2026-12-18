# --------------------------------------------------
# INGRES FASTAPI BACKEND
# --------------------------------------------------

import sys
import os
import pandas as pd

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel


# --------------------------------------------------
# PROJECT PATH
# --------------------------------------------------

PROJECT_ROOT = os.path.abspath(
    os.path.join(
        os.path.dirname(__file__),
        "..",
        ".."
    )
)

SRC_PATH = os.path.join(
    PROJECT_ROOT,
    "src"
)

FRONTEND_DIR = os.path.join(
    PROJECT_ROOT,
    "web",
    "frontend"
)

sys.path.append(SRC_PATH)


# --------------------------------------------------
# IMPORT INGRES PIPELINE
# --------------------------------------------------

from full_pipeline import run_full_pipeline


# --------------------------------------------------
# FASTAPI APP
# --------------------------------------------------

app = FastAPI(
    title="INGRES API",
    description="AI-driven groundwater data analysis API",
    version="1.0.0"
)


# --------------------------------------------------
# CORS CONFIGURATION
# --------------------------------------------------

_cors_env = os.environ.get("CORS_ORIGINS", "")
ALLOWED_ORIGINS = (
    [origin.strip() for origin in _cors_env.split(",") if origin.strip()]
    if _cors_env
    else ["*"]
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"]
)


# --------------------------------------------------
# CHAT REQUEST MODEL
# --------------------------------------------------

class ChatRequest(BaseModel):
    query: str


# --------------------------------------------------
# HELPER: DATASET PATH
# --------------------------------------------------

def get_dataset_path():

    return os.path.join(
        PROJECT_ROOT,
        "data",
        "INGRES_Step1_Cleaned_Dataset.csv"
    )


# --------------------------------------------------
# HELPER: LOAD DATASET
# --------------------------------------------------

def load_dataset():

    data_path = get_dataset_path()

    if not os.path.exists(data_path):
        raise FileNotFoundError(
            f"Dataset not found: {data_path}"
        )

    return pd.read_csv(data_path)


# --------------------------------------------------
# ROOT ENDPOINT
# --------------------------------------------------

@app.get("/api")
def api_info():

    return {
        "success": True,
        "message": "INGRES API is running",
        "endpoints": [
            "/api/health",
            "/api/dataset",
            "/api/map-data",
            "/api/chat"
        ]
    }


# --------------------------------------------------
# HEALTH CHECK ENDPOINT
# --------------------------------------------------

@app.get("/api/health")
def health():

    return {
        "success": True,
        "status": "healthy"
    }


# --------------------------------------------------
# DATASET ENDPOINT
# --------------------------------------------------

@app.get("/api/dataset")
def get_dataset():

    try:

        df = load_dataset()

        # Convert NaN and infinite values to JSON-safe nulls.
        df = df.astype(object)
        df = df.where(pd.notna(df), None)

        records = df.to_dict(orient="records")

        return {
            "success": True,
            "count": len(records),
            "columns": list(df.columns),
            "data": records
        }

    except Exception as e:

        return {
            "success": False,
            "error": str(e)
        }


# --------------------------------------------------
# MAP DATA ENDPOINT
# --------------------------------------------------

@app.get("/api/map-data")
def get_map_data():

    try:

        df = load_dataset()

        records = []

        for _, row in df.iterrows():

            extraction = row.get(
                "Stage_of_Ground_Water_Extraction_pct",
                None
            )

            # Convert missing extraction values to None.
            if pd.isna(extraction):
                extraction = None
            else:
                extraction = float(extraction)

            state = row.get("STATE", None)
            district = row.get("DISTRICT", None)
            category = row.get(
                "Extraction_Category",
                "Unknown"
            )

            records.append({
                "state": (
                    None if pd.isna(state) else str(state)
                ),
                "district": (
                    None if pd.isna(district) else str(district)
                ),
                "category": (
                    "Unknown"
                    if pd.isna(category)
                    else str(category)
                ),
                "extraction": extraction
            })

        return {
            "success": True,
            "count": len(records),
            "data": records
        }

    except Exception as e:

        return {
            "success": False,
            "error": str(e)
        }


# --------------------------------------------------
# CHAT ENDPOINT
# --------------------------------------------------

@app.post("/api/chat")
def chat(request: ChatRequest):

    try:

        query = request.query.strip()

        if not query:
            return {
                "success": False,
                "error": "Query cannot be empty"
            }

        result = run_full_pipeline(query)

        # Ensure the pipeline returns a dictionary.
        if not isinstance(result, dict):
            return {
                "success": False,
                "error": "Unexpected response from INGRES pipeline"
            }

        # Make sure the frontend receives a success field.
        result["success"] = True

        # ------------------------------------------
        # FIX MISSING STATE IN RESPONSE
        # ------------------------------------------

        if (
            result.get("district")
            and not result.get("state")
        ):

            database_result = result.get(
                "database_result",
                {}
            )

            if isinstance(database_result, dict):

                state_values = database_result.get("STATE")

                if isinstance(state_values, dict) and state_values:

                    result["state"] = next(
                        iter(state_values.values())
                    )

        return result

    except Exception as e:

        return {
            "success": False,
            "error": str(e)
        }


# --------------------------------------------------
# SERVE FRONTEND STATIC FILES
# --------------------------------------------------

if os.path.isdir(FRONTEND_DIR):
    app.mount(
        "/",
        StaticFiles(directory=FRONTEND_DIR, html=True),
        name="frontend"
    )


# --------------------------------------------------
# RUN SERVER
# --------------------------------------------------

if __name__ == "__main__":

    import uvicorn

    port = int(os.environ.get("PORT", 8000))
    reload_enabled = os.environ.get("RELOAD", "false").lower() == "true"

    uvicorn.run(
        "web.backend.api:app",
        host="0.0.0.0",
        port=port,
        reload=reload_enabled
    )
