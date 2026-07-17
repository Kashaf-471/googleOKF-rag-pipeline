import uuid
import logging
from typing import List, Dict, Any, Optional
from .config import settings
from .models import Chunk

logger = logging.getLogger(__name__)

class VectorStore:
    def add_chunks(self, chunks: List[Chunk]):
        raise NotImplementedError

    def search(self, query: str, user_groups: List[str], limit: int = 5) -> List[Chunk]:
        raise NotImplementedError

    def clear(self):
        raise NotImplementedError

class ChromaVectorStore(VectorStore):
    def __init__(self):
        import chromadb
        self.client = chromadb.PersistentClient(path=settings.chroma_path)
        self.collection = self.client.get_or_create_collection(name="policy_docs")

    def add_chunks(self, chunks: List[Chunk]):
        if not chunks:
            return
        
        ids = [c.chunk_id for c in chunks]
        documents = [c.text for c in chunks]
        metadatas = [c.metadata for c in chunks]
        
        # ChromaDB requires metadata values to be str, int, float, or bool.
        # We need to flatten allowed_groups to a string if it's a list.
        for m in metadatas:
            if 'allowed_groups' in m and isinstance(m['allowed_groups'], list):
                # Using a comma separated string to allow simple regex/contains filtering,
                # though Chroma might have limited array support depending on version.
                m['allowed_groups'] = ",".join(m['allowed_groups'])

        self.collection.upsert(ids=ids, documents=documents, metadatas=metadatas)

    def search(self, query: str, user_groups: List[str], limit: int = 5) -> List[Chunk]:
        # For simplicity in local Chroma, we just retrieve and post-filter 
        # or use a complex where clause if Chroma supports it.
        # We'll retrieve a bit more and post-filter.
        results = self.collection.query(
            query_texts=[query],
            n_results=limit * 3
        )
        
        chunks = []
        if not results["ids"] or not results["ids"][0]:
            return chunks
            
        ids = results["ids"][0]
        documents = results["documents"][0]
        metadatas = results["metadatas"][0]
        
        for i in range(len(ids)):
            meta = metadatas[i]
            allowed = meta.get('allowed_groups', '')
            allowed_list = allowed.split(',') if allowed else []
            
            # Post-filtering for ACL
            if any(g in allowed_list for g in user_groups):
                # Restore list in metadata
                meta['allowed_groups'] = allowed_list
                chunks.append(Chunk(chunk_id=ids[i], text=documents[i], metadata=meta))
                if len(chunks) == limit:
                    break
                    
        return chunks

    def clear(self):
        # Simply delete and recreate collection
        try:
            self.client.delete_collection("policy_docs")
        except Exception:
            pass
        self.collection = self.client.get_or_create_collection(name="policy_docs")

class PGVectorStore(VectorStore):
    def __init__(self):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        # Basic setup without full schema generation for brevity, 
        # expecting actual deployment to use migrations or declarative base.
        self.engine = create_engine(settings.postgres_dsn)
        self.Session = sessionmaker(bind=self.engine)
        self._init_db()
        
    def _init_db(self):
        from sqlalchemy import text
        with self.engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS document_chunks (
                    id VARCHAR PRIMARY KEY,
                    text TEXT,
                    metadata JSONB,
                    embedding vector(768)
                )
            """))

    def _get_embedding(self, text: str) -> List[float]:
        # Simple mock embedding since we might not have vertex init yet.
        # In a real app we use Vertex AI / Gemini Embeddings API here.
        try:
            from google import genai
            client = genai.Client(api_key=settings.gemini_api_key) if not settings.google_genai_use_vertexai else genai.Client(vertexai=True, project=settings.google_cloud_project, location=settings.google_cloud_location)
            result = client.models.embed_content(
                model="text-embedding-004",
                contents=text
            )
            return result.embeddings[0].values
        except Exception as e:
            logger.warning(f"Embedding failed, using zero vector: {e}")
            return [0.0] * 768

    def add_chunks(self, chunks: List[Chunk]):
        from sqlalchemy import text
        import json
        with self.Session() as session:
            for chunk in chunks:
                emb = self._get_embedding(chunk.text)
                session.execute(
                    text("""
                        INSERT INTO document_chunks (id, text, metadata, embedding)
                        VALUES (:id, :text, :metadata, :embedding)
                        ON CONFLICT (id) DO UPDATE SET 
                            text = EXCLUDED.text,
                            metadata = EXCLUDED.metadata,
                            embedding = EXCLUDED.embedding
                    """),
                    {
                        "id": chunk.chunk_id,
                        "text": chunk.text,
                        "metadata": json.dumps(chunk.metadata),
                        "embedding": f"[{','.join(map(str, emb))}]"
                    }
                )
            session.commit()

    def search(self, query: str, user_groups: List[str], limit: int = 5) -> List[Chunk]:
        from sqlalchemy import text
        import json
        emb = self._get_embedding(query)
        chunks = []
        with self.Session() as session:
            # We use Postgres JSONB to filter on allowed_groups
            # metadata->'allowed_groups' ?| array['hr', 'compliance']
            res = session.execute(
                text("""
                    SELECT id, text, metadata
                    FROM document_chunks
                    WHERE metadata->'allowed_groups' ?| :groups
                    ORDER BY embedding <=> :embedding
                    LIMIT :limit
                """),
                {
                    "groups": tuple(user_groups),
                    "embedding": f"[{','.join(map(str, emb))}]",
                    "limit": limit
                }
            )
            for row in res:
                meta = row.metadata if isinstance(row.metadata, dict) else json.loads(row.metadata)
                chunks.append(Chunk(chunk_id=row.id, text=row.text, metadata=meta))
        return chunks

    def clear(self):
        from sqlalchemy import text
        with self.engine.begin() as conn:
            conn.execute(text("TRUNCATE TABLE document_chunks"))

def get_vectorstore() -> VectorStore:
    if settings.vector_backend == "pgvector":
        return PGVectorStore()
    return ChromaVectorStore()
