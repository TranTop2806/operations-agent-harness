"""Build the files to upload to the root of a Hugging Face Static Space."""

import argparse
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]


def build(output):
    output.mkdir(parents=True, exist_ok=True)
    page = (ROOT / "ops/chat.html").read_text(encoding="utf-8")
    page = page.replace("{{mode}}", "Offline browser demo · mock tools")
    page = page.replace("<!-- Browser demo transport -->", '<script src="space-client.js"></script>')
    (output / "index.html").write_text(page, encoding="utf-8")
    for filename in ("space-client.js", "space-worker.js"):
        shutil.copyfile(ROOT / "deploy" / filename, output / filename)
    with ZipFile(output / "agent.zip", "w", compression=ZIP_DEFLATED) as bundle:
        for filename in ("ops/__init__.py", "ops/harness.py", "ops/models.py", "ops/tools.py",
                         "datasets/ops/fixtures.jsonl"):
            bundle.write(ROOT / filename, filename)
        bundle.write(ROOT / "deploy/browser_harness.py", "browser_harness.py")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    build(parser.parse_args().output)
