import os
import shutil
import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration
import structlog
from fastapi import FastAPI, UploadFile, File, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

from backend.logging_config import setup_logging
from backend.exceptions import (
    AppException, 
    app_exception_handler, 
    generic_exception_handler
)
from pageindex import PageIndexClient
from backend.llm import query_documents

# Setup Structured Logging
setup_logging()
logger = structlog.get_logger(__name__)

# Initialize Sentry
sentry_dsn = os.getenv("SENTRY_DSN")
if sentry_dsn:
    sentry_sdk.init(
        dsn=sentry_dsn,
        integrations=[FastApiIntegration()],
        traces_sample_rate=1.0,
        profiles_sample_rate=1.0,
    )
    logger.info("Sentry integration initialized")

app = FastAPI(title="PageVector App Backend")

# Register Exception Handlers
app.add_exception_handler(AppException, app_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

pi_client = PageIndexClient(api_key=os.getenv("PAGEINDEX_API_KEY", ""))

# Temporary upload directory
UPLOAD_DIR = "./data"
os.makedirs(UPLOAD_DIR, exist_ok=True)

class QueryRequest(BaseModel):
    query: str
    doc_ids: list[str]

@app.get("/")
def read_root():
    return {"status": "ok", "message": "PageVector API is running"}

@app.post("/upload")
async def upload_document(file: UploadFile = File(...)):
    if not file.filename.endswith(".pdf"):
        logger.warning("Upload rejected: Invalid file format", filename=file.filename)
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")
    
    file_path = os.path.join(UPLOAD_DIR, file.filename)
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        submit_resp = pi_client.submit_document(file_path)
        doc_id = submit_resp.get("doc_id") or submit_resp.get("id") or submit_resp
        logger.info("Document uploaded successfully", doc_id=doc_id, filename=file.filename)
        return {"doc_id": doc_id, "filename": file.filename}
    except Exception as e:
        logger.error("Upload failed", exc_info=e, filename=file.filename)
        raise AppException(message="Failed to upload document to PageIndex", status_code=500)
    finally:
        if os.path.exists(file_path):
            os.remove(file_path)

@app.get("/documents")
def list_documents():
    try:
        resp = pi_client.list_documents(limit=50)
        return resp
    except Exception as e:
        logger.error("List documents failed", exc_info=e)
        raise AppException(message="Failed to retrieve document list", status_code=500)

@app.get("/documents/{doc_id}/status")
def check_document_status(doc_id: str):
    try:
        result = pi_client.get_tree(doc_id)
        ready = result.get("retrieval_ready", False)
        progress = result.get("progress", 0)
        return {
            "doc_id": doc_id, 
            "ready": ready, 
            "progress": progress,
            "raw": result
        }
    except Exception as e:
        logger.error("Check status failed", exc_info=e, doc_id=doc_id)
        raise AppException(message=f"Failed to check status for document {doc_id}", status_code=500)

@app.delete("/documents/{doc_id}")
def delete_document(doc_id: str):
    try:
        pi_client.delete_document(doc_id)
        logger.info("Document deleted", doc_id=doc_id)
        return {"doc_id": doc_id, "deleted": True}
    except Exception as e:
        logger.error("Delete document failed", exc_info=e, doc_id=doc_id)
        raise AppException(message=f"Failed to delete document {doc_id}", status_code=500)

@app.post("/query")
async def handle_query(request: QueryRequest):
    if not request.doc_ids:
        logger.warning("Query rejected: No document IDs provided")
        raise HTTPException(status_code=400, detail="At least one document ID is required.")
    
    try:
        logger.info("Processing query", query=request.query, doc_ids=request.doc_ids)
        result = await query_documents(request.doc_ids, request.query)
        logger.info("Query successful")
        return result
    except Exception as e:
        logger.error("Query failed", exc_info=e, query=request.query, doc_ids=request.doc_ids)
        raise AppException(message="Query processing failed", status_code=500)
