#!/usr/bin/env python3
"""Report downloaded ImgEdit parquet counts and unreadable files."""
from pathlib import Path

import pyarrow.parquet as pq


def main():
    root = Path(__file__).resolve().parents[1]
    files = sorted((root / 'data/parquet').glob('*.parquet'))
    total, bad = 0, []
    for path in files:
        try:
            total += pq.ParquetFile(path).metadata.num_rows
        except Exception as exc:
            bad.append((str(path), str(exc)))
    print('parquet files:', len(files), 'total rows:', total, 'bad:', bad[:5])
    if bad or not files:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
