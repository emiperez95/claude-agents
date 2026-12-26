#!/usr/bin/env python3
"""Prepare one review run: a clean, frozen copy of the text plus its settings.

Usage:
  prep.py --draft FILE --slug NAME --level full|section|changes|sentences
          --profile blog|thesis|general [--external yes|no]
          [--section "Heading"] [--previous last|FILE] [--source PATH_OR_URL ...]

Prints one JSON object. Never writes next to the draft: everything goes to
$WRITING_REVIEW_HOME (default ~/.local/share/writing-review)/<slug>/.
"""
import argparse, datetime, difflib, html, json, os, re, sys, unicodedata
from pathlib import Path

HTML_TAGS = ("a|abbr|b|br|button|caption|cite|code|details|div|em|figcaption|figure|h[1-6]|hr|i|iframe|img|kbd|li|mark|ol|p|pre|"
             "s|section|small|source|span|strong|sub|summary|sup|table|tbody|td|th|thead|tr|u|ul|video")
# Only real tag syntax: "a<b and c>d" and "$n<p$ ... $m>3$" are the author's words.
TAG = re.compile(rf"""</?(?:{HTML_TAGS})(?:\s+(?:[\w:@.-]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'>]+)"""
                 r"""|(?:open|hidden|controls|async|defer|disabled|checked|allowfullscreen)\b))*\s*/?>""", re.I)

# Read left to right, so whatever opens first wins: a comment that holds code is a
# comment, and a comment inside a code block is code.
MD_TOKEN = re.compile(r"""
    (?P<keep> ^\ {0,3}(?P<bt>`{3,})[^`\n]*\n .*? (?: ^\ {0,3}(?P=bt)`*[ \t]*$ | \Z )
            | ^\ {0,3}(?P<td>~{3,})[^\n]*\n .*? (?: ^\ {0,3}(?P=td)~*[ \t]*$ | \Z )
            | (?<!`)(?P<c>`+)(?!`) (?:(?!\n[ \t]*\n).)*? (?<!`)(?P=c)(?!`) )
  | (?P<drop> <!--.*?--> | <(?P<sc>script|style)\b.*?</(?P=sc)\s*> )
""", re.S | re.M | re.X)

TEX_TOKEN = re.compile(r"""
    (?P<drop> \\begin\{comment\}.*?\\end\{comment\}[ \t]*\n?
            | ^[ \t]*%[^\n]*(?:\n|\Z) )
  | (?P<keep> \\begin\{(?P<env>verbatim\*?|Verbatim|lstlisting|minted)\}.*?\\end\{(?P=env)\}
            | \\lstinline(?:\[[^\]]*\])?\{[^}]*\}
            | \\(?:verb\*?|lstinline(?:\[[^\]]*\])?)(?P<d>[^\sA-Za-z0-9*{\[]).*?(?P=d)
            | \\(?:url|nolinkurl|path|href)\{[^}]*\}
            | \\. )
  | (?P<tail> %[^\n]* )
""", re.S | re.M | re.X)


def fail(msg):
    print(json.dumps({"ok": False, "error": msg}))
    sys.exit(1)


def frontmatter(s):
    """(title, description, rest). A '---' that opens no 'key:' block is a rule in the text."""
    m = re.match(r"---[ \t]*\n(?=[ \t]*(?:#[^\n]*\n[ \t]*)*[\w-]+[ \t]*:)(.*?)\n(?:---|\.\.\.)[ \t]*(?:\n|\Z)", s, re.S)
    if not m:
        return "", "", s
    got = {}
    lines = m.group(1).split("\n")
    for i, line in enumerate(lines):
        k = re.match(r"(title|description)[ \t]*:[ \t]*(.*)$", line)
        if not k:
            continue
        value = k.group(2).strip()
        if re.fullmatch(r"[>|][+-]?\d?", value) or not value:
            block = []
            for more in lines[i + 1:]:
                if more.strip() and not more.startswith((" ", "\t")):
                    break
                block.append(more.strip())
            value = " ".join(b for b in block if b)
        got[k.group(1)] = value.strip("\"'")
    return got.get("title", ""), got.get("description", ""), s[m.end():]


def clean_markdown(s):
    title, description, s = frontmatter(s)
    out, pos = [], 0

    def prose(t):
        t = re.sub(r"<iframe\b[^>]*?\btitle=\"([^\"]*)\"[^>]*>\s*</iframe>", r"[Embedded: \1]", t, flags=re.S)
        return html.unescape(TAG.sub("", t))

    for m in MD_TOKEN.finditer(s):
        out.append(prose(s[pos:m.start()]))
        if m.group("keep"):
            out.append(m.group("keep"))
        pos = m.end()
    out.append(prose(s[pos:]))
    body = "".join(out).strip()
    first = headings(body, False)[:1]
    head = "" if not title or (first and heading_key(first[0][1], False) == heading_key(title, False)) else f"# {title}\n\n"
    return head + (f"{description}\n\n" if description else "") + body + "\n"


