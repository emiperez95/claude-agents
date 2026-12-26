#!/usr/bin/env python3
"""Merge every reviewer's findings into one anonymous, quote-checked list.

Usage: collect.py <runDir>

Writes findings.json (what the filter reads: no reviewer names) and who.json
(id -> reviewer, for the report only). A quote that is not in the text is marked,
because reviewers sometimes quote words that are not there.
"""
import hashlib, json, re, sys, unicodedata
from pathlib import Path


def norm(s):
    s = unicodedata.normalize("NFC", s).translate(str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "\u00a0": " "}))
    s = re.sub(r"\[([^\]]*)\]\((?:[^()]|\([^()]*\))*\)", r"\1", s)   # Markdown links
    s = re.sub(r"\\[a-zA-Z]+\*?|\\(?=[^\w\s])|[{}~]", " ", s)       # LaTeX commands, escapes
    s = re.sub(r"[*_`#>|]", "", s)
    return re.sub(r"\s+", "", s).lower()


def found(quote, text):
    quote = re.sub(r"""^\s*["'“‘«]+|["'”’»]+\s*$""", "", quote)
    pieces = [norm(p) for p in re.split(r"\s*(?:\[?\.{3}\]?|…)\s*", quote)]
    pieces = [p for p in pieces if p]
    return bool(pieces) and all(p in text for p in pieces)


def problems_in(raw):
    """Models sometimes wrap the JSON in a code fence or return the bare list."""
    doc = json.loads(re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", raw))
    problems = doc if isinstance(doc, list) else doc["problems"]
    if not isinstance(problems, list):
        raise TypeError("problems is not a list")
    return problems


def write(path, doc):
    path.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8", errors="replace")


def main():
    run = Path(sys.argv[1])
    text = norm((run / "text.md").read_text(encoding="utf-8"))
    prev = norm((run / "previous.md").read_text(encoding="utf-8")) if (run / "previous.md").is_file() else None
    rows, per, broken = [], {}, []
    for f in sorted((run / "findings").glob("*.json")):
        try:
            problems = problems_in(f.read_text(encoding="utf-8-sig"))
        except (ValueError, KeyError, TypeError):
            broken.append(f.name)
            continue
        per[f.stem] = len(problems)
        for p in problems:
            if not isinstance(p, dict) or not p.get("problem"):
                broken.append(f"{f.name}: entry without a problem")
                continue
            q, o = str(p.get("quote") or ""), str(p.get("source_quote") or "")
            row = {"quote": q, "other_quote": o, "problem": str(p["problem"]),
                   "severity": str(p.get("severity") or "medium").lower(),
                   "quote_in_text": found(q, text) if q else None}
            if o:
                row["other_quote_in_text"] = found(o, prev if prev is not None else text)
            rows.append((f.stem, row))
    # A stable order that does not reveal who said what.
    rows.sort(key=lambda r: hashlib.sha256((r[1]["problem"] + r[1]["quote"]).encode("utf-8", "replace")).hexdigest())
    write(run / "findings.json", [{"id": i, **r} for i, (_, r) in enumerate(rows)])
    write(run / "who.json", {str(i): w for i, (w, _) in enumerate(rows)})
    print(json.dumps({"ok": True, "total": len(rows), "perReviewer": per, "broken": broken,
                      "quotesNotFound": sum(r["quote_in_text"] is False for _, r in rows)}))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # the caller only sees this line, so it must say what broke
        print(json.dumps({"ok": False, "total": 0, "broken": [], "error": f"{type(e).__name__}: {e}"}))
        sys.exit(1)
