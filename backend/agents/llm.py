import os

from langchain_ollama import ChatOllama


llm = ChatOllama(
    model=os.getenv("OLLAMA_MODEL", "llama3.2:3b"),
    temperature=0,
    num_ctx=8192,
    num_predict=1500,
)
