# Threat model: Deus Witness release approval

Written 22 December 2026 against the Deus Witness source tree at commit `00de6fa5` (the tree of client 0.2.124). Formats: `dw-release-approval-2`,
`dw-release-authorizers-2`, `dw-release-receipt-2`. To report a vulnerability see [SECURITY.md](SECURITY.md).

Read this before you rely on the step. It says what an approval receipt proves, what it does not, who you end up trusting for what,
and what is still open. Where a defence is weaker than it sounds, the last column of the table says so.

## 1. Status

- **First public release.** The Action is the repository `sipkigroup/release-approval` on GitHub. The verifier
  `deus-witness-verify-release` is in the `deus-witness` package on PyPI since 0.2.122; this text describes 0.2.124. The
  specification is a draft (revision 2.1), open for comment.
- **What has run.** On 22 and 23 December 2026, on github.com with real OIDC tokens and private repositories, against the hosted
  server, the verifier installed from the hashed list: approvals on `ubuntu-latest`, `macos-latest` and `windows-latest` (checked
  in the approve and the publish job, a GitHub Release made; a file changed after the approval refused, nothing published), denied
  and nobody decided (ubuntu, macOS), the limit of one repository, and a first-time publisher's path by the README (the first run
  ends with code 4). In every run the approver was an automated browser with a virtual passkey, and the step ran from a copy in the
  test repository. Not yet: a real phone as the approver, a person who is not one of us, a live time-stamp authority, an upload to
  PyPI or to registry.npmjs.org (README, *Tested so far*). ghcr and npm on GitHub Packages (npm.pkg.github.com) were each run
  once, with a private package (README, *Works with*).
- **The hosted server stamps no time.** `witness.sipkigroup.com` runs with `DW_RELEASE_TSA=off`: it asks no time-stamp authority,
  and its receipts carry no RFC 3161 token. Every sentence below about a time-stamp describes what the format and the verifier can
  do and what a server with the default setting does, not what receipts of the hosted service hold today (rows T17, 8.2).
- **No outside review.** Every attack below was run by us (three red-team rounds and one server review, December 2026). Nobody
  outside the project has audited the format, the verifiers or the server.
- **Evidence you cannot see.** The table cites files of our source tree. The specification, the vectors, the verifier and this Action
  are open (Apache-2.0); the server and its tests are not public today. A row whose only evidence is under `server/` is our word
  until that changes. A test checks that every cited file and test exists (`server/tests/test_r0681_security.py`); it does not
  check that the tests are good.
- **Fixed in this release.** The findings of our own attack rounds that were open in the first text of this document are fixed in
  this tree; section 9 lists them, so that a reader of the earlier text sees what moved. A fix is in force for you only when you use
  the Action at a commit that contains it and the hosted server runs this release.

## 2. The system in six lines

1. A step in your release workflow hashes the files and asks GitHub for an OIDC token whose audience is `<server>/agents/<agent>`.
2. It sends our server the token, the file names, sizes and SHA-256, the version, the destination and a fresh 16-byte nonce. The
   files themselves are never sent.
3. The server checks the token against GitHub's keys, takes repository, ids, ref and commit from the token only, builds the payload
   and tells the people on your approver list.
4. A person opens the approval page, reads the release and confirms with a passkey (user verification required). The passkey signs
   the payload. Deny needs no passkey.
5. The step takes the receipt once and has it checked on the runner by an offline verifier: against the same files, the facts of
   this run, its nonce, and the *anchor* you pinned in the workflow (`owner-kid` and/or `trust-head`).
6. Only then does the step succeed. The receipt is kept as a build artifact; anyone can check it later without our server.

## 3. What is protected

| Asset | Why it matters |
|---|---|
| The decision "these bytes may be published as this version to this destination" | The whole point: it should take a person with a listed passkey, not just whoever can start a workflow. |
| The approver list (signed chain of versions) and its threshold | Whoever controls it decides who can approve. |
| The anchor in your workflow (`owner-kid`, `trust-head`) | It is what makes a receipt mean "one of *my* people". Without it a receipt proves nothing. |
| Passkey private keys | Stay in the authenticator or its sync provider. We never hold them. |
| The receipt | Evidence for a later audit. Integrity matters; it is not secret. |
| Poll token of a request | The right to take the receipt of one request. Secret for the life of the request (at most 24 h). |
| GitHub OIDC token | Proves which repository, ref and commit asks. Short-lived, audience-bound, single use at our server. |
| Metadata held by our server | File names, sizes, hashes, version, destination, repository name and ids, ref, commit, who started the run, the runner type, team members' names and notification channels. Confidential for private projects. |

Not an asset here: the files' contents (we never receive them) and your registry credentials (the step never touches them).

## 4. Who attacks

| | Adversary | What they start with |
|---|---|---|
| A | A compromised or dishonest Deus Witness server (or its operator, host, TLS endpoint) | Everything the server stores and serves, including the approval page's scripts. |
| B | A current or former team member | A session; possibly a passkey that is or was on the list. |
| C | Code in your workflow or on your runner; a compromised dependency of the job | Whatever the job can do, including asking for OIDC tokens when the job has `id-token: write`. |
| D | An outsider with their own Deus Witness account | Public values: your agent id, `owner-kid`, repository ids. |
| E | Someone who gets an approval link or a notification | The link. |
| F | Someone who takes over a maintainer's GitHub account | Write or admin rights on the repository. |
| G | Someone who holds an approver's phone or synced passkey account | The device, with or without its unlock secret. |
| H | A compromise of what the step installs (our PyPI package, its dependencies, the Action repository) | Code execution inside the approve job. |

## 5. Trust boundaries

