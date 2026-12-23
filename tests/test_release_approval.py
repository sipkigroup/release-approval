"""Unit tests of release_approval.py without a server, without GitHub and without the network (standard library only).

What they cover: reading the inputs (file patterns, destination, version from the tag), escaping of text that reaches the log, the
facts of the run given to the verifier, and the refusals that happen before anything is sent (no anchor, http://, no agent, ttl,
no OIDC token). The exchange with the server and the receipt check are tested in the Deus Witness repository against a real server.
Run: python -m unittest discover -s tests -v
"""
import base64
import contextlib
import hashlib
import importlib.util
import io
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("release_approval", os.path.join(ROOT, "release_approval.py"))
ra = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ra)

ENV_KEYS = ("GITHUB_ACTIONS", "GITHUB_REF", "GITHUB_OUTPUT", "GITHUB_STEP_SUMMARY", "GITHUB_REPOSITORY", "GITHUB_REPOSITORY_ID",
            "GITHUB_REPOSITORY_OWNER_ID", "GITHUB_SHA", "ACTIONS_ID_TOKEN_REQUEST_URL", "ACTIONS_ID_TOKEN_REQUEST_TOKEN",
            "DW_FILES", "DW_DEST", "DW_SERVER", "DW_AGENT", "DW_VERSION", "DW_TTL", "DW_OWNER_KID", "DW_TRUST_HEAD", "DW_TSA_ROOTS",
            "DW_OUT", "DW_VERIFIER", "DW_ALLOW_HTTP", "DW_AUDIENCE", "DW_WAIT", "DW_POLL_INTERVAL", "DW_ARTIFACT_NAME", "GITHUB_RUN_ID")
KID = "ab" * 32


class Base(unittest.TestCase):
    def setUp(self):
        self._env = {k: os.environ.pop(k) for k in ENV_KEYS if k in os.environ}
        self._cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)

    def tearDown(self):
        os.chdir(self._cwd)
        self.tmp.cleanup()
        for k in ENV_KEYS:
            os.environ.pop(k, None)
        os.environ.update(self._env)

    def write(self, path, data=b"x"):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)

    def fail_code(self, fn, *args):
        with self.assertRaises(ra.Fail) as c:
            fn(*args)
        return c.exception.code, str(c.exception)


