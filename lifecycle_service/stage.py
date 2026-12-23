"""Produce an independent, credential-free service directory, never the repository root."""

from pathlib import Path
from shutil import copyfile

HERE = Path(__file__).resolve().parent


def stage(out):
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    for folder in ("console", "console/backend", "ledger"):
        (out / folder).mkdir()
        (out / folder / "__init__.py").touch()
    for name in (
        "console/lifecycle_contract.py",
        "console/backend/lifecycle.py",
        "console/backend/monitoring.py",
        "console/backend/lifecycle_preview.py",
        "ledger/audit.py",
        "ledger/models.py",
        "ledger/platform_models.py",
    ):
        copyfile(HERE.parent / name, out / name)
    for name in ("index.py", "requirements.txt", "vercel.json"):
        copyfile(HERE / name, out / name)


if __name__ == "__main__":
    import sys

    stage(Path(sys.argv[1]))
