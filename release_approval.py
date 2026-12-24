#!/usr/bin/env python3
"""The CI side of the Deus Witness release approval (request dw-release-approval-2, receipt dw-release-receipt-2), run by action.yml.

  hash the files -> GitHub OIDC token (audience <server>/agents/<agent>) -> POST /v1/release/request -> the approval link in the job
  summary -> poll GET /v1/release/request/<rid> no longer than the deadline -> approved: claim (single use) -> the receipt, checked by
  deus-witness-verify-release against THE SAME FILES and the facts of this run (repo and its ids, ref, sha, version, dest, nonce, --trust-head/--owner-kid, --tsa-roots) -> the
  receipt is written to --out -> exit 0.

Default is refusal: denied, expired, the deadline passed, a receipt that does not verify (a file changed after it was hashed, another
signer than --owner-kid, another commit ...), any error -> exit != 0 and no receipt file.
Exit: 0 approved and verified | 1 refused (denied / expired / deadline / receipt INVALID or NOT PROVEN) | 2 error (usage, network,
server answer) | 4 not set up yet: the first run of a repository with no approver list (expected once; sign the list on the
approvers page, run again). Standard library only; the only other program is the verifier of the deus-witness client.
The poll token is a secret of this run: masked in the log, never printed, never written.
SPEC n below = section n of the specification of dw-release-approval-2 (contract/release/SPEC.md of Deus Witness)."""
import argparse
import base64
import glob
import hashlib
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

EXIT_OK, EXIT_REFUSED, EXIT_ERROR, EXIT_SETUP = 0, 1, 2, 4
# what stands in `check` where the person's own anchor goes: plain letters and dashes, so that the line pasted as it is reaches the
# checker (which refuses it by name) and the shell reads nothing into it
ANCHOR_PLACEHOLDER = "--owner-kid=PUT-YOUR-KID-HERE"
UA = "deus-witness-release-action/1"
MAX_FILES = 256
MAX_ANSWER = 8 << 20                                   # bytes of one server answer (a receipt of 64 registries is < 2 MB)
_RID = re.compile(r"ra_[A-Z2-7]{16}")                  # SPEC 3; the rid from the server becomes a file name and a step output
_FILE = re.compile(r"[\x21-\x2e\x30-\x5b\x5d-\x7e]{1,255}")   # SPEC 3 file name: printable ASCII, no space, '/', '\'


class Fail(Exception):
    def __init__(self, code, msg, net=False):
        super().__init__(msg)
        self.code = code
        self.net = net          # no answer at all: refused, timed out, no such host (not an answer the server gave)


def gh():
    return os.environ.get("GITHUB_ACTIONS") == "true"


def log(s):
    print(s, flush=True)


def mask(secret):
    if gh() and secret:
        log("::add-mask::%s" % secret)


def esc(s):
    """Workflow-command data escaping (% CR LF): text from the server or a file name cannot start a command line of its own."""
    return str(s).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def annotate(kind, s):
    log(("::%s::%s" % (kind, esc(s))) if gh() else "%s: %s" % (kind, esc(s)))


def env_file(name, text):
    p = os.environ.get(name)
    if p:
        with open(p, "a", encoding="utf-8", newline="") as f:    # LF as written, also on Windows (text mode would write CRLF)
            f.write(text)


def output(k, v):
    env_file("GITHUB_OUTPUT", "%s=%s\n" % (k, v))


# ---------------------------------------------------------------- inputs

def split_list(s):
    return [x for x in (s or "").replace(",", " ").split() if x]


def files_of(patterns):
    """Patterns (one per line or space separated, e.g. dist/*) -> sorted list of {name, sha256, size, path}; directories are skipped,
    two files with one base name are refused (the payload names a file by its base name)."""
    paths = []
    for pat in split_list(patterns):
        hit = sorted(glob.glob(pat))
        if not hit:
            raise Fail(EXIT_ERROR, "no file matches %r" % pat)
        paths += [p for p in hit if os.path.isfile(p)]
    if len(set(paths)) > MAX_FILES:                      # count before hashing (a pattern that matches a million files)
        raise Fail(EXIT_ERROR, "1..%d files to approve, the patterns match %d" % (MAX_FILES, len(set(paths))))
    out, seen = [], {}
    for p in paths:
        n = os.path.basename(p)
        if not _FILE.fullmatch(n) or n in (".", ".."):      # before it is logged: a name with a line break would write log lines
            raise Fail(EXIT_ERROR, "file name %r: printable ASCII without space, '/' and '\\' (SPEC 3)" % n)
        if n in seen:
            if os.path.realpath(seen[n]) == os.path.realpath(p):
                continue
            raise Fail(EXIT_ERROR, "two files named %s (%s, %s): the approval names files by base name" % (n, seen[n], p))
        seen[n] = p
        h, size = hashlib.sha256(), 0
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
                size += len(chunk)
        out.append({"name": n, "sha256": h.hexdigest(), "size": size, "path": p})
    if not 1 <= len(out) <= MAX_FILES:
        raise Fail(EXIT_ERROR, "1..%d files to approve, found %d" % (MAX_FILES, len(out)))
    return sorted(out, key=lambda x: x["name"])


