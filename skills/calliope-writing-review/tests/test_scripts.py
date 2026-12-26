#!/usr/bin/env python3
"""Offline tests for the scripts: no model is called. Run: python3 tests/test_scripts.py"""
import json, os, stat, subprocess, sys, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
FIX = SKILL / "tests" / "fixtures"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name).resolve()
        self.env = {**os.environ, "WRITING_REVIEW_HOME": str(self.dir / "state")}

    def tearDown(self):
        self.tmp.cleanup()

    def prep(self, draft, *args, ok=True, slug="t", level="full", profile="blog"):
        r = subprocess.run([sys.executable, SKILL / "scripts/prep.py", "--draft", str(draft), "--slug", slug,
                            "--level", level, "--profile", profile, *args], capture_output=True, text=True, env=self.env)
        out = json.loads(r.stdout)
        self.assertEqual(out["ok"], ok, out)
        return out

    def draft(self, text, name="d.md"):
        p = self.dir / name
        p.write_text(text, encoding="utf-8")
        return p

    def finish(self, out):
        """What the end of a real review leaves behind."""
        (Path(out["runDir"]) / "findings.json").write_text("[]")
        return out

    def text(self, out):
        return (Path(out["runDir"]) / "text.md").read_text(encoding="utf-8")


class Prep(Base):
    def test_markdown_is_cleaned_and_draft_untouched(self):
        src = ('---\ntitle: "T"\ndescription: "D"\nauthor: X\n---\n\nA <span data-x="1">word</span> &amp; <model>.\n'
               '<iframe src="x" title="A chart" height="1"></iframe>\n\n```html\n<div>&amp;</div>\n```\nUse `<b>`.\n')
        p = self.draft(src)
        t = self.text(self.prep(p))
        self.assertIn("# T\n\nD\n", t)
        self.assertIn("A word & <model>.", t)      # unknown tags are text
        self.assertIn("[Embedded: A chart]", t)
        self.assertIn("<div>&amp;</div>", t)       # code is left alone
        self.assertIn("`<b>`", t)
        self.assertNotIn("author", t)
        self.assertEqual(p.read_text(), src)

    def test_tex_comments_go_and_percent_stays(self):
        p = self.draft("\\begin{document}\n% TUTOR: x\n\\section{Uno}\nSubió 5\\% hoy. % nota\n\\end{document}\n", "d.tex")
        t = self.text(self.prep(p))
        self.assertIn("Subió 5\\% hoy.", t)
        self.assertNotIn("TUTOR", t)
        self.assertNotIn("nota", t)

    def test_section_stops_at_next_heading_and_ignores_code(self):
        p = self.draft("# A\n\n## Uno\nx\n\n```sh\n# not a heading\n```\n\n### Sub\ny\n\n## Dos\nz\n")
        out = self.prep(p, "--section", "uno", level="section")
        self.assertEqual(out["section"], "Uno")
        t = self.text(out)
        self.assertIn("# not a heading", t)
        self.assertIn("### Sub", t)
        self.assertNotIn("Dos", t)
        bad = self.prep(p, "--section", "Tres", level="section", ok=False)
        self.assertIn("A > Uno | A > Uno > Sub | A > Dos", bad["error"])

    def test_tex_section(self):
        p = self.draft("\\chapter{A}\n\\section{Uno}\nx\n\\subsection{S}\ny\n\\section{Dos}\nz\n", "d.tex")
        t = self.text(self.prep(p, "--section", "Uno", level="section"))
        self.assertIn("\\subsection{S}", t)
        self.assertNotIn("Dos", t)

    def test_external_defaults(self):
        p = self.draft("x\n")
        self.assertTrue(self.prep(p)["external"])
        self.assertFalse(self.prep(p, profile="thesis")["external"])
        self.assertTrue(self.prep(p, "--external", "yes", profile="thesis")["external"])
        self.assertIn("--external", self.prep(p, profile="general", ok=False)["error"])

    def test_changes_uses_last_run_of_same_draft(self):
        p, other = self.draft("one\n"), self.draft("other\n", "o.md")
        self.assertIn("no finished review", self.prep(p, level="changes", ok=False)["error"])
        self.finish(self.prep(p))
        self.finish(self.prep(other))
        self.assertIn("not changed", self.prep(p, level="changes", ok=False)["error"])
        p.write_text("two\n")
        self.prep(p, level="changes")                      # prepared, never finished
        self.finish(self.prep(p, level="sentences"))       # does not check meaning
        run = Path(self.prep(p, level="changes")["runDir"])
        self.assertEqual((run / "previous.md").read_text(), "one\n")
        self.assertIn("+two", (run / "changes.diff").read_text())

    def test_brief_is_copied_and_missing_source_fails(self):
        p = self.draft("x\n")
        self.assertFalse(self.prep(p)["hasBrief"])
        (self.dir / "state/t/brief.md").write_text("B")
        out = self.prep(p)
        self.assertTrue(out["hasBrief"])
        self.assertIn("source not found", self.prep(p, "--source", str(self.dir / "nope"), ok=False)["error"])

    def clean(self, src, name="d.md"):
        return self.text(self.prep(self.draft(src, name)))

    def test_less_than_signs_do_not_eat_text(self):
        for src in ("Let $n<p$ hold. IMPORTANT.\n\nMore.\n\nThen $m>3$ holds.\n",
                    "If a<b then stop. Never deploy on Friday. If c>d go.\n", "a<b and c>d\n"):
            self.assertEqual(self.clean(src), src)
        self.assertEqual(self.clean('<p class="x">A<br/>B <b>c</b> <details open>d</details></p>\n'), "AB c d\n")

    def test_comments_never_reach_the_copy(self):
        t = self.clean("A <!-- TUTOR: `foo` is SECRET --> B\n\n<!--\n```\nSECRET\n```\n-->\nC costs $5 <!-- SECRET --> or $6\n\n`<!-- shown -->`\n")
        self.assertNotIn("SECRET", t)
        self.assertIn("`<!-- shown -->`", t)
        t = self.clean("a \\\\% SECRET\n\\begin{comment}\nSECRET\n\\end{comment}\nb\n", "d.tex")
        self.assertNotIn("SECRET", t)
        self.assertIn("b", t)

    def test_tex_percent_that_is_not_a_comment(self):
        src = ("\\verb|50% off| and more. See \\url{http://x.org/a%20b} for it.\n"
               "\\begin{lstlisting}\nx = 5 % 2\n% kept\n\\end{lstlisting}\n")
        self.assertEqual(self.clean(src, "d.tex"), src)

    def test_tex_input_is_followed(self):
        (self.dir / "cap").mkdir()
        self.draft("\\section{Uno}\nHola. % SECRET\n\\input{cap/dos.tex}\n", "cap/uno.tex")
        self.draft("Chau.\n", "cap/dos.tex")
        t = self.clean("\\documentclass{x}\n\\begin{document}\n%\\input{cap/no}\n\\input{cap/uno}\n\\end{document}\n", "m.tex")
        self.assertEqual(t, "\\section{Uno}\nHola. \nChau.\n")
        bad = self.prep(self.draft("\\include{cap/tres}\n", "m.tex"), ok=False)
        self.assertIn("tres.tex", bad["error"])
        self.assertIn("inside itself", self.prep(self.draft("\\input{m}\n", "m.tex"), ok=False)["error"])

    def test_nested_and_odd_fences(self):
        for fence in ("````md\n```sh\n# inner\n```\n````", "~~~\n```\n# inner\n~~~", "```foo```", "``` js\nx = \"```\"\n# inner\n<b>k</b>\n```"):
            t = self.text(self.prep(self.draft(f"# A\n\n## Uno\n{fence}\nlast\n\n## Dos\nz\n"), "--section", "Uno", level="section"))
            self.assertIn("last", t, fence)
            self.assertIn(fence, t)
            self.assertNotIn("Dos", t, fence)

    def test_underlined_indented_and_repeated_headings(self):
        p = self.draft("T\n===\n\nCase A\n------\n\n  ### Results\na\n\nCase B\n---\n\n### Results\nb\n\n| x | y |\n|---|---|\n")
        self.assertIn("matches 2", self.prep(p, "--section", "Results", level="section", ok=False)["error"])
        out = self.prep(p, "--section", "Case B > Results", level="section")
        self.assertEqual(out["section"], "T > Case B > Results")
        self.assertIn("b\n", self.text(out))
        self.assertNotIn("a\n", self.text(self.prep(p, "--section", "case b", level="section")).replace("Case", ""))

    def test_tex_heading_with_a_command_inside(self):
        p = self.draft("\\section{Uso de \\texttt{foo} en CI}\nx\n\\section{Dos}\n", "d.tex")
        self.assertIn("x", self.text(self.prep(p, "--section", "Uso de foo en CI", level="section")))

    def test_frontmatter_variants(self):
        self.assertIn("Lost?", self.clean("---\n\nLost? Kept.\n\n---\n\nEnd\n"))
        t = self.clean("\ufeff--- \nkey: SECRET\ntitle: >-\n  Two\n  lines\ndescription: D\n---\n\nBody\n")
        self.assertEqual(t, "# Two lines\n\nD\n\nBody\n")
        self.assertEqual(self.clean("---\ntitle: Same\n---\n# Same\nx\n"), "# Same\nx\n")

    def test_not_utf8_is_an_error_message(self):
        p = self.dir / "l.tex"
        p.write_bytes("Introducción".encode("latin-1"))
        self.assertIn("UTF-8", self.prep(p, ok=False)["error"])

    def test_empty_template_is_not_a_brief_and_failed_prep_leaves_no_run(self):
        p = self.draft("x\n")
        self.prep(p, "--source", str(self.dir / "nope"), ok=False)
        self.assertFalse((self.dir / "state/t/runs").exists())
        (self.dir / "state/t").mkdir(parents=True)
        (self.dir / "state/t/brief.md").write_text((SKILL / "templates/brief.md").read_text())
        self.assertFalse(self.prep(p)["hasBrief"])
        (self.dir / "state/t/brief.md").write_text((FIX / "standups-brief.md").read_text())
        self.assertTrue(self.prep(p)["hasBrief"])

    def test_wrong_arguments_are_json_too(self):
        self.assertIn("--level", self.prep(self.draft("x\n"), level="chapter", ok=False)["error"])

    def test_bad_slug(self):
        self.assertIn("slug", self.prep(self.draft("x\n"), slug="../x", ok=False)["error"])


