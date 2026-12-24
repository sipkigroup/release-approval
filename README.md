# Deus Witness release approval (GitHub Action)

**Your release workflow stops until a person approves the exact files with a passkey, and it keeps a signed receipt that anyone
can check.**

**What it is for.** Showing who approved each release: your customer accepting a release, or an auditor asking "who said yes to
these bytes". The approver's passkey signs the list of the exact files (SHA-256 and size), the version, the commit and the
destination while your workflow waits. The receipt carries the passkey's own WebAuthn signature, not a statement of ours, and
whoever holds it checks it offline, without our server, against the approver keys *they* chose to trust.

**Not supply-chain protection on its own.** If the code or the build is poisoned before the files are hashed, the person approves
the poisoned files; an upload made with a stolen registry token, or from outside the workflow, never meets the step. A real case,
step by step: [the ultralytics attack on PyPI](https://witness.sipkigroup.com/compare/ultralytics-pypi-github-actions-attack.html).
Use it next to Trusted Publishing and build provenance (SLSA), not instead of them: they say which workflow published and how the
files were built; the receipt adds whose passkey signed which files.

**It also stops your workflow, with one limit.** The step stops *your workflow*: without the signature of a person on your list over these
exact files it fails, and the publish step after it does not run; the receipt shows that approval to anyone, offline. The limit: it is not a gate
GitHub enforces. Whoever can change the workflow file, or push a release tag on a commit that carries another workflow file, can
publish without the step. Such a release has no receipt signed by your list: attach the receipt to every release (the examples
do) and its absence is there for anyone to see. To make going around the step hard, not only visible, turn on GitHub's own rules
with it: [Close the way around with GitHub's rules](#close-the-way-around-with-githubs-rules).

**Status (23 December 2026): early preview.** No outside users yet, and no outside audit (every attack so far was run by us:
[THREAT-MODEL.md](THREAT-MODEL.md)).

For maintainers who publish from GitHub Actions (GitHub Releases, PyPI, npm, ghcr) and want a named person to say yes first, in a
public or private repository, on any GitHub plan.

1. The step hashes your release files and stops; GitHub's OIDC token says which repository, ref and commit asks (no secrets to create).
2. A person on your approver list opens the link, sees every file (name, size, SHA-256), version and destination, and approves with
   Touch ID / Face ID, or denies.
3. Approved: the step checks the signed receipt against the same files, keeps it as an artifact, and the next step publishes.
   Denied, no answer in time, or a receipt that does not match: the step fails and the publish step does not run
   (unless you mark it `if: always()`: don't, see [When it is not approved](#when-it-is-not-approved)).

On Windows the passkey is Windows Hello (PIN, fingerprint or face), a phone or a security key: the pages take any passkey that
verifies the user and signs with ES256 (P-256), and do not limit which device holds it. We have not yet run an approval with
Windows Hello ourselves.

**To start:**

1. Create an account at [witness.sipkigroup.com](https://witness.sipkigroup.com/signup.html) (passkey).
2. On [`/approvers.html`](https://witness.sipkigroup.com/approvers.html) press **Connect GitHub Actions** and copy the workflow
   file the page gives: it is the file below with your two IDs written in.
3. Push a tag. The first run fails on purpose; sign your approver list and re-run ([Quick start](#quick-start)).

```yaml
on: { push: { tags: ["v*"] } }
permissions: {}
jobs:
  build:                                                 # your build: no power to publish, no OIDC token
    runs-on: ubuntu-latest
    permissions: { contents: read }
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1   # v7.0.1
      - run: make dist
      - uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9   # v7.0.2
        with: { name: dist, path: dist/ }
  release:
    needs: build
    runs-on: ubuntu-latest
    permissions: { contents: write, id-token: write }    # id-token: GitHub tells Witness who asks
    steps:
      - uses: actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333   # v8.0.2
        with: { name: dist, path: dist/ }
      - uses: sipkigroup/release-approval@12cb17715e1821998cc4c44d81f44e748f4674ff   # the full commit SHA from the release page
        with:
          files: dist/*
          destination: github-releases:${{ github.repository }}
          agent: ${{ vars.DW_AGENT }}                    # both from /approvers.html: repository variables (below)
          owner-kid: ${{ vars.DW_OWNER_KID }}
      - run: gh release create "$GITHUB_REF_NAME" dist/* release-receipt/* --repo "$GITHUB_REPOSITORY"   # only after an approval
        env: { GH_TOKEN: "${{ github.token }}" }
```

**What it does not do.** Beyond not being a gate (above): it does not prove the files were built from the commit (that is build
provenance) or that they are safe. It depends on our server for every new approval (no uptime promise; if it is down the step fails
and the publish step does not run). Receipts you hold check offline with an Apache-2.0 verifier.
Details: [What it does not prove](#what-it-does-not-prove), [THREAT-MODEL.md](THREAT-MODEL.md).

Run end to end so far with `github-releases:` (see [Tested so far](#tested-so-far)) and once with `ghcr:` (a private package, see
[Works with](#works-with-goreleaser-semantic-release-changesets-release-please-ghcr)); `npm:` was run once on GitHub
Packages (npm.pkg.github.com, a private package), not on registry.npmjs.org; `pypi:` is accepted but not yet run against PyPI. The first run of a new repository fails on purpose (exit 4) until you sign your approver list
([Quick start](#quick-start)).

## Next to GitHub's required reviewers

GitHub's own approval is the *required reviewers* rule of an environment: a reviewer approves the workflow job that names the
environment. Use it if it is enough for you; the two can run together (`environment:` on the publish job, this step before it).

- **Plans.** On GitHub Free, Pro and Team, required reviewers exist for public repositories only (GitHub Docs, *Deployments and
  environments*, read on 22 December 2026). This is a step of your workflow, so it runs in a private repository on any plan.
- **What is approved.** A required reviewer approves a job. Here the person is shown every file by name, size and SHA-256 and signs
  that list with a passkey; the step refuses any other set of files.
- **What you keep.** GitHub keeps its approval inside GitHub. Here you get a file, the receipt, that anyone checks offline with an
  open verifier, without GitHub and without our server.
- **What GitHub's rule has and this step lacks.** Its rule lives in the repository settings, not in the workflow file, and it needs
  no third party. This step can be deleted by whoever edits the workflow, and it depends on our server (below).
- **Open format.** The receipt format, the verification rules and 89 test vectors are published on our site: the
  [specification](https://witness.sipkigroup.com/dl/spec/release/SPEC.md) and the
  [vectors (zip)](https://witness.sipkigroup.com/dl/spec/release/release-vectors.zip); the verifier is Apache-2.0.

Publishing to npm or PyPI, or using a manual approval job in another CI? npm's staged publishing, PyPI and GitLab's deployment
approvals are compared, with quotes from their documentation, on [the comparison page](https://witness.sipkigroup.com/compare/release-approval.html).

## Close the way around with GitHub's rules

The step is a line in your workflow file. These GitHub settings decide who can take it out, or start a release from a commit that
does not have it. They are GitHub's own, described here from GitHub Docs (*About rulesets*, *Available rules for rulesets*,
*Deployments and environments*, read on 23 December 2026). We have not yet run the step together with them.

1. **The workflow file on the default branch.** A branch ruleset on the default branch with *Require a pull request before
   merging* and a required approval; with a `CODEOWNERS` line for `.github/workflows/`, also *Require review from Code Owners*.
   A change of the workflow then needs a second person and leaves a pull request.
2. **Release tags.** A tag ruleset on `v*` with *Restrict creations*, *Restrict updates* and *Restrict deletions*: only the people
   on its bypass list create or move a release tag. A tag can still point at any commit, also one on a side branch whose workflow
   file has no step, so keep that list short. A commit made before you added the step stays available to a tag as well, and no
   push ruleset closes that way (point 3 closes only the side branch): the short bypass list is what guards it.
3. **Workflow files on every branch** (private and internal repositories on GitHub Team or Enterprise Cloud). A push ruleset with
   *Restrict file paths* for `.github/workflows/**/*`: a push with a commit that changes a workflow file is refused, whatever the
   branch, unless it comes from the bypass list. This is the rule that closes the side-branch way of point 2.

Plans, as GitHub Docs states them: rulesets are available in public repositories on GitHub Free, and in public and private
repositories on GitHub Pro, GitHub Team and GitHub Enterprise Cloud; push rulesets only in private and internal repositories, on
Team and Enterprise Cloud. Where point 3 is not available (a public repository, or Free and Pro), the nearest control is an
environment on the publish job with *Deployment branches and tags* limited to your release tags (public repositories on every
plan, private ones on Pro and Team), and for PyPI the trusted publisher that names this workflow file and that environment
([Quick start](#quick-start), step 3).

We do not list *required status checks*: we have not found a way for them to demand this step of a release that a tag starts, and
have not tested one. A repository administrator can still change all of these rules. What stays then is the receipt: a release
without one was not approved by anyone on your list.

## Cost, who you trust, and if our server is down

- **Cost.** Free for individuals and teams up to 10, no card ([pricing](https://witness.sipkigroup.com/#licence)). Current limits:
  20 release requests an hour for one workflow connection, and 5 an hour for one repository (every run and re-run of the step
  counts, the refused first run too). Over a limit the server says how long to wait: 2 minutes or less, and the step waits and
  tries again (3 tries in all); longer, and the step fails with exit code 2 and its log says in how many seconds to run again.
- **Which runs may ask.** Only a run started by `push`, `workflow_dispatch`, `release` or `schedule`. A run started by any other
  event (`pull_request_target`, `issue_comment`, `workflow_run`, `merge_group`, ...) is refused with `403 RELEASE_EVENT` and nobody
  is asked: anyone can cause some of those events, and their token names your default branch.
- **What our server gets.** For each file its name, size and SHA-256; the version and the destination; and what GitHub's OIDC token
  says about the run (repository, ref, commit, who started it). The step never uploads the files themselves.
- **What you trust it for.** It serves the approval page on which the person reads the release, and it hands out the receipt. It
  cannot approve for you: the step checks, on the runner, that the receipt carries a passkey signature of an approver you pinned
  (`owner-kid` / `trust-head`) over this run's files and nonce.
- **If it cannot be reached.** The step fails (exit 2) and the publish step does not run; its log and the job summary say that
  the server cannot be reached and that the release is not approved. It does not hang until the job's timeout: one exchange with the
  server is given 30 seconds; while the person decides, the step forgives a short outage (a restart: 10 questions in a row or 2
  minutes without an answer), then fails. A re-run asks the person again. We promise no uptime. To publish anyway you take the step
  out of the workflow yourself.
- **If it is gone for good.** Receipts you already hold keep checking: the check is offline and the verifier is Apache-2.0. New
  approvals need a running server.

## Quick start

The order, in short: sign up and press **Connect GitHub Actions** (step 1); add the workflow, for PyPI bind the publisher, and push
a tag (steps 2 to 4). That first run **fails on purpose**: the step exits with code 4, so GitHub shows the job as failed; nobody is
asked and nothing is published. This is how Witness learns your repository's two numbers. Then, on `/approvers.html`, press
**Use these numbers**, add yourself and sign the list (step 1, *2. Repository*), and re-run the job: from then on every release
waits for an approval.

**1. Make your list of approvers.** Sign in to [witness.sipkigroup.com](https://witness.sipkigroup.com) with a passkey (new
account: `/signup.html`) and open [`/approvers.html`](https://witness.sipkigroup.com/approvers.html).
- *1. You*: press **Connect GitHub Actions** (no key needed). The connection is the identity your workflow signs in as; its id (*Workflow ID*)
  looks like `ag_...`, and the workflow on this page already names it.
- *2. Repository*: the list is tied to the repository's two numbers (repository id and owner id), not to its name, so a renamed or
  re-created repository gets no approvals. Easiest: put the workflow in first (step 2) and push a tag once. That run is refused
  on purpose (no list yet: the step exits 4, the job shows as failed, and its log and summary say "expected on the first run" with
  these same steps), and the repository appears on this page under **Repositories that asked** with the two numbers from GitHub's
  signed token; check that the name is yours and press **Use these numbers**. (Or type `OWNER/REPO` and the two numbers yourself.)
- Press **Add me as an approver**, then **Sign and save approver list** and confirm with your passkey. Until a list is signed, every
  release request from this repository is refused.

**2. Copy the workflow.** Section 3 of the same page (*3. Your workflow*) has the whole workflow file under **Set up GitHub Actions:
the workflow file** (press it to open; **Step only** gives just the step), with your `agent` and `owner-kid` (the public ID of your
signing passkey, not a secret; for a list of two or more approvers the file carries `trust-head`, the list's fingerprint,
in its place) already written in, so it needs no repository variables. Type your files and destination (for a
GitHub Release: `github-releases:OWNER/REPO`, and the file then ends with `gh release create`), press **Copy workflow file**, and
save it as `.github/workflows/release.yml` (the step alone goes into the job that
publishes, right before the publish step). The page fills in the full commit SHA of a release of this action in its
`uses:` line ([how to check it](#pin-the-full-commit-sha)); the same workflow is in
[Full example (GitHub Releases)](#full-example-github-releases). The job with the step needs
`permissions:` with `id-token: write`; add `contents: read` only if that job checks out your repository (a job-level
`permissions:` block sets everything it does not name to none, and `actions/checkout` needs `contents: read`). A job that
makes a GitHub Release needs `contents: write`.

Using the README's examples instead of the page's file? They read `vars.DW_AGENT` and `vars.DW_OWNER_KID`: create both on GitHub
under Settings, Secrets and variables, Actions, tab Variables, **New repository variable** (or `gh variable set DW_AGENT --body
ag_...` and `gh variable set DW_OWNER_KID --body <kid>`), with the values *Workflow ID* and the signing passkey's ID from
`/approvers.html`. Or write the two values into the file as the page does: they are not secrets. A variable that does not exist is
an empty string, and the step then fails with a wrong input.

**3. Publishing to PyPI: bind the trusted publisher to the publish job (required).** On PyPI, in your project's Publishing
settings, the GitHub trusted publisher must have **Environment name** = `pypi`, the `environment:` of the publish job in
[Full example (GitHub-hosted runners, PyPI)](#full-example-github-hosted-runners-pypi). Why: without an environment PyPI accepts the
OIDC token of any job of that workflow file, and the approve job holds `id-token: write`, so its token could publish before anybody
approves. PyPI calls the environment optional (PyPI docs, *Adding a trusted publisher*: "In addition, you may optionally provide the
name of a GitHub Actions environment"; "Configuring an environment is optional, but strongly recommended"); here it is not. Give
`id-token: write` to no other job of that workflow that does not need it. Not publishing to PyPI: skip this step.

**4. Release.** Push a tag (e.g. `v1.2.0`). Everyone on the approver list gets a phone notification (if turned on) and a message in the channels
set up (Telegram, Slack, e-mail), and the release is listed on their Dashboard under **Releases waiting for you**. The step also prints
the link in its log at once (`Approve or deny this release ...`); the job summary (**Release approval needed**) appears when the step ends. Open the link, check what is shown, press Approve and confirm with Touch ID / Face ID (Deny needs no passkey). The job
continues within seconds; the receipt is uploaded as the artifact `release-receipt`. The log and the job summary then list the
steps to check the receipt yourself.

> Where `uses:` points: this action is `sipkigroup/release-approval` (this repository, with action.yml at its root),
> used by the full 40-character commit SHA of a release (see [Pin the full commit SHA](#pin-the-full-commit-sha)); not `@v1`: a tag
> can be moved. The same files without git, to read them or to keep a reviewed copy:
> [release-approval.zip](https://witness.sipkigroup.com/dl/release-approval.zip) (the site builds it from the files of this
> action; a workflow should still name the commit SHA).
>
> The verifier: the step installs `deus-witness-verify-release` into a private venv from `requirements-verify-min.txt` of this action:
> deus-witness 0.2.127 and the six packages its release checker needs (cbor2, cryptography, asn1crypto, cffi, pycparser,
> typing-extensions), by exact version and the SHA-256 of every file PyPI holds for it; the MCP proxy's packages (mcp, httpx,
> pydantic, ...) are not installed in this job. Every block of that file is a block of the full lock `requirements-verify.txt`.
> Right after the install, before anybody is asked, the step imports every module of the checker and checks one signature
> (`verifier_probe.py`): if a package is missing, the step stops and no request is made
> (`pip install --no-deps --require-hashes --only-binary :all:`; the runner's `python3`, or `python` where there is no `python3` (Windows), must be 3.10 or newer). The job holds `id-token: write`, so nothing unpinned runs in it: a substituted
> or newer package is refused by its hash. The other way is `client:` = the path of a `deus-witness` wheel kept in your repository
> (installed as is; what it needs comes from the same hashed list). A requirement such as `deus-witness>=X` is refused.

## Full example (GitHub Releases)

The workflow file of `/approvers.html` for `github-releases:`, as a whole: two jobs. `build` runs your build and nothing else;
`release` asks for the approval and, only if the step verified the receipt against the files, makes the GitHub Release. The Action is
named by the full commit SHA of a release ([Pin the full commit SHA](#pin-the-full-commit-sha)). Replace `make dist` with your build.

```yaml
name: release
on:
  push:
    tags: ["v*"]

permissions: {}

jobs:
  build:
    runs-on: ubuntu-latest
    permissions:
      contents: read
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1   # v7.0.1
      - run: make dist                                   # your build: it writes the files into dist/
      - uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9   # v7.0.2
        with:
          name: dist
          path: dist/
          if-no-files-found: error

  release:
    needs: build
    runs-on: ubuntu-latest
    permissions:
      id-token: write          # GitHub's OIDC token names this repository, ref and commit to Deus Witness
      contents: write          # gh release create
    steps:
      - uses: actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333   # v8.0.2
        with:
          name: dist
          path: dist/
      - uses: sipkigroup/release-approval@12cb17715e1821998cc4c44d81f44e748f4674ff   # the release you picked (Pin the full commit SHA)
        with:
          files: dist/*
          destination: github-releases:${{ github.repository }}
          agent: ${{ vars.DW_AGENT }}
          owner-kid: ${{ vars.DW_OWNER_KID }}
      - run: gh release create "$GITHUB_REF_NAME" dist/* release-receipt/* --repo "$GITHUB_REPOSITORY"   # only if approved and verified
        env:
          GH_TOKEN: ${{ github.token }}
```

Why two jobs and not one: your build's code (and everything it installs) never runs in the job that holds `id-token: write` and
`contents: write`, so it cannot ask for an approval of other files or make a release by itself. Why the release is made in the same job
as the approval: the step checks the receipt against `dist/*` right before it ends and hashes the files once more after that check;
the next step uploads those same paths, and nothing but the step's own upload of the receipt artifact runs in between (no checkout, no
code of yours). The receipt (`release-receipt/<rid>.dwr` and `<rid>.json`) goes into the Release next to the files, so anybody can
check it later.

The job does not check out your repository, so `gh release create` is told which repository with `--repo "$GITHUB_REPOSITORY"` and
signs in with `GH_TOKEN` (the job's own token, `contents: write`). Without `--repo` it stops with `fatal: not a git repository`, and
nothing is released.

The download step is `download-artifact` v8.0.2 (Node 24, the pair of `upload-artifact` v7). It stops the job when the downloaded
file does not match the digest GitHub recorded at upload; older releases only warned.

## Full example (GitHub-hosted runners, PyPI)

Build, approve and publish in three jobs. The publish job runs only if `approve` succeeded, and checks the receipt again against the
files it is about to upload. Set two repository variables: `DW_AGENT` and `DW_OWNER_KID` (both from `/approvers.html`; how: Quick
start, step 2).

A GitHub Release needs only two jobs (the approval and the release in one): [Full example (GitHub Releases)](#full-example-github-releases).
PyPI keeps a publish job of its own: the trusted publisher is bound to its `environment:` (Quick start, step 3).

```yaml
name: publish
on:
  push:
    tags: ["v*"]

permissions: {}

jobs:
  build:
    runs-on: ubuntu-latest
    permissions:
      contents: read
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1   # v7.0.1
      - uses: actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0   # v7.1.0
        with:
          python-version: "3.12"
      - run: python -m pip install build && python -m build
      - uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9   # v7.0.2
        with:
          name: dist
          path: dist/
          if-no-files-found: error

  approve:
    needs: build
    runs-on: ubuntu-latest
    permissions:
      id-token: write          # GitHub's OIDC token names this repository, ref and commit to Deus Witness
    outputs:
      rid: ${{ steps.dw.outputs.rid }}
      nonce: ${{ steps.dw.outputs.nonce }}     # the publish job checks that the receipt answers this run's request
    steps:
      - uses: actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333   # v8.0.2
        with:
          name: dist
          path: dist/
      - id: dw
        # the full commit SHA from the release page (not a tag); the comment names the release for people and Dependabot
        uses: sipkigroup/release-approval@12cb17715e1821998cc4c44d81f44e748f4674ff   # v1.0.4
        with:
          files: dist/*
          destination: pypi:YOUR-PACKAGE
          agent: ${{ vars.DW_AGENT }}
          owner-kid: ${{ vars.DW_OWNER_KID }}
          # client: ci/deus_witness-<version>-py3-none-any.whl   # optional: a wheel in your repository instead of the hashed list

  publish:
    needs: approve
    runs-on: ubuntu-latest
    environment: pypi          # = Environment name of the trusted publisher on PyPI (Quick start, step 3)
    permissions:
      id-token: write          # PyPI trusted publishing
    steps:
      - uses: actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333   # v8.0.2
        with:
          name: dist
          path: dist/
      - uses: actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333   # v8.0.2
        with:
          name: release-receipt
          path: release-receipt/
      - name: The Action's hashed lock of the verifier (its own repository, at the commit pinned above)
        uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1   # v7.0.1
        with:
          repository: sipkigroup/release-approval
          ref: 12cb17715e1821998cc4c44d81f44e748f4674ff      # the same full commit SHA as in the approve job
          path: dw-action     # must stay inside the workspace
          persist-credentials: false
      - name: The receipt still matches the files about to be uploaded
        env:
          RID: ${{ needs.approve.outputs.rid }}
          NONCE: ${{ needs.approve.outputs.nonce }}
          OWNER_KID: ${{ vars.DW_OWNER_KID }}
        shell: bash                                        # the same script on Linux, macOS and Windows runners (Git Bash there)
        run: |
          # Windows runners: a venv keeps its programs in Scripts\ (bin/ elsewhere), and python3 may be absent: python is the fallback
          t="$RUNNER_TEMP" b=bin
          if [ "$RUNNER_OS" = Windows ]; then t="$(cygpath -u "$RUNNER_TEMP")" b=Scripts; fi
          py=python3; "$py" -I -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null || py=python
          "$py" -I -m venv "$RUNNER_TEMP/dw"               # PEP 668: the runner's system Python may refuse a global pip install
          # the verifier only from the Action's own hashed lock (deus-witness 0.2.127 and every package it pulls, by SHA-256); never an unpinned install in a job with id-token: write
          "$t/dw/$b/python" -I -m pip install --quiet --disable-pip-version-check --require-hashes --only-binary :all: -r "$GITHUB_WORKSPACE/dw-action/requirements-verify.txt"
          "$t/dw/$b/deus-witness-verify-release" "release-receipt/$RID.dwr" --owner-kid="$OWNER_KID" --nonce="$NONCE" \
            --repo="$GITHUB_REPOSITORY" --repo-id="$GITHUB_REPOSITORY_ID" --repo-owner-id="$GITHUB_REPOSITORY_OWNER_ID" \
            --ref="$GITHUB_REF" --sha="$GITHUB_SHA" --version="${GITHUB_REF_NAME#v}" --dest=pypi:YOUR-PACKAGE -- dist/*
      - uses: pypa/gh-action-pypi-publish@7245906fb61fa33a13554f9d5fb856fe61758086   # v1.14.3
```

## Pin the full commit SHA

Use this action by the full commit SHA of a release, never by a tag or a branch: whoever controls a repository can move a tag
(`v1`, even `v1.0.0`) to other code, a commit SHA cannot be moved. GitHub recommends the same ("Pin references to actions to a
commit SHA", docs.github.com, *Secure use reference*).

1. Open the [releases page](https://github.com/sipkigroup/release-approval/releases) of this repository and pick a release, e.g.
   `v1.0.0`.
2. Take its commit: the release notes give the full SHA (40 hex characters); or click the short commit id next to the tag and
   copy the full one from the commit page. A short SHA is not enough.
3. Or from a terminal, without trusting a web page:
   ```bash
   git ls-remote https://github.com/sipkigroup/release-approval 'refs/tags/v1.0.0^{}' refs/tags/v1.0.0
   ```
   For an annotated tag the line ending in `^{}` is the commit; for a lightweight tag the only line is.
4. Write it with the version as a comment, so people (and Dependabot, which updates such pins) can read it:
   ```yaml
   uses: sipkigroup/release-approval@0123456789abcdef0123456789abcdef01234567   # v1.0.0
   ```
   (that SHA is a placeholder: take the real one.)

Take the SHA from this repository, `sipkigroup/release-approval`, not from a fork: a fork's commit can be addressed through the
same name. To upgrade, repeat with the new release and read its notes first.

Which commit the examples here name: a README cannot contain the SHA of its own commit. So the README on the default branch
(the one GitHub and the Marketplace page show), the approvers page and the release notes all name the commit of the latest release
that changed the action's code (`action.yml`, `release_approval.py`, the requirement locks, `verifier_probe.py`), with that
release's tag as the comment. Right after such a release, one more commit on the default branch changes only this README so that
it names that release; the README inside the release's own tag still names the release before it.

The other actions in these examples are pinned the same way, by a commit GitHub's API named on 23 December 2026, with the version
as a comment. By the commit of the latest release: `actions/checkout` v7.0.1, `actions/upload-artifact` v7.0.2,
`actions/setup-python` v7.1.0 and `pypa/gh-action-pypi-publish` v1.14.3. `actions/download-artifact` is pinned to v8.0.2, the
commit the tag `v8` named that day. Check each the same way before you copy it. The runs in [Tested so far](#tested-so-far) used
checkout and upload-artifact at these commits and download-artifact as `v4`; with download-artifact v8.0.2 we have one run so far
(a private repository on a GitHub-hosted Ubuntu runner: build, upload with v7.0.2, download with v8.0.2, approve, verify the
receipt). The PyPI publish action has not been run by us.

## How the person approves

1. The step hashes the files, gets a GitHub OIDC token for `<server>/agents/<agent>`, and sends the request with a fresh random
   `nonce` (16 bytes). The server takes repository, ref and commit from the token only.
2. The log and the run's annotations show the link at once (`release ra_... waits for approval: <server>/release/<rid>`). The job
   summary (**Approve or deny ra_...**, the version, destination and every file with its SHA-256 and size, and the time after
   which nothing is published) appears when the step ends. If no approver of the repository has notifications on (a phone or
   browser with Web Push, or a channel such as Telegram or Slack), the step says so at once, in the log and as a warning:
   `Nobody was notified`. Then send the link to an approver yourself. It counts who has a way to be told, not who received it.
3. The approval page shows the release (repository, commit, files, destination, time left, who may approve). Approve needs Touch ID
   / Face ID; Deny needs nothing. Each release needs one approval from anyone on the list.
4. The step polls every 5 seconds. On approval it takes the receipt once (the request becomes `used`), checks it, writes it and
   uploads it.

## Inputs

| Input | Required | Default | What it is |
|---|---|---|---|
| `files` | yes | | Files to approve: glob patterns separated by spaces or new lines (`dist/*`). Exactly these files may be published. Directories are skipped; 1 to 256 files; names must be printable ASCII without space, `/` or `\`; two files with the same base name are refused. |
| `destination` | yes | | Where they go, `REGISTRY:NAME`. Registries: `pypi:NAME`, `npm:NAME`, `github-releases:OWNER/REPO`, `ghcr:OWNER/IMAGE` (`github-release:` is accepted as `github-releases:`). |
| `agent` | yes | | The agent id your CI signs in as (`ag_...`). The OIDC token's audience is `<server>/agents/<agent>`, so the token is good for that account only. |
| `owner-kid` | one of the two | `""` | SHA-256 thumbprint (64 hex) of the passkey whose approval you accept; several separated by spaces. Shown on `/approvers.html`, under Details of *Your signing passkey*. |
| `trust-head` | one of the two | `""` | SHA-256 (64 hex) of a version of your signed approver list (the *List fingerprint* on `/approvers.html`, under Details). For teams: later versions count only when enough members of the version before signed them. |
| `server` | no | `https://witness.sipkigroup.com` | The Deus Witness server. Must be `https://`. |
| `version` | no | the tag without a leading `v` | The version the destination will show. On a run that is not on a tag, give it. |
| `ttl` | no | `3600` | Lifetime of the request and the longest wait for a decision, seconds, 60 to 86400. |
| `tsa-roots` | no | `""` | Root certificate file(s) of time-stamp authorities you trust (PEM/DER). With them the RFC 3161 time-stamp in the receipt decides whether an approval came before a key was revoked. The default client has what it needs (the `verify` extra is in the hashed list). The hosted server `witness.sipkigroup.com` puts no time-stamp into receipts today (see [What it does not prove](#what-it-does-not-prove)), so against it this input changes nothing. |
| `receipt-dir` | no | `release-receipt` | Where the verified receipt is written. |
| `artifact-name` | no | `release-receipt` | Name of the uploaded artifact. |
| `client` | no | `""` | Where `deus-witness-verify-release` comes from, into a private venv of the job. Empty: `requirements-verify-min.txt` of this action (deus-witness 0.2.127 and what its checker imports, every file by SHA-256). Or the path of a `.whl` in your repository. A requirement string is refused. Skipped if the command is already on `PATH`. |
| `audience` | no | `""` | The server's origin as the OIDC audience names it, when it is not `server`. |
| `allow-http` | no | `false` | `true` only for a local test server over `http://`. Read from this input only, never from the job's environment. |
| `wait` | no | `0` | Wait for a decision at most this long, seconds (0 = the ttl). |
| `poll-interval` | no | `5` | Seconds between two questions to the server while waiting. |

`owner-kid` and `trust-head` are the *anchor*: who you accept as approver. Take them from `/approvers.html` once, keep them in the
workflow or in repository variables, never from a receipt or from the server at release time.

**Two or more approvers: give `trust-head`, and no `owner-kid`.** `owner-kid` accepts only the passkeys it names, and it is
checked first: an approval by anybody else on your list ends with `RESULT: INVALID RELEASE_OWNER_KID`, also when `trust-head`
stands next to it. With `trust-head` alone every approver of the signed list is accepted, and a later version of the list counts
when enough members of the version before signed it. In the examples of this page replace
`owner-kid: ${{ vars.DW_OWNER_KID }}` with `trust-head: ${{ vars.DW_TRUST_HEAD }}` (a repository variable holding the *List
fingerprint*), and in a publish job that checks the receipt again, `--owner-kid="$OWNER_KID"` with `--trust-head="$TRUST_HEAD"`.
If your workflow file carries `owner-kid` and your list has two or more approvers, change it by hand as above, wherever the
file came from. After a key is revoked `/approvers.html` tells you to pin the new fingerprint. Run by us on 24 December 2026 (UTC) with two approvers, v1.0.3 against the hosted
server, both of them automated browsers: with `owner-kid` of the first approver the second one's approval was refused as above
(with and without `trust-head` beside it); with `trust-head` alone it was `RESULT: VALID` and the release was made.

## Outputs

| Output | Value |
|---|---|
| `rid` | The release request id, `ra_` + 16 characters. |
| `status` | `approved`, `denied`, `expired`, `used` (already taken by another run) or `deadline` (no decision within `ttl`). |
| `receipt` | Path of the verified receipt, `<receipt-dir>/<rid>.dwr` (CBOR, format `dw-release-receipt-2`). Set only on success. |
| `nonce` | This run's nonce (32 hex). Not a secret: it is signed into the receipt. |
| `version` | The approved version. |

Next to the receipt the step writes `<rid>.json`: rid, signer kid, approver list hash, version, destination, nonce, repository name and
ids, ref, commit, the files, and `check`, the full command to check the receipt later.

## Container images

Witness approves files, so a container image is approved as its **manifest**: the raw JSON that the registry stores for the image. The
SHA-256 of exactly those bytes is the image digest (`sha256:...`) that GHCR, Docker and `kubectl` show. Save the manifest of the image you
just pushed, by digest, with one of these (any one):

```bash
docker buildx imagetools inspect --raw ghcr.io/OWNER/IMAGE@sha256:<digest> > image-manifest.json
crane manifest ghcr.io/OWNER/IMAGE@sha256:<digest> > image-manifest.json
```

Use the raw output. Do not use `docker manifest inspect`, `jq` or anything that pretty-prints: re-formatted bytes have another hash. For a
multi-platform image the file is the index, and its hash is the digest of the whole image (the one you pull by). Check it yourself:

```bash
sha256sum image-manifest.json     # macOS: shasum -a 256 image-manifest.json
```

The result must equal `<digest>`. Put `image-manifest.json` in the step's `files:` and publish only that same digest. The approval page
and `deus-witness-verify-release` print `image digest sha256:<64 hex>` next to a file whose name ends in `manifest.json` (or is
`manifest`, or ends in `.manifest`): compare it with the digest GHCR shows for the image. The receipt itself does not change.

The commands above read the manifest of an image that is already in the registry, so the image (untagged, by digest) is there before
anyone approved it. To push nothing before the approval, build to an archive and approve the manifest inside it: the `ghcr.io` row
below.

## Works with goreleaser, semantic-release, changesets, release-please, ghcr

The step approves files. It fits a release tool once building and publishing are two steps: **build, approve those files, check
the receipt, publish the same bytes**. A tool that builds and publishes in one command (plain `goreleaser release`,
semantic-release with a build in `prepareCmd`, `changeset publish`, `docker/build-push-action` with `push: true`) leaves nothing
to approve in between: put before it, the step says nothing about the bytes that get published. The recipes below split the two.

Each row was run on 23 December 2026 in a private repository of ours, on `ubuntu-latest`, with v1.0.3 of this Action against the
hosted server; the approver was our automated browser with a virtual passkey. In each: approved, `RESULT: VALID`, published;
and with one approved file changed in the publish job, `INVALID RELEASE_ARTIFACT_HASH` and nothing published.

| Tool (version run) | Recipe that was run | Limits |
|---|---|---|
| softprops/action-gh-release v3.1.0 | As it is: give it the approved files and `release-receipt/*` after the check. | None found. |
| goreleaser v2.20.7 | Build job: `goreleaser release --clean --skip=publish`. Approve `dist/*.tar.gz` and `dist/checksums.txt`. Publish job: check the receipt, then `gh release create` with those files. | goreleaser does not publish here, so its own publishers (Homebrew, Docker and the rest) are not used. |
| semantic-release 26.0.3 | Plan job: `semantic-release --dry-run`, where a `verifyReleaseCmd` (`@semantic-release/exec`) writes the next version to a file. Build with that version, approve with `version:`. Publish job: check the receipt, then `semantic-release` for real; `@semantic-release/github` takes `dist/*` and `release-receipt/*` as assets, and the same `verifyReleaseCmd` refuses any version but the approved one. | semantic-release 26.0.3 requires Node ≥ 26.13 (its `engines` field); the run used `actions/setup-node` with `node-version: "26"`. The refusal when a commit lands between the plan and the publish job was not run on a runner. The release notes and the tag are not part of the approval. |
| changesets (cli 3.2.0, action v2.2.0) | After the "Version Packages" pull request is merged: `npm pack --pack-destination dist`, approve the `.tgz`, check the receipt, then a tag and a GitHub Release with that file. | Run without an upload to npm. With one, the last step would be `npm publish ./dist/NAME-VERSION.tgz --ignore-scripts` (the approved bytes; without the leading `./` npm reads `dist/NAME.tgz` as a GitHub `owner/repo` and fails), not `changeset publish`, which packs again. |
| release-please v5.0.4 | `"draft": true` in its config, so it opens the release as a draft. Build, approve, check the receipt, then `gh release upload` and `gh release edit --draft=false`. | The notes and the tag name are not part of the approval (files only). The draft exists before the approval; people with write access see it. |
| ghcr.io (a private package) | Build job: `docker buildx build --output type=oci,dest=img.tar` (one platform, `--provenance=false --sbom=false`); take the image manifest out of the archive as `image-manifest.json` and approve it with `destination: ghcr:OWNER/IMAGE`. Publish job: take the manifest again **from the archive about to be pushed**, check the receipt over it, `skopeo copy --preserve-digests oci-archive:img.tar docker://ghcr.io/OWNER/IMAGE:TAG`, then compare the digest the registry serves with the approved one. | Nothing reaches the registry before the approval. Run for a single-platform image only. |
| npm on GitHub Packages (npm.pkg.github.com, a private package; run on 23 December 2026 with v1.0.4) | Build job: `npm pack --ignore-scripts --pack-destination dist`. Approve the `.tgz` with `destination: npm:@SCOPE/NAME`. Publish job: check the receipt over the `.tgz` about to be published, `npm publish ./dist/FILE.tgz --ignore-scripts`, then compare the `dist.shasum` the registry serves with the file. The lines are [below](#npm-github-packages). | Run once approved and once with the `.tgz` swapped before the check (refused, `npm publish` not started, the version absent from the registry). Not run on registry.npmjs.org. The receipt names "npm" and the package, not the registry's address: the same receipt fits either registry. |

In every recipe the check of the receipt and the upload are steps of one job, so the time between them is still open
([What it does not prove](#what-it-does-not-prove)).

### npm (GitHub Packages)

What differs from the [PyPI example](#full-example-github-hosted-runners-pypi): the approve job names the package, and the
publish job ends with these lines (after the same check of the receipt, with `--dest="npm:@SCOPE/NAME"`).

```yaml
  # approve job, the step's input:
          destination: npm:@SCOPE/NAME       # the name in package.json; SCOPE is the owner of the repository, in lower case

  # publish job:
    permissions:
      contents: read
      packages: write          # lets the job's GITHUB_TOKEN publish to GitHub Packages
    steps:
      # ... download dist/ and release-receipt/, check the receipt over dist/* as in the PyPI example ...
      - run: |
          printf '//npm.pkg.github.com/:_authToken=${NODE_AUTH_TOKEN}\n@SCOPE:registry=https://npm.pkg.github.com\n' > "$RUNNER_TEMP/npmrc"
          npm publish ./dist/*.tgz --registry https://npm.pkg.github.com --ignore-scripts --userconfig "$RUNNER_TEMP/npmrc"
        env:
          NODE_AUTH_TOKEN: ${{ github.token }}
```

- In our run `package.json` had `"repository"` set to this repository's URL and the package's scope was the repository's
  owner: GitHub Packages takes scoped packages only, and `"repository"` links the package to the repository whose
  `GITHUB_TOKEN` publishes it. We did not try without them.
- Publish the approved file (`npm publish ./dist/FILE.tgz`), never `npm publish` from the project folder: that packs again,
  and the new bytes are not the approved ones. `--ignore-scripts` keeps lifecycle scripts from running in the publish job.
- Build with `npm pack --ignore-scripts --pack-destination dist`; exactly one `.tgz` must be in `dist/`.

## When it is not approved

The step fails (exit 1) and the publish step after it does not run. GitHub runs a later step only while the steps before it
succeeded, unless that step is marked `if: always()`, `if: failure()` or `if: ${{ !cancelled() }}`, or the failed step carries
`continue-on-error: true`; the same goes for a job that `needs:` this one. Put none of these on the approval step or on
anything that publishes. The job summary says why the step failed:

- `denied`: the person pressed Deny;
- `expired` or `deadline`: nobody decided within `ttl`;
- `used`: another run already took this approval;
- the receipt does not verify, or a file changed or was added while it was checked (`FILES_CHANGED`).
- approved, but the owner paused this workflow's release requests (Dashboard) and did not resume them within the step's wait.
  Paused after the approval, the step waits for Resume and then takes the same approval: nobody is asked again.
  An approval withdrawn or expired while paused ends the wait at once, with the reason.

In every one of these cases no receipt is written and no artifact is uploaded. A network or server error fails the step too (exit 2).
To try again, re-run the job: it makes a new request.

Exit codes of the step (the publish step after it runs only on 0):

| Exit | Meaning | What to do |
|---|---|---|
| 0 | approved, and the receipt verified against the same files | nothing: the publish step runs |
| 1 | refused: denied, expired, no decision in time, already used, or the receipt does not verify | read the job summary; re-run for a new request |
| 2 | error: a wrong input, the network, or an answer of the server the step cannot use | read the `::error::` line of the log |
| 4 | not set up yet: the first run of a repository that has no approver list (Quick start, step 1). Nobody was asked | expected once: on `/approvers.html` press **Use these numbers** under **Repositories that asked**, sign the list, re-run the job |

## Checking a receipt later (auditors)

An auditor, a customer or anybody who downloaded a release needs three things besides the receipt and the files. None of them may
come from the receipt, from the `<rid>.json` next to it, or from our server:

| What | Where it comes from | What you believe by taking it |
|---|---|---|
| The anchor: `owner-kid` and/or `trust-head` | the publisher's own channel (below) | the publisher, through that channel |
| The time to check at (`--at`) | the registry's record of the upload, such as `published_at` of a GitHub Release | the registry's clock |
| The checker | PyPI files accepted only by the SHA-256 in `requirements-verify-min.txt` of this action at a commit SHA | the list as we wrote it on that day (THREAT-MODEL.md, T14) |

### How the publisher shares the approver key

A receipt carries its own approver list and the key that signed it, so anyone can make a receipt that is correct by its own word:
a new passkey, a list naming it, a signature. With no anchor the checker says `RESULT: NOT PROVEN`, never `VALID`. The anchor is
what the auditor trusts the publisher for, so it has to reach the auditor by a channel the publisher controls and the maker of a
receipt does not (SPEC section 7, item 8: "A value read from the server that issued the receipt is not out of band"):

- **A file in the repository**, for example `.github/release-approvers.json`, on a branch only the publisher can push to (branch
  protection or a ruleset, required review, signed commits help). Its history shows every change of the key. Our example does this:
  [`sipkigroup/release-approval-example`, `.github/release-approvers.json`](https://github.com/sipkigroup/release-approval-example/blob/main/.github/release-approvers.json).
- **SECURITY.md or the README**, with the same protection.
- **A signed tag or commit** that carries the value, for auditors who already trust the signing key.
- **A contract or a letter** for one customer.

Which value: `trust-head` (the *List fingerprint*, SHA-256 of one version of the signed approver list) is the anchor of the format
(SPEC 4.1); with it, every approver of that list and of later versions signed by its members is accepted. A project with one
approver may publish `owner-kid` too and the auditor passes both: then only that key is accepted. A project with two or more
approvers publishes `trust-head` alone (`owner-kid` would refuse the others).

Where the publisher gets the value: `/approvers.html`, under Details, once (trust on first use, THREAT-MODEL.md T6). A passkey on a
phone does not show its thumbprint, so compare the value on two devices and networks before publishing it. After that the
published file, not our page, is the source, and a change of key is a change of that file. What the auditor then believes is the
channel: a file in a repository is as good as the account that can push to it.

### The commands

Install the checker from the hashed list of this action at the full commit SHA the publisher's workflow names in its `uses:`
line (the release workflow is in their repository; the same commit installed the checker in the release job):

```bash
SHA=PUT-THE-COMMIT-SHA-HERE   # the 40-hex commit after sipkigroup/release-approval@ in the publisher's workflow
curl -fsSLO https://raw.githubusercontent.com/sipkigroup/release-approval/$SHA/requirements-verify-min.txt
python3 -m venv v
v/bin/pip install --no-deps --require-hashes --only-binary :all: -r requirements-verify-min.txt
```

`--no-deps` because the package also names the MCP proxy's dependencies, which the checker never imports; pip refuses a file or a
package whose hash is not in the list. (Installing the package by name, without the list, also works, but then you trust whatever
PyPI serves that day, and get about 33 packages instead of 7.)

Download the receipt (`ra_XXXXXXXXXXXXXXXX.dwr`) and the files that were actually published. The command is the `check` value of
`<rid>.json` (also in the job log, which outsiders cannot open), for example:

```bash
v/bin/deus-witness-verify-release ra_XXXXXXXXXXXXXXXX.dwr --trust-head=<from the publisher> --at=<unix time of the upload> \
  --repo=OWNER/REPO --repo-id=<id> --repo-owner-id=<id> \
  --ref=refs/tags/v1.2.0 --sha=<commit> --version=1.2.0 --dest=pypi:YOUR-PACKAGE -- your_package-1.2.0.tar.gz your_package-1.2.0-py3-none-any.whl
```

Put in the anchor you got from the publisher (`--trust-head`, `--owner-kid`, or both; `check` carries a placeholder,
`--owner-kid=PUT-YOUR-KID-HERE`). The commit of a tag is GitHub's to tell (`git ls-remote https://github.com/OWNER/REPO
refs/tags/v1.2.0`). The check runs offline. The last line is `RESULT: VALID` (exit 0), `RESULT: INVALID <reason>` (exit 1) or
`RESULT: NOT PROVEN` (exit 3: no anchor given, so who signed is not established); exit 64 is a wrong argument (for example the
placeholder left in: `--owner-kid: 64 hex characters`, and nothing is checked). Releases of this step up to v1.0.1 print the
placeholder as `--trust-head=<hash>|--owner-kid=<kid>`: do not paste that line as it is, the shell reads `<` and `|` before the
checker starts. With `--owner-kid` alone, a line `registry: version N; NOT anchored (pin --trust-head ...)` above `RESULT: VALID`
is expected. Facts you leave out are printed as "not compared". Leave out `--nonce` as an auditor: it is the release job's own
request, and the value in `<rid>.json` proves nothing to you (the checker then says `this run: NOT checked`). Add
`--seen-rid=<rid>` for every receipt you have already accepted to refuse reuse.

### `--at`: needed after the approval's window, and what it rests on

An approval is valid for a window (an hour by default), and the window is signed. Without `--at` the checker uses your computer's
clock, so any check after the window ends with `RESULT: INVALID RELEASE_EXPIRED`, on an honest release: the window has passed,
nothing was forged. An audit therefore always gives `--at`, and the moment to give is the one the registry recorded for the upload
(a GitHub Release's `published_at`, a PyPI file's upload time). `VALID` then says that the files published at that moment are the
ones approved and that the moment is inside the window, as far as you believe the registry's clock.

What it does not say: when the passkey signed. Our server puts no time-stamp from an outside authority into receipts today, so the
checker prints `--at: a time you named, not proven` and `APPROVAL_TIMELINESS_UNPROVEN` whatever time you give; the `at` of
`<rid>.json` is our server's word. Whoever holds an approver's key can sign a payload with any window. That the approval came
before the release, and not later with a window in the past, rests on the publisher and on us (SPEC section 7, item 6).

The publisher's way: after you press Approve, the release page shows the whole command with the list your passkey signed already
in place; that is for you, the approver, not for an outsider, who takes the anchor from your channel.

## What the step checks

- The receipt against the same files, the run's repository name, repository id and owner id, ref, commit, version, destination,
  nonce, your anchor (`owner-kid` and/or `trust-head`) and, if given, `tsa-roots`.
- The nonce: the approval must carry the one this run sent, so a server cannot hand back an earlier approval to this run.
- The files once more after the check, by the same patterns: a file changed or added meanwhile is refused.
- Everything from the server (rid, link, texts) is checked or escaped before it reaches a file name, an output or the log. The poll
  token is masked in the log and never written.
- Not the signing origin. The step does not pass `--signing-origin` to the verifier, and neither does the publish job of the example.
  Its log says `signed at: https://witness.sipkigroup.com (NOT pinned ...)`. What that pin does and does not do, and how to add it to
  your publish job: [What it does not prove](#what-it-does-not-prove), the item on a compromised server.

## Runners

Use a GitHub-hosted runner for the jobs that approve and publish. A self-hosted runner, and whoever controls the machine, can replace
the files after the approval (before or during the upload); the receipt still names the approved hashes, so the swap is caught only
by someone who checks the receipt against the files actually published. The approval page looks the same for both kinds of runner.
If the job must run self-hosted: only on a private repository, ephemeral (one job, then removed), and check the published files
against the receipt afterwards.

`ubuntu-latest`, `macos-latest` and `windows-latest` run the same steps: the action's steps are `shell: bash` (on Windows the bash of
Git for Windows), take `python3` or else `python`, and find the venv's programs in `bin/` or, on Windows, `Scripts\`. A `run:` step
of your own on Windows needs `shell: bash` for the publish check above (there the default shell is PowerShell). Some publish actions
run only on Linux (`pypa/gh-action-pypi-publish` is a container action): keep that job on `ubuntu-latest`.

## What it does not prove

- **It is not a gate.** Whoever can edit the workflow can delete this step, or change `owner-kid`/`trust-head`. No registry we know of
  demands the receipt. Keep the workflow file and the anchor variables under review (branch protection, required reviews).
- **Not that the files were built from the commit.** That is build provenance (SLSA, artifact attestations); this is a complement.
- **Not that the files are safe**, or that the person read and understood them. The passkey device shows nothing; the person trusts the
  approval page. Look-alike names in ASCII (`rn`/`m`, `l`/`1`/`I`) and a version that differs from the tag are for the person to read.
- **Not that the person saw this release, if our server is compromised.** Sign-in and approval are pages of one site, and a passkey
  prompt looks the same for both. A server that is hostile and serves the person a changed page can obtain a valid signature over a
  release the person never saw, while they believe they sign in. The receipt then verifies: it proves that a listed key signed these
  exact files on `witness.sipkigroup.com`, not that a person read them. What we do about it on one site: the sign-in page signs a
  value no server answer can turn into an approval (the attack needs a changed page, not just a changed answer), and every approval
  and every change of the approver list is announced to all approvers, the signer included; these notices come from the same
  server, so they catch misuse around it, not the server itself. If you need more than that, add a rule our server cannot satisfy:
  put the publish job in a GitHub environment with required reviewers. ([SPEC 4.3](https://witness.sipkigroup.com/dl/spec/release/SPEC.md), "One origin".)

  The verifier has a pin for this, `--signing-origin`: with it, the approval and every change of the approver list after your
  `trust-head` must have been signed on a page of the origin you name, else `RESULT: INVALID RELEASE_ORIGIN`. Neither this step nor
  the example publish job passes it, and today it would not help: sign-in and approval are both on `https://witness.sipkigroup.com`,
  so pinning that origin does not tell the two apart (THREAT-MODEL.md row T9 stays *Open*). It is there for a separate signing page
  on another name, which does not exist. If you want the pin anyway, add `--signing-origin=https://witness.sipkigroup.com` to the
  `deus-witness-verify-release` line of your publish job: a receipt signed on any other origin then stops the publish.
- **Not what happens after the step.** The publish step must upload the same paths, right after the step in the same job (the
  GitHub Releases example) or after checking the receipt again in a job of its own (the PyPI example); the moment between the last
  check and the upload stays open.
- **Not single use across runs.** The step keeps no list of used approvals. A re-run of a later job (for example `publish`) can reuse
  the receipt of the earlier `approve` job for the same files, version and destination, inside its window (at most 24 h).
- **Not the runner.** The receipt names repository, ref and commit, not the machine (see [Runners](#runners)).
- **Not time, without a time-stamp authority you trust.** Expiry is checked by whoever consumes the receipt. The hosted server
  `witness.sipkigroup.com` asks no time-stamp authority today (it runs with `DW_RELEASE_TSA=off`), so its receipts carry no
  time-stamp. For you that means: `tsa-roots` and `--time-from-token` have nothing to check; a later audit checks the window against
  a time somebody names (`--at`, e.g. the upload time the registry shows); and if a key is revoked later, a verifier that is given
  the revoking list refuses every receipt that key signed, the honest ones from before the revocation included.
- **Not that an approver still belongs to your GitHub organization.** The server does not know your GitHub organization. Someone
  removed there, but still a member of your team in Deus Witness with a passkey on the approvers list, can still approve, and the
  receipt is valid. Remove them from the team in Deus Witness too: from then on the server refuses their decisions, withdraws an
  approval of theirs that no run has collected yet, and proposes a new version of the list with their key revoked. Sign that version
  (or the account owner presses **Remove…** next to the approver on `/approvers.html`, shown when the list has two or more): with
  it, a verifier that is given the list refuses their key too.
- **Not that someone other than the person who started the run approved.** The server does not link a GitHub account to a
  passkey, so the person who pushed the tag can approve their own release; a maintainer working alone needs exactly that. For a
  second pair of eyes, let other people than the approvers push `v*` tags (a tag ruleset), or add an `environment:` with required
  reviewers to the job that publishes.

The full list is section 7 of the [specification](https://witness.sipkigroup.com/dl/spec/release/SPEC.md) (format
`dw-release-approval-2`, receipt `dw-release-receipt-2`).

Who you end up trusting for what, what a compromised server, a stolen phone or a stolen GitHub account can do, and what is still
open: [THREAT-MODEL.md](THREAT-MODEL.md). To report a vulnerability: [SECURITY.md](SECURITY.md).

## Tested so far

All on github.com, in private repositories, against the hosted server witness.sipkigroup.com, with the verifier installed from the
action's hashed lock (`requirements-verify.txt`). The approver was an automated browser with a virtual passkey, using the pages a
person uses (sign-up, `/approvers.html`, the Dashboard, the release page); not yet a real phone, and not yet a person who is not
one of us. Most runs below used our test workflow (started by hand, `workflow_dispatch`), not the file `/approvers.html` gives:
the same three jobs and the same check, but its `gh release create` named the repository with `--repo`. The file from the page
was first run on 23 December, and it did not release (the first bullet).

- **The workflow file of `/approvers.html` as copied** (23 December 2026, our newcomer walk: an automated reader given only this
  README, `ubuntu-latest`, v1.0.0 of the Action, deus-witness 0.2.127; only the build line replaced by `make dist`): first run refused with exit 4 as described; after the list was signed, approve and
  publish each said `RESULT: VALID`, but the publish job then failed: `gh release create` without `--repo` in a job with no
  checkout (`fatal: not a git repository`), **no release**. With `--repo "$GITHUB_REPOSITORY"` added (the file and the example now
  have it) the next tag made a GitHub Release with the files and the receipt, about 5.5 minutes from opening this README; a file
  changed in the publish job stopped it (`INVALID RELEASE_ARTIFACT_HASH`, no release).
- **From its published address**, with our test workflow (23 December 2026, server 0.2.225, deus-witness 0.2.127): the approve job named
  `sipkigroup/release-approval` by a full commit SHA and GitHub downloaded it (no copy of the action in the test repository), and the publish job installed the verifier from `requirements-verify.txt` of the same commit. At `5e3c2ff1655b6f2b19747db024017910ffb2854e`:
  `ubuntu-latest`, `macos-latest` and `windows-latest` each `RESULT: VALID` in approve and in publish and a GitHub Release made
  (by the test workflow's own `gh release create ... --repo`);
  a file changed after the approval stopped the publish job on all three (`INVALID RELEASE_ARTIFACT_HASH`); Deny on ubuntu: no
  receipt, publish skipped, no release. At v1.0.0 (`752a3cdb086766254afb1d7a4810657d50908b3a`, which differs from the commit above
  only in README.md, SECURITY.md and THREAT-MODEL.md): approve on `ubuntu-latest`, `VALID`, the changed file refused. The release
  appeared on the Dashboard 12 to 28 seconds after the step started.
- **Approve, on GitHub-hosted runners**, earlier, from a copy of the action inside the test repository (23 December 2026,
  deus-witness 0.2.124 and 0.2.125): `ubuntu-latest`, `macos-latest` and `windows-latest`, each `RESULT: VALID` in the approve job and again in the publish job, and a GitHub Release made. The
  release appeared on the approver's Dashboard under **Releases waiting for you** 14 to 28 seconds after the step started
  (once 42 seconds, on a slow Windows runner).
- **A file changed after the approval**: the publish job's check said `RESULT: INVALID RELEASE_ARTIFACT_HASH`, the job failed, no
  release (on all three systems).
- **Denied** (ubuntu, macOS): the job failed 2 to 5 seconds after Deny, no receipt, the publish job did not run. **Nobody decided**
  (ttl 60, ubuntu, macOS): the job failed after about 60 seconds with `expired`, nothing published.
- **The limit of one repository**: a sixth request within the hour was refused (`429 RELEASE_RATE_REPO`, "the server asks to
  wait ... s"), the step failed with exit 2 and nothing was asked.
- **A first-time publisher's path, by this README** (23 December 2026, `ubuntu-latest`, client 0.2.126; the walker was
  handed the folder of the action and fixed the publish job by hand, the two places this README now answers): sign-up,
  **Connect GitHub Actions**, the workflow from the page; the first run stopped with exit 4 ("expected on the first run");
  **Repositories that asked**, **Use these numbers**, **Add me as an approver**, **Sign and save approver list**; the re-run
  appeared on the Dashboard in 25 seconds and was approved; `VALID` in approve and in publish, a GitHub Release made; about 5
  minutes in all. The same path with a file changed in the publish job: `INVALID RELEASE_ARTIFACT_HASH`, no release.
- **The receipt checked offline** by an auditor with deus-witness from PyPI: `VALID`; and `INVALID` with a changed file,
  another nonce, a reused request id, another repository id and another approver key, each with its own reason; `NOT PROVEN`
  without an anchor.

Not run yet: a publish to PyPI, a publish to registry.npmjs.org, and a time-stamp authority (`tsa-roots`). npm was run once on
GitHub Packages (npm.pkg.github.com, a private package) and ghcr once, for a private package
(the table in [Works with](#works-with-goreleaser-semantic-release-changesets-release-please-ghcr)). Denied and expired on `windows-latest`
were not run (the same code waits there).

## Questions / Stuck?

- **Help**: https://witness.sipkigroup.com/help
- **Support bot** in Telegram: https://t.me/DeusWitnessBot
- **Open an issue** in this repository: [New issue](https://github.com/sipkigroup/release-approval/issues/new/choose), with the
  templates *Question* and *Bug*. Paste the step's log lines and the request id (`ra_...`) if there is one; never paste a secret.
- **Email**: support@sipkigroup.com.

## Reporting a vulnerability

See [SECURITY.md](SECURITY.md). Please do not open a public issue for a vulnerability.

## License

Apache-2.0, see [LICENSE](LICENSE) and [NOTICE](NOTICE). Deus Witness is a trademark of Sipki LLC.
