"""Build a fresh allowlisted upload directory from a reviewed checkout."""

import argparse
import re
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent


def stage(out):
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    for name in ("index.py", "requirements.txt", "vercel.json"):
        shutil.copyfile(HERE / name, out / name)
    runtime = out / "console" / "ops"
    runtime.mkdir(parents=True)
    (out / "console" / "__init__.py").touch()
    shutil.copyfile(
        HERE.parent / "console" / "lifecycle_contract.py", out / "console" / "lifecycle_contract.py"
    )
    for name in (
        "__init__.py",
        "api.py",
        "core.py",
        "preflight.py",
        "standalone.py",
        "lifecycle.py",
        "incidents.py",
    ):
        shutil.copyfile(HERE.parent / "console" / "ops" / name, runtime / name)
    (out / "ui" / "assets").mkdir(parents=True)
    shutil.copyfile(HERE / "dist" / "index.html", out / "ui" / "index.html")
    for suffix in ("css", "js"):
        (asset,) = (HERE / "dist" / "assets").glob("*." + suffix)
        if not re.fullmatch(r"index-[a-zA-Z0-9_-]+[.](js|css)", asset.name):
            raise ValueError("Unexpected asset")
        shutil.copyfile(asset, out / "ui" / "assets" / asset.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    stage(parser.parse_args().output)
