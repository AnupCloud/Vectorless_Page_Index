# PageVector App

A production-grade application for querying multiple PDF documents using PageIndex and Gemini AI. 

The application is split into two components:
1. **FastAPI Backend**: Handles document uploads, PageIndex communication (parsing, status polling), and multi-document concurrent search via Gemini LLM.
2. **Streamlit Frontend**: Provides a user-friendly UI for document management and cross-document Q&A.

## 📂 Repository Structure

```
├── pyproject.toml       # Modern uv dependency definitions
├── uv.lock              # Reproducible dependency lockfile
├── .env                 # API Keys (PageIndex, Gemini)
├── README.md            # This documentation
├── backend/
│   ├── main.py          # FastAPI application & endpoints
│   └── llm.py           # Core logic for searching PageIndex & Gemini API integration
├── frontend/
│   └── app.py           # Streamlit Web UI
└── data/                # Temporary backend storage for uploading PDFs
```

## 🚀 Installation

This project uses [uv](https://docs.astral.sh/uv/) for incredibly fast Python dependency management.

1. **Install Dependencies**  
   Run the following command to automatically create a virtual environment and install all packages locked in `uv.lock`:
   ```bash
   uv sync
   ```

2. **Setup Credentials**  
   Create or edit the `.env` file in the root directory and add your API keys:
   ```env
   PAGEINDEX_API_KEY=your_pageindex_key_here
   GEMINI_API_KEY=your_gemini_key_here
   ```

## 💻 Running the Application

You must run both the backend and frontend at the same time. Open **two separate terminal windows** inside the project folder:

### 1. Start the FastAPI Backend (Terminal 1)
```bash
uv run uvicorn backend.main:app --reload --port 8000 --host 0.0.0.0
```
*The backend API will start on `http://localhost:8000`*

### 2. Start the Streamlit Frontend (Terminal 2)
```bash
uv run streamlit run frontend/app.py --server.port 8501
```
*The Streamlit Web UI will launch in your browser at `http://localhost:8501`*

## 💡 How It Works
1. Upload a PDF via the sidebar. It might take a few minutes for PageIndex to generate the tree (the status will say `⏳ Processing`).
2. Once the status shows `✅ Ready`, check the **Include** box for the documents you want to search.
3. Type a question in the main chat. The backend concurrently searches all selected document trees using Gemini, downloads exactly what is needed, and generates a final synthesized answer!
