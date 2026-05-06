import json
import logging
import os
import re
import sys
from typing import Any
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP


logging.basicConfig(stream=sys.stderr, level=logging.INFO)
load_dotenv(override=False)
mcp = FastMCP("scu-mcp-tools")


def _clean_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text


def _html_to_text(html: str) -> str:
    soup = BeautifulSoup(html or "", "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = soup.get_text(separator="\n")
    lines = [_clean_text(l) for l in text.splitlines()]
    lines = [l for l in lines if l]
    return "\n".join(lines)


@mcp.tool()
def web_search(query: str, max_results: int = 5) -> dict[str, Any]:
    url = f"https://duckduckgo.com/html/?q={quote_plus(query)}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept-Language": "en-US,en;q=0.9,pt-BR;q=0.8,pt;q=0.7",
    }
    resp = requests.get(url, headers=headers, timeout=20)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")
    results: list[dict[str, Any]] = []
    for a in soup.select("a.result__a"):
        title = _clean_text(a.get_text())
        href = a.get("href") or ""
        snippet_tag = a.find_parent("div", class_="result__body")
        snippet = ""
        if snippet_tag:
            snippet_text = snippet_tag.get_text(" ", strip=True)
            snippet = _clean_text(snippet_text)
        if href and title:
            results.append({"title": title, "url": href, "snippet": snippet})
        if len(results) >= max_results:
            break

    return {"query": query, "results": results}


@mcp.tool()
def fetch_url(url: str, max_chars: int = 12000) -> dict[str, Any]:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept-Language": "en-US,en;q=0.9,pt-BR;q=0.8,pt;q=0.7",
    }
    resp = requests.get(url, headers=headers, timeout=30)
    resp.raise_for_status()

    content_type = resp.headers.get("content-type", "")
    if "text/html" in content_type:
        text = _html_to_text(resp.text)
    else:
        text = resp.text

    if len(text) > max_chars:
        text = text[:max_chars]

    return {"url": url, "content_type": content_type, "text": text}


@mcp.tool()
def to_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False)


def _md_to_text(md: str) -> str:
    text = md or ""
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1 (\2)", text)
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"\*\*(.*?)\*\*", r"\1", text)
    text = re.sub(r"\*(.*?)\*", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    return text


def _google_creds():
    from google.oauth2.credentials import Credentials

    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    refresh_token = os.getenv("GOOGLE_REFRESH_TOKEN", "").strip()
    token_uri = os.getenv("GOOGLE_TOKEN_URI", "https://oauth2.googleapis.com/token").strip()

    if not client_id or not client_secret or not refresh_token:
        raise RuntimeError("Credenciais do Google ausentes (GOOGLE_CLIENT_ID/SECRET/REFRESH_TOKEN)")

    scopes = [
        "https://www.googleapis.com/auth/documents",
        "https://www.googleapis.com/auth/drive.file",
    ]
    return Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri=token_uri,
        client_id=client_id,
        client_secret=client_secret,
        scopes=scopes,
    )


@mcp.tool()
def google_docs_create_from_markdown(title: str, markdown: str, folder_id: str | None = None) -> dict[str, Any]:
    from googleapiclient.discovery import build
    from google.auth.transport.requests import Request

    creds = _google_creds()
    creds.refresh(Request())

    docs = build("docs", "v1", credentials=creds, cache_discovery=False)
    drive = build("drive", "v3", credentials=creds, cache_discovery=False)

    doc = docs.documents().create(body={"title": title}).execute()
    document_id = doc.get("documentId")
    if not document_id:
        raise RuntimeError("Falha ao criar documento no Google Docs (sem documentId)")

    text = _md_to_text(markdown)
    docs.documents().batchUpdate(
        documentId=document_id,
        body={"requests": [{"insertText": {"location": {"index": 1}, "text": text}}]},
    ).execute()

    if folder_id:
        current = drive.files().get(fileId=document_id, fields="parents").execute()
        parents = ",".join(current.get("parents", []))
        drive.files().update(fileId=document_id, addParents=folder_id, removeParents=parents, fields="id,parents").execute()

    return {"document_id": document_id, "url": f"https://docs.google.com/document/d/{document_id}/edit", "title": title}


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
