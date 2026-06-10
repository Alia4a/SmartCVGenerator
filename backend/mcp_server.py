"""
SmartCV MCP Server
==================
Exposes four tools via the Model Context Protocol (stdio transport):

  1. search_jobs(query, location)      — direct JSearch query
  2. estimate_salary(cv_id, token)     — calls FastAPI /jobs/salary/{cv_id}
  3. match_cv_to_jobs(cv_id, token)    — calls FastAPI /jobs/match/{cv_id}
  4. generate_roadmap(target_role, timeline_months, token, cv_id?)
                                       — calls FastAPI /roadmap/generate

Run standalone:
    python backend/mcp_server.py

Register in .mcp.json at the project root for Claude Code integration.
"""
import asyncio
import json
import sys
import os

# Ensure the backend directory is on sys.path
sys.path.insert(0, os.path.dirname(__file__))

import httpx
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

from services.jobs import search_jobs as _search_jobs

API_BASE = "http://localhost:8000"

app = Server("smartcv")


# ── Tool definitions ──────────────────────────────────────────────

@app.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="search_jobs",
            description=(
                "Search for job listings in Saudi Arabia matching a query. "
                "Returns title, company, location, apply URL, and a short description."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "query":    {"type": "string", "description": "Job title or skill keywords"},
                    "location": {"type": "string", "description": "Location to search (default: Saudi Arabia)", "default": "Saudi Arabia"},
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="estimate_salary",
            description=(
                "Estimate the expected monthly salary range in SAR (Saudi Riyals) "
                "for a specific CV stored in SmartCV. Requires a valid JWT token."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "cv_id": {"type": "integer", "description": "SmartCV CV ID"},
                    "token": {"type": "string",  "description": "SmartCV JWT access token"},
                },
                "required": ["cv_id", "token"],
            },
        ),
        Tool(
            name="match_cv_to_jobs",
            description=(
                "Return Saudi Arabia job listings that match a specific CV in SmartCV. "
                "Results are cached for 30 minutes. Requires a valid JWT token."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "cv_id": {"type": "integer", "description": "SmartCV CV ID"},
                    "token": {"type": "string",  "description": "SmartCV JWT access token"},
                },
                "required": ["cv_id", "token"],
            },
        ),
        Tool(
            name="generate_roadmap",
            description=(
                "Generate a personalised career roadmap with milestone plans and Coursera "
                "course recommendations. Optionally attach a SmartCV CV for skill-aware planning. "
                "Requires a valid JWT token."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "target_role":     {"type": "string",  "description": "Target job role (e.g. 'Data Scientist')"},
                    "timeline_months": {"type": "integer", "description": "Timeline in months — must be 3, 6, 9, or 12", "default": 6},
                    "token":           {"type": "string",  "description": "SmartCV JWT access token"},
                    "cv_id":           {"type": "integer", "description": "Optional CV ID to personalise the roadmap"},
                },
                "required": ["target_role", "token"],
            },
        ),
    ]


# ── Tool call handlers ────────────────────────────────────────────

@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    if name == "search_jobs":
        query    = arguments["query"]
        location = arguments.get("location", "Saudi Arabia")

        try:
            jobs = await asyncio.to_thread(_search_jobs, query, location)
            return [TextContent(type="text", text=json.dumps(jobs, ensure_ascii=False, indent=2))]
        except Exception as e:
            return [TextContent(type="text", text=json.dumps({"error": str(e)}))]

    elif name == "estimate_salary":
        cv_id = int(arguments["cv_id"])
        token = arguments["token"]

        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.get(
                    f"{API_BASE}/jobs/salary/{cv_id}",
                    headers={"Authorization": f"Bearer {token}"},
                )
            resp.raise_for_status()
            return [TextContent(type="text", text=json.dumps(resp.json(), ensure_ascii=False, indent=2))]
        except httpx.HTTPStatusError as e:
            return [TextContent(type="text", text=json.dumps({"error": f"API {e.response.status_code}: check token and cv_id"}))]
        except Exception as e:
            return [TextContent(type="text", text=json.dumps({"error": str(e)}))]

    elif name == "match_cv_to_jobs":
        cv_id = int(arguments["cv_id"])
        token = arguments["token"]

        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.get(
                    f"{API_BASE}/jobs/match/{cv_id}",
                    headers={"Authorization": f"Bearer {token}"},
                )
            resp.raise_for_status()
            return [TextContent(type="text", text=json.dumps(resp.json(), ensure_ascii=False, indent=2))]
        except httpx.HTTPStatusError as e:
            return [TextContent(type="text", text=json.dumps({"error": f"API {e.response.status_code}: check token and cv_id"}))]
        except Exception as e:
            return [TextContent(type="text", text=json.dumps({"error": str(e)}))]

    elif name == "generate_roadmap":
        body: dict = {
            "target_role":     arguments["target_role"],
            "timeline_months": int(arguments.get("timeline_months", 6)),
        }
        if arguments.get("cv_id"):
            body["cv_id"] = int(arguments["cv_id"])
        token = arguments["token"]

        try:
            async with httpx.AsyncClient(timeout=60) as client:
                resp = await client.post(
                    f"{API_BASE}/roadmap/generate",
                    json=body,
                    headers={"Authorization": f"Bearer {token}"},
                )
            resp.raise_for_status()
            return [TextContent(type="text", text=json.dumps(resp.json(), ensure_ascii=False, indent=2))]
        except httpx.HTTPStatusError as e:
            return [TextContent(type="text", text=json.dumps({"error": f"API {e.response.status_code}"}))]
        except Exception as e:
            return [TextContent(type="text", text=json.dumps({"error": str(e)}))]

    else:
        return [TextContent(type="text", text=f"Unknown tool: {name}")]


# ── Entry point ───────────────────────────────────────────────────

async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
