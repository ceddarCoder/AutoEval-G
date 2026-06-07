import os
from functools import lru_cache


@lru_cache(maxsize=1)
def get_llm_judge():
    """Returns Gemini Flash Lite, falls back to Groq llama-3.3-70b."""
    gemini_key = os.getenv("GEMINI_API_KEY", "")
    groq_key = os.getenv("GROQ_API_KEY", "")

    if gemini_key:
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI
            return ChatGoogleGenerativeAI(
                model="gemini-3.1-flash-lite",
                google_api_key=gemini_key,
                temperature=0.1,
            )
        except Exception:
            pass

    if groq_key:
        try:
            from langchain_groq import ChatGroq
            return ChatGroq(
                model="llama-3.3-70b-versatile",
                groq_api_key=groq_key,
                temperature=0.1,
            )
        except Exception:
            pass

    # Fallback: raise with clear message
    raise RuntimeError(
        "No LLM API key configured. Set GEMINI_API_KEY or GROQ_API_KEY in your .env file.\n"
        "Both are free: https://ai.google.dev | https://console.groq.com"
    )
