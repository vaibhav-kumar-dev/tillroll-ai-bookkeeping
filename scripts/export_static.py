"""Writes the state the GitHub Pages demo starts from (docs/data.json)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import pipeline  # noqa: E402

out = Path(__file__).resolve().parents[1] / "web" / "public" / "data.json"
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps(pipeline.run(), separators=(",", ":")))
print(f"wrote {out} ({out.stat().st_size // 1024} KB)")