**GitHub (OIDC issuer).** The server accepts a token only if it is RS256, signed by a key in GitHub's published key set, with issuer
`https://token.actions.githubusercontent.com`, the exact audience of your agent, valid in time, and not seen before
(`server/app/gh_oidc.py`). Repository name, `repository_id`, `repository_owner_id`, `ref` and `sha` come from the token only. You
trust GitHub completely for these facts: if GitHub's signing keys or its claims are wrong, so is every approval request. The token
names the repository, not the workflow file, the job or the person's intent: any job in the repository that has `id-token: write`
can ask. We do not check `workflow_ref`, `environment` or `ref_protected`. The event is checked: a request is taken
only from a run started by `push`, `workflow_dispatch`, `release` or `schedule`: events nobody without write access can cause (a
scheduled run is started by GitHub from the workflow file of the default branch; nobody initiates it, so read such a request with
the same care). `merge_group`, `repository_dispatch` and any other event are refused. A run started by
`pull_request_target`, `issue_comment`, `issues`, `fork`, `watch` or `workflow_run` carries the same repository, default branch
and commit in its token, and anyone can start one: it is refused (403 `RELEASE_EVENT`), nobody is asked and no limit is spent.

**Our server.** Trusted to be available, to show the person the truth, to notify, and to keep metadata private. Not trusted to
approve: a receipt needs a passkey signature under the anchor you pinned, and the runner checks that itself. Not trusted to manage
the approver list: every list version after your anchor must be signed by the members of the version before it. Section 8.1 lists
what a compromised server can still do. It is more than nothing.

**The approval page and the browser.** The passkey signs bytes; the person sees a web page that our server serves. This is the
weakest boundary in the design. The authenticator displays nothing about the release. The page's scripts rebuild what is shown from
the bytes to be signed and refuse anything outside printable ASCII, and the server sends a content security policy that allows
scripts from its own origin only; neither helps if the server itself serves a different script.

**The passkey device and its sync provider.** We require user presence and user verification on every signature and check both
flags, the relying party and the origin in the verifier. That the device really verified the user is the device's claim. Attestation
is "none": we cannot tell a hardware-bound key from one synced through a cloud account, and a synced passkey is as safe as that
account. One passkey may serve sign-in and signing.

**The anchor.** `owner-kid` or `trust-head` must reach your workflow out of band. In practice you copy it from `/approvers.html`,
which our server serves: trust on first use. A server that lies at that moment gets you to pin the wrong key (section 8.1).

**The runner.** The receipt names repository, ref and commit, not the machine. A self-hosted runner, and whoever controls it, can
swap files after the check. The step runs as ordinary job code: any other step of the same job can read what it reads.
An earlier step of the same job can do more than read: what it writes to the job's environment (`BASH_ENV`, `LD_PRELOAD`, `PATH`,
`PIP_REQUIREMENT`, `PIP_CONFIG_FILE`) reaches this step, and the first of these runs a file of its choice before any line of the
step. The step starts every Python with `-I` and hands the verifier no `PYTHON*` variable, so that an honest `PYTHONPATH` of the job
or a file in the workspace (`pip.py`, `shlex.py`) is not loaded in place of the hashed packages; that does not stop a hostile earlier
step. Give the Action a job of its own, as the README's workflow does, and unpack build artifacts into a folder, not the workspace root.

**The verifier and its supply chain.** The check on the runner is only as good as the program that runs it. The step installs
`deus-witness` and everything it pulls only from the Action's own list of exact versions and SHA-256 hashes; what that still
leaves is in row T14.

**The time-stamp authority.** The server software asks one for every approval by default (the operator can switch that off; the
hosted server has it off today, section 1); a token counts only if you give the verifier its root certificates. Then you trust that authority for time; its certificates are not checked for revocation. Without it nothing here
proves when anything was signed.

**The package registry.** PyPI, npm, GHCR and GitHub Releases do not know about receipts and do not demand them. Nothing on the
registry side enforces an approval.

## 6. What a receipt proves, and what it does not

Proven to anyone who holds the receipt, the files and an anchor they obtained themselves:

- a passkey listed in the approver list signed exactly this payload, with user verification, on the named relying party and origin;
- the payload names these files (name, SHA-256, size), this version, this repository (name and both numeric ids), this ref and
  commit, this destination, this time window and this request (rid, nonce);
- every list version after the anchor was signed by at least the threshold of the members of the version before it;
- with a time-stamp token and a time-stamp authority the verifier trusts: the record existed at the token's time;
- any change to any of the above after signing is detected.

Not proven. Each of these is a real limit, not a formality (specification section 7 has the full list of 19):

1. **It is not a gate.** Whoever can edit the workflow can delete the step or change the anchor. A missing receipt stops nothing
   unless a rule outside the workflow demands it.
2. **Not that the person read or understood it.** The person trusts the page. Hashes are opaque to a human; what a person can
   really judge is "did I expect a release of this version, from this commit, now".
3. **Not that the files are safe.** A person can approve malware.
4. **Not that the files were built from the commit.** That is build provenance; this complements it.
5. **Not that anything was published, or published once.** The receipt is permission, not a registry's acknowledgement.
6. **Not two-person control.** One approval from any one person on the list is enough for a release. The list's threshold governs
   changes of the list only.
7. **Not time**, without a time-stamp authority you trust. The window (`nbf`, `exp`) is written by our server.
8. **Not who signed**, without an anchor. A receipt carries its own list; anyone can make a self-consistent one. The verifier then
   says `NOT PROVEN`, never `VALID`.
9. **Not that the list you see is the latest or the only one.** A verifier applies only the revocations of the versions it was
   given. A member key can sign a second, different next version; the format cannot tell the branches apart.
