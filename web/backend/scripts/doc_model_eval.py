"""Try a document-reading model on SAMPLE ID photos before real use. Run it once per model and compare.

    python scripts/doc_model_eval.py ./samples --url http://localhost:8000/v1 --model qwen3-vl

Use blank, masked or consenting-volunteer samples only, never real customers' IDs.
Name each file  <type>__<Name as printed>.<jpg|png>  where type is aadhaar, pan or passport, for example
    pan__Raju Kumar.jpg      aadhaar__Sita Devi.png      pan__Raju Kumar EDITED.jpg   (add EDITED if you doctored it)

It prints, per file, what the same checks as the live app decide. It never prints the full number or the name the
model read, and it writes nothing to disk. Photos go only to the --url server you give.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import kyc  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.errors import ApiError  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--url", required=True, help="OpenAI-compatible server you host, for example http://localhost:8000/v1")
    ap.add_argument("--model", required=True)
    ap.add_argument("--api-key", default="")
    a = ap.parse_args()

    s = get_settings()
    s.doc_check_enabled, s.doc_llm_url, s.doc_model, s.doc_llm_api_key = True, a.url, a.model, a.api_key

    files = sorted(p for p in Path(a.folder).iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"})
    if not files:
        print("No .jpg or .png files found.")
        return 1
    print(f"Model {a.model} at {a.url}\n")
    print(f"{'file':34} {'type':>5} {'number':>7} {'name':>6} {'edited?':>8} {'risk':>7} {'secs':>5}")
    n = right = 0
    for p in files:
        stem = p.stem
        doc, _, rest = stem.partition("__")
        if doc not in kyc.DOC_TYPES or not rest:
            print(f"{p.name[:34]:34} skipped: name it <type>__<Name>.jpg")
            continue
        expected_edit = rest.upper().endswith("EDITED")
        expected_name = rest[: -len("EDITED")].strip() if expected_edit else rest
        data = p.read_bytes()
        mime = kyc.sniff(data)
        if not mime:
            print(f"{p.name[:34]:34} not a JPEG or PNG")
            continue
        t0 = time.time()
        try:
            read = kyc.read_document(data, mime)
        except ApiError as e:
            print(f"{p.name[:34]:34} model error: {e.code}")
            continue
        f = kyc.features(doc, read, expected_name, None)
        risk = kyc.rules(f)["risk"]
        n += 1
        ok = f["type_matches"] and f["number_valid"] and (f["name_match"] or 0) >= 0.75 and f["looks_edited"] == expected_edit
        right += ok
        print(f"{p.name[:34]:34} {'ok' if f['type_matches'] else 'WRONG':>5} {'ok' if f['number_valid'] else 'BAD':>7} "
              f"{(f['name_match'] if f['name_match'] is not None else '-')!s:>6} {'yes' if f['looks_edited'] else 'no':>8} {risk:>7} {time.time() - t0:5.1f}")
    print(f"\n{right} of {n} files came out as expected (right type, valid number, name matches, edit flag as labelled).")
    print("An EDITED file counts as expected only if the model flagged it. A model that never flags edits will miss those.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
