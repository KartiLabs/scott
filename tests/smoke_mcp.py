"""End-to-end smoke test: start bin/karti-hw over stdio (as Claude Code does) and call every tool.

Usage: python tests/smoke_mcp.py <path-to-product-repo>
Needs a Python with mcp installed (e.g. the server's own venv) and KiCad 10 on this machine.
"""
import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


async def main(repo: str) -> int:
    params = StdioServerParameters(command=str(ROOT / "bin" / "karti-hw"))
    failures = 0
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as s:
            await s.initialize()
            tools = sorted(t.name for t in (await s.list_tools()).tools)
            print("tools:", tools)
            calls = [
                ("project_info", {"repo": repo}),
                ("run_erc", {"repo": repo, "severity": "error", "limit": 3}),
                ("run_drc", {"repo": repo, "section": "unconnected_items", "limit": 2}),
                ("list_components", {"repo": repo, "reference_prefix": "U"}),
                ("lint_schematic", {"repo": repo, "limit": 2}),
                ("export_outputs", {"repo": repo, "outputs": ["pdf", "bom"]}),
                ("project_info", {"repo": "/definitely/not/a/repo"}),  # must fail cleanly
            ]
            for name, args in calls:
                r = await s.call_tool(name, args)
                data = r.structured_content or (json.loads(r.content[0].text) if r.content and r.content[0].text.startswith("{") else r.content[0].text)
                expected_error = args["repo"].startswith("/definitely")
                ok = r.is_error == expected_error
                failures += not ok
                print(f"\n=== {name} {'OK' if ok else 'FAIL'} (isError={r.is_error})")
                print(json.dumps(data, indent=1, default=str)[:900])
    return failures


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1])))
