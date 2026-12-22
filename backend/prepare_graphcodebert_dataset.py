"""Package separately supplied GraphCodeBERT split files into dataset.zip.

The source files remain read-only. The generated archive has the exact
dataset/data.jsonl, dataset/train.txt, dataset/valid.txt and dataset/test.txt
layout consumed by ``training_data.read_archive``.
"""
import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, help="Path to data.jsonl")
    parser.add_argument("--train", required=True, help="Path to train.txt")
    parser.add_argument("--valid", required=True, help="Path to valid.txt")
    parser.add_argument("--test", required=True, help="Path to test.txt")
    parser.add_argument("--output", required=True, help="New .zip destination")
    args = parser.parse_args()
    inputs = {"data.jsonl": Path(args.data), "train.txt": Path(args.train),
              "valid.txt": Path(args.valid), "test.txt": Path(args.test)}
    if any(not path.is_file() for path in inputs.values()):
        raise SystemExit("All four input files must exist")
    output = Path(args.output).resolve()
    if output.exists():
        raise SystemExit(f"Refusing to overwrite {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "x", compression=ZIP_DEFLATED) as archive:
        for name, path in inputs.items():
            archive.write(path, f"dataset/{name}")
    print(f"Created {output}")


if __name__ == "__main__":
    main()
