import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import get_settings
from app.core.http import json_default
from app.main import app


def main() -> None:
    get_settings()
    schema = app.openapi()
    out = Path(__file__).resolve().parent.parent / "docs" / "openapi.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(schema, indent=2, default=json_default), encoding="utf-8")
    print(f"wrote {out} with {len(schema.get('paths', {}))} paths")


if __name__ == "__main__":
    main()
