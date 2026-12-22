# Security policy

## Reporting a vulnerability

Email **support@sipkigroup.com** with the subject `SECURITY release-approval`. Please do not open a public issue for a vulnerability.
We read this mailbox every day; we aim to acknowledge within 3 business days and to give you a first assessment within 10.
The same contact is published at `https://witness.sipkigroup.com/.well-known/security.txt`.

Include: the release (tag and commit SHA) you used, what an attacker gains, steps or a proof of concept. Encrypted mail is not set up
yet; if you need it, ask for a channel in your first message (without details).

## Scope

In scope: this action (`action.yml`, `release_approval.py`): a way to make the step succeed without a person's approval of exactly
these files, to make it accept a receipt for other files, another repository, ref, commit, version, destination or nonce, to inject
a command or a workflow command through an input, a file name or a server answer, or to leak the poll token.
The approval server and the receipt verifier (`deus-witness-verify-release`, Python package `deus-witness`) are covered by the same
contact; please do not test the hosted service at witness.sipkigroup.com at volume.
Out of scope: what the README lists under "What it does not prove" (for example someone who can edit your workflow removing this
step, or a self-hosted runner whose owner swaps files), social engineering, denial of service by volume.

## Supported versions

Only the latest release gets fixes. Pin by full commit SHA (see README) and upgrade by reading the release notes.

## Our commitments

Coordinated disclosure: we fix, release, then publish an advisory crediting you (if you want), normally within 90 days of your report.
We do not run a paid bounty program at this time. We will not take legal action against good-faith research that follows this policy.