def clean_tex(s, folder, seen=()):
    """Remove comments and put the files named by \\input and \\include in their place."""
    s = TEX_TOKEN.sub(lambda m: m.group("keep") or "", s)

    def inline(m):
        name = m.group(1).strip()
        f = folder / name
        if not f.suffix:
            f = f.with_suffix(".tex")
        elif f.suffix != ".tex" and not f.is_file():
            f = f.with_name(f.name + ".tex")
        if f.suffix != ".tex":
            return m.group(0)
        if not f.is_file():
            fail(f"the draft includes a file that was not found: {f}")
        f = f.resolve()
        if f in seen:
            fail(f"the draft includes {f} inside itself")
        return clean_tex(read(f), folder, (*seen, f))

    s = re.sub(r"\\(?:input|include|subfile)\{([^}]+)\}", inline, s)
    m = re.search(r"\\begin\{document\}(.*?)(?:\\end\{document\}|\Z)", s, re.S)
    if m:
        s = m.group(1)
    return re.sub(r"\n{3,}", "\n\n", s).strip() + "\n"


TEX_LEVEL = {"part": 0, "chapter": 1, "section": 2, "subsection": 3, "subsubsection": 4}


def heading_key(title, tex):
    if tex:
        title = re.sub(r"\\[a-zA-Z]+\*?", " ", title)
    return re.sub(r"\W+", " ", unicodedata.normalize("NFC", title)).strip().lower()


def headings(text, tex):
    """[(level, title, start)] for every heading that is not inside code."""
    blank = lambda m: re.sub(r"[^\n]", " ", m.group(0))
    out = []
    if tex:
        code = re.compile(r"\\begin\{(verbatim\*?|Verbatim|lstlisting|minted)\}.*?\\end\{\1\}", re.S)
        masked = code.sub(blank, text)
        for m in re.finditer(r"\\(part|chapter|section|subsection|subsubsection)\*?\s*(?:\[[^\]]*\])?\s*\{", masked):
            depth, i = 1, m.end()
            while i < len(text) and depth:
                depth += {"{": 1, "}": -1}.get(text[i], 0) if text[i - 1] != "\\" else 0
                i += 1
            out.append((TEX_LEVEL[m.group(1)], text[m.end():i - 1].strip(), m.start()))
        return out
    masked = MD_TOKEN.sub(lambda m: blank(m) if m.group("bt") or m.group("td") else m.group(0), text)
    for m in re.finditer(r"^ {0,3}(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$", masked, re.M):
        out.append((len(m.group(1)), m.group(2), m.start()))
    # Underlined headings: one line of text after a blank line, then === or ---.
    for m in re.finditer(r"(?:\A|\n[ \t]*\n)( {0,3}(?![#>|`~\-*+]|\d+[.)][ \t])\S[^\n]*)\n {0,3}(=+|-+)[ \t]*(?=\n|\Z)", masked):
        out.append((1 if m.group(2)[0] == "=" else 2, m.group(1).strip(), m.start(1)))
    return sorted(out, key=lambda h: h[2])


def cut_section(text, tex, wanted):
    hs = headings(text, tex)
    paths, stack = [], []
    for level, title, _ in hs:
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title))
        paths.append([t for _, t in stack])
    parts = [heading_key(w, tex) for w in re.split(r"\s+>\s+", wanted)]
    keys = [[heading_key(t, tex) for t in path] for path in paths]

    def fits(path, same):
        """The last part is the heading; the ones before it are above it, in order."""
        if not same(path[-1], parts[-1]):
            return False
        above = iter(path[:-1])
        return all(any(same(k, p) for k in above) for p in parts[:-1])

    hits = [i for i, k in enumerate(keys) if fits(k, lambda x, y: x == y)]
    hits = hits or [i for i, k in enumerate(keys) if fits(k, lambda x, y: y in x)]
    if len(hits) != 1:
        fail(f"section {wanted!r} matches {len(hits)} headings. Name one of these, with the part above it when a heading repeats: "
             + " | ".join(" > ".join(p) for p in paths))
    i = hits[0]
    repeated = sum(k[-1] == keys[i][-1] for k in keys) > 1
    end = next((h[2] for h in hs[i + 1:] if h[0] <= hs[i][0]), len(text))
    return " > ".join(paths[i]) if repeated else hs[i][1], text[hs[i][2]:end].strip() + "\n"


