import logging
from typing import List, Dict, Any
from .config import settings
from .models import Chunk, Citation, AskResponse
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

logger = logging.getLogger(__name__)

# Initialize client lazily or handle fallback
def get_llm():
    if not settings.gemini_api_key and not settings.google_cloud_project:
        logger.warning("No Gemini API key or GCP project set. Will use fallback deterministic generator.")
        return None
        
    try:
        if settings.google_genai_use_vertexai:
            from langchain_google_vertexai import ChatVertexAI
            return ChatVertexAI(
                model_name=settings.gemini_model,
                project=settings.google_cloud_project,
                location=settings.google_cloud_location,
                temperature=0.1
            )
        else:
            from langchain_google_genai import ChatGoogleGenerativeAI
            return ChatGoogleGenerativeAI(
                model=settings.gemini_model,
                google_api_key=settings.gemini_api_key,
                temperature=0.1
            )
    except Exception as e:
        logger.error(f"Failed to initialize LangChain LLM: {e}")
        return None

SYSTEM_INSTRUCTION = """
You are an Enterprise Policy and Compliance Copilot.
Your job is to answer the user's question based strictly on the provided context (which has been PII-redacted and ACL-filtered).
If the context does not contain the answer, you must say "I cannot find the answer in the provided documents."
When you use a piece of context to formulate your answer, you MUST cite it by its [source_id].
Do not invent information.
"""

def generate_answer(question: str, chunks: List[Chunk]) -> AskResponse:
    citations = []
    
    if not chunks:
        return AskResponse(
            answer="No relevant documents found for your query or you do not have permission to view them.",
            citations=[],
            retrieval_count=0,
            model="none"
        )
        
    context_text = ""
    for idx, c in enumerate(chunks):
        # build citation
        citations.append(Citation(
            source_id=c.metadata.get('source_id', 'Unknown'),
            title=c.metadata.get('title', 'Unknown'),
            excerpt=c.text[:200] + "...",
            classification=c.metadata.get('classification', 'Unknown')
        ))
        
        context_text += f"\n--- Document [{c.metadata.get('source_id', 'Unknown')}] ---\n"
        context_text += f"Title: {c.metadata.get('title', 'Unknown')}\n"
        context_text += f"Body: {c.text}\n"

    llm = get_llm()
    model_name = settings.gemini_model
    
    if llm:
        try:
            prompt = ChatPromptTemplate.from_messages([
                ("system", SYSTEM_INSTRUCTION),
                ("human", "Context documents:\n{context}\n\nUser Question: {question}")
            ])
            
            chain = prompt | llm | StrOutputParser()
            answer_text = chain.invoke({"context": context_text, "question": question})
        except Exception as e:
            logger.error(f"LangChain API error: {e}")
            answer_text = f"An error occurred while calling the LLM API: {e}"
            model_name = "error_fallback"
    else:
        # Deterministic local fallback
        answer_text = "I am a local fallback because no API keys were configured. Based on the context, I see the following sources: "
        answer_text += ", ".join([f"[{c.source_id}]" for c in citations])
        answer_text += ". Please configure a Gemini API key or Vertex AI for real answers."
        model_name = "deterministic_fallback"

    return AskResponse(
        answer=answer_text,
        citations=citations,
        retrieval_count=len(chunks),
        model=model_name
    )
