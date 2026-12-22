# Deus Witness release approval (GitHub Action)

**A person approves the exact files before your workflow publishes them. You keep a signed receipt.**

Your release workflow stops before it publishes. A person on your approver list opens a link, sees the exact files (SHA-256 and
size), version, repository, commit and destination, and approves or denies with a passkey (Touch ID / Face ID). Only after an
approval does the step get a signed receipt, check it against the same files, keep it as a build artifact and let the publish
step run. Anything else (denied, no answer in time, a receipt that does not match the files) fails the step, so nothing is published.

No secrets to create: GitHub itself tells Witness which repository, ref and commit is asking (an OIDC token, see
[Inputs](#inputs)). Destinations: `pypi:`, `github-releases:`, `ghcr:`, `npm:`. Run end to end so far with `github-releases:` (see
[Tested so far](#tested-so-far)).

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
- **Open format.** The receipt format, the verification rules and 58 test vectors are published on our site: the
  [specification](https://witness.sipkigroup.com/dl/spec/release/SPEC.md) and the
  [vectors (zip)](https://witness.sipkigroup.com/dl/spec/release/release-vectors.zip); the verifier is Apache-2.0.

Publishing to npm or PyPI, or using a manual approval job in another CI? npm's staged publishing, PyPI and GitLab's deployment
approvals are compared, with quotes from their documentation, on [the comparison page](https://witness.sipkigroup.com/compare/release-approval.html).

## Cost, who you trust, and if our server is down

- **Cost.** Free for individuals and teams up to 10, no card ([pricing](https://witness.sipkigroup.com/#licence)). Current limit:
  20 release requests an hour for one workflow connection.
- **What our server gets.** For each file its name, size and SHA-256; the version and the destination; and what GitHub's OIDC token
  says about the run (repository, ref, commit, who started it). The step never uploads the files themselves.
- **What you trust it for.** It serves the approval page on which the person reads the release, and it hands out the receipt. It
  cannot approve for you: the step checks, on the runner, that the receipt carries a passkey signature of an approver you pinned
  (`owner-kid` / `trust-head`) over this run's files and nonce.
- **If it cannot be reached.** The step fails (exit 2) and the publish step does not run. We promise no uptime. To publish anyway
  you take the step out of the workflow yourself.
- **If it is gone for good.** Receipts you already hold keep checking: the check is offline and the verifier is Apache-2.0. New
  approvals need a running server.

## Quick start

**1. Make your list of approvers.** Sign in to [witness.sipkigroup.com](https://witness.sipkigroup.com) with a passkey (new
account: `/signup.html`) and open [`/approvers.html`](https://witness.sipkigroup.com/approvers.html).
- *1. You*: press **Connect GitHub Actions** (no key needed). The connection is the identity your workflow signs in as; its id (*Workflow ID*)
  looks like `ag_...`, and the workflow on this page already names it.
- *2. Repository*: the list is tied to the repository's two numbers (repository id and owner id), not to its name, so a renamed or
  re-created repository gets no approvals. Easiest: put the workflow in first (step 2) and push a tag once. That run is refused
  (no list yet), and the repository appears on this page under **Repositories that asked** with the two numbers from GitHub's
  signed token; check that the name is yours and press **Use these numbers**. (Or type `OWNER/REPO` and the two numbers yourself.)
- Press **Add me as an approver**, then **Sign and save approver list** and confirm with your passkey. Until a list is signed, every
  release request from this repository is refused.

**2. Copy the workflow.** Section 3 of the same page (*3. Your workflow*) shows the whole workflow file (or, under **Step only**, just
the step) with your `agent` and `owner-kid` (the public ID of your signing passkey, not a secret) already filled in. Type your files
and destination, press **Copy workflow file**, and save it as `.github/workflows/release.yml` (the step alone goes into the job that
publishes, right before the publish step). Once the action is published, the page fills in the full commit SHA of a release in its
`uses:` line ([how to check it](#pin-the-full-commit-sha)). Copy is off until the Action is published: until then select the text
on the page, copy this folder into your repository as `.github/actions/release-approval`, and in the approve job put
`- uses: actions/checkout@...` first and change the action's line to `uses: ./.github/actions/release-approval`. The job needs
`permissions:` with `id-token: write` and `contents: read` (a job-level `permissions:` block sets everything it does not name to
none, and `actions/checkout` needs `contents: read`).

**3. Release.** Push a tag (e.g. `v1.2.0`). Everyone on the approver list gets a phone notification (if turned on) and a message in the channels
set up (Telegram, Slack, e-mail), and the release is listed on their Dashboard under **Releases waiting for you**. The step also prints
the link in its log at once (`Approve or deny this release ...`); the job summary (**Release approval needed**) appears when the step ends. Open the link, check what is shown, press Approve and confirm with Touch ID / Face ID (Deny needs no passkey). The job
continues within seconds; the receipt is uploaded as the artifact `release-receipt`. The log and the job summary then list the
steps to check the receipt yourself.

> Where `uses:` points: this action will be published as `sipkigroup/release-approval` (this folder, with action.yml at its root),
> used by the full 40-character commit SHA of a release (see [Pin the full commit SHA](#pin-the-full-commit-sha)); not `@v1`: a tag
> can be moved. Until then, copy this folder into your repository as `.github/actions/release-approval` and use
> `uses: ./.github/actions/release-approval` after `actions/checkout`.
>
> The verifier: the step installs `deus-witness-verify-release` into a private venv from `requirements-verify.txt` of this action:
> deus-witness 0.2.122 and every package it pulls, by exact version and the SHA-256 of every file PyPI holds for it
> (`pip install --require-hashes --only-binary :all:`; the runner's `python3` must be 3.10 or newer). The job holds `id-token: write`, so nothing unpinned runs in it: a substituted
> or newer package is refused by its hash. The other way is `client:` = the path of a `deus-witness` wheel kept in your repository
> (installed as is; what it needs comes from the same hashed list). A requirement such as `deus-witness>=X` is refused.

> **PyPI Trusted Publishing: bind the publisher to the publish job's environment.** A PyPI trusted publisher for GitHub is the
> repository owner, the repository and the workflow file; the GitHub Actions environment is optional (PyPI docs, *Adding a trusted
> publisher*: "In addition, you may optionally provide the name of a GitHub Actions environment"; "Configuring an environment is
> optional, but strongly recommended"). Without it PyPI accepts an OIDC token from any job of that workflow file, and the `approve` job
> has `id-token: write`: its token would publish without the person's approval. In the publisher settings on PyPI set Environment
> name = `pypi` (the `environment:` of the publish job below), and give `id-token: write` to no other job of that workflow that does
> not need it.

## Full example (GitHub-hosted runners, PyPI)

Build, approve and publish in three jobs. The publish job runs only if `approve` succeeded, and checks the receipt again against the
files it is about to upload. Set two repository variables: `DW_AGENT` and `DW_OWNER_KID` (both from `/approvers.html`).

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
    steps:
      - uses: actions/download-artifact@v4     # a tag: pin its commit SHA (none verified by us yet)
        with:
          name: dist
          path: dist/
      - id: dw
        # the full commit SHA from the release page (not a tag); the comment names the release for people and Dependabot
        uses: sipkigroup/release-approval@<FULL-COMMIT-SHA>   # v1.0.0
        with:
          files: dist/*
          destination: pypi:YOUR-PACKAGE
          agent: ${{ vars.DW_AGENT }}
          owner-kid: ${{ vars.DW_OWNER_KID }}
          # client: ci/deus_witness-<version>-py3-none-any.whl   # optional: a wheel in your repository instead of the hashed list

  publish:
    needs: approve
    runs-on: ubuntu-latest
    environment: pypi
    permissions:
      id-token: write          # PyPI trusted publishing
    steps:
      - uses: actions/download-artifact@v4     # a tag: pin its commit SHA (none verified by us yet)
        with:
          name: dist
          path: dist/
      - uses: actions/download-artifact@v4     # a tag: pin its commit SHA (none verified by us yet)
        with:
          name: release-receipt
          path: release-receipt/
      - name: The Action's hashed lock of the verifier (its own repository, at the commit pinned above)
        uses: actions/checkout@v4     # a tag: pin its commit SHA (none verified by us yet; 22.12)
        with:
          repository: sipkigroup/release-approval
          ref: <FULL-COMMIT-SHA>      # the same full commit SHA as in the approve job
          path: dw-action     # must stay inside the workspace
          persist-credentials: false
      - name: The receipt still matches the files about to be uploaded
        env:
          RID: ${{ needs.approve.outputs.rid }}
          OWNER_KID: ${{ vars.DW_OWNER_KID }}
        run: |
          python3 -m venv "$RUNNER_TEMP/dw"                # PEP 668: the runner's system Python may refuse a global pip install
          # the verifier only from the Action's own hashed lock (deus-witness 0.2.122 and every package it pulls, by SHA-256); never an unpinned install in a job with id-token: write
          "$RUNNER_TEMP/dw/bin/pip" install --quiet --disable-pip-version-check --require-hashes --only-binary :all: -r "$GITHUB_WORKSPACE/dw-action/requirements-verify.txt"
          "$RUNNER_TEMP/dw/bin/deus-witness-verify-release" "release-receipt/$RID.dwr" --owner-kid="$OWNER_KID" \
            --repo="$GITHUB_REPOSITORY" --repo-id="$GITHUB_REPOSITORY_ID" --repo-owner-id="$GITHUB_REPOSITORY_OWNER_ID" \
            --ref="$GITHUB_REF" --sha="$GITHUB_SHA" --version="${GITHUB_REF_NAME#v}" --dest=pypi:YOUR-PACKAGE -- dist/*
      - uses: pypa/gh-action-pypi-publish@release/v1     # pin a commit SHA
```

## Pin the full commit SHA

Use this action by the full commit SHA of a release, never by a tag or a branch: whoever controls a repository can move a tag
(`v1`, even `v1.0.0`) to other code, a commit SHA cannot be moved. GitHub recommends the same ("Pin references to actions to a
commit SHA", docs.github.com, *Secure use reference*).

1. Once `sipkigroup/release-approval` is published, open its releases page on GitHub and pick a release, e.g. `v1.0.0`. (It is not
   published yet; until then use the local copy described in [Quick start](#quick-start).)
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

## How the person approves

1. The step hashes the files, gets a GitHub OIDC token for `<server>/agents/<agent>`, and sends the request with a fresh random
   `nonce` (16 bytes). The server takes repository, ref and commit from the token only.
2. The job summary shows **Approve or deny ra_...** (a link to `<server>/release/<rid>`), the version, destination and every file
   with its SHA-256 and size, and the time after which nothing is published.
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
| `tsa-roots` | no | `""` | Root certificate file(s) of time-stamp authorities you trust (PEM/DER). With them the RFC 3161 time-stamp in the receipt decides whether an approval came before a key was revoked. The default client has what it needs (the `verify` extra is in the hashed list). |
| `receipt-dir` | no | `release-receipt` | Where the verified receipt is written. |
| `artifact-name` | no | `release-receipt` | Name of the uploaded artifact. |
| `client` | no | `""` | Where `deus-witness-verify-release` comes from, into a private venv of the job. Empty: `requirements-verify.txt` of this action (deus-witness 0.2.122, every file by SHA-256). Or the path of a `.whl` in your repository. A requirement string is refused. Skipped if the command is already on `PATH`. |
| `audience` | no | `""` | The server's origin as the OIDC audience names it, when it is not `server`. |
| `allow-http` | no | `false` | `true` only for a local test server over `http://`. Read from this input only, never from the job's environment. |
| `wait` | no | `0` | Wait for a decision at most this long, seconds (0 = the ttl). |
| `poll-interval` | no | `5` | Seconds between two questions to the server while waiting. |

`owner-kid` and `trust-head` are the *anchor*: who you accept as approver. Take them from `/approvers.html` once, keep them in the
workflow or in repository variables, never from a receipt or from the server at release time.

## Outputs

| Output | Value |
|---|---|
| `rid` | The release request id, `ra_` + 16 characters. |
| `status` | `approved`, `denied`, `expired`, `used` (already taken by another run) or `deadline` (no decision within `ttl`). |
| `receipt` | Path of the verified receipt, `<receipt-dir>/<rid>.dwr` (CBOR, format `dw-release-receipt-2`). Set only on success. |
| `nonce` | This run's nonce (32 hex). Not a secret: it is signed into the receipt. |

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

## When it is not approved

The step fails (exit 1) and the job stops; the publish step after it does not run. The job summary says why:

- `denied`: the person pressed Deny;
- `expired` or `deadline`: nobody decided within `ttl`;
- `used`: another run already took this approval;
- the receipt does not verify, or a file changed or was added while it was checked (`FILES_CHANGED`).

In every one of these cases no receipt is written and no artifact is uploaded. A network or server error fails the step too (exit 2).
To try again, re-run the job: it makes a new request.

## Checking a receipt later (auditors)

The simplest way: after you press Approve, the release page shows the whole command, with the anchor (the approver list your passkey
signed into the approval) already in place, and the install line. The job log and summary say the same steps in words.

Install `deus-witness` (the release that contains `deus-witness-verify-release`) and download the `release-receipt` artifact and the
files that were actually published. The command is the `check` value in `<rid>.json` (also in the job log), for example:

```bash
deus-witness-verify-release ra_XXXXXXXXXXXXXXXX.dwr --owner-kid=<kid> \
  --nonce=<nonce> --repo=OWNER/REPO --repo-id=<id> --repo-owner-id=<id> \
  --ref=refs/tags/v1.2.0 --sha=<commit> --version=1.2.0 --dest=pypi:YOUR-PACKAGE -- your_package-1.2.0.tar.gz your_package-1.2.0-py3-none-any.whl
```

Replace the anchor placeholder (`--trust-head=<hash>|--owner-kid=<kid>`) with the value you pinned yourself; do not take it from
`<rid>.json`. The check runs offline. The last line is `RESULT: VALID` (exit 0), `RESULT: INVALID <reason>` (exit 1) or
`RESULT: NOT PROVEN` (exit 3: no anchor given, so who signed is not established). Facts you leave out are printed as "not compared".
Add `--seen-rid=<rid>` for every receipt you have already accepted to refuse reuse, and `--at=<unix time>` to check at the time of
the publish rather than now.

## What the step checks

- The receipt against the same files, the run's repository name, repository id and owner id, ref, commit, version, destination,
  nonce, your anchor (`owner-kid` and/or `trust-head`) and, if given, `tsa-roots`.
- The nonce: the approval must carry the one this run sent, so a server cannot hand back an earlier approval to this run.
- The files once more after the check, by the same patterns: a file changed or added meanwhile is refused.
- Everything from the server (rid, link, texts) is checked or escaped before it reaches a file name, an output or the log. The poll
  token is masked in the log and never written.

## Runners

Use a GitHub-hosted runner for the jobs that approve and publish. A self-hosted runner, and whoever controls the machine, can replace
the files after the approval (before or during the upload); the receipt still names the approved hashes, so the swap is caught only
by someone who checks the receipt against the files actually published. The approval page looks the same for both kinds of runner.
If the job must run self-hosted: only on a private repository, ephemeral (one job, then removed), and check the published files
against the receipt afterwards.

## What it does not prove

- **It is not a gate.** Whoever can edit the workflow can delete this step, or change `owner-kid`/`trust-head`. No registry we know of
  demands the receipt. Keep the workflow file and the anchor variables under review (branch protection, required reviews).
- **Not that the files were built from the commit.** That is build provenance (SLSA, artifact attestations); this is a complement.
- **Not that the files are safe**, or that the person read and understood them. The passkey device shows nothing; the person trusts the
  approval page. Look-alike names in ASCII (`rn`/`m`, `l`/`1`/`I`) and a version that differs from the tag are for the person to read.
- **Not what happens after the step.** The publish step must upload the same paths and should check the receipt again right before
  uploading (the example does); the moment between that check and the upload stays open.
- **Not single use across runs.** The step keeps no list of used approvals. A re-run of a later job (for example `publish`) can reuse
  the receipt of the earlier `approve` job for the same files, version and destination, inside its window (at most 24 h).
- **Not the runner.** The receipt names repository, ref and commit, not the machine (see [Runners](#runners)).
- **Not time, without a time-stamp authority you trust.** Expiry is checked by whoever consumes the receipt.
- **Not that an approver still belongs to your team.** Someone removed from your GitHub organization, whose passkey is still on the
  approvers list, can still approve, and the receipt is valid. The key must be revoked in the list: on `/approvers.html` the
  account owner presses **Remove…** next to that approver (shown when the list has two or more) and the new version of the list is
  signed with a passkey. Until that is done, a person who leaves keeps the power to approve.

The full list is section 7 of the [specification](https://witness.sipkigroup.com/dl/spec/release/SPEC.md) (format
`dw-release-approval-2`, receipt `dw-release-receipt-2`).

## Tested so far

On 22 December 2026, on github.com, GitHub-hosted runners (`ubuntu-latest`), the hosted server witness.sipkigroup.com, the
verifier installed from PyPI (deus-witness 0.2.122), a private repository:

- approved: the receipt was checked `RESULT: VALID` 2 seconds after the decision, the publish job checked it
  again and published two files and the receipt to a GitHub Release;
- denied: the job failed 4 seconds after the decision, nothing was published, no receipt artifact;
- nobody decided (ttl 900): the job failed after the ttl, nothing was published;
- the receipt checked offline: `VALID`, and `INVALID` with a changed file, another nonce, a reused request id, another
  repository id and another approver key, each with its own reason.

The approver in these runs was an automated browser with a virtual passkey. The action ran from a copy inside the test
repository (`uses: ./...`), not yet by the address `sipkigroup/release-approval@<FULL-COMMIT-SHA>`. The approver took the link
from a helper step of the test workflow: while the step waited, GitHub's API showed the link nowhere (the Dashboard listing
came later and has not run on the hosted server yet). Earlier the same day the same flow ran on a self-hosted runner against a
local server. Not run yet: a publish to PyPI, npm or ghcr, and a time-stamp authority (`tsa-roots`). In these runs the step
installed the verifier by name from PyPI; its install from the hashed lock (`requirements-verify.txt`), added the same evening, has
not run on GitHub yet.

## Reporting a vulnerability

See [SECURITY.md](SECURITY.md). Please do not open a public issue for a vulnerability.

## License

Apache-2.0, see [LICENSE](LICENSE) and [NOTICE](NOTICE). Deus Witness is a trademark of Sipki LLC.
