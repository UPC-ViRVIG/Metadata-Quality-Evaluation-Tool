"""
tools/build_language_subtags.py
-------------------------------
Rebuilds metrics/language_subtags.json from the IANA Language Subtag
Registry, the official list behind BCP 47 language tags.

Only what the language tag checks use is kept. To update the list,
download the registry and run, from the backend folder:

    python tools/build_language_subtags.py language-subtag-registry.txt

The registry is published at
https://www.iana.org/assignments/language-subtag-registry
"""

import json
import sys
from pathlib import Path

OUTPUT = (Path(__file__).parent.parent
          / "src" / "echoes_mqe" / "metrics" / "language_subtags.json")

SUBTAG_TYPES = ("language", "extlang", "script", "region", "variant")


def _records(text: str):
    """Yield each registry record as a dict of its first field values."""
    for block in text.split("%%"):
        record = {}
        for line in block.splitlines():
            # Lines starting with a space continue the previous field;
            # no field used here is ever long enough to be continued.
            if ":" in line and not line.startswith(" "):
                field, value = line.split(":", 1)
                record.setdefault(field, value.strip())
        if record:
            yield record


def build(text: str) -> dict:
    """
    Build the subtag lists from the registry text.

    Parameters
    ----------
    text : str
        Content of the registry file.

    Returns
    -------
    dict
        file_date, one sorted list per subtag type, ranges (reserved
        private-use subtags, as [first, last] pairs), grandfathered
        (irregular tags valid as a whole) and default_script (language
        to the script it is normally written in).
    """
    out = {"file_date": None}
    out.update({kind: [] for kind in SUBTAG_TYPES})
    out["ranges"] = {kind: [] for kind in SUBTAG_TYPES}
    out["grandfathered"] = []
    out["default_script"] = {}

    for record in _records(text):
        kind = record.get("Type")
        if "File-Date" in record:
            out["file_date"] = record["File-Date"]
        elif kind == "grandfathered":
            out["grandfathered"].append(record["Tag"].lower())
        elif kind in SUBTAG_TYPES:
            subtag = record["Subtag"].lower()
            if ".." in subtag:
                out["ranges"][kind].append(subtag.split(".."))
            else:
                out[kind].append(subtag)
            if kind == "language" and "Suppress-Script" in record:
                out["default_script"][subtag] = record["Suppress-Script"].lower()

    for kind in SUBTAG_TYPES:
        out[kind].sort()
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python tools/build_language_subtags.py REGISTRY_FILE")
    data = build(Path(sys.argv[1]).read_text(encoding="utf-8"))
    lines = [f"{json.dumps(k)}: {json.dumps(v, separators=(',', ':'))}"
             for k, v in data.items()]
    OUTPUT.write_text("{\n" + ",\n".join(lines) + "\n}\n",
                      encoding="utf-8", newline="\n")
    print(f"Wrote {OUTPUT} (registry dated {data['file_date']})")
