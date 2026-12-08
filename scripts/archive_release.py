from __future__ import annotations

import argparse
import tempfile
import zipfile
from pathlib import Path

REQUIRED = {
    "README.md",
    "CHANGELOG.md",
    "ASSESSMENT_REQUIREMENTS.md",
    "ASSESSMENT_COMPLETION_REPORT.md",
    "requirements.txt",
    "data/synthetic_tickets.jsonl",
}


def create_and_verify(source: Path, archive: Path, project_name: str) -> None:
    source = source.resolve()
    archive = archive.resolve()
    archive.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as output:
        for file in sorted(source.rglob("*")):
            if file.is_file():
                entry = (Path(project_name) / file.relative_to(source)).as_posix()
                output.write(file, entry)

    with zipfile.ZipFile(archive, "r") as packaged:
        names = set(packaged.namelist())
        prefix = f"{project_name}/"
        missing = {prefix + name for name in REQUIRED} - names
        if missing:
            raise RuntimeError(f"Release archive is missing required entries: {sorted(missing)}")
        forbidden = [
            name for name in names
            if name == prefix + ".env"
            or name.startswith(prefix + ".venv/")
            or name.startswith(prefix + "__pycache__/")
            or name.startswith(prefix + ".pytest_cache/")
            or name.lower().endswith((".sqlite", ".sqlite3", ".db", ".log", ".pyc"))
        ]
        if forbidden:
            raise RuntimeError(f"Release archive contains excluded files: {sorted(forbidden)}")
        with tempfile.TemporaryDirectory(prefix="cehpoint-zip-check-") as temp_dir:
            packaged.extractall(temp_dir)
            extracted = Path(temp_dir) / project_name
            if not (extracted / "README.md").is_file():
                raise RuntimeError("Release archive extraction did not produce README.md")
            if sum(1 for _ in (extracted / "data" / "synthetic_tickets.jsonl").open(encoding="utf-8")) != 600:
                raise RuntimeError("Release archive does not contain all 600 synthetic ticket records")
            if not list((extracted / "tests").glob("test_*.py")):
                raise RuntimeError("Release archive does not contain the automated tests")


def main() -> None:
    parser = argparse.ArgumentParser(description="Create and verify the versioned helpdesk ZIP.")
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--project-name", default="Cehpoint-Multilingual-Helpdesk")
    args = parser.parse_args()
    create_and_verify(args.source, args.archive, args.project_name)
    print(f"Verified release archive: {args.archive.resolve()} ({args.archive.stat().st_size} bytes)")


if __name__ == "__main__":
    main()

