from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import os
import shutil

from pageindex import PageIndexClient
from backend.llm import query_documents

app = FastAPI(title="PageVector App Backend")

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
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")
    
    file_path = os.path.join(UPLOAD_DIR, file.filename)
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        submit_resp = pi_client.submit_document(file_path)
        doc_id = submit_resp.get("doc_id") or submit_resp.get("id") or submit_resp
        return {"doc_id": doc_id, "filename": file.filename}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        # Clean up the file if you don't want to store it locally
        if os.path.exists(file_path):
            os.remove(file_path)

@app.get("/documents")
def list_documents():
    try:
        resp = pi_client.list_documents(limit=50)
        return resp
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/documents/{doc_id}/status")
def check_document_status(doc_id: str):
    try:
        # get_tree usually includes status, progress, etc.
        result = pi_client.get_tree(doc_id)
        ready = result.get("retrieval_ready", False)
        progress = result.get("progress", 0)  # Extract percentage if provided
        return {
            "doc_id": doc_id, 
            "ready": ready, 
            "progress": progress,
            "raw": result
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/documents/{doc_id}")
def delete_document(doc_id: str):
    try:
        pi_client.delete_document(doc_id)
        return {"doc_id": doc_id, "deleted": True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/query")
async def handle_query(request: QueryRequest):
    if not request.doc_ids:
        raise HTTPException(status_code=400, detail="At least one document ID is required.")
    
    try:
        result = await query_documents(request.doc_ids, request.query)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