def dest_of(s):
    if not s or ":" not in s:
        raise Fail(EXIT_ERROR, "destination: REGISTRY:NAME, e.g. pypi:fastcsv, github-releases:owner/repo, ghcr:owner/image")
    reg, name = s.split(":", 1)
    if reg == "github-release":           # the spelling people type; the registered name is github-releases (SPEC 3)
        reg = "github-releases"
    return {"registry": reg, "name": name}


TF_SHOW_MAX = 160 * 1024     # the server's cap on changes.json (server/app/tfdeploy.py SHOW_MAX)


def version_of(given, dest=None):
    if given:
        return given
    if dest and dest.get("registry") == "terraform":
        # a deployment (an experiment, off on the hosted server) names its plan run; the apply job is given the same value
        run_id, attempt = os.environ.get("GITHUB_RUN_ID"), os.environ.get("GITHUB_RUN_ATTEMPT") or "1"
        if run_id:
            return "plan-%s-%s" % (run_id, attempt)
        raise Fail(EXIT_ERROR, "version: give the input `version` (no GITHUB_RUN_ID to name the plan run)")
    ref = os.environ.get("GITHUB_REF", "")
    if ref.startswith("refs/tags/"):
        tag = ref[len("refs/tags/"):]
        return tag[1:] if tag[:1] == "v" and tag[1:2].isdigit() else tag
    raise Fail(EXIT_ERROR, "version: give the input `version` (this run is not on a tag: %s)" % (ref or "no GITHUB_REF"))


def tf_show(files):
    """A deployment (an experiment, off on the hosted server): dest terraform -> exactly two files, one of them changes.json; -> its text for the request (`show`). The
    server refuses it unless its SHA-256 is the one of the file being approved; the apply job rebuilds it from the plan."""
    names = [f["name"] for f in files]
    if len(files) != 2 or "changes.json" not in names:
        raise Fail(EXIT_ERROR, "destination terraform: files must be exactly the saved plan and changes.json "
                               "(deus-witness-tf-changes --plan tfplan -o changes.json), found: %s" % ", ".join(names))
    f = files[names.index("changes.json")]
    with open(f["path"], "rb") as h:
        raw = h.read(TF_SHOW_MAX + 1)
    if len(raw) > TF_SHOW_MAX:
        raise Fail(EXIT_ERROR, "changes.json is larger than %d bytes: split the plan (fewer resources per apply)" % TF_SHOW_MAX)
    if hashlib.sha256(raw).hexdigest() != f["sha256"]:
        raise Fail(EXIT_ERROR, "changes.json changed while it was read")
    try:
        return raw.decode("ascii")
    except UnicodeDecodeError:
        raise Fail(EXIT_ERROR, "changes.json is not ASCII: not made by deus-witness-tf-changes")


# ---------------------------------------------------------------- HTTP

RATE_TRIES, RATE_WAIT_MAX = 3, 120      # POST /v1/release/request on 429: at most 3 tries, each wait capped at 2 minutes


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """urllib follows a redirect and sends the Authorization header along, to any host. The poll token (the right
    to take this run's receipt) and the runner's OIDC request token go only to the address they were meant for: a 3xx is an answer
    like any other, and no answer this step accepts."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


NET_TIMEOUT = 30        # seconds one exchange may take (connect + answer): a server that accepts and says nothing ends here
OUTAGE_MAX = 120        # seconds without an answer in a row that the wait for the decision forgives (a restart, a deploy)
ISSUES = "https://github.com/sipkigroup/release-approval/issues"


def http(method, url, body=None, bearer=None, timeout=NET_TIMEOUT):
    """-> (status, json or None). Network errors raise Fail(EXIT_ERROR, net=True)."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"User-Agent": UA, "Accept": "application/json"})
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if bearer:
        req.add_header("Authorization", "Bearer " + bearer)
    try:
        with _OPENER.open(req, timeout=timeout) as r:
            st, raw = r.status, r.read(MAX_ANSWER + 1)
    except urllib.error.HTTPError as e:
        st, raw = e.code, e.read(MAX_ANSWER + 1)
    except (urllib.error.URLError, OSError) as e:
        raise Fail(EXIT_ERROR, "%s %s: %s" % (method, url.split("?")[0], getattr(e, "reason", e) or "timed out"), net=True)
    if len(raw) > MAX_ANSWER:
        raise Fail(EXIT_ERROR, "%s %s: answer longer than %d bytes" % (method, url.split("?")[0], MAX_ANSWER))
    try:
        return st, json.loads(raw.decode("utf-8")) if raw else None
    except ValueError:
        return st, None


