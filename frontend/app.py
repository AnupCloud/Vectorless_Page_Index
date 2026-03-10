import streamlit as st
import requests
import time
import os

# Configuration
API_URL = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(page_title="PageVector App", page_icon="📄", layout="wide")

st.title("📄 PageVector Search")
st.markdown("Upload PDFs and ask questions across them using PageIndex and Gemini.")

# Initialize session state for active documents
if "documents" not in st.session_state:
    st.session_state["documents"] = {}
if "selected_docs" not in st.session_state:
    st.session_state["selected_docs"] = set()

def fetch_documents():
    """Fetch all documents from the backend and update session state."""
    try:
        response = requests.get(f"{API_URL}/documents")
        if response.status_code == 200:
            data = response.json()
            docs = data.get("documents", [])
            
            # Sync session state with remote state
            remote_ids = {doc["id"] for doc in docs}
            st.session_state["documents"] = {
                doc["id"]: {
                    "name": doc.get("name", "Unnamed PDF"),
                    "status": "Ready" if doc.get("status") == "ready" else "Processing"
                }
                for doc in docs
            }
            # Remove deleted docs from selection
            st.session_state["selected_docs"].intersection_update(remote_ids)
    except Exception as e:
        st.sidebar.error(f"Error fetching documents: {e}")

def check_status(doc_id):
    """Check retrieval readiness status and progress for a document."""
    try:
        res = requests.get(f"{API_URL}/documents/{doc_id}/status")
        if res.status_code == 200:
            data = res.json()
            return {"ready": data.get("ready", False), "progress": data.get("progress", 0)}
    except:
        pass
    return {"ready": False, "progress": 0}

# ── Sidebar: Document Management ─────────────────────────────────────────────
with st.sidebar:
    st.header("Document Manager")
    
    # Upload new PDF
    uploaded_file = st.file_uploader("Upload a PDF", type=["pdf"])
    if uploaded_file is not None:
        if st.button("Submit to PageIndex"):
            with st.spinner("Uploading and submitting..."):
                files = {"file": (uploaded_file.name, uploaded_file.getvalue(), "application/pdf")}
                try:
                    res = requests.post(f"{API_URL}/upload", files=files)
                    if res.status_code == 200:
                        doc_id = res.json()["doc_id"]
                        st.success(f"Uploaded! Doc ID: {doc_id}")
                        st.session_state["documents"][doc_id] = {"name": uploaded_file.name, "status": "Processing"}
                        # Force a refresh
                        st.rerun()
                    else:
                        st.error(f"Upload failed: {res.text}")
                except Exception as e:
                    st.error(f"Error connecting to backend: {e}")

    st.divider()
    
    # Refresh button
    if st.button("🔄 Refresh List"):
        fetch_documents()

    st.subheader("Your Documents")
    
    # Initial fetch
    if len(st.session_state["documents"]) == 0:
        fetch_documents()

    docs_to_delete = []

    for doc_id, info in list(st.session_state["documents"].items()):
        
        # Check status if still processing
        progress = 0
        if info["status"] != "Ready":
            status_data = check_status(doc_id)
            if status_data["ready"]:
                st.session_state["documents"][doc_id]["status"] = "Ready"
                info["status"] = "Ready"
                # Auto-select the newly ready document
                st.session_state["selected_docs"].add(doc_id)
                st.rerun()
            else:
                progress = status_data["progress"]

        # Determine icon based on status
        status_icon = "✅" if info["status"] == "Ready" else "⏳"
        
        # UI for each document
        with st.container(border=True):
            st.write(f"**{info['name']}**")
            st.caption(f"{status_icon} {info['status']} | ID: `{doc_id[-6:]}`")
            
            # Show progress bar if processing
            if info["status"] != "Ready" and isinstance(progress, (int, float)):
                # Handle cases where progress might be unexpectedly high or low
                prog_val = max(0.0, min(float(progress) / 100.0, 1.0))
                if prog_val > 0:
                    st.progress(prog_val, text=f"Processing: {progress}%")
            
            col1, col2 = st.columns(2)
            with col1:
                # Selection toggle
                is_selected = doc_id in st.session_state["selected_docs"]
                selected = st.checkbox(
                    "Include", 
                    value=is_selected, 
                    key=f"chk_{doc_id}",
                    disabled=(info["status"] != "Ready")
                )
                if selected and not is_selected:
                    st.session_state["selected_docs"].add(doc_id)
                elif not selected and is_selected:
                    st.session_state["selected_docs"].remove(doc_id)
                    
            with col2:
                # Delete button
                if st.button("🗑️ Delete", key=f"del_{doc_id}"):
                    docs_to_delete.append(doc_id)

    # Process deletions
    for doc_id in docs_to_delete:
        try:
            res = requests.delete(f"{API_URL}/documents/{doc_id}")
            if res.status_code == 200:
                del st.session_state["documents"][doc_id]
                if doc_id in st.session_state["selected_docs"]:
                    st.session_state["selected_docs"].remove(doc_id)
                st.rerun()
            else:
                st.sidebar.error("Failed to delete document.")
        except Exception as e:
            st.sidebar.error(f"Error deleting: {e}")

# ── Main Chat Area ───────────────────────────────────────────────────────────
st.header("Search & Chat")

if not st.session_state["selected_docs"]:
    st.info("Please upload a PDF and check 'Include' in the sidebar to start searching.")
else:
    st.write(f"Searching across **{len(st.session_state['selected_docs'])}** selected document(s).")
    
    query = st.chat_input("Ask a question about the selected documents...")
    
    if query:
        st.chat_message("user").write(query)
        
        with st.chat_message("assistant"):
            with st.spinner("Searching document trees with Gemini..."):
                payload = {
                    "query": query,
                    "doc_ids": list(st.session_state["selected_docs"])
                }
                try:
                    res = requests.post(f"{API_URL}/query", json=payload)
                    if res.status_code == 200:
                        data = res.json()
                        st.write(data["answer"])
                        
                        with st.expander("View Retrieved Context Nodes"):
                            for snippet in data.get("context_snippets", []):
                                st.text(snippet)
                    else:
                        st.error(f"Search failed: {res.text}")
                except Exception as e:
                    st.error(f"Error connecting to backend: {e}")

# ── Auto-Refresh Polling ─────────────────────────────────────────────────────
# If any document is still processing, wait 3 seconds and rerun the UI.
if any(info["status"] != "Ready" for info in st.session_state["documents"].values()):
    time.sleep(3)
    st.rerun()