class Collect(Base):
    def test_merge_checks_quotes_and_hides_names(self):
        out = self.prep(self.draft("The **run** can’t start.\nIt [stops](u) at 5%.\n"))
        run = Path(out["runDir"])
        P = lambda q, s="", t="p": {"quote": q, "source_quote": s, "problem": t, "severity": "high"}
        (run / "findings/codex.threads.json").write_text(json.dumps({"problems": [
            P("The run can't start.", "It stops at 5%", "a"), P("never said", "", "b"), P("", "", "c")]}))
        (run / "findings/claude.evidence.json").write_text(json.dumps({"problems": [P("The run ... at 5%.", "", "d")]}))
        (run / "findings/bad.json").write_text("{")
        r = json.loads(subprocess.run([sys.executable, SKILL / "scripts/collect.py", run], capture_output=True, text=True).stdout)
        self.assertEqual((r["total"], r["quotesNotFound"], r["broken"]), (4, 1, ["bad.json"]))
        raw = (run / "findings.json").read_text()
        rows = {x["problem"]: x for x in json.loads(raw)}
        self.assertTrue(rows["a"]["quote_in_text"] and rows["a"]["other_quote_in_text"] and rows["d"]["quote_in_text"])
        self.assertFalse(rows["b"]["quote_in_text"])
        self.assertIsNone(rows["c"]["quote_in_text"])
        self.assertNotIn("codex", raw)
        self.assertEqual(sorted(json.loads((run / "who.json").read_text()).values()),
                         ["claude.evidence"] + ["codex.threads"] * 3)

    def collect(self, run):
        return json.loads(subprocess.run([sys.executable, SKILL / "scripts/collect.py", run], capture_output=True, text=True).stdout)

    def test_reply_shapes_that_models_get_wrong(self):
        run = Path(self.prep(self.draft("x\n"))["runDir"])
        one = {"quote": "x", "source_quote": "", "problem": "p", "severity": "low"}
        (run / "findings/a.json").write_text("```json\n" + json.dumps({"problems": [one]}) + "\n```")
        (run / "findings/b.json").write_text(json.dumps([one]))
        (run / "findings/c.json").write_text('{"problems": [{"quote": "bad \\ud83d", "problem": "q"}]}')
        r = self.collect(run)
        self.assertEqual((r["ok"], r["total"], r["broken"]), (True, 3, []))
        self.assertEqual(len(json.loads((run / "findings.json").read_text(encoding="utf-8"))), 3)
        self.assertFalse(self.collect(self.dir / "nowhere")["ok"])

    def test_quotes_that_are_there_are_found(self):
        import unicodedata
        run = Path(self.prep(self.draft(unicodedata.normalize("NFD", "Introducción") + " de 5\\*3, \\emph{muy} útil y [esto](http://a/b_(c)) va.\n"))["runDir"])
        qs = ["“Introducción de 5*3”", "muy útil", "esto va."]
        (run / "findings/a.json").write_text(json.dumps([{"quote": q, "problem": q} for q in qs]))
        self.assertEqual(self.collect(run)["quotesNotFound"], 0)

    def test_other_quote_is_checked_against_previous(self):
        p = self.draft("old words\n")
        self.finish(self.prep(p))
        p.write_text("new words\n")
        run = Path(self.prep(p, level="changes")["runDir"])
        (run / "findings/x.json").write_text(json.dumps({"problems": [
            {"quote": "new words", "source_quote": "old words", "problem": "p", "severity": "low"}]}))
        subprocess.run([sys.executable, SKILL / "scripts/collect.py", run], capture_output=True)
        self.assertTrue(json.loads((run / "findings.json").read_text())[0]["other_quote_in_text"])


