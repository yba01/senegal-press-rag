import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings
from app.ingestion import write_artifacts


def main() -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description="Construit l'index FAISS versionné depuis le PDF source."
    )
    parser.add_argument("--pdf", type=Path, default=settings.pdf_path)
    parser.add_argument("--output", type=Path, default=settings.index_dir)
    args = parser.parse_args()
    manifest = write_artifacts(
        args.pdf,
        args.output,
        settings.embedding_model,
        settings.embedding_device,
        settings.embedding_batch_size,
        settings.index_version,
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
