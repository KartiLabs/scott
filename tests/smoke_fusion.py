"""End-to-end Fusion test through the karti-hw MCP server and the KartiFusion add-in.

Creates a NEW document "KartiFusion test" with a parametric block, changes a parameter, checks the geometry
updated, exports STEP/3MF/STL into a scratch repo and saves a screenshot. Fusion must be open with KartiFusion
running. Usage: python tests/smoke_fusion.py <scratch-dir>
"""
import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]

BUILD = """
import adsk.core, adsk.fusion
doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
d = adsk.fusion.Design.cast(app.activeProduct)
d.designType = adsk.fusion.DesignTypes.ParametricDesignType
VI = adsk.core.ValueInput
d.userParameters.add('block_w', VI.createByString('40 mm'), 'mm', 'test block width')
d.userParameters.add('block_h', VI.createByString('12 mm'), 'mm', 'test block height')
r = d.rootComponent
sk = r.sketches.add(r.xYConstructionPlane)
sk.sketchCurves.sketchLines.addTwoPointRectangle(adsk.core.Point3D.create(0, 0, 0), adsk.core.Point3D.create(4, 3, 0))
ext = r.features.extrudeFeatures.addSimple(sk.profiles.item(0), VI.createByString('block_h'),
                                           adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
ext.bodies.item(0).name = 'test_block'
result = {'document': doc.name, 'bodies': r.bRepBodies.count}
"""

MEASURE = """
b = root.bRepBodies.itemByName('test_block').boundingBox
result = {'height_mm': round((b.maxPoint.z - b.minPoint.z) * 10, 3)}
"""


async def main(scratch: str) -> int:
    repo = Path(scratch)
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "karti.yml").write_text("name: Fusion test\ncodename: fusion-test\nkind: product\nphase: concept\n")
    fails = 0
    async with stdio_client(StdioServerParameters(command=str(ROOT / "bin" / "karti-hw"))) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()

            async def call(name, args=None, expect_error=False):
                nonlocal fails
                res = await s.call_tool(name, args or {})
                data = res.structured_content or res.content[0].text
                if isinstance(data, str) and data.lstrip().startswith(("{", "[")):
                    data = json.loads(data)
                ok = res.is_error == expect_error
                fails += not ok
                print(f"=== {name} {'OK' if ok else 'FAIL'}\n{json.dumps(data, indent=1, default=str)[:700]}\n")
                return data

            await call("fusion_status")
            await call("fusion_run", {"code": BUILD})
            await call("fusion_parameters")
            h1 = await call("fusion_run", {"code": MEASURE})
            await call("fusion_set_parameters", {"values": {"block_h": "20 mm"}})
            h2 = await call("fusion_run", {"code": MEASURE})
            got = (h2.get("result") or {}).get("height_mm") if isinstance(h2, dict) else None
            if got != 20.0:
                fails += 1
                print(f"!!! expected 20 mm after parameter change, got {got} (was {h1})")
            await call("fusion_export", {"repo": str(repo), "formats": ["step", "3mf", "stl"]})
            await call("fusion_screenshot", {"path": str(repo / "out" / "fusion-test.png")})
            await call("fusion_run", {"code": "raise ValueError('expected failure')"}, expect_error=True)
    return fails


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1])))
