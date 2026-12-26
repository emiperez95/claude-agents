#!/usr/bin/env python3
"""State of one pre-writing plan. It shares its folder with calliope-writing-review.

Usage:
  plan.py start     --slug NAME     make the folder, brief.md and plan.md; never overwrites
  plan.py status    --slug NAME     what is written, what is open, which step is next
  plan.py challenge --slug NAME --profile blog|thesis|general [--external yes|no]
                                    freeze the plan in a run folder for the challenge

Prints one JSON object, also for errors. Files are in
$WRITING_REVIEW_HOME (default ~/.local/share/writing-review)/<slug>/.
"""
import argparse, datetime, json, os, re, sys, unicodedata
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
REVIEW = SKILL.parent / "calliope-writing-review"
END = r"(?=\s*(?:\.?$|[,;:(])|\s+[–—-])"
NOTHING = re.compile(r"(?:nothing(?: yet)?|none(?: yet)?|not yet|no|n/a|todo|tbd|pending|nada(?: todav[ií]a| a[uú]n| por ahora)?"
                     r"|todav[ií]a nada|a[uú]n nada|ningun[oa]?|ningún|pendiente|falta|\?+|-+|–|—)" + END, re.I)
CUT = re.compile(r"(?:cut|dropped|cortad[oa]|sacad[oa]|fuera|descartad[oa])" + END, re.I)
# The five lines of the brief, by how their label starts. The labels stay as in the template.
BRIEF = {"reader": "Reader", "main point": "Main point", "what they should": "What they should do or believe afterwards",
         "what i am not": "What I am NOT claiming", "how sure": "How sure I am, and why"}
STEPS = ("unload", "evidence", "challenge", "outline")


def fail(msg):
    print(json.dumps({"ok": False, "error": msg}, ensure_ascii=False))
    sys.exit(1)


def read(p):
    try:
        return p.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    except FileNotFoundError:
        return ""
    except UnicodeDecodeError:
        fail(f"{p} is not UTF-8 text")


def bare(s):
    return re.sub(r"<!--.*?-->", "", s, flags=re.S)


def plain(s):
    return re.sub(r"[*_`]", "", s).strip()


def key(s):
    s = re.sub(r"^\s*\d+[.)]\s+", "", unicodedata.normalize("NFC", plain(s)).replace("#", ""))
    return re.sub(r"\W+", " ", s).strip().lower()


def brief_lines(s):
    """{label: answer} for all five lines; an answer runs until the next label."""
    head = re.split(r"^#{1,6}[ \t]*\W*outline\b", s, maxsplit=1, flags=re.M | re.I)[0]
    label = re.compile(r"^[ \t]*(?:[-*+][ \t]+|\d+[.)][ \t]+)?[*_]{0,3}(" + "|".join(BRIEF) + r")\b[^:\n]*:[*_]{0,3}", re.M | re.I)
    hits = list(label.finditer(head))
    out = dict.fromkeys(BRIEF.values(), "")
    for m, after in zip(hits, hits[1:] + [None]):
        out[BRIEF[m.group(1).lower()]] = head[m.end():after.start() if after else len(head)].strip()
    return out


def outline(s):
    """[(heading, what the reader knows)] from '- Heading: line' or '1. Heading: line'."""
    m = re.search(r"^#{1,6}[ \t]*\W*outline\b[^\n]*\n(.*?)(?=^#{1,6}[ \t]|\Z)", s, re.S | re.M | re.I)
    out = []
    for m in re.finditer(r"^[ \t]*(?:[-*+]|\d+[.)])[ \t]+(.+)$", m.group(1) if m else "", re.M):
        line, gap = m.group(1).strip(), r"[ \t]*(?::(?=\s|$)|：|[ \t][–—-](?=\s))[ \t]*"
        # A colon ends the heading, so "Step 1: Setup" needs bold.
        b = re.match(rf"\*\*(.+?)\*\*(?:{gap}|$)(.*)$", line)
        head, rest = b.groups() if b else (re.split(gap, line, maxsplit=1) + [""])[:2]
        out.append((plain(head).rstrip(":").strip(), rest.strip()))
    return out


def claims(s):
    """(claims, rows that could not be read). Any table row with a claim id counts, whatever the heading above it."""
    out, unread = [], []
    for line in s.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", re.sub(r"^\||(?<!\\)\|$", "", line.strip()))]
        first = plain(cells[0]).rstrip(".:")
        if re.fullmatch(r"[Cc]?\d+", first):
            cells += [""] * (4 - len(cells))
            out.append({"id": "C" + first.lstrip("Cc"), "claim": cells[1], "support": cells[2], "section": cells[3]})
        elif first.lower() != "id" and re.search(r"\w", line):
            unread.append(line.strip()[:80])
    return out, unread


def decisions(s):
    """[(mark, text)] for the lines '- [mark] text', whatever the heading above them."""
    return [(m.group(1).lower(), m.group(2)) for m in re.finditer(r"^[ \t]*[-*+][ \t]+\[(\w+)\](.*)$", s, re.M)]


def live(cs):
    return [c for c in cs if not CUT.match(plain(c["section"]))]