class Inputs(Base):
    def test_split_list_spaces_commas_newlines(self):
        self.assertEqual(ra.split_list(" dist/*  a,b\nc\n"), ["dist/*", "a", "b", "c"])
        self.assertEqual(ra.split_list(""), [])
        self.assertEqual(ra.split_list(None), [])

    def test_files_hashed_sorted_directories_skipped(self):
        self.write("dist/b.whl", b"bbb")
        self.write("dist/a.tar.gz", b"")
        os.makedirs("dist/sub")
        got = ra.files_of("dist/*")
        self.assertEqual([f["name"] for f in got], ["a.tar.gz", "b.whl"])
        self.assertEqual(got[1]["sha256"], hashlib.sha256(b"bbb").hexdigest())
        self.assertEqual(got[1]["size"], 3)
        self.assertEqual(got[0]["sha256"], hashlib.sha256(b"").hexdigest())

    def test_the_same_file_twice_counts_once(self):
        self.write("dist/a.whl")
        self.assertEqual(len(ra.files_of("dist/* dist/a.whl")), 1)

    def test_no_match_refused(self):
        code, msg = self.fail_code(ra.files_of, "dist/*")
        self.assertEqual(code, ra.EXIT_ERROR)
        self.assertIn("no file matches", msg)

    def test_only_directories_refused(self):
        os.makedirs("dist/sub")
        self.assertEqual(self.fail_code(ra.files_of, "dist/*")[0], ra.EXIT_ERROR)

    def test_two_files_with_one_base_name_refused(self):
        self.write("a/pkg.whl", b"1")
        self.write("b/pkg.whl", b"2")
        code, msg = self.fail_code(ra.files_of, "a/* b/*")
        self.assertEqual(code, ra.EXIT_ERROR)
        self.assertIn("two files named pkg.whl", msg)

    def test_file_names_outside_printable_ascii_refused(self):
        for name in ("with space.whl", "line\nbreak.whl", "back\\slash.whl", "café.whl"):
            with self.subTest(name=name):
                d = tempfile.mkdtemp(dir=".")
                try:
                    self.write(os.path.join(d, name))
                except OSError:
                    self.skipTest("the file system refuses %r" % name)
                self.assertEqual(self.fail_code(ra.files_of, d + "/*")[0], ra.EXIT_ERROR)

    def test_too_many_files_refused_before_hashing(self):
        for i in range(ra.MAX_FILES + 1):
            self.write("dist/f%03d" % i)
        code, msg = self.fail_code(ra.files_of, "dist/*")
        self.assertEqual(code, ra.EXIT_ERROR)
        self.assertIn("%d" % (ra.MAX_FILES + 1), msg)

    def test_destination(self):
        self.assertEqual(ra.dest_of("pypi:fastcsv"), {"registry": "pypi", "name": "fastcsv"})
        self.assertEqual(ra.dest_of("github-release:o/r"), {"registry": "github-releases", "name": "o/r"})
        self.assertEqual(ra.dest_of("ghcr:o/img:tag"), {"registry": "ghcr", "name": "o/img:tag"})
        for bad in ("", "fastcsv", None):
            with self.subTest(bad=bad):
                self.assertEqual(self.fail_code(ra.dest_of, bad)[0], ra.EXIT_ERROR)

    def test_version_from_input_or_tag(self):
        self.assertEqual(ra.version_of("2.0.0rc1"), "2.0.0rc1")
        os.environ["GITHUB_REF"] = "refs/tags/v1.2.0"
        self.assertEqual(ra.version_of(""), "1.2.0")
        os.environ["GITHUB_REF"] = "refs/tags/vnext"
        self.assertEqual(ra.version_of(""), "vnext")
        os.environ["GITHUB_REF"] = "refs/tags/1.2.0"
        self.assertEqual(ra.version_of(""), "1.2.0")
        os.environ["GITHUB_REF"] = "refs/heads/main"
        self.assertEqual(self.fail_code(ra.version_of, "")[0], ra.EXIT_ERROR)
        del os.environ["GITHUB_REF"]
        self.assertEqual(self.fail_code(ra.version_of, "")[0], ra.EXIT_ERROR)


