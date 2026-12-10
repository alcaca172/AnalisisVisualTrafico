"""Build a local FAISS index from the project's curated Markdown knowledge."""
from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
KNOWLEDGE_DIR = ROOT / "knowledge"
INDEX_DIR = KNOWLEDGE_DIR / "index"
MODEL_NAME = "intfloat/multilingual-e5-base"


def load_chunks() -> list[dict[str, str]]:
    chunks = []
    for path in sorted(KNOWLEDGE_DIR.rglob("*.md")):
        if INDEX_DIR in path.parents:
            continue
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            continue
        chunks.append({
            "id": path.relative_to(KNOWLEDGE_DIR).as_posix(),
            "type": path.parent.name,
            "source": path.relative_to(ROOT).as_posix(),
            "text": text,
        })
    if not chunks:
        raise RuntimeError(f"No hay documentos Markdown en {KNOWLEDGE_DIR}")
    return chunks


def main() -> None:
    try:
        import faiss
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise SystemExit(
            "Faltan dependencias opcionales. Instala con "
            ".venv\\Scripts\\python.exe -m pip install -r requirements-ai.txt"
        ) from exc

    chunks = load_chunks()
    model = SentenceTransformer(MODEL_NAME)
    texts = ["passage: " + chunk["text"] for chunk in chunks]
    embeddings = model.encode(
        texts,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=True,
        batch_size=16,
    ).astype("float32")
    index = faiss.IndexFlatIP(embeddings.shape[1])
    index.add(embeddings)

    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    # FAISS's Windows bindings can mishandle non-ASCII absolute paths. Write to
    # an ASCII temp path, then copy with Python's Unicode-aware filesystem API.
    with tempfile.TemporaryDirectory(prefix="avd_faiss_") as temp_dir:
        staged_index = Path(temp_dir) / "knowledge.index"
        faiss.write_index(index, str(staged_index))
        shutil.copyfile(staged_index, INDEX_DIR / "knowledge.index")
    (INDEX_DIR / "chunks.json").write_text(
        json.dumps(chunks, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    digest = hashlib.sha256("\n".join(c["text"] for c in chunks).encode("utf-8")).hexdigest()
    manifest = {
        "model": MODEL_NAME,
        "dimension": int(embeddings.shape[1]),
        "chunks": len(chunks),
        "knowledge_sha256": digest,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    (INDEX_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