def oidc_token(audience):
    """GitHub Actions: the runner's token endpoint (needs `permissions: id-token: write`)."""
    url, rt = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL"), os.environ.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN")
    if not url or not rt:
        raise Fail(EXIT_ERROR, "no GitHub OIDC token: give the job `permissions: id-token: write` (ACTIONS_ID_TOKEN_REQUEST_URL is unset)")
    mask(rt)
    sep = "&" if "?" in url else "?"
    st, j = http("GET", url + sep + "audience=" + urllib.parse.quote(audience, safe=""), bearer=rt)
    if st != 200 or not isinstance(j, dict) or not isinstance(j.get("value"), str):
        raise Fail(EXIT_ERROR, "GitHub OIDC token endpoint answered %s" % st)
    mask(j["value"])
    return j["value"]


def server_down(server, what, when="", rid=None):
    """Our server gave no usable answer (no connection, a timeout, a 5xx of it or of its proxy): what happened, that nothing is
    approved, what to do. The same words go to the log (::error::) and to the job summary."""
    head = "the Deus Witness server %s cannot be reached%s (%s)." % (server, when, what)
    tail = ("The release is NOT approved and nothing may be published. Open %s/healthz "
            "(it answers when the server is up), then run the job again%s. If the server stays down, see %s" %
            (server, ": it asks the person again" if rid else "", ISSUES))
    summary(["", "### Deus Witness server cannot be reached", "", "**%s**" % head[0].upper() + head[1:], "", tail])
    return Fail(EXIT_ERROR, head + " " + tail, net=True)


def err_text(st, j):
    if isinstance(j, dict) and j.get("error"):
        return "%s %s: %s" % (st, j["error"], j.get("detail", ""))
    return str(st)


# ---------------------------------------------------------------- verification

def verifier_cmd(given):
    if given:
        return shlex.split(given)
    exe = shutil.which("deus-witness-verify-release")
    if exe:
        return [exe]
    return [sys.executable, "-m", "deus_witness.verify_release"]


