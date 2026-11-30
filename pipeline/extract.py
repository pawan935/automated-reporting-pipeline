"""Find new export files and read them safely."""
import hashlib
import logging
from pathlib import Path

import pandas as pd

log = logging.getLogger(__name__)


def file_hash(path: Path) -> str:
    """Content hash - identifies the same file even if it is re-sent under another name."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def list_incoming(folder: Path) -> list[Path]:
    # case-insensitive sort so the processing order is identical on Windows and Linux
    files = sorted((p for p in folder.glob("*.csv") if p.is_file()), key=lambda p: p.name.lower())
    log.info("found %d file(s) in %s", len(files), folder)
    return files


def read_export(path: Path) -> pd.DataFrame:
    # read everything as text first: type problems are the validator's job, not a crash
    df = pd.read_csv(path, dtype=str, keep_default_na=True)
    df.columns = [c.strip().lower() for c in df.columns]
    df = df.apply(lambda s: s.str.strip() if s.dtype == object else s)
    return df
