# Federated Policy & Compliance Copilot (OKF + RAG)

A privacy-first, access-controlled Retrieval-Augmented Generation (RAG) reference application utilizing **Google Open Knowledge Federation (OKF)**. It connects federated data silos (Google Drive, BigQuery, SQLite databases, and REST APIs), applies local or cloud-based PII redaction, enforces user-group-based access controls (ACL), and orchestrates answers via a **LangChain** pipeline with **Gemini**.

---

## 🏗️ Architecture

```mermaid
graph TD
    %% Silos (Data Sources)
    subgraph Data Silos
        Drive[Google Drive Connector]
        BQ[BigQuery Connector]
        SQL[SQLite Local DB]
        API[REST API Connector]
    end

    %% Pipeline Processing
    Registry[Silo Registry] --> PII[PII Redaction Layer]
    Drive --> Registry
    BQ --> Registry
    SQL --> Registry
    API --> Registry

    %% Storage & Indexing
    PII --> Embed[Gemini Embeddings]
    Embed --> DB[(ChromaDB / pgvector)]

    %% Retrieval & Reasoning
    User[User UI / API] --> Auth[ACL Filter / User Groups]
    Auth --> Query[Semantic Retrieval]
    DB --> Query
    Query --> LangChain[LangChain Reasoning Agent]
    LangChain --> Gemini[Gemini LLM]
    Gemini --> Citations[Citations & Answer Output]
```

1. **Federated Silo Connectors**: Pulls data from Google Drive (OAuth/API), BigQuery (ADC), local SQLite, or HTTP endpoints using unified Pydantic models.
2. **Standardization & Masking**: Redacts sensitive PII (names, emails, SSNs/IDs) using either local regex filters or Google Cloud Sensitive Data Protection (DLP) *before* indexing.
3. **ACL Vector Storage**: Stores chunks in ChromaDB or pgvector with strict permission metadata (`allowed_groups`).
4. **LangChain Reasoning Engine**: Orchestrates query prompt templating and LLM generation via LangChain Expression Language (LCEL) and the `ChatGoogleGenerativeAI` wrapper.

---

## 🚀 Quick Start

### 1. Environment Setup

Copy the example configuration to your local `.env`:
```powershell
Copy-Item .env.example .env
```

Create a virtual environment and install the required dependencies:
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Silo Configurations

* **SQLite (`local_db`)**: Active by default. Automatically seeded with a synthetic company policy corpus.
* **BigQuery (`bigquery`)**:
  1. Login with your local Application Default Credentials:
     ```powershell
     gcloud auth application-default login
     gcloud config set project your-gcp-project-id
     ```
  2. Setup the BigQuery table:
     ```powershell
     python -m app.cli bootstrap-bigquery
     ```
* **Google Drive (`drive`)**:
  1. Download your `client_secret.json` (Desktop App type) from the [GCP Console OAuth Credentials page](https://console.cloud.google.com/apis/credentials).
  2. Save it at the project root (`d:\Abacus\GoogleOKF\client_secret.json`).
  3. Add your email to the **Test Users** section under the GCP OAuth Consent Screen page.
  4. Paste your Drive folder ID in `.env`:
     ```env
     DRIVE_FOLDER_ID=11NcGkpfQXMkHvMwiGnTvQ4MtSOhPqTBR
     ```
* **REST API (`api`)**: Set `API_CONNECTOR_URL` and `API_CONNECTOR_TOKEN` in `.env`.

### 3. Build & Seed the Index

To connect to your silos, fetch documents, redact PII, and build the vector database index:
```powershell
python -m app.cli seed
```
*(On the first run with Google Drive enabled, this will open a browser window to authenticate the OAuth flow and cache credentials to `token.json`)*.

### 4. Run the Copilot UI

Launch the FastAPI application server:
```powershell
uvicorn app.main:app --reload --port 8080
```
Open `http://localhost:8080` in your browser.

---

## 🛠️ API & CLI Commands

### CLI Commands
* `python -m app.cli seed` — Run full ingestion across all registered silos.
* `python -m app.cli seed-local-db` — Re-seed only the local SQLite database in isolation.
* `python -m app.cli bootstrap-bigquery` — Provision the BigQuery table and upload synthetic audit data.

### API Endpoints
* `POST /api/ask` — Ask questions with ACL metadata:
  ```json
  {
    "question": "What is our third-party vendor offboarding audit results?",
    "user_groups": ["compliance", "audit"]
  }
  ```
* `POST /api/admin/seed` — Programmatically trigger indexing.
* `GET /api/admin/status` — View active providers and configurations.