10. **Not the runner, and not the files after the check.**
11. **Not that an approver still belongs to your team.** Removing someone from your GitHub organization changes nothing here; their
    key must be revoked in the list.

## 7. Threats

Status: **Protected** = defended in this tree, evidence cited. **Partly** = defended in part; read the last column.
**Open** = not defended, or defended only against a weaker attacker than the row names. Paths are
relative to the source tree; `file::name` is a test in that file; `nNN` / `pNN` are vectors in `contract/vectors/release/`; "SPEC"
is `contract/release/SPEC.md`; the vectors of the signing address (SPEC 4.3) are in `contract/vectors/release-origin/`.

| # | Threat (who) | Defence | Status | Evidence | What remains |
|---|---|---|---|---|---|
| T1 | A file is swapped, added or dropped between approval and the step's check (C) | The verifier compares every file's SHA-256 and size and requires the same set; the step hashes the files again after the verifier read them | Protected | SPEC 6 step 6; `contract/vectors/release/n01-file-substituted.json`, `contract/vectors/release/n14-extra-artifact.json`, `contract/vectors/release/n15-missing-artifact.json`; `server/tests/test_release_action.py::test_action_file_replaced_between_hash_and_check`; `server/tests/test_release_ataka.py::test_a5_file_added_while_the_receipt_is_checked` | Up to the end of the step only. See T2. |
| T2 | A file is swapped after the step ended, before or during the upload (C, self-hosted runner) | None in the step. The GitHub Releases example uploads in the next step of the same job (no code of yours runs there); the PyPI example's publish job checks the receipt again right before uploading | Open | SPEC 7 items 14, 17; `examples/release-approval/publish.yml` | The moment between the last check and the upload is always open. On a self-hosted runner the machine's owner can swap freely. Caught only by someone who later checks the published files against the receipt. |
| T3 | An approval is used for another version, destination, repository, commit or ref (A, C) | All are in the signed payload and compared exactly; repositories by numeric id, so a re-created or renamed repository does not inherit approvals | Protected | SPEC 6 step 6; `contract/vectors/release/n03-version-substituted.json`, `contract/vectors/release/n11-foreign-repository-same-name.json`, `contract/vectors/release/n13-repository-renamed.json`, `contract/vectors/release/n17-other-commit.json`; `contract/release/test_release_approval.py::test_every_expected_fact_matters`; `server/tests/test_release_ataka.py::test_a7_repository_ids_compared` | A later checker without the OIDC token takes the ids from wherever they find them (SPEC 7 item 12). |
| T4 | The same approval is used twice, or an earlier approval of the identical release is handed to a new run (A, C) | The server gives a receipt out once per request; the step sends its own nonce and refuses a receipt with another; a consumer that keeps a list of seen request ids refuses a repeat | Partly | `server/tests/test_release_ataka.py::test_a6_server_hands_back_an_earlier_approval`, `server/tests/test_release_ataka.py::test_b11_decide_and_claim_races`; `server/tests/test_release_request.py::test_release_rid_replay_refused`; `contract/vectors/release/n06-rid-replayed.json` | The step keeps no list of used receipts. A re-run of a later job can reuse the receipt for the same files, version and destination inside its window (at most 24 h). "Once" at the server is our server's word. |
| T5 | An approval is forged by someone with no listed passkey: our server, an outsider who registers your repository ids in their own account (A, D) | The runner verifies the signature against the anchor you pinned; another signer or another list is refused; with no anchor the result is `NOT PROVEN` and the step refuses to start | Protected | `contract/vectors/release/n09-key-not-in-registry.json`, `contract/vectors/release/n19-signature-corrupted.json`, `contract/vectors/release/n31-registry-not-trusted.json`; `server/tests/test_release_ataka.py::test_b7_same_repo_in_another_account`; `server/tests/test_release_action.py::test_action_another_owner_kid_refused`, `server/tests/test_release_action.py::test_action_without_any_anchor_refused` | Only as good as the anchor (T6) and the verifier that runs (T14). |
| T6 | You pin the wrong anchor because the page you copied it from lied (A) | None. The page tells you to keep the value outside our server once you have it | Open | SPEC 7 item 8; `server/app/release.py` | Trust on first use. There is no independent way today to read a passkey's thumbprint off the device. Compare the value on two devices and networks before pinning; re-check it whenever you change it. |
| T7 | Our server adds an approver, lowers the threshold, changes the relying party or drops a revocation (A) | Each list version is signed by the threshold of the members of the version before it; a version the server composes alone fails every verifier pinned earlier | Partly | SPEC 4.1; `contract/release/test_release_approval.py::test_threshold_rules`; `server/tests/test_release_registry_signed.py::test_server_cannot_add_an_approver`; `contract/release/test_release_approval.py::test_stated_limit_a_member_key_can_fork_after_an_old_anchor` | Holds for `trust-head`. With `owner-kid` alone the list is not what decides who signs. One member key at threshold 1 can issue a competing next version (fork); no transparency log exists. Nobody can be forced to show you the latest version. The server can still trick members into signing a version other than the one displayed (T9). |
| T8 | A signature made without user verification, on another site, or for another purpose is offered as a release approval (A, E) | The verifier requires user presence and verification, the relying-party hash and the origin; the message type is part of the challenge, so a list signature is not an approval and the reverse | Protected | `contract/vectors/release/n20-wrong-rp-id.json`, `contract/vectors/release/n21-no-user-verification.json`, `contract/vectors/release/n22-foreign-origin.json`, `contract/vectors/release/n25-wrong-typ.json`; `contract/release/test_release_approval.py::test_every_envelope_bit_matters` | "Verified" is the device's claim; attestation is none. This does not stop our own origin from asking for a signature under a false pretext (T9). |
| T9 | The approval page shows one release and has the passkey sign another; or any passkey prompt on our origin (even sign-in) is used to sign a payload of the server's choosing (A) | None against the server itself | Open | SPEC 4.3; SPEC 7 item 2; `web/js/release.js`; `web/js/webauthn.js`; `server/app/auth.py` | The signature would still have to match a real run's files, commit and nonce to pass the step, so the attacker also needs a run in your repository (C or F). With both, the human check is gone. Three things are built and none of them stops a server that also serves a changed page: sign-in signs a derived value, every approver is told of every approval, the verifier can be pinned to a signing address (8.7). We do not run a separate signing page (owner decision of 22 December 2026). |
| T10 | Text that reaches the approval page misleads the person: look-alike Unicode, direction overrides, oversized names, markup (C, F) | Names are limited to printable ASCII in the format and refused by the page otherwise; drawn in monospace as text; scripts only from the server's own origin | Partly | `web/test/r0676_release_ataka.test.mjs`; `web/js/release.js`; `server/app/main.py`; `server/tests/test_release_request.py::test_release_view_has_no_unsigned_run_id_or_actor` | ASCII look-alikes (`rn`/`m`, `l`/`1`/`I`, `O`/`0`), a file that does not belong in the package, and a version that differs from the tag are for the person to notice. |
| T11 | A forged, replayed or misdirected OIDC token starts a request (C, D) | RS256 only, GitHub's keys, exact issuer, the agent's own audience, time; one request per token, re-encodings of the same token included; unknown agent and wrong audience answer alike | Protected | `server/app/gh_oidc.py`; `server/tests/test_0286_run_context_oidc.py::test_0286_forged_tokens_refused`; `server/tests/test_release_request.py::test_release_wrong_oidc_audience_refused`; `server/tests/test_release_ataka.py::test_b1_oidc_token_respelled` | A genuine token from any job of your repository with `id-token: write` is accepted, from any branch or tag. The request only reaches a person; the person sees the ref and the commit. |
| T12 | A request arrives for a repository the account never listed (D, C) | Refused before anything is stored unless both numeric ids match a signed list of the account | Protected | `server/tests/test_release_request.py::test_release_foreign_repository_refused`; `contract/vectors/release/n12-foreign-owner.json` | Nobody proves they own a repository when they list its ids. That is harmless to you only because of T5: their receipts fail your anchor. |
| T13 | Text from our server or a file name writes into the CI log, the step outputs or a path (A, C) | The request id is pattern-checked before it becomes a path or an output; workflow-command characters are escaped; file names with control characters are refused before logging; option-like names stay files; the approval link shown must be `<server>/release/<rid>` of this request; no redirect is followed, so neither the poll token nor the OIDC request token leaves for another host; the signer named in the summary is read from the receipt; a version or a file name cannot write Markdown into the summary; `DW_*` variables set by an earlier step of the job do not switch on plain `http` | Protected | `server/tests/test_release_ataka.py::test_a1_rid_from_server_is_not_a_path_nor_an_output_line`, `server/tests/test_release_ataka.py::test_a2_server_text_cannot_start_a_workflow_command`, `server/tests/test_release_ataka.py::test_a3_file_name_with_line_break_refused_before_it_is_logged`, `server/tests/test_release_ataka.py::test_a4_option_like_file_name_stays_a_file`, `server/tests/test_r0680_ataka3_action.py::test_a3_4_the_link_of_another_host_is_not_shown`, `server/tests/test_r0680_ataka3_action.py::test_a3_5_a_redirect_does_not_carry_the_poll_token_away`, `server/tests/test_r0680_ataka3_action.py::test_a3_6_the_signer_named_is_the_one_in_the_receipt`, `server/tests/test_r0680_ataka3_action.py::test_a3_7_a_version_or_file_name_does_not_write_markdown_into_the_summary`, `server/tests/test_r0680_ataka3b.py::test_dw_env_of_the_job_does_not_switch_on_http` | Found and fixed by our own attack rounds only; nobody outside has tried (section 1). |
| T14 | What the step installs is compromised: our PyPI package, one of its dependencies, the Action repository (H) | The Action is used by full commit SHA; its one third-party step is pinned by SHA; the verifier and the six packages its checker needs (not the MCP proxy's: 7 packages in that job, not 36) are installed only from the Action's own list of exact versions and SHA-256 hashes, wheels only, and the checker is loaded once before anybody is asked; a requirement such as `deus-witness>=X` given as `client:` is refused | Partly | `action/release-approval/action.yml`; `action/release-approval/requirements-verify-min.txt` (blocks of `requirements-verify.txt`, `tools/verifier_lock.py`); `server/tests/test_r0686_zamok_proverschika.py`; `server/tests/test_release_action.py::test_action_third_party_steps_pinned_by_commit_sha`; `server/tests/test_r0680_ataka3b.py::test_a3_8_the_action_installs_the_verifier_from_the_lock_only`, `server/tests/test_r0680_ataka3b.py::test_a3_8_a_substituted_package_never_runs`, `server/tests/test_r0680_ataka3b.py::test_a3_8_a_requirement_string_as_client_is_refused` | The hashes pin what we chose on the day we wrote the list: a package that was already bad that day is installed faithfully. pip, the runner's Python and the Action's own repository are trusted as they are. A substituted package in that job could still print `RESULT: VALID` and mint OIDC tokens; the list makes the substitution fail to install, it does not sandbox what is installed. A wheel given through `client:` is taken as you give it. |
| T15 | A person who was removed from the team, or whose key was revoked, approves; or their earlier approval is collected afterwards (B) | The server refuses a decision from a removed person, from a key not in the list now in force, and from a revoked key; an approval not yet collected is withdrawn when the key is revoked or the person removed; the receipt is handed out by the claim only, never by the status poll; removing a passkey under Devices withdraws an approval that was not collected yet | Partly | `server/tests/test_release_team.py::test_1_removed_member_cannot_decide_a_release`; `server/tests/test_release_ataka.py::test_b4_dropped_approver_decides_pending_request`, `server/tests/test_release_ataka.py::test_b8_revoked_between_request_and_decide`, `server/tests/test_release_ataka.py::test_b2_claim_after_key_revoked`; `contract/vectors/release/n10-key-revoked.json`; `server/tests/test_r0680_bez_dorabotka.py::test_d1_poll_has_no_receipt_only_the_claim`, `server/tests/test_r0680_bez_release.py::test_r2_claim_after_the_holder_removed_the_passkey` | These are server rules. The format itself still accepts a key that was dropped but not revoked for list versions that named it: such a person can assemble a receipt without our server. A receipt collected before the revocation stays valid to a verifier that never sees the revoking version. With `owner-kid` alone, revoking in the list does not stop the key: change the pin. |
| T16 | The list cannot be changed any more: a threshold of two or more and one signer gone; or a single listed passkey that is lost (B, G) | The server refuses a threshold equal to the number of approvers when there are two or more; a threshold counts people, not passkeys: one person with two listed passkeys is one voice | Open | `server/tests/test_release_ataka.py::test_b13_stated_limit_a_removed_approver_freezes_a_threshold_two_list`; `server/tests/test_release_team.py::test_7_a_threshold_of_every_member_is_refused`; `server/tests/test_r0680_bez_release.py::test_r1_two_passkeys_of_one_person_are_one_voice` | A frozen list keeps naming the departed key to every offline verifier, for good. What a verifier can do by itself today is in SPEC 4.4 (SPEC 7 item 19): accept only the approver keys it names, or pin a new list it was handed directly, which stops the earlier receipts verifying under it. Repairing the list itself needs a format change (a recovery key or a different threshold rule). |
| T17 | An approval signed with a stolen key is back-dated before the revocation; or honest approvals die with a revocation (A, G) | Without a verified time-stamp a revoked key is rejected whenever it signed. With one, records stamped before the revocation survive and later ones do not. The server software asks a time-stamp authority for every approval by default and does not hand out an unstamped receipt unless the operator chose so; the hosted server's operator chose `off` (section 1). A later check can take the time from the token instead of a time somebody names (`--time-from-token`) | Partly | SPEC 4.2; `contract/vectors/release/n46-timestamp-not-before-revocation.json`, `contract/vectors/release/n48-timestamp-time-rewritten.json`; `contract/release/test_release_approval.py::test_no_edit_of_the_token_moves_its_time`; `server/tests/test_release_registry_signed.py::test_trusted_time_keeps_an_approval_made_before_the_revocation`; `server/tests/test_release_registry_signed.py::test_r0680_required_time_stamp_falls_back_and_never_downgrades_silently`; `contract/vectors/release/n52-timeliness-unproven-bound-at-expiry.json` | Only when you hold the authority's roots. With the operator's setting `optional` or `off` a receipt carries no token and the approval stands; every receipt of the hosted server is such a receipt today, so for it this row reduces to the first sentence of the defence: a revoked key is rejected whenever it signed. A token gives an upper bound on when the record existed, not the moment. The revocation time is what the members declare, not when the key was taken: what a thief signed and had stamped earlier is accepted. Never run against a live authority through the Action. |
| T18 | The approval link or a notification reaches the wrong person; a cross-site request decides (E) | Deciding needs a session of an active signing member of the account, the page's own origin, and for approval a listed passkey of that same person; a removed person's Telegram, Slack and e-mail channels no longer receive the account's messages | Protected | `server/tests/test_release_ataka.py::test_b9_link_in_wrong_hands`; `server/tests/test_release_request.py::test_release_decide_is_a_persons_act_not_the_agents`; `server/tests/test_release_notify.py::test_request_does_not_tell_a_person_who_left`; `server/tests/test_r0680_ataka3_notify.py::test_a3_1_channel_of_a_removed_person_hears_nothing_of_the_account` | The link itself is not secret and shows nothing without a session. |
| T19 | Approval fatigue: a flood of requests, or a twin request for the same version with other files next to the real one (C, F) | 20 requests an hour per workflow connection and 5 an hour per repository; the page shows ref and commit from the signed bytes and says how many requests wait for the same version; the Dashboard row of a waiting release says ref and commit | Partly | `server/tests/test_release_request.py::test_release_rate_per_agent_caps_and_does_not_spend_the_token`; `server/tests/test_r0680_ataka3b.py::test_a3_9_five_an_hour_per_repository`, `server/tests/test_r0680_ataka3b.py::test_a3_2_the_page_hears_of_twins_as_a_server_hint`; `server/tests/test_r0680_ataka3_notify.py::test_a3_2_twin_requests_differ_on_the_dashboard`; `server/app/release.py` | Two requests for one version still carry the same notification text; telling them apart means comparing the commit on the page. The count of twins is an unsigned hint of the server. Five requests an hour are still enough to tire one person. |
| T20 | Releases are blocked on purpose: anyone with a session of a signing member denies every request without a passkey (B, G) | None, by design: refusal is the safe direction and must not be harder than approval. The journal names who denied | Open | `server/tests/test_release_ataka.py::test_b12_deny_needs_no_passkey_and_is_named` | A stolen session can stop your releases until the session is ended. |
| T21 | The journal or the page names the wrong person: a member takes the owner's display name; an outsider's account makes yours name a stranger's key (B, D) | Names are shown only for people of the same account; equal-looking names inside an account are shown with the user id | Partly | `server/tests/test_release_ataka.py::test_b5_journal_same_display_name`, `server/tests/test_release_ataka.py::test_b6_journal_names_foreign_kid` | Look-alikes across alphabets are not caught. Names, labels and the whole journal are unsigned statements of our server; the proof of who signed is the key id in the receipt. |
| T22 | Guessing: which agent ids exist, a request's poll token; brute force from many addresses (D) | Unknown agent and bad token answer alike; an unknown request and a wrong poll token answer alike; the poll token is 32 random bytes, stored hashed, masked in the log; refused requests are limited per address; an IPv6 sender is counted as its /64 | Partly | `server/tests/test_release_request.py::test_release_frozen_agent_is_said_only_after_the_token`, `server/tests/test_release_request.py::test_release_rate_per_ip_counts_only_refused_tokens`; `server/app/release.py`; `server/tests/test_r0680_bez_limits.py::test_l4_refused_release_requests_from_one_ipv6_network` | A sender with many IPv4 addresses or many IPv6 networks is not limited. GitHub's hosted runners share addresses, and a refused first run of a repository that is not listed yet counts as a refusal, so the per-address limit can also hold up an honest first run for ten minutes. |
| T23 | The verifiers disagree, or a malformed input crashes one into saying yes | A reference verifier (Python) and a second one (Rust) are held to the same verdict on 89 vectors and a 1000-case generated corpus; garbage inputs return a code, never an exception. A third (Node.js) was written in a clean room from the specification text alone, without the code of the other two, and is held to the reference on every vector folder | Partly | `contract/release/test_release_approval.py::test_vectors`, `contract/release/test_release_approval.py::test_garbage_inputs_never_raise`; `contract/release/test_release_ataka.py::test_c2_fuzz_corpus_is_current`; `rust-proverka/tests/release_vectors.rs`, `rust-proverka/tests/release_fuzz.rs`; `contract/release/test_independent_node.py`; `contract/release/independent/README.md` | All three come from this project. The first two were written by the same team from the same text. The clean room of the third is our own arrangement: it was written by an AI coding model that this project ran, given only the specification, and nobody outside checked that it saw nothing else. So all three can share a misunderstanding of the text. The step runs the reference one only. No external audit. |
| T24 | Whoever can edit the workflow deletes the step, changes the anchor, or points `server` elsewhere (F, C) | None | Open | SPEC 7 item 5 | Nothing in this product stops or reports it; see section 8.5. |
| T25 | An approver approves something harmful, or without reading (B, anyone persuasive) | None | Open | SPEC 7 items 2, 3 | One person is enough (section 6 item 6). |

## 8. Scenarios

### 8.1 Our server is compromised

What the attacker **cannot** do with the server alone:

- publish anything, or change what your workflow publishes: the server never has your files or your registry credentials;
- produce a receipt that passes a step whose anchor was pinned before the compromise, without a real passkey signature from a
  listed person over that run's exact files, commit and nonce (T5);
- add themselves to your approver list in a way a `trust-head` verifier accepts (T7);
- hand a new run an old approval (T4), or alter a receipt you already hold (every byte outside the time-stamp is covered).

What the attacker **can** do:

- **Deceive the person.** Serve a page that shows release X and signs release Y, or turn any passkey prompt on our origin into a
  signature of their choosing (T9). This pays off only together with the ability to start a run in your repository (C or F): then
  the one human check this product adds is defeated, and the receipt looks perfect.
- **Poison a new or changed anchor.** Anyone who copies `owner-kid` / `trust-head` from the page during the compromise may pin the
  attacker's key (T6).
- **Stop your releases.** Refuse, expire, or never notify. The step fails closed.
- **Read metadata** of every request and team (section 3), including file names of private projects.
- **Rewrite the journal**, names and labels. None of it is signed.
- **Drop or withhold the time-stamp**, and choose the validity window.

A compromise of **our PyPI package or the Action's dependencies** is worse than a compromise of the server: it runs code in your
approve job and decides what "VALID" means (T14).

If you learn that our server was compromised: treat approvals made in that period as unproven, compare the published files of each
release against what you intended, re-check your pinned anchor against a copy you kept elsewhere, and do not pin a new anchor until
the incident is closed.

### 8.2 Our server is unreachable

The step fails with exit code 2 and the publish job does not run. We promise no uptime. If GitHub's key set cannot be fetched the
server refuses requests. If every time-stamp authority is down, it depends on the operator's setting: with the default
`required` the approval stays approved but its receipt is not handed out (`503 RELEASE_TIMESTAMP_REQUIRED`) until a token is
obtained or the window ends, so the step fails (exit 2); with `optional` the receipt goes out without a token; with `off`, the setting of
the hosted server today, no authority is asked at all (`server/app/release.py`, `claim`). The only way to publish anyway
is to take the step out of the workflow, which is exactly the edit an attacker would make (T24): treat that change like any other
change to release permissions.

### 8.3 Our server is gone for good

- Receipts you hold keep verifying: a receipt carries the signed list chain up to the version it was signed under, the check is
  offline, the verifier and the specification are Apache-2.0.
- Your anchor keeps working for old receipts.
- Revocations published after a receipt was issued are not inside it. If you did not keep your own copy of the later list versions,
  that knowledge is gone with the server.
- No new approvals. The `server` input exists, but we publish no server for release approval that you could run yourself today.
- Our journal is gone. The receipts are the only record; keep them somewhere that outlives the CI artifact retention.

### 8.4 An approver's phone is stolen

- **Locked, and the thief does not know the unlock secret:** no signature is possible; every approval needs user verification
  (T8). Notification previews may show a repository name and a version.
- **The thief can unlock it** (knows the PIN, or coerces the owner): they can approve any waiting request and deny all of them, and
  with the passkey they can sign any payload. To turn that into a publication they still need a run in your repository whose files
  they control (C or F). The phone alone publishes nothing; the phone plus your GitHub account is everything.
- **Synced passkeys:** the same holds for whoever gets into the cloud account the passkey syncs through, without the phone. We cannot
  see whether a key is synced.

What to do, in this order:

1. Change the pin. If the workflow uses `owner-kid`, replace it with the thumbprint of another listed key that you still hold.
   This is the only step that takes effect at once and does not depend on our server.
2. Revoke the key in every approver list (`/approvers.html`, **Remove…**). The new list version must be signed by the threshold of
   the current members. If the stolen passkey was the only one on the list, you cannot sign that version: the list is frozen (T16),
   and the only way out today is a new list under a new account and a new pin. Put two passkeys on separate devices on the list
   from the start.
3. Remove the passkey under Devices and end its sessions.
4. Pin `trust-head` at the list version that carries the revocation, so that your step refuses the old key.
5. Review receipts issued since the device was last in your hands.

What stays open: at threshold 1 the thief can sign a competing list version before you do (T7). Receipts already collected stay
valid for any verifier that does not see the revocation. Without time-stamps, revoking also invalidates the honest approvals that
key made earlier; with them, whatever the thief had stamped before your declared revocation time is accepted (T17). Removing the
passkey under Devices withdraws an approval that CI has not collected yet (T15).

### 8.5 A maintainer's GitHub account is taken over

This product does little here, and you should not adopt it believing otherwise.

- **The attacker edits the workflow:** deletes the step, replaces `owner-kid`, or points `server` at their own. Nothing in this
  product prevents or reports it. What decides is your registry credential and the rules around it. The only trace is negative: no
  receipt under your real anchor exists for that release, and nobody checks that automatically.
- **The attacker leaves the workflow alone and pushes a tag:** this is the one case the step is for. A request reaches the approvers
  on a separate channel, protected by a separate credential (sign-in to Deus Witness is by passkey, not through GitHub). It is
  stopped if an approver notices that nobody planned this release, or that the commit is not the expected one. It is not stopped if
  the person approves by habit, or if the request is timed next to a real release of the same version (T19).
- **The attacker re-creates or renames the repository:** requests are refused (T3, T12).
- **The attacker floods requests:** limited to 20 an hour per workflow connection and 5 an hour per repository; a nuisance and a cover for the case above (T19).

What actually limits a stolen GitHub account lies outside this step: protect the workflow file and the anchor variables with branch
protection and required review; put the publish job behind a rule that lives in repository settings rather than in the workflow
file; bind the registry's publishing credential as narrowly as the registry allows. Use this step in addition to those, not
instead.

### 8.6 An approver leaves the team

Removing the person from the team in Deus Witness makes the server refuse their approvals and propose a list version that revokes
their key; the remaining members must sign it (T15). Until it is signed, offline verifiers still accept the key. Removing them from
your GitHub organization does nothing here. At a threshold of two or more, a departed signer can freeze the list (T16).

### 8.7 One origin (T9)

Sign-in, approval and every other page are served from one address. We decided not to build a separate signing page (owner's
decision, 22 December 2026). What that means, in plain words:

- **The gap.** A passkey signature covers the address of the page that asked and a 32-byte challenge that page supplies. The device
  shows nothing, and to the person the prompt of a sign-in and the prompt of an approval look the same. So a server that is
  compromised and also serves a changed page can show "sign in", hand the passkey the challenge of a release the person never saw, and
  keep a signature that passes the verifier. It then holds an approval in which every byte is authentic. Nothing on one address
  prevents that: a browser vouches only for the address of the page (SPEC 4.3 and SPEC 7 item 2).
- **What the attacker still needs.** The signature must match a real run's files, commit and nonce, so the attacker also
  needs a run in your repository (C or F). Server alone is not enough.
- **What is built against it** (in this tree; none of it stops a server that also serves a changed page, so row T9 stays open):
  1. The sign-in and step-up pages no longer give the passkey the bytes the server sent. They give it
     SHA-256("deus-witness-login-1" 0x00 followed by those 32 bytes), computed in the page (`web/js/webauthn.js`,
     `loginChallenge`; the server computes the same value, `server/app/auth.py`, `login_challenge`). A release
     approval is a different construction, SHA-256("deus-aar-wa-0.1" 0x00 type 0x00 payload), so an answer of the server alone can no
     longer turn a sign-in into an approval; that would take a SHA-256 preimage. The attacker must now serve a changed page.
     Honest limit: this is a rule of the page; a server that serves another page is not bound by it, and an old page from a browser
     cache still signs the plain bytes and still signs in (`server/app/auth.py`, `_expected_challenge`).
  2. Every active approver, the one who signed included, is told of every approval of a release and of every change of the approver
     list: a push message with a fixed sentence and a message in the account's channels (Telegram, Slack, mail) with repository,
     version, the key and the SHA-256 of the record, or the version of the list (`server/app/release.py`,
     `tell_decided`, `tell_list_changed`; `web/sw.js`, kinds `y` and `z`;
     `server/tests/test_release_r0681_tell.py::test_approval_tells_every_approver_the_signer_included`).
  3. The verifier can be given a list of allowed signing addresses, entry 7 of the inputs of the verifier (SPEC 5:
     `others` is entry 6, `signing_origins` entry 7; on the command line `--signing-origin`). Nothing passes it today: not the
     Action (`action/release-approval/release_approval.py`, function `verify`, builds the command without it), not the example
     publish job (`examples/release-approval/publish.yml`), not the command the release page shows. The verifier then prints
     `signed at: <origin> (NOT pinned ...)`. You can add `--signing-origin=https://witness.sipkigroup.com` to the check of your
     publish job by hand; a receipt signed on any other origin is then `INVALID RELEASE_ORIGIN`. Against this row it gains you
     nothing today: sign-in and approval share that one origin, so the pin cannot tell them apart. It is the way back to a separate
     page without changing a signed byte.
- **What the notices do not do.** They are sent by the same server. They catch a stolen session, a colleague, a person talked into
  pressing "approve", an approver list changed under you. They do not catch a hostile server that assembles an approval itself: that
  never passes the place that sends them, and nobody announces it. A journal on the same server proves what is in it, not what is not.
- **A separate passkey "for approvals only" does not help.** Any page of the same site may ask for any passkey of the site.
- **What we promise.** A receipt says: a key from the approver list signed exactly these bytes, on our address, with the device
  verifying its user. It does not say: a person looked at this release. With our server compromised, the second sentence is false and
  the first still holds. We will not write "a person approved" anywhere on the strength of this receipt (README of the Action, "Not that
  the person saw this release, if our server is compromised").
- **If you need more now.** Put a rule outside our server on the publish job: a GitHub environment with required reviewers.
- **When we come back to a separate source.** When the first outside users depend on a receipt that must hold against us as the
  operator (the relying party asks for it), or when a browser can pin a top-level document. Then: a static page on a name our server
  does not control, the Action pins it, the registries move once. Not before: until there are outside users, the cost is two days of
  work and the one scenario it closes (our server taken over and a run started in a client's repository) harms nobody.

## 9. Fixed in this release

Open in the first text of this document (22 December 2026, tree `a7c46499`), fixed in this tree. The row says what still remains.

| Finding | Row |
|---|---|
| The step's verifier is installed only from a hash-locked requirements file; the example publish job too | T14 |
| The approval link must be `<server>/release/<rid>` of this request; no redirect is followed; the signer named in the summary is read from the receipt; backticks cannot break the summary | T13 |
| Variables `DW_*` set by an earlier step of the same job no longer switch on plain `http` or change the audience | T13 |
| The receipt is handed out by the claim only, not by the status poll | T15 |
| Removing a passkey under Devices withdraws an uncollected approval | T15 |
| A list threshold counts people, not passkeys | T16 |
| A removed person's notification channel stops receiving the account's messages | T18 |
| 5 requests an hour per repository; the page says how many requests wait for the same version | T19 |
| Per-address limits count an IPv6 /64 as one sender | T22 |
| The session cookie gets the `__Host-` prefix; a Viewer or a pending invitee can be removed from the team (before, they kept reading the release journal); unused invitations can be listed and revoked | — |
| Checking a receipt long after its window by the time-stamp instead of a time you name; checking one file of an approved set (specification revision 2.1, no signed byte changes) | T17 |
| A request is taken only from a run started by `push`, `workflow_dispatch`, `release` or `schedule` (before: by any event, so a run a stranger starts with a pull request from a fork or a comment could ask as your default branch; found by us on 23 December 2026, section 5) | — |
| Sign-in no longer signs the server's bytes; every approver is told of each approval and each change of the list; the verifier accepts a list of signing addresses (open only in part: a hostile server that serves a changed page is not stopped, see 8.7) | T9 |

## 10. Not examined

- A real phone as the approver, a person who is not one of us, a live time-stamp authority, an upload to PyPI or to
  registry.npmjs.org (section 1).
- How Telegram, Slack and mail clients render a repository name that looks like a link.
- The server's clock being set back.
- The account system of the hosted service (sign-in, recovery codes, team roles) beyond the places where it meets release approval.
  A session opened with a recovery code may only add a passkey; a new passkey is not on any approver list until the list's members
  sign it in.
- Denial of service by volume.
- Registries other than by their names: "pypi", "npm", "ghcr" and "github-releases" are labels a person reads, not integrations.
  **The receipt does not name the registry's address.** `npm:@SCOPE/NAME` fits registry.npmjs.org and npm.pkg.github.com alike
  (and any other npm registry): an approval given for one is accepted by the verifier for the other. Which registry the bytes go
  to is decided by your publish command and its credential, not by the receipt.

## 11. If you adopt it anyway

1. Pin the Action by full commit SHA. At that commit, read `requirements-verify-min.txt`: the step installs the verifier only from
   it, by SHA-256. If you would rather review the code yourself, give `client:` a `deus-witness` wheel you reviewed; a verifier
   already on `PATH` is used as it is.
2. Prefer `trust-head` for teams; with `owner-kid` remember that only changing the pin stops a key.
3. Copy the anchor once, verify it from a second device, keep it in the workflow file or a repository variable under review, and keep
   a copy outside both GitHub and our server.
4. List two passkeys on separate devices; keep the threshold below the number of people.
5. Use GitHub-hosted runners for the approve and publish jobs. Upload right after the step in the same job, or check the receipt again
   in a publish job of its own, right before the upload.
6. Keep the workflow file under branch protection and required review, and keep a second control on the publish job that lives
   outside the workflow file.
7. Keep every receipt and every signed list version yourself.
8. Tell approvers the one thing they can really judge: was this release expected, at this commit, now. If not, deny; denying costs
   nothing.