def look(state):
    brief, plan = bare(read(state / "brief.md")), bare(read(state / "plan.md"))
    lines, heads, (rows, unread) = brief_lines(brief), outline(brief), claims(plan)
    cs, marks = live(rows), [m for m, _ in decisions(plan)]
    skipped = {w for m, t in decisions(plan) if m == "skipped" for w in STEPS if re.search(rf"\b{w}\b", t, re.I)}
    names = [key(h) for h, _ in heads]
    placed = lambda c: [key(p) for p in c["section"].split(";") if p.strip()]
    ids = [c["id"] for c in rows]
    st = {
        "hasUnload": bool(bare(read(state / "unload.md")).strip()),
        "briefOpen": [k for k, v in lines.items() if not re.search(r"\w", v)],
        "claims": len(cs),
        "unreadRows": unread,
        "repeatedIds": sorted({i for i in ids if ids.count(i) > 1}),
        "unsupported": [c["id"] for c in cs if not c["support"] or NOTHING.match(plain(c["support"]))],
        "supportNotAsked": [c["id"] for c in cs if not c["support"]],
        # An idea given early is logged as [early]. It does not stand for the challenge.
        "challenged": any(m in marks for m in ("open", "decided")) or bool(skipped & {"challenge", "evidence"}),
        "openPoints": marks.count("open"),
        "skipped": sorted(skipped),
        "sections": len(heads),
        "sectionsWithoutLine": [h for h, w in heads if not w],
        # Only once there is an outline: before that, no claim can have a place.
        "claimsWithoutPlace": [c["id"] for c in cs if heads and not (placed(c) and all(p in names for p in placed(c)))],
        "sectionsWithoutClaim": [h for h, _ in heads if not any(key(h) in placed(c) for c in cs)],
    }
    st["next"] = ("unload" if len(st["briefOpen"]) == 5 and not st["hasUnload"] and not cs and "unload" not in skipped else
                  "brief" if st["briefOpen"] else
                  "evidence" if unread or st["supportNotAsked"] or (not cs and "evidence" not in skipped) else
                  "challenge" if not st["challenged"] else
                  "decisions" if st["openPoints"] else
                  "outline" if (not heads and "outline" not in skipped) or st["sectionsWithoutLine"] or st["claimsWithoutPlace"] else
                  "draft")
    return st


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.error = fail
    a.add_argument("command", choices=["start", "status", "challenge"])
    a.add_argument("--slug", required=True)
    a.add_argument("--profile", choices=["blog", "thesis", "general"])
    a.add_argument("--external", choices=["yes", "no"])
    o = a.parse_args()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,60}", o.slug):
        fail("slug must be lowercase letters, digits and hyphens")
    if not (REVIEW / "scripts" / "run-reviewer.sh").is_file():
        fail(f"the calliope-writing-review skill was not found next to this one ({REVIEW})")
    state = Path(os.environ.get("WRITING_REVIEW_HOME", "~/.local/share/writing-review")).expanduser().resolve() / o.slug

    if o.command == "start":
        state.mkdir(parents=True, exist_ok=True)
        made = []
        for name, src in (("brief.md", REVIEW / "templates" / "brief.md"), ("plan.md", SKILL / "templates" / "plan.md")):
            if not (state / name).exists():
                (state / name).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
                made.append(name)
        print(json.dumps({"ok": True, "stateDir": str(state), "created": made, **look(state)}, ensure_ascii=False))
        return

    if not state.is_dir():
        fail(f"no plan called {o.slug!r}; run start first")
    st = look(state)
    if o.command == "status":
        print(json.dumps({"ok": True, "stateDir": str(state), **st}, ensure_ascii=False))
        return

    if not o.profile:
        fail("challenge needs --profile")
    if o.external is None:
        # Same rule as the review: only a blog post is meant to be public.
        if o.profile == "general":
            fail("--external yes|no is required for the general profile")
        o.external = "yes" if o.profile == "blog" else "no"
    if st["briefOpen"]:
        fail("the brief is not finished; open lines: " + ", ".join(st["briefOpen"]))
    if not st["claims"]:
        fail("plan.md has no claims yet")
    if st["unreadRows"]:
        fail("rows of the claims table without an id like C1: " + " / ".join(st["unreadRows"]))
    if st["repeatedIds"]:
        fail("claim ids used twice: " + ", ".join(st["repeatedIds"]))

    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3]
    run = state / "runs" / f"{stamp}-challenge"
    for sub in ("findings", "logs"):
        (run / sub).mkdir(parents=True)
    # What goes out is built from what was read, never copied as a block: the brief and the
    # claims that are still in. The raw notes, the decisions and the cut claims stay here.
    brief = bare(read(state / "brief.md"))
    cell = lambda v: re.sub(r"\s+", " ", v).replace("|", "\\|")
    text = "\n".join(["# Brief", ""] + [f"- **{k}:** {v}" for k, v in brief_lines(brief).items()]
                     + (["", "## Outline", ""] + [f"- **{h}**: {w}" for h, w in outline(brief)] if outline(brief) else [])
                     + ["", "## Claims", "", "| Id | Claim | Support | Section |", "|---|---|---|---|"]
                     + ["| " + " | ".join(cell(c[k]) for k in ("id", "claim", "support", "section")) + " |"
                        for c in live(claims(bare(read(state / "plan.md")))[0])]) + "\n"
    (run / "text.md").write_text(text, encoding="utf-8")
    meta = {"slug": o.slug, "level": "challenge", "profile": o.profile, "external": o.external == "yes", "started": stamp}
    (run / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "runDir": str(run), "stateDir": str(state), "skillDir": str(SKILL),
                      "runner": str(REVIEW / "scripts" / "run-reviewer.sh"), **meta}, ensure_ascii=False))


if __name__ == "__main__":
    main()
