import asyncio
import json
import os
import re
import structlog
from dotenv import load_dotenv

from google import genai
from pageindex import PageIndexClient
import pageindex.utils as utils
from backend.exceptions import LLMQueryError

load_dotenv()

# Logger will use the configuration set in main.py
logger = structlog.get_logger(__name__)

pi_client = PageIndexClient(api_key=os.getenv("PAGEINDEX_API_KEY", ""))
genai_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY", ""))

async def call_llm(prompt: str, model: str = "gemini-2.5-flash", temperature: float = 0.0) -> str:
    """Async wrapper around the Gemini SDK for text prompting."""
    def _call_sync() -> str:
        response = genai_client.models.generate_content(
            model=model,
            contents=prompt,
            config=genai.types.GenerateContentConfig(temperature=temperature),
        )
        return (response.text or "").strip()
    return await asyncio.to_thread(_call_sync)

async def _search_document(doc_id: str, query: str) -> list[str]:
    """Search a single document's tree and return relevant nodes' text."""
    tree_resp = pi_client.get_tree(doc_id, node_summary=True)
    tree = tree_resp.get("result") if isinstance(tree_resp, dict) and "result" in tree_resp else tree_resp
    if not tree:
        return []

    node_map = utils.create_node_mapping(tree)
    tree_without_text = utils.remove_fields(tree.copy(), fields=["text"])

    search_prompt = f"""\
You are given a question and a tree structure of a document.
Each node contains a node id, node title, and a corresponding summary.
Your task is to find all nodes that are likely to contain the answer to the question.

Question: {query}

Document tree structure:
{json.dumps(tree_without_text, indent=2)}

Please reply in the following JSON format:
{{
    "thinking": "<Your thinking process on which nodes are relevant to the question>",
    "node_list": ["node_id_1", "node_id_2"]
}}
Directly return the final JSON structure. Do not output anything else.
"""

    tree_search_result_text = await call_llm(search_prompt)
    
    # Clean up markdown JSON formatting if present
    cleaned_json_text = tree_search_result_text
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned_json_text, re.DOTALL)
    if match:
        cleaned_json_text = match.group(1)
        
    try:
        tree_search_result = json.loads(cleaned_json_text)
    except json.JSONDecodeError as e:
        logger.error("Failed to parse LLM response", doc_id=doc_id, raw_text=tree_search_result_text, exc_info=e)
        raise LLMQueryError(f"Failed to parse search results for document {doc_id}")

    retrieved_node_ids = tree_search_result.get("node_list", [])
    retrieved_texts: list[str] = []
    
    for nid in retrieved_node_ids:
        node = node_map.get(nid)
        if not node:
            continue
        node_text = node.get("text") or ""
        if isinstance(node_text, list):
            node_text = "\n\n".join(node_text)
        retrieved_texts.append(f"--- Document ({doc_id}) Node {nid}: {node.get('title')} ---\n{node_text}")
        
    return retrieved_texts

async def query_documents(doc_ids: list[str], query: str) -> dict:
    """Query multiple documents concurrently and synthesize an answer."""
    # Find relevant nodes from all docs concurrently
    tasks = [_search_document(doc_id, query) for doc_id in doc_ids]
    results = await asyncio.gather(*tasks)
    
    # Flatten the retrieved texts
    all_retrieved_texts = [text for res in results for text in res]
    combined_context = "\n\n".join(all_retrieved_texts) or "No relevant context found in the selected documents."

    # Answer generation from aggregated context
    answer_prompt = f"""\
Answer the question based only on the context below.

Question: {query}

Context:
{combined_context}

Provide a concise, grounded answer and include references to the document IDs and node IDs you used.
"""

    final_answer = await call_llm(answer_prompt)
    
    if not final_answer:
        logger.warning("LLM returned an empty answer")
        raise LLMQueryError("The AI was unable to generate an answer based on the provided context.")

    return {
        "answer": final_answer,
        "context_snippets": all_retrieved_texts
    }