def checker_env():
    """The environment of the checker: this step's, without any PYTHON* variable. The checker is a console script of a venv,
    its Python is not started with -I: with PYTHONPATH of the job (an honest `env: PYTHONPATH: src` is enough) a module of that
    folder named like one of the checker's would be imported before the one installed by hash, after the probe (which runs with
    -I) said the checker loads. PYTHONUTF8: the checker's output is read as UTF-8 on every runner."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PYTHON")}
    env["PYTHONUTF8"] = "1"
    return env


_FULL_SHA = re.compile(r"^(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})$")


def ref_warning(ref):
    """-> a warning when the workflow names this Action by a tag or a branch (`@v1`, `@v1.0.0`, `@main`, a short SHA), else None.
    Whoever controls the Action's repository can move a tag to other code; a full commit SHA cannot be moved. Empty: a local
    action (`uses: ./...`), nothing to say."""
    if not ref or _FULL_SHA.match(ref):
        return None
    return ("this Action is used by the ref '%s', which is not a full commit SHA: a tag or a branch can be moved to other code that "
            "then runs in this job with its OIDC token. Pin the full commit SHA of a release (README, Pin the full commit SHA)"
            % re.sub(r"[^\x21-\x7e]", "?", ref)[:80])


def run_facts(dest, version, nonce):
    """The facts of THIS run as options of deus-witness-verify-release, in one order: the check of this step and the command written
    next to the receipt for a later auditor (without the nonce nobody can bind the approval to the run independently of the
    server). The nonce is not a secret: it is inside the signed payload of the receipt (SPEC 3, 7 item 15)."""
    facts = [("--nonce", nonce)]
    for k, env in (("--repo", "GITHUB_REPOSITORY"), ("--repo-id", "GITHUB_REPOSITORY_ID"),
                   ("--repo-owner-id", "GITHUB_REPOSITORY_OWNER_ID"), ("--ref", "GITHUB_REF"), ("--sha", "GITHUB_SHA")):
        if os.environ.get(env):
            facts.append((k, os.environ[env]))
    return facts + [("--version", version), ("--dest", "%s:%s" % (dest["registry"], dest["name"]))]


def verify(cmd, receipt_path, a, files, dest, version, nonce, at=None):
    argv = list(cmd) + [receipt_path] + ["--owner-kid=" + k for k in a.owner_kid]
    if at is not None:
        argv.append("--at=%d" % at)
    if a.trust_head:
        argv.append("--trust-head=" + a.trust_head)
    argv += ["--tsa-roots=" + f for f in a.tsa_roots]      # approval-2: the RFC 3161 token is evidence only under roots YOU trust
    argv += ["%s=%s" % kv for kv in run_facts(dest, version, nonce)]
    argv += ["--"] + [f["path"] for f in files]          # a file named like an option stays a file
    try:
        r = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120, env=checker_env())
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Fail(EXIT_ERROR, "verifier %s: %s" % (argv[0], e))
    out = r.stdout.decode("utf-8", "replace")
    log(out.rstrip())
    return r.returncode, out


def b64u_dec(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


# ---------------------------------------------------------------- the run

# What the step says when the server reports that no approver has notifications on
NOBODY_TOLD = ("Nobody was notified: no approver of this repository has notifications on. Send this link to an approver now, "
               "or the request expires. To be told next time: open the link, sign in, press \"Tell me when a release waits\".")


def summary(lines):
    env_file("GITHUB_STEP_SUMMARY", "\n".join(lines) + "\n")


def span(s):
    """Text for a code span of the job summary (markdown). A backtick would end the span and let what follows be
    rendered (a link under "Release approval needed"): a version is a tag name or an input, a file name comes from the build."""
    return str(s).replace("`", "'")


def run(a):
    if not a.owner_kid and not a.trust_head:
        raise Fail(EXIT_ERROR, "owner-kid or trust-head: the anchor, pinned out of band (the passkey thumbprint you accept, or the "
                               "SHA-256 of a registry version you trust); without it a receipt proves nothing (anyone can sign with "
                               "a registry of their own)")
    w = ref_warning(os.environ.get("DW_ACTION_REF", ""))
    if w:
        annotate("warning", w)
    server = a.server.rstrip("/")
    if not server.startswith("https://") and not a.allow_http:
        raise Fail(EXIT_ERROR, "server must be https:// (%s)" % server)
    if not a.agent:
        raise Fail(EXIT_ERROR, "agent: the agent id of this repository's CI in Deus Witness (ag_...)")
    dest = dest_of(a.dest)
    version = version_of(a.version, dest)
    if not 60 <= a.ttl <= 86400:
        raise Fail(EXIT_ERROR, "ttl: 60..86400 seconds")
    files = files_of(a.files)
    show = tf_show(files) if dest["registry"] == "terraform" else None
    log("files to approve (%d):" % len(files))
    for f in files:
        log("  %s  %s  %d" % (f["sha256"], f["name"], f["size"]))

    nonce = secrets.token_hex(16)        # the approval must carry THIS run's nonce (a server cannot hand back another approval)
    ids = (os.environ.get("GITHUB_REPOSITORY_ID") or "-", os.environ.get("GITHUB_REPOSITORY_OWNER_ID") or "-")
    log("nonce of this run: %s (not a secret: it is signed into the receipt; give it as --nonce to check the receipt later)" % nonce)
    output("nonce", nonce)
    log("repository id %s, owner id %s, version %s, destination %s:%s" % (ids + (esc(version), esc(dest["registry"]), esc(dest["name"]))))
    tok = oidc_token("%s/agents/%s" % ((a.audience or server).rstrip("/"), a.agent))      # the agent-scoped audience
    body = {"oidc_token": tok, "agent": a.agent, "version": version, "dest": dest, "ttl": a.ttl, "nonce": nonce,
            "artifacts": [{k: f[k] for k in ("name", "sha256", "size")} for f in files]}
    if show is not None:
        body["show"] = show
    output("version", version)
    for attempt in range(RATE_TRIES):       # 429 RELEASE_RATE says when (retry_after): wait that long, a few times, then refuse
        try:
            st, j = http("POST", server + "/v1/release/request", body)
        except Fail as f:
            if not f.net:
                raise
            raise server_down(server, str(f))
        if st >= 500:                       # the server or its proxy is down or restarting (502/503/504 of a proxy carry no JSON)
            raise server_down(server, "it answered %s: the server or its proxy is down or restarting" % err_text(st, j))
        if st != 429 or attempt == RATE_TRIES - 1:
            break
        wait = j.get("retry_after") if isinstance(j, dict) else None
        wait = wait if isinstance(wait, int) and not isinstance(wait, bool) and wait > 0 else 30
        if wait > RATE_WAIT_MAX:            # the agent's hourly allowance can say up to an hour: refuse now, not after minutes of waiting
            raise Fail(EXIT_ERROR, "release request refused: the server asks to wait %d s, more than %d s this step waits (%s). "
                                   "Run the job again later." % (wait, RATE_WAIT_MAX, err_text(st, j)))
        log("the server asks to slow down (429): trying again in %d s (try %d of %d)" % (wait, attempt + 2, RATE_TRIES))
        time.sleep(wait)
        body["oidc_token"] = oidc_token("%s/agents/%s" % ((a.audience or server).rstrip("/"), a.agent))      # a fresh token: the old one may have aged
    if st == 403 and isinstance(j, dict) and j.get("error") == "RELEASE_REPO_FOREIGN" and j.get("first_run") is True:
        # the Quick start's first run: no approver list yet, so nobody was asked and nothing may be published. Not an error of the
        # network or the server (exit 2): its own code, and the next step in words. The address is the one this step was given.
        page = "%s/approvers.html" % (a.audience or server).rstrip("/")
        repo = os.environ.get("GITHUB_REPOSITORY") or "this repository"
        summary(["### First run: confirm this repository", "",
                 "Expected on the first run: `%s` has no approver list yet, so nobody was asked and nothing may be published." % span(repo), "",
                 "1. Open %s and find `%s` under **Repositories that asked**." % (page, span(repo)),
                 "2. Press **Use these numbers**, then **Add me as an approver** and **Sign and save approver list** (your passkey).",
                 "3. Run this job again: the release then waits for your approval."])
        raise Fail(EXIT_SETUP, "expected on the first run: %s has no approver list yet, so nothing was asked and nothing is published. "
                               "Open %s, find it under Repositories that asked, press Use these numbers, Add me as an approver and Sign "
                               "and save approver list, then run this "
                               "job again (exit 4)" % (repo, page))
    if st != 200 or not isinstance(j, dict) or not all(isinstance(j.get(k), str) for k in ("rid", "poll_token", "approve_url")):
        raise Fail(EXIT_ERROR, "release request refused: %s" % err_text(st, j))
    rid, poll, link, exp = j["rid"], j["poll_token"], j["approve_url"], j.get("exp")
    mask(poll)
    if not _RID.fullmatch(rid):                 # it becomes a path (out/<rid>.dwr) and a line of GITHUB_OUTPUT
        raise Fail(EXIT_ERROR, "the server's rid is not ra_ + 16 base32 characters: %r" % rid[:64])
    if not re.fullmatch(r"https://[\x21-\x7e]{1,500}", link) and not (a.allow_http and re.fullmatch(r"http://[\x21-\x7e]{1,500}", link)):
        raise Fail(EXIT_ERROR, "the server's approval link is not an https URL")
    # The link is the server's word and goes to a person from GitHub's own page. It is the approval page of THIS
    # request on the origin the OIDC audience names (what the server builds: <origin>/release/<rid>) or nothing is shown: not another
    # host, not another request, not a page with parameters. The refused link is not printed.
    if link != "%s/release/%s" % ((a.audience or server).rstrip("/"), rid):
        raise Fail(EXIT_ERROR, "the server's approval link is not this server's page of %s: nothing is shown, nobody is asked" % rid)
    if "(" in link or ")" in link or "]" in link:
        raise Fail(EXIT_ERROR, "the server's approval link has characters that would break the job summary")
    output("rid", rid)
    # GitHub renders the job summary only AFTER this step ends, and the step waits for the person: the link must
    # be in the log, which GitHub streams while the step runs (one plain line, the first thing said after the request)
    log("Approve or deny this release (Deus Witness, passkey): %s" % esc(link))
    # The server says how many approvers have a way to be told (a push device or a working channel). 0 = nobody learns that this
    # run waits: said in plain words, at once, while the step waits (an absent or odd value from an older server: nothing said)
    told = j.get("told")
    nobody = isinstance(told, int) and not isinstance(told, bool) and told == 0
    if nobody:
        log(NOBODY_TOLD)
        annotate("warning", NOBODY_TOLD + " " + link)
    annotate("notice", "release %s %s -> %s:%s waits for approval: %s" % (rid, version, dest["registry"], dest["name"], link))
    summary(["### Release approval needed", "", "**[Approve or deny %s](%s)** (Deus Witness, passkey)" % (rid, link), ""] +
            (["> " + NOBODY_TOLD, ""] if nobody else []) + [
             "Version `%s` -> `%s:%s`, %d file(s):" % (span(version), span(dest["registry"]), span(dest["name"]), len(files)), ""] +
            ["- `%s` sha256 `%s` (%d bytes)" % (span(f["name"]), f["sha256"], f["size"]) for f in files] +
            ["", "This run: nonce `%s`, repository id `%s`, owner id `%s` (the approval must carry this nonce)." % ((nonce,) + ids)] +
            ["", "Nothing is published unless it is approved before %s." %
             (time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(exp)) if isinstance(exp, int) else "the deadline")])

    t0 = time.monotonic()
    limit = min(a.wait if a.wait else a.ttl, a.ttl) + 5
    if isinstance(exp, int):
        limit = min(limit, max(0, exp - int(time.time())) + 5)
    status, net_errors, decided, down_since = "reserved", 0, None, None
    while True:
        # no answer, a 5xx or a 429 while the person decides (a restart of the server, a deploy): forgiven up to 10 times in a row
        # and OUTAGE_MAX seconds; then the step ends with plain words (it did end at the first lost connection up to v1.0.2: a
        # deploy during the wait made a re-run ask the person again)
        try:
            st, j = http("GET", "%s/v1/release/request/%s" % (server, rid), bearer=poll)
            gone = None
        except Fail as f:
            if not f.net:
                raise
            st, j, gone = 0, None, str(f)
        if st == 200 and isinstance(j, dict) and j.get("status") in ("reserved", "approved", "denied", "expired", "used"):
            status, net_errors, down_since = j["status"], 0, None
            decided = j.get("decided_at")
            if status != "reserved":
                break
        elif st == 0 or st >= 500 or st == 429:
            net_errors += 1
            down_since = down_since or time.monotonic()
            if net_errors > 10 or time.monotonic() - down_since > OUTAGE_MAX:
                raise server_down(server, "%s; %d questions in a row without an answer" % (gone or err_text(st, j), net_errors),
                                  " while waiting for the decision on %s" % rid, rid)
        else:
            raise Fail(EXIT_ERROR, "status: %s" % err_text(st, j))
        if time.monotonic() - t0 >= limit:
            status = "deadline"
            break
        time.sleep(min(a.poll_interval, max(0.1, limit - (time.monotonic() - t0))))
    output("status", status)
    if status != "approved":
        why = {"denied": "denied by the person", "expired": "not approved in time (expired)", "used": "already used by another run",
               "deadline": "no decision within %d s" % limit}[status]
        summary(["", "**Refused: %s.** Nothing may be published." % why])
        raise Fail(EXIT_REFUSED, "release %s: %s" % (rid, why))

    # Approved, then the owner paused this workflow's CI connection before the claim -> 403 AGENT_FROZEN. The
    # server keeps the approval approved (the person's signature stands, claim() of release.py) and hands it out after Resume. This
    # step held the only poll token of that approval: failing here made a re-run ask again under a new rid, a second signature for the
    # same files. So it waits for Resume within its own wait (the same deadline as the wait for the decision), asking the claim again;
    # the claim stays single use (approved -> used under the server's lock) and stays this run's (its poll token, its nonce).
    # The wait asks every poll-interval for up to the whole wait. One 5xx / 429 of a proxy or a restarting server in that time must
    # not end the step (a re-run would ask the person again): while paused, such an answer is forgiven as the wait for the decision
    # forgives it (10 in a row). A paused claim says only AGENT_FROZEN, also for an approval withdrawn or expired meanwhile, so the
    # step asks the status too: an approval that is no longer `approved` ends the wait at once, with the reason (and the server
    # writes the withdrawal then, not at some later Resume).
    paused, blips = False, 0
    while True:
        try:
            st, j = http("POST", "%s/v1/release/request/%s/claim" % (server, rid), bearer=poll)
        except Fail as f:
            if not f.net:
                raise
            raise server_down(server, str(f), " when taking the approved receipt of %s" % rid, rid)
        frozen = st == 403 and isinstance(j, dict) and j.get("error") == "AGENT_FROZEN"
        if frozen:
            blips = 0
        elif paused and (st >= 500 or st == 429) and blips < 10:
            blips += 1
        else:
            break
        left = limit - (time.monotonic() - t0)
        if not paused:
            paused = True
            msg = ("Approved, but release requests of this workflow are paused in Deus Witness (Dashboard, CI connection; "
                   "the server answers 403 AGENT_FROZEN). "
                   "Nothing is handed out while paused. This step waits up to %d s for Resume, then takes THIS approval: "
                   "nobody is asked again." % max(0, int(left)))
            log(msg)
            annotate("warning", msg)
        if left <= 0:
            if not frozen:
                break                   # the last answer was not the pause: said below as the claim's refusal
            summary(["", "**Refused: approved, but release requests of this workflow stayed paused** (no Resume within %d s). "
                     "Nothing may be published. The approval of %s was not used; a re-run of the job asks again." % (limit, rid)])
            raise Fail(EXIT_REFUSED, "release %s: approved, but this workflow's release requests stayed paused in Deus Witness "
                                     "(403 AGENT_FROZEN, no Resume within %d s); nothing is published. Resume them on the Dashboard and run the job "
                                     "again: it asks again" % (rid, limit))
        if frozen:
            s2, j2 = http("GET", "%s/v1/release/request/%s" % (server, rid), bearer=poll)
            if s2 == 200 and isinstance(j2, dict) and j2.get("status") in ("denied", "expired", "used"):
                code = j2.get("withdrawn")
                code = code if isinstance(code, str) and re.fullmatch(r"[A-Z_]{1,40}", code) else None
                why = ("the approval was withdrawn while this workflow was paused (%s)" % code if j2["status"] == "denied" and code
                       else {"denied": "the approval was closed while this workflow was paused", "used": "already used by another run",
                             "expired": "the approval expired while this workflow was paused"}[j2["status"]])
                output("status", j2["status"])
                summary(["", "**Refused: %s.** Nothing may be published. A re-run of the job asks again." % why])
                raise Fail(EXIT_REFUSED, "release %s: %s; nothing is published" % (rid, why))
        time.sleep(min(a.poll_interval, max(0.1, left)))
    if paused and st == 200:
        log("resumed: the approval of %s is handed out" % rid)
    if st != 200 or not isinstance(j, dict) or j.get("status") != "used" or not isinstance(j.get("receipt"), dict):
        raise Fail(EXIT_REFUSED if st == 409 else EXIT_ERROR, "claim refused: %s" % err_text(st, j))
    rc = j["receipt"]
    if rc.get("v") != "dw-release-receipt-2" or rc.get("rid") != rid or not isinstance(rc.get("receipt_b64"), str):
        raise Fail(EXIT_ERROR, "the server's receipt is not a dw-release-receipt-2 for %s" % rid)
    try:
        raw = b64u_dec(rc["receipt_b64"])
    except ValueError:
        raise Fail(EXIT_ERROR, "the server's receipt is not base64url")
    os.makedirs(a.out, exist_ok=True)
    tmp = os.path.join(a.out, ".%s.dwr.unverified" % rid)
    with open(tmp, "wb") as f:
        f.write(raw)
    # --at: the moment the approval was stored (the server's decided_at), the same number the release page puts in its command, so
    # the person and the log show one command. It only chooses the instant the window is checked at; the verifier still refuses an
    # instant outside the signed window. No such number from the server (an older one), or one in the future: this step's clock.
    at = int(time.time())
    if isinstance(decided, int) and not isinstance(decided, bool) and 0 < decided <= at:
        at = min(decided, exp - 1) if isinstance(exp, int) else decided
    code, out = verify(verifier_cmd(a.verifier), tmp, a, files, dest, version, nonce, at)
    last = out.strip().splitlines()[-1] if out.strip() else ""
    if code == 0 and last == "RESULT: VALID":
        # a race: the files are hashed again AFTER the verifier read them, by the same patterns: a file changed or added
        # meanwhile (another step, a process left running) refuses. After this step ends nothing here can watch the files: the
        # publish step must read the same paths, and checks the receipt again (as the full example in the README does).
        try:
            again = files_of(a.files)
        except Fail as f:
            again, why = None, str(f)
        if again is None or [(x["name"], x["sha256"], x["size"]) for x in again] != [(x["name"], x["sha256"], x["size"]) for x in files]:
            code, last = 1, "RESULT: INVALID FILES_CHANGED"
            log("the files changed while the receipt was being checked%s" % ("" if again is not None else ": " + why))
    # Who signed is what the verifier read in the signed envelope (its line "signer: kid <64 hex>"), never the
    # server's JSON beside the receipt: that named any kid, in any words, in the summary and in <rid>.json
    m = re.search(r"^signer: kid ([0-9a-f]{64}) ", out, re.M)
    signer = m.group(1) if m else None
    reg_hash = rc.get("registry_sha256")       # the server's word (not checked here): kept only when it reads as a hash; never an anchor
    reg_hash = reg_hash if isinstance(reg_hash, str) and re.fullmatch(r"[0-9a-f]{64}", reg_hash) else None
    if code != 0 or last != "RESULT: VALID":
        os.unlink(tmp)
        summary(["", "**Refused: the receipt does not verify** (`%s`). Nothing may be published." % (last or "exit %d" % code)])
        raise Fail(EXIT_REFUSED if code in (1, 3) else EXIT_ERROR, "receipt of %s: %s" % (rid, last or "verifier exit %d" % code))
    final = os.path.join(a.out, "%s.dwr" % rid)
    os.replace(tmp, final)
    facts = run_facts(dest, version, nonce)
    # the anchor stays a placeholder: it must come out of band (SPEC 7 item 8), not from a file this run wrote.
    # The placeholder is one plain word: pasted as it is, the line reaches the checker, which answers `--owner-kid: 64 hex
    # characters` (exit 64) and checks nothing. (Up to v1.0.1 it held angle brackets and a bar, which a shell reads itself.)
    # --at: the moment of the approval (above), as on the release page; without it an auditor's clock after the ttl says RELEASE_EXPIRED
    check = " ".join([shlex.quote("deus-witness-verify-release"), shlex.quote(os.path.basename(final)), ANCHOR_PLACEHOLDER,
                      "--at=%d" % at] + [shlex.quote("%s=%s" % kv) for kv in facts] + ["--"] + [shlex.quote(x["name"]) for x in files])
    fd = dict(facts)
    with open(os.path.join(a.out, "%s.json" % rid), "w", encoding="utf-8") as f:
        json.dump({"rid": rid, "receipt": os.path.basename(final), "signer_kid": signer,
                   "registry_sha256": reg_hash, "version": version, "dest": dest,
                   "nonce": nonce, "repo": fd.get("--repo"), "repo_id": fd.get("--repo-id"), "repo_owner_id": fd.get("--repo-owner-id"),
                   "ref": fd.get("--ref"), "sha": fd.get("--sha"),
                   "artifacts": [{k: x[k] for k in ("name", "sha256", "size")} for x in files],
                   "at": at, "check": check}, f, indent=1)
    output("receipt", final)
    steps = how_to_check(rid)
    summary(["", "**Approved and verified** (rid `%s`, signer kid `%s`). Receipt: `%s`." % (rid, signer or "see the log", span(final)), "",
             "This run: nonce `%s`, repository id `%s`, owner id `%s`. To check the receipt later, the full command is `check` in `%s.json` "
             "next to it (and in the log)." % ((nonce,) + ids + (rid,)), "", "**Next: check the receipt yourself**", ""] +
            ["%d. %s" % (i + 1, x) for i, x in enumerate(steps)])
    log("check later (the anchor from out of band, not from this run): %s" % esc(check))
    log("next, to check the receipt yourself:")
    for i, x in enumerate(steps):
        log("  %d. %s" % (i + 1, esc(x.replace("`", ""))))
    log("approved and verified: %s" % final)
    return EXIT_OK


def how_to_check(rid):
    """What to do with `check`, in words: where the receipt is, where the checker comes from, what replaces the anchor
    placeholder. The anchor stays the person's own: from their approvers page (or the release page after
    Approve), never from this run, whose workflow file anyone with write access can edit."""
    art = os.environ.get("DW_ARTIFACT_NAME") or "release-receipt"
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    get = "gh run download %s -n %s" % (run_id, shlex.quote(art)) if run_id.isdigit() else "the run page, Artifacts"
    # the person who reads this log may be on the runner's OS: on Windows a venv keeps its programs in Scripts\ and `python3`
    # may be the Microsoft Store stub (L3 23.12, windows-latest: the hint gave POSIX commands only)
    if os.environ.get("RUNNER_OS") == "Windows":
        inst = "`python -m venv dw && dw\\Scripts\\pip install deus-witness==0.2.127` (Windows; on macOS/Linux: " \
               "`python3 -m venv dw && dw/bin/pip install deus-witness==0.2.127`)"
        pre = "`dw\\Scripts\\` (Windows; `dw/bin/` on macOS/Linux)"
    else:
        inst = "`python3 -m venv dw && dw/bin/pip install deus-witness==0.2.127` (on Windows: " \
               "`python -m venv dw && dw\\Scripts\\pip install deus-witness==0.2.127`)"
        pre = "`dw/bin/` (on Windows `dw\\Scripts\\`)"
    return ["Download the artifact `%s` of this run (`%s`): it holds `%s.dwr` and `%s.json`." % (art, get, rid, rid),
            "Put the published files next to `%s.dwr`, under the same names." % rid,
            "Install the checker once: %s." % inst,
            ("Run `check` with %s in front; replace `%s` with `--owner-kid=` your passkey's "
             "owner-kid as shown on your approvers page (or `--trust-head=` the list fingerprint there). Take it from that page, not from "
             "this log. With the placeholder left in, the checker stops with `--owner-kid: 64 hex characters` and checks nothing. "
             "The release page shows the whole command after you approve. The last line must be `RESULT: VALID`.") % (pre, ANCHOR_PLACEHOLDER)]


def parser():
    p = argparse.ArgumentParser(prog="release_approval.py", description=__doc__.split("\n\n")[0])
    # The inputs of action.yml arrive as DW_* set by the step itself (never inherited from the job: an earlier step's
    # $GITHUB_ENV cannot switch on http, change the audience or the waits); the old names without INPUT_ are not read
    e = os.environ.get
    p.add_argument("--files", default=e("DW_FILES", ""), help="patterns, e.g. 'dist/*'")
    p.add_argument("--dest", default=e("DW_DEST", ""), help="REGISTRY:NAME (pypi:pkg, github-releases:owner/repo, ghcr:owner/image)")
    p.add_argument("--server", default=e("DW_SERVER") or "https://witness.sipkigroup.com")
    p.add_argument("--agent", default=e("DW_AGENT", ""))
    p.add_argument("--audience", default=e("DW_INPUT_AUDIENCE", ""), help="the server's origin, if not --server (default: --server)")
    p.add_argument("--version", default=e("DW_VERSION", ""))
    p.add_argument("--ttl", type=int, default=int(e("DW_TTL") or 3600), help="the approval's lifetime and the longest wait, seconds")
    p.add_argument("--wait", type=int, default=int(e("DW_INPUT_WAIT") or 0), help="wait at most this long (default: ttl)")
    p.add_argument("--poll-interval", type=float, default=float(e("DW_INPUT_POLL_INTERVAL") or 5))
    p.add_argument("--owner-kid", action="append", default=None)
    p.add_argument("--trust-head", default=e("DW_TRUST_HEAD", ""))
    p.add_argument("--tsa-roots", action="append", default=None, help="TSA root certificate file(s) you trust (approval-2, optional)")
    p.add_argument("--out", default=e("DW_OUT") or "release-receipt")
    p.add_argument("--verifier", default=e("DW_VERIFIER", ""), help="command of deus-witness-verify-release")
    p.add_argument("--allow-http", action="store_true", default=e("DW_INPUT_ALLOW_HTTP") == "true")
    return p


def main(argv=None):
    a = parser().parse_args(sys.argv[1:] if argv is None else argv)
    a.owner_kid = [k.lower() for k in (a.owner_kid or split_list(os.environ.get("DW_OWNER_KID", "")))]
    a.tsa_roots = a.tsa_roots or split_list(os.environ.get("DW_TSA_ROOTS", ""))
    a.trust_head = a.trust_head.lower()
    try:
        return run(a)
    except Fail as f:
        annotate("notice" if f.code == EXIT_SETUP else "error", str(f))      # the first run is a step, not an error; the step still fails
        return f.code


if __name__ == "__main__":
    sys.exit(main())