class Runner(Base):
    """Uses fake codex and agy programs that record what they were sent."""

    def fake(self, name, body):
        b = self.dir / "bin"
        b.mkdir(exist_ok=True)
        f = b / name
        f.write_text("#!/usr/bin/env python3\nimport json, sys, time\nfrom pathlib import Path\n"
                     f"log = Path({str(self.dir)!r}) / '{name}.sent'\n" + body)
        f.chmod(f.stat().st_mode | stat.S_IXUSR)

    def setUp(self):
        super().setUp()
        self.fake("codex", """
if sys.argv[1] == 'debug':
    print(json.dumps({'models': [{'slug': s, 'visibility': 'list'} for s in ['gpt-6.3-astra', 'gpt-6.10-astra', 'gpt-7-sol']]})); sys.exit()
log.write_text(json.dumps(sys.argv))
Path(sys.argv[sys.argv.index('-o') + 1]).write_text(json.dumps({'problems': [{'quote': 'q', 'source_quote': '', 'problem': 'p', 'severity': 'low'}]}))
""")
        self.fake("agy", """
if sys.argv[1] == 'models':
    print('gemini-4-carbon-high\\tGemini Carbon'); sys.exit()
log.write_text(json.dumps(sys.argv))
print(json.dumps({'response': '```json\\n{"main_point": {"answer": "m", "quotes": []}}\\n```'}))
""")
        self.env["PATH"] = f"{self.dir / 'bin'}:{self.env['PATH']}"

    def run_it(self, who, task, run, **env):
        r = subprocess.run([SKILL / "scripts/run-reviewer.sh", who, task, run], capture_output=True, text=True, env={**self.env, **env})
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def make(self, *args, **kw):
        (self.dir / "state/t").mkdir(parents=True, exist_ok=True)
        (self.dir / "state/t/brief.md").write_text("SECRET BRIEF")
        return self.prep(self.draft("DRAFT WORDS\n"), *args, **kw)["runDir"]

    def test_nothing_is_sent_when_external_is_off(self):
        run = self.make(profile="thesis")
        for who in ("codex", "gemini"):
            r = self.run_it(who, "cold", run)
            self.assertFalse(r["ok"])
            self.assertIn("turned off", r["reason"])
            self.assertFalse((self.dir / f"{'agy' if who == 'gemini' else who}.sent").exists())

    def test_codex_picks_newest_and_writes_findings(self):
        run = self.make()
        r = self.run_it("codex", "threads", run)
        self.assertEqual((r["ok"], r["model"], r["count"]), (True, "gpt-6.10-astra", 1))
        sent = (self.dir / "codex.sent").read_text()
        self.assertIn("DRAFT WORDS", sent)
        self.assertNotIn("SECRET BRIEF", sent)
        self.run_it("codex", "structure", run)
        self.assertIn("SECRET BRIEF", (self.dir / "codex.sent").read_text())

    def test_gemini_reply_is_unwrapped_and_reader_is_blind(self):
        run = self.make()
        r = self.run_it("gemini", "cold", run)
        self.assertTrue(r["ok"], r)
        self.assertEqual(json.loads((Path(run) / "cold/gemini.json").read_text())["main_point"]["answer"], "m")
        self.assertNotIn("SECRET BRIEF", (self.dir / "agy.sent").read_text())

    def test_bad_reply_and_timeout_are_skips(self):
        run = self.make()
        self.fake("agy", "print('gemini-4-carbon-high x' if sys.argv[1] == 'models' else 'sorry')\n")
        self.assertIn("could not parse", self.run_it("gemini", "cold", run)["reason"])
        self.fake("agy", "print('gemini-4-carbon-high x') if sys.argv[1] == 'models' else time.sleep(20)\n")
        self.assertIn("timed out", self.run_it("gemini", "cold", run, CALLIOPE_TIMEOUT="1")["reason"])

    def test_failure_reason_never_repeats_the_draft(self):
        run = self.make()
        self.fake("codex", """
if sys.argv[1] == 'debug': print(json.dumps({'models': [{'slug': 'gpt-6-astra', 'visibility': 'list'}]})); sys.exit()
print('We hit an error in March, says the DRAFT'); print('\\n' * 20); print('ERROR: Not logged in'); sys.exit(1)
""")
        reason = self.run_it("codex", "threads", run)["reason"]
        self.assertIn("Not logged in", reason)
        self.assertNotIn("DRAFT", reason)


class Prompts(unittest.TestCase):
    def test_every_prompt_the_workflow_names_exists(self):
        import re
        js = (SKILL / "workflows/review.js").read_text()
        used = set(re.findall(r"P\('([a-z-]+)'\)", js)) | set(re.findall(r"claude\('([a-z-]+)'", js)) | set(re.findall(r"external\('\w+', '([a-z-]+)'", js))
        have = {p.stem for p in (SKILL / "prompts").glob("*.md")}
        self.assertEqual(used - {"cold"}, have - {"cold"})


if __name__ == "__main__":
    unittest.main()
