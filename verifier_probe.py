"""Before a person is asked: does the installed release checker really load, every module of its path?

The Action's own install (requirements-verify-min.txt) goes in with pip --no-deps, so pip does not say whether a package the checker
imports is missing. Two of its imports happen late: the RFC 3161 module (and asn1crypto) only when a receipt carries a time-stamp
token, and there a failed import is taken as "no token can be accepted", not as an error; OpenSSL's binding (cffi) only at the first
signature check. Both would show AFTER the approval: a person asked for nothing. So this file, run by the venv's Python right after
the install: it imports every module of the path, checks one ECDSA P-256 signature and one CBOR value, and exits 0 only if all of it
worked. Any failure: one line that names what is missing, exit 1; the step stops and no request is made.

  python -I verifier_probe.py          # the release checker (deus-witness-verify-release)
  python -I verifier_probe.py --tf     # and the changes.json generator (deus-witness-tf-changes)"""
import importlib
import sys

MODULES = ("cbor2", "cryptography", "asn1crypto", "deus_witness", "deus_witness.verify_pack.wa_profile",
           "deus_witness.verify_pack.release_ref", "deus_witness.verify_pack.tsa", "deus_witness.verify_release")
TF = ("deus_witness.tfchanges",)


def probe(tf=False):
    """-> None, or one line saying what does not work."""
    for name in MODULES + (TF if tf else ()):
        try:
            importlib.import_module(name)
        except BaseException as e:      # a broken wheel may raise anything at import, pyo3's PanicException included
            return "import %s: %s: %s" % (name, type(e).__name__, e)
    try:
        import cbor2
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography import x509   # noqa: F401  (the certificates of a time-stamp token)
        from asn1crypto import cms, tsp  # noqa: F401
        from deus_witness.verify_pack import release_ref

        if cbor2.loads(cbor2.dumps({1: b"dw", 2: [3]})) != {1: b"dw", 2: [3]}:
            return "cbor2 does not give back what it wrote"
        key = ec.generate_private_key(ec.SECP256R1())
        sig = key.sign(b"deus-witness probe", ec.ECDSA(hashes.SHA256()))
        key.public_key().verify(sig, b"deus-witness probe", ec.ECDSA(hashes.SHA256()))
        try:
            key.public_key().verify(sig, b"another message", ec.ECDSA(hashes.SHA256()))
            return "cryptography accepted a signature of another message"
        except InvalidSignature:
            pass
        # the checker's own late import of the RFC 3161 module: None there means "no token can be accepted", silently
        if release_ref._tsa() is None:
            return "the checker could not load its RFC 3161 module (deus_witness.verify_pack.tsa)"
    except BaseException as e:
        return "%s: %s" % (type(e).__name__, e)
    return None


def main(argv):
    err = probe(tf="--tf" in argv)
    if err:
        print("verifier probe: FAILED: %s" % err)
        return 1
    print("verifier probe: ok (%d modules)" % (len(MODULES) + (len(TF) if "--tf" in argv else 0)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
