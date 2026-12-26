#!/usr/bin/env python3
"""Offline tests: no model is called. Run: python3 tests/test_plan.py"""
import json, os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
RUNNER = SKILL.parent / "calliope-writing-review" / "scripts" / "run-reviewer.sh"
PREP = SKILL.parent / "calliope-writing-review" / "scripts" / "prep.py"
FIX = SKILL / "tests" / "fixtures" / "standups"


class Plan(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name).resolve()
        self.env = {**os.environ, "WRITING_REVIEW_HOME": str(self.dir / "state")}
        self.state = self.dir / "state" / "t"

    def tearDown(self):
        self.tmp.cleanup()

    def plan(self, *args, ok=True):
        r = subprocess.run([sys.executable, SKILL / "scripts/plan.py", *args], capture_output=True, text=True, env=self.env)
        out = json.loads(r.stdout)
        self.assertEqual(out["ok"], ok, out)
        return out

    def status(self):
        return self.plan("status", "--slug", "t")

    def fixture(self):
        self.plan("start", "--slug", "t")
        for name in ("brief.md", "plan.md"):
            shutil.copy(FIX / name, self.state / name)

    def edit(self, name, old, new):
        p = self.state / name
        s = p.read_text(encoding="utf-8")
        self.assertIn(old, s)
        p.write_text(s.replace(old, new), encoding="utf-8")

    def test_start_creates_and_never_overwrites(self):
        out = self.plan("start", "--slug", "t")
        self.assertEqual(out["created"], ["brief.md", "plan.md"])
        self.assertEqual(out["next"], "unload")
        self.assertEqual(len(out["briefOpen"]), 5)
        self.assertEqual((out["claims"], out["sections"], out["challenged"]), (0, 0, False))   # template comments do not count
        (self.state / "brief.md").write_text("mine")
        self.assertEqual(self.plan("start", "--slug", "t")["created"], [])
        self.assertEqual((self.state / "brief.md").read_text(), "mine")

    def test_steps_follow_each_other(self):
        self.plan("start", "--slug", "t")
        (self.state / "unload.md").write_text("things")
        self.assertEqual(self.status()["next"], "brief")
        shutil.copy(FIX / "brief.md", self.state / "brief.md")
        self.assertEqual(self.status()["next"], "evidence")
        shutil.copy(FIX / "plan.md", self.state / "plan.md")
        st = self.status()
        self.edit("plan.md", "| asked three people |", "| |")
        self.assertEqual((self.status()["supportNotAsked"], self.status()["next"]), (["C2"], "evidence"))
        self.edit("plan.md", "10 minutes a day | |", "10 minutes a day | asked three people |")
        self.assertEqual((st["next"], st["unsupported"], st["claimsWithoutPlace"]), ("challenge", ["C5"], []))
        self.edit("plan.md", "## Decisions", "## Decisions\n\n- [early] 2026-12-26: an idea they asked for. From: agent.\n")
        self.assertEqual(self.status()["next"], "challenge")      # an early idea is not the challenge
        self.edit("plan.md", "- [early]", "- [open] 2026-12-26, C1: the hour does not add up. From: agent.\n- [early]")
        st = self.status()
        self.assertEqual((st["openPoints"], st["next"]), (1, "decisions"))
        self.edit("plan.md", "- [open]", "- [decided]")
        self.assertEqual(self.status()["next"], "outline")
        self.edit("brief.md", "## Outline", "## Outline\n\n- Intro: why I looked\n- **Step 1: The numbers**: what we measured\n- Limits:")
        self.edit("plan.md", "calendar, 6 weeks | |", "calendar, 6 weeks | Step 1: the numbers |")
        self.edit("plan.md", "asked three people | |", "asked three people | Step 1: The numbers; Limits |")
        self.edit("plan.md", "nothing yet | |", "nothing yet | cut |")
        self.edit("plan.md", "week 6 | |", "week 6 | Ending |")
        st = self.status()
        self.assertEqual(st["claimsWithoutPlace"], ["C3", "C4", "C6"])
        self.assertEqual((st["sectionsWithoutLine"], st["sectionsWithoutClaim"]), (["Limits"], ["Intro"]))
        self.assertEqual((st["claims"], st["unsupported"], st["next"]), (5, [], "outline"))   # a cut claim needs nothing
        for tail in ("written updates | own experience | |", "for them too | own experience | |"):
            self.edit("plan.md", tail, tail[:-1] + "Limits |")
        self.edit("plan.md", "| Ending |", "| Limits |")
        self.edit("brief.md", "- Limits:", "- Limits: where it stops")
        self.assertEqual(self.status()["next"], "draft")

    def test_support_words(self):
        self.fixture()
        for word, open_ in (("Nothing", True), ("", True), ("todo", True), ("nada todavía", True), ("`nothing yet`", True), ("nothing yet, ask Ana", True),
                            ("**none yet**", True), ("n/a", True), ("pendiente", True), ("nothing-to-hide.md", False), ("notes.md", False),
                            ("no-meeting survey 2026", False), ("https://x.org/a?b=1", False)):
            self.edit("plan.md", "| own experience | |\n| C4", f"| {word} | |\n| C4")
            self.assertEqual("C3" in self.status()["unsupported"], open_, word)
            shutil.copy(FIX / "plan.md", self.state / "plan.md")

    def test_challenge_freezes_the_plan_without_private_parts(self):
        self.fixture()
        (self.state / "unload.md").write_text("PRIVATE NOTES")
        self.edit("brief.md", "- **Reader:**", "<!-- PRIVATE COMMENT -->\n- **Reader:**")
        self.edit("plan.md", "## Decisions", "## Decisions\n\n- PRIVATE DECISION")
        out = self.plan("challenge", "--slug", "t", "--profile", "blog")
        text = (Path(out["runDir"]) / "text.md").read_text(encoding="utf-8")
        self.assertIn("about an hour per person", text)
        self.assertIn("| C6 |", text)
        self.assertNotIn("PRIVATE", text)
        self.assertNotIn("## Outline", text)     # an empty outline is not sent as if it said something
        self.assertTrue(out["external"])
        self.assertTrue(Path(out["runner"]).is_file())

    def test_decisions_never_leave_whatever_the_headings_look_like(self):
        for heading in ("### Decisions", "# Decisions", "##Decisions", "**Decisions**", "## Decisiones"):
            self.fixture()
            self.edit("plan.md", "## Decisions", f"{heading}\n\n- [decided] 2026-12-26, C1: PRIVATE client. From: author.")
            self.edit("plan.md", "## Claims", "### Afirmaciones")
            out = self.plan("challenge", "--slug", "t", "--profile", "blog")
            text = (Path(out["runDir"]) / "text.md").read_text(encoding="utf-8")
            self.assertNotIn("PRIVATE", text, heading)
            self.assertIn("| C6 |", text)
            self.assertTrue(self.status()["challenged"])

    def test_cut_claims_stay_here(self):
        for word in ("cut", "`cut`", "cut (too weak)", "**Cut**", "descartada"):
            self.fixture()
            self.edit("plan.md", "| calendar, 6 weeks | |", f"| PRIVATE | {word} |")
            text = (Path(self.plan("challenge", "--slug", "t", "--profile", "blog")["runDir"]) / "text.md").read_text()
            self.assertNotIn("PRIVATE", text, word)
            self.assertEqual(self.status()["claims"], 5, word)

    def test_brief_as_people_type_it(self):
        self.fixture()
        good = (self.state / "brief.md").read_text()
        for change in (lambda s: s.replace("- **", "1. **"), lambda s: s.replace("- **", "**"), lambda s: s.replace("**", ""),
                       lambda s: s.replace("fairly sure, we", "\n- **Measured:** six weeks\n- **Felt:** we"),
                       lambda s: s.replace("**Reader:** engineering", "**reader**: engineering")):
            (self.state / "brief.md").write_text(change(good))
            self.assertEqual(self.status()["briefOpen"], [], change(good)[:300])
        self.assertEqual(self.status()["next"], "challenge")
        import re
        for line in ("- Main point:\n", ""):                 # emptied, or deleted
            (self.state / "brief.md").write_text(re.sub(r"- \*\*Main point.*\n", line, good))
            self.assertEqual(self.status()["briefOpen"], ["Main point"])
            self.plan("challenge", "--slug", "t", "--profile", "blog", ok=False)

    def test_claim_ids_as_people_type_them(self):
        self.fixture()
        for i in ("**C1**", "c1", "C1.", "`C1`", "1"):
            self.edit("plan.md", "| C1 |", f"| {i} |")
            st = self.status()
            self.assertEqual((st["claims"], st["unreadRows"]), (6, []), i)
            shutil.copy(FIX / "plan.md", self.state / "plan.md")
        self.edit("plan.md", "| C1 |", "| |")
        self.assertEqual(len(self.status()["unreadRows"]), 1)      # never dropped in silence
        self.assertEqual(self.status()["next"], "evidence")
        self.plan("challenge", "--slug", "t", "--profile", "blog", ok=False)

    def test_outline_as_people_type_it(self):
        self.fixture()
        for line, cell in (("1. Intro: why", "1. Intro"), ("- Intro — why", "Intro"), ("- Intro：why", "intro"),
                           ("- **Why** standups fail: they learn x", "Why standups fail"), ("- **Step 1: Setup** - x", "Step 1: Setup")):
            self.edit("brief.md", "## Outline", f"## Outline\n\n{line}")
            self.edit("plan.md", "calendar, 6 weeks | |", f"calendar, 6 weeks | {cell} |")
            st = self.status()
            self.assertEqual((st["sectionsWithoutLine"], st["sectionsWithoutClaim"]), ([], []), line)
            self.assertNotIn("C1", st["claimsWithoutPlace"], line)
            self.fixture()

    def test_short_path_reaches_the_draft(self):
        self.plan("start", "--slug", "t")
        shutil.copy(FIX / "brief.md", self.state / "brief.md")
        self.edit("brief.md", "## Outline", "## Outline\n\n- Intro: why")
        self.assertEqual(self.status()["next"], "evidence")
        self.edit("plan.md", "## Decisions", "## Decisions\n\n- [skipped] 2026-12-26, evidence")
        self.assertEqual(self.status()["next"], "draft")

    def test_external_defaults(self):
        self.fixture()
        self.assertFalse(self.plan("challenge", "--slug", "t", "--profile", "thesis")["external"])
        self.plan("challenge", "--slug", "t", "--profile", "general", ok=False)
        self.plan("challenge", "--slug", "t", ok=False)

    def test_challenge_needs_a_brief_and_claims(self):
        self.plan("start", "--slug", "t")
        self.assertIn("Main point", self.plan("challenge", "--slug", "t", "--profile", "blog", ok=False)["error"])
        shutil.copy(FIX / "brief.md", self.state / "brief.md")
        self.assertIn("no claims", self.plan("challenge", "--slug", "t", "--profile", "blog", ok=False)["error"])

    def test_errors_are_json(self):
        self.plan("status", "--slug", "nope", ok=False)
        self.plan("status", "--slug", "Bad Slug", ok=False)
        self.plan("nonsense", ok=False)

    def runner(self, run, reply):
        fake = self.dir / "bin" / "codex"
        fake.parent.mkdir(exist_ok=True)
        fake.write_text(f"""#!{sys.executable}
import json, sys
if sys.argv[1] == "debug":
    print(json.dumps({{"models": [{{"slug": "gpt-6.3-astra", "visibility": "list"}}]}})); sys.exit()
a = sys.argv
open({str(self.dir / 'sent')!r}, "w").write(json.dumps(a))
open(a[a.index("-o") + 1], "w").write({reply!r})
""")
        fake.chmod(0o755)
        r = subprocess.run([RUNNER, "codex", "challenge", run, SKILL], capture_output=True, text=True,
                           env={**self.env, "PATH": f"{fake.parent}:{os.environ['PATH']}"})
        return json.loads(r.stdout)

    def test_runner_uses_this_skills_prompt_and_schema(self):
        self.fixture()
        run = self.plan("challenge", "--slug", "t", "--profile", "blog")["runDir"]
        point = {"kind": "objection", "about": "C1", "point": "p", "matters": "m", "question": "q"}
        r = self.runner(run, json.dumps({"points": [point]}))
        self.assertEqual((r["ok"], r["count"]), (True, 1), r)
        sent = (self.dir / "sent").read_text()
        self.assertIn("<plan>", sent)
        self.assertNotIn("<draft>", sent)
        self.assertIn("schema-challenge.json", sent)
        self.assertEqual(json.loads((Path(run) / "findings/codex.challenge.json").read_text())["points"], [point])
        for bad in ("sorry", '{"points": null}'):
            self.assertFalse(self.runner(run, bad)["ok"], bad)

    def test_runner_sends_nothing_when_external_is_off(self):
        self.fixture()
        run = self.plan("challenge", "--slug", "t", "--profile", "thesis")["runDir"]
        self.assertFalse(self.runner(run, "{}")["ok"])
        self.assertFalse((self.dir / "sent").exists())

    def test_review_uses_the_brief_and_ignores_the_challenge_run(self):
        self.fixture()
        self.plan("challenge", "--slug", "t", "--profile", "blog")
        draft = self.dir / "d.md"
        draft.write_text("# A\n\ntext\n")
        def prep(level):
            r = subprocess.run([sys.executable, PREP, "--draft", draft, "--slug", "t", "--level", level, "--profile", "blog"],
                               capture_output=True, text=True, env=self.env)
            return json.loads(r.stdout)
        self.assertTrue(prep("full")["hasBrief"])
        self.assertIn("no finished review", prep("changes")["error"])


if __name__ == "__main__":
    unittest.main()
