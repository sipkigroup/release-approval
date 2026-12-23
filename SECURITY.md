# Security policy: Deus Witness release approval

This covers the release approval step (this folder), the formats `dw-release-approval-2`, `dw-release-authorizers-2` and
`dw-release-receipt-2`, and the verifier `deus-witness-verify-release`. What the design does and does not defend is in
[THREAT-MODEL.md](THREAT-MODEL.md); please read it first, because much of what looks like a finding is listed there as a known limit.

## Reporting a vulnerability

Email **support@sipkigroup.com** with the subject `SECURITY`. Please do not open a public issue for a vulnerability.

This is the contact published at `https://witness.sipkigroup.com/.well-known/security.txt` and in the security policy of
`github.com/sipkigroup/witness`. There is no separate security mailbox, and private vulnerability reporting on GitHub is not
switched on for that repository today. Encrypted mail is not set up; if you need it, ask for a channel in your first message,
without details.

Include: the component and version (for the Action, the commit SHA you use; for the verifier, the `deus-witness` version), what an
attacker gains, and steps or a proof of concept. A receipt file and the command that gives the wrong verdict are the best report
there is.

We aim to acknowledge within 3 business days and to give a first assessment within 10. We fix, release, then publish an advisory
that credits you if you want, normally within 90 days of your report. There is no paid bounty. We will not take legal action against
good-faith research that follows this policy.

## In scope

- A receipt that verifies (`RESULT: VALID`) and should not: for other files, another version, repository, ref, commit, destination
  or nonce, another signer than the anchor allows, a revoked key, an approver list that its members did not sign.
- Two of the verifiers giving different verdicts on the same input: the reference (Python, the one the step runs), the second one
  (Rust) or the clean-room one (Node.js). All three come from this project (THREAT-MODEL.md row T23).
- The step succeeding without an approval, or after a denial, an expiry, or a changed file.
- Our server approving, or changing an approver list, without the passkey signatures the format requires.
- Anything from our server or from a file name that reaches the job log, the step outputs or the file system of the runner in a way
  the step did not intend: a command or a workflow command injected through an input, a file name or a server answer, or a leak of
  the poll token.
- A way to make the approval page show something other than the bytes the passkey signs, without controlling our server.
- Leaks of one account's release data to another account.

## Known limits, not vulnerabilities

Reports that restate these are welcome as arguments for changing the design, but they are not treated as vulnerabilities:

- whoever can edit the workflow can remove the step or change the anchor;
- a compromised Deus Witness server can show a person one release and have them sign another (sign-in and approval share one
  origin; `--signing-origin` does not separate them while they do, THREAT-MODEL.md row T9);
- receipts of the hosted server carry no time-stamp today (it runs with `DW_RELEASE_TSA=off`);
- a self-hosted runner can replace files after the check;
- one approver is enough for a release;
- an unlocked passkey in the wrong hands can approve;
- the other items of THREAT-MODEL.md section 6 and the rows marked *Open* in its section 7.

Section 9 there lists what our own attack rounds found and this tree fixed; a report on one of those is useful if the fix is
incomplete. A fix reaches you only when you use the Action at a commit that contains it and the hosted server runs that release.

Out of scope: social engineering of our staff or yours, denial of service by volume, and findings that need a modified client on a
machine the attacker already controls. Please do not test the hosted service at volume, and use your own account and repositories.

## Supported versions

| Component | Supported |
|---|---|
| The Action `sipkigroup/release-approval` | Not published yet. Once it is: the latest release only, used by its full commit SHA. |
| The verifier `deus-witness-verify-release` (PyPI package `deus-witness`) | The latest release only. The first release that contains it is 0.2.122. |
| Formats | `dw-release-approval-2` / `dw-release-receipt-2`. The draft version 1 was never deployed and is not accepted by any verifier. |
| The hosted service | The version that is running; fixes are deployed, not back-ported. |

This is a young project (0.x). A security fix arrives as a new release; older releases get no patches.