def read(p):
    try:
        return p.read_text(encoding="utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError:
        fail(f"{p} is not UTF-8 text. Export or convert it to UTF-8 .md, .txt or .tex first")


def load(path):
    p = Path(path).expanduser()
    if not p.is_file():
        fail(f"file not found: {p}")
    p = p.resolve()
    tex = p.suffix.lower() == ".tex"
    s = clean_tex(read(p), p.parent, (p,)) if tex else clean_markdown(read(p))
    if not s.strip():
        fail(f"no text left in {p} after removing markup and comments")
    return p, tex, s


def filled(brief):
    """False for the empty template."""
    s = re.sub(r"<!--.*?-->", "", brief, flags=re.S)
    s = re.sub(r"^#.*$|\*\*[^*\n]+:\*\*", "", s, flags=re.M)
    return bool(re.search(r"\w", s))


def write(path, s):
    path.write_text(s, encoding="utf-8", errors="replace")


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.error = fail
    a.add_argument("--draft", required=True)
    a.add_argument("--slug", required=True)
    a.add_argument("--level", required=True, choices=["full", "section", "changes", "sentences"])
    a.add_argument("--profile", required=True, choices=["blog", "thesis", "general"])
    a.add_argument("--external", choices=["yes", "no"])
    a.add_argument("--section")
    a.add_argument("--previous")
    a.add_argument("--source", action="append", default=[])
    o = a.parse_args()

    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,60}", o.slug):
        fail("slug must be lowercase letters, digits and hyphens")
    if o.level == "section" and not o.section:
        fail("--level section needs --section")
    if o.external is None:
        # Only a blog post is meant to be public. For anything else, sending the
        # text to OpenAI and Google has to be a decision someone made.
        if o.profile == "general":
            fail("--external yes|no is required for the general profile")
        o.external = "yes" if o.profile == "blog" else "no"

    draft, tex, text = load(o.draft)
    section = None
    if o.section:
        section, text = cut_section(text, tex, o.section)

    state = Path(os.environ.get("WRITING_REVIEW_HOME", "~/.local/share/writing-review")).expanduser().resolve() / o.slug
    runs = state / "runs"
    earlier = []
    if runs.is_dir():
        for d in sorted(runs.iterdir()):
            try:
                m = json.loads((d / "meta.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            # Only a version whose meaning was really reviewed counts: findings.json is
            # written at the end of a review, and a sentences pass does not check meaning.
            if (d / "findings.json").is_file() and m.get("level") != "sentences" \
                    and m.get("draft") == str(draft) and m.get("section") == section:
                earlier.append(d)

    previous = None
    if o.level == "changes":
        which = o.previous or "last"
        if which == "last":
            if not earlier:
                fail("no finished review of this draft to compare with; pass --previous FILE")
            previous = (earlier[-1] / "text.md").read_text(encoding="utf-8")
        else:
            _, ptex, previous = load(which)
            if o.section:
                _, previous = cut_section(previous, ptex, o.section)
        if previous == text:
            fail("the text has not changed since the version it is compared with")

    sources = [s if re.match(r"https?://", s) else str(Path(s).expanduser().resolve()) for s in o.source]
    missing = [s for s in sources if not re.match(r"https?://", s) and not Path(s).exists()]
    if missing:
        fail("source not found: " + ", ".join(missing))

    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3]
    run = runs / f"{stamp}-{o.level}"
    for sub in ("findings", "cold", "logs"):
        (run / sub).mkdir(parents=True)
    write(run / "text.md", text)
    if previous is not None:
        write(run / "previous.md", previous)
        write(run / "changes.diff", "".join(difflib.unified_diff(
            previous.splitlines(True), text.splitlines(True), "previous", "current", n=1)))
    for name in ("brief.md", "notes.md"):
        if (state / name).is_file():
            kept = read(state / name)
            if name != "brief.md" or filled(kept):
                write(run / name, kept)

    meta = {"draft": str(draft), "slug": o.slug, "level": o.level, "profile": o.profile,
            "external": o.external == "yes", "section": section, "sources": sources,
            "words": len(text.split()), "hasBrief": (run / "brief.md").is_file(),
            "hasNotes": (run / "notes.md").is_file(), "started": stamp}
    write(run / "meta.json", json.dumps(meta, indent=2, ensure_ascii=False))
    print(json.dumps({"ok": True, "runDir": str(run), "stateDir": str(state), **meta}))


if __name__ == "__main__":
    main()
