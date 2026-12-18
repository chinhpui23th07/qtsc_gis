"""Build or verify the private B08.1 table. Never replace an existing snapshot."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from geospatial_ai.adapters.qtsc_energy import FOLDER, ROOT, TABLE, snapshot, verify


def build(output: Path = ROOT / FOLDER, root: Path = ROOT) -> dict:
    if output.exists():
        return verify(output, root)
    table, manifest = snapshot(root)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as work:
        staged = Path(work) / "snapshot"
        staged.mkdir()
        (staged / TABLE).write_bytes(table)
        (staged / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        result = verify(staged, root)
        staged.rename(output)
    return result


if __name__ == "__main__":
    result = build()
    print(f"Verified {result['row_count']} simulated daily records in {FOLDER / TABLE}.")
    print(f"SHA-256 {result['table_sha256']}")