class Output(Base):
    def test_escape_cannot_start_a_workflow_command(self):
        self.assertEqual(ra.esc("a%b\r\n::error::x"), "a%25b%0D%0A::error::x")
        self.assertNotIn("\n", ra.esc("x\ny"))

    def test_annotate_outside_github_is_plain_and_escaped(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            ra.annotate("error", "bad\n::set-output name=x::y")
        self.assertEqual(buf.getvalue(), "error: bad%0A::set-output name=x::y\n")

    def test_mask_only_on_github(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            ra.mask("s3cret")
        self.assertEqual(buf.getvalue(), "")
        os.environ["GITHUB_ACTIONS"] = "true"
        with contextlib.redirect_stdout(buf):
            ra.mask("s3cret")
        self.assertEqual(buf.getvalue(), "::add-mask::s3cret\n")

    def test_outputs_go_to_the_github_output_file(self):
        os.environ["GITHUB_OUTPUT"] = os.path.abspath("out.txt")
        ra.output("rid", "ra_AAAAAAAAAAAAAAAA")
        with open("out.txt", encoding="utf-8") as f:
            self.assertEqual(f.read(), "rid=ra_AAAAAAAAAAAAAAAA\n")

    def test_rid_pattern(self):
        self.assertTrue(ra._RID.fullmatch("ra_ABCDEFGHIJKLMNO2"))
        for bad in ("ra_abcdefghijklmnop", "ra_ABC", "ra_ABCDEFGHIJKLMNO2/../x", "ra_ABCDEFGHIJKLMN01"):
            self.assertIsNone(ra._RID.fullmatch(bad), bad)

    def test_b64u_without_padding(self):
        for raw in (b"", b"a", b"ab", b"abc", bytes(range(256))):
            enc = base64.urlsafe_b64encode(raw).decode().rstrip("=")
            self.assertEqual(ra.b64u_dec(enc), raw)


class Facts(Base):
    def test_run_facts_in_one_order(self):
        os.environ.update({"GITHUB_REPOSITORY": "o/r", "GITHUB_REPOSITORY_ID": "1", "GITHUB_REPOSITORY_OWNER_ID": "2",
                           "GITHUB_REF": "refs/tags/v1.0.0", "GITHUB_SHA": "c" * 40})
        got = ra.run_facts({"registry": "pypi", "name": "p"}, "1.0.0", "n" * 32)
        self.assertEqual([k for k, _ in got], ["--nonce", "--repo", "--repo-id", "--repo-owner-id", "--ref", "--sha", "--version", "--dest"])
        self.assertEqual(got[-1], ("--dest", "pypi:p"))

    def test_run_facts_skip_what_the_runner_does_not_give(self):
        got = ra.run_facts({"registry": "npm", "name": "p"}, "1", "n")
        self.assertEqual([k for k, _ in got], ["--nonce", "--version", "--dest"])

    def test_verifier_command_given_is_split_like_a_shell(self):
        self.assertEqual(ra.verifier_cmd("'/tmp/a b/verify' --x"), ["/tmp/a b/verify", "--x"])


class RefusedBeforeSending(Base):
    """main() -> exit code; every case here stops before any network call (no OIDC endpoint is set)."""

    def run_main(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = ra.main(list(argv))
        return code, buf.getvalue()

    def ok_args(self, **over):
        self.write("dist/a.whl")
        a = {"--files": "dist/*", "--dest": "pypi:p", "--agent": "ag_test", "--version": "1.0.0", "--owner-kid": KID}
        a.update(over)
        return [x for k, v in a.items() if v is not None for x in (k, v)]

    def test_no_anchor(self):
        code, out = self.run_main(*self.ok_args(**{"--owner-kid": None}))
        self.assertEqual(code, ra.EXIT_ERROR)
        self.assertIn("owner-kid or trust-head", out)

    def test_http_server(self):
        code, out = self.run_main(*self.ok_args(**{"--server": "http://witness.example"}))
        self.assertEqual(code, ra.EXIT_ERROR)
        self.assertIn("https://", out)

    def test_no_agent(self):
        code, out = self.run_main(*self.ok_args(**{"--agent": ""}))
        self.assertEqual(code, ra.EXIT_ERROR)
        self.assertIn("agent", out)

    def test_ttl_out_of_range(self):
        for ttl in ("59", "86401"):
            with self.subTest(ttl=ttl):
                code, out = self.run_main(*self.ok_args(**{"--ttl": ttl}))
                self.assertEqual(code, ra.EXIT_ERROR)
                self.assertIn("ttl", out)

    def test_no_oidc_token_permission(self):
        os.environ["GITHUB_OUTPUT"] = os.path.abspath("out.txt")
        code, out = self.run_main(*self.ok_args())
        self.assertEqual(code, ra.EXIT_ERROR)
        self.assertIn("id-token: write", out)
        self.assertFalse(os.path.exists("release-receipt"))

    def test_inputs_from_env_like_action_yml(self):
        self.write("dist/a.whl")
        os.environ.update({"DW_FILES": "dist/*", "DW_DEST": "pypi:p", "DW_AGENT": "ag_t", "DW_VERSION": "1", "DW_OWNER_KID": KID.upper(),
                           "DW_SERVER": "http://x"})
        a = ra.parser().parse_args([])
        self.assertEqual((a.files, a.dest, a.agent, a.server), ("dist/*", "pypi:p", "ag_t", "http://x"))
        code, out = self.run_main()
        self.assertEqual(code, ra.EXIT_ERROR)          # http:// refused before anything is sent
        self.assertIn("https://", out)


class ServerDown(Base):
    """Our server cannot be reached (refused, timed out, a 502/503 of its proxy): the step ends within a bounded time, its words say
    what happened, that the release is NOT approved, and what to do. No network: the opener is replaced."""

    def setUp(self):
        super().setUp()
        self._open, self._tok, self._sleep = ra._OPENER.open, ra.oidc_token, ra.time.sleep
        ra.oidc_token = lambda audience: "tok"
        ra.time.sleep = lambda s: None
        self.calls = []
        os.environ["GITHUB_STEP_SUMMARY"] = os.path.abspath("summary.md")

    run_main = RefusedBeforeSending.run_main
    ok_args = RefusedBeforeSending.ok_args

    def tearDown(self):
        ra._OPENER.open, ra.oidc_token, ra.time.sleep = self._open, self._tok, self._sleep
        super().tearDown()

    def opener(self, answers):
        """answers: list of exceptions or (status, json) in order; the last one repeats."""
        import json as _j
        import urllib.error as ue

        class R(io.BytesIO):
            def __init__(s, st, raw):
                super().__init__(raw)
                s.status = st
            def __enter__(s):
                return s
            def __exit__(s, *a):
                return False

        def open_(req, timeout=None):
            self.calls.append((req.get_method(), req.full_url, timeout))
            x = answers[min(len(self.calls), len(answers)) - 1]
            if isinstance(x, BaseException):
                raise x
            st, j = x
            raw = _j.dumps(j).encode() if j is not None else b"<html>502 Bad Gateway</html>"
            if st >= 400:
                raise ue.HTTPError(req.full_url, st, "x", {}, io.BytesIO(raw))
            return R(st, raw)
        ra._OPENER.open = open_

    def said_plainly(self, out):
        text = out + (open("summary.md").read() if os.path.exists("summary.md") else "")
        for w in ("cannot be reached", "NOT approved", "nothing may be published", "/healthz", "run the job again"):
            self.assertIn(w, text)
        self.assertIn("cannot be reached", open("summary.md").read())     # the job summary says it too, not only the log
        self.assertFalse(os.path.exists("release-receipt"))

    def test_refused_connection_said_plainly(self):
        import urllib.error as ue
        self.opener([ue.URLError(ConnectionRefusedError(61, "Connection refused"))])
        code, out = self.run_main(*self.ok_args())
        self.assertEqual(code, ra.EXIT_ERROR)
        self.said_plainly(out)
        self.assertIn("Connection refused", out)

    def test_timeout_bounded_and_said_plainly(self):
        import socket
        self.opener([socket.timeout("timed out")])
        code, out = self.run_main(*self.ok_args())
        self.assertEqual(code, ra.EXIT_ERROR)
        self.said_plainly(out)
        self.assertTrue(all(t is not None and t <= 30 for _, _, t in self.calls))

    def test_502_503_of_the_proxy_said_plainly(self):
        for st in (502, 503, 504):
            with self.subTest(st=st):
                self.calls.clear()
                if os.path.exists("summary.md"):
                    os.unlink("summary.md")
                self.opener([(st, None)])
                code, out = self.run_main(*self.ok_args())
                self.assertEqual(code, ra.EXIT_ERROR)
                self.said_plainly(out)
                self.assertIn(str(st), out)

    def asked(self):
        return (200, {"rid": "ra_AAAAAAAAAAAAAAAA", "poll_token": "p", "approve_url": "https://witness.sipkigroup.com/release/ra_AAAAAAAAAAAAAAAA",
                      "exp": 4102444800})

    def test_one_lost_connection_while_waiting_is_forgiven(self):
        # a restart of the server (a deploy) while the person decides: one refused connection must not end the wait
        import urllib.error as ue
        self.opener([self.asked(), ue.URLError(ConnectionRefusedError(61, "Connection refused")), (200, {"status": "denied"})])
        code, out = self.run_main(*self.ok_args())
        self.assertEqual(code, ra.EXIT_REFUSED)           # the decision came through, not a network error
        self.assertIn("denied", out)

    def test_server_gone_while_waiting_ends_bounded_and_said_plainly(self):
        import urllib.error as ue
        self.opener([self.asked(), ue.URLError(ConnectionRefusedError(61, "Connection refused"))])
        code, out = self.run_main(*self.ok_args())
        self.assertEqual(code, ra.EXIT_ERROR)
        self.said_plainly(out)
        self.assertLessEqual(len(self.calls), 12)          # bounded: the request + at most 11 questions, not the ttl of an hour


class HowToCheck(Base):
    """The steps printed after an approval: where the receipt is, where the checker comes from, where the anchor comes from."""

    def test_steps_name_the_artifact_and_the_run(self):
        os.environ.update({"DW_ARTIFACT_NAME": "my receipt", "GITHUB_RUN_ID": "51124616584"})
        steps = ra.how_to_check("ra_AAAAAAAAAAAAAAAA")
        self.assertEqual(len(steps), 4)
        self.assertIn("gh run download 51124616584 -n 'my receipt'", steps[0])
        self.assertIn("ra_AAAAAAAAAAAAAAAA.dwr", steps[0])
        self.assertRegex(steps[2], r"dw/bin/pip install deus-witness==[0-9]+\.[0-9]+\.[0-9]+`")   # one exact version, the one the lock names
        self.assertIn("not from this log", steps[3])
        self.assertTrue(steps[3].rstrip().endswith("`RESULT: VALID`."))
        # the placeholder of `check` is one plain word: a shell that gets the line as it is reads nothing into it
        self.assertEqual(ra.ANCHOR_PLACEHOLDER, "--owner-kid=PUT-YOUR-KID-HERE")
        self.assertIn("`%s`" % ra.ANCHOR_PLACEHOLDER, steps[3])
        self.assertNotRegex(steps[3], r"[<>|]")

    def test_defaults_without_a_run_id(self):
        steps = ra.how_to_check("ra_AAAAAAAAAAAAAAAA")
        self.assertIn("release-receipt", steps[0])
        self.assertIn("the run page, Artifacts", steps[0])
        os.environ["GITHUB_RUN_ID"] = "1; rm -rf /"          # not a number: not put into a command
        self.assertIn("the run page, Artifacts", ra.how_to_check("ra_AAAAAAAAAAAAAAAA")[0])


class PublicText(unittest.TestCase):
    """What a reader of this repository sees: no notes of the people who wrote it, no file that is not here."""
    NOTES = r"r0[0-9]{3}|brief [0-9]|Fable|PLAN-|ROBOT|day [0-9]|live run|svod|/Users/|Vault|open-server-ci|examples/release-approval|[\u0400-\u04ff]"

    def files(self):
        for d, dirs, names in os.walk(ROOT):
            dirs[:] = [x for x in dirs if x not in (".git", "__pycache__")]
            for n in names:
                if n.endswith((".py", ".yml", ".md")) or n in ("NOTICE", ".gitignore"):
                    yield os.path.join(d, n)

    # THREAT-MODEL.md names the tests that prove each claim (`test_r0680_...`) and the example folder: those names ARE the meaning of
    # the document, so for this one file the two patterns that match them are not looked for. Every other pattern (names of people
    # and tools, paths, Cyrillic) is still looked for in it, and all patterns in every other file.
    NAMES_OF_PROOFS = ("r0[0-9]{3}", "examples/release-approval")

    def notes_for(self, path):
        if os.path.basename(path) != "THREAT-MODEL.md":
            return self.NOTES
        keep = [x for x in self.NOTES.split("|") if x not in self.NAMES_OF_PROOFS]
        self.assertEqual(len(keep), len(self.NOTES.split("|")) - len(self.NAMES_OF_PROOFS))
        return "|".join(keep)

    def test_no_internal_notes(self):
        import re
        for p in self.files():
            if os.path.basename(p) == "test_release_approval.py":
                continue                      # this test names the patterns it looks for
            pattern = self.notes_for(p)
            with open(p, encoding="utf-8") as f:
                for i, line in enumerate(f, 1):
                    self.assertIsNone(re.search(pattern, line), "%s:%d: %s" % (os.path.relpath(p, ROOT), i, line.strip()))

    def test_readme_links_to_files_of_this_repository(self):
        import re
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            text = f.read()
        for target in re.findall(r"\]\(([^)#:]+)\)", text):
            self.assertTrue(os.path.exists(os.path.join(ROOT, target)), target)
        # the examples name a released commit of this repository (or the placeholder, in the first release): never a tag or a branch
        uses = re.findall(r"uses: sipkigroup/release-approval@(\S+)", text)
        self.assertTrue(uses)
        for ref in uses:
            self.assertTrue(ref == "<FULL-COMMIT-SHA>" or re.fullmatch(r"[0-9a-f]{40}", ref), ref)
        self.assertFalse("Advanced → Add an agent" in text, "stale: the page has Create the CI agent")


if __name__ == "__main__":
    unittest.main()
