"""Audit chain check. Standard library only: runs in Termux with python3.

Checks the hash rule on a short in-memory chain. Database behaviour is tested on the server.
Run from the repo root: python3 backend/tests/audit_chain_check.py
"""

import hashlib
import json
import sys

def link(prev, body):
    return hashlib.sha256((prev + json.dumps(body, sort_keys=True, default=str)).encode("utf-8")).hexdigest()

chain, prev = [], "0" * 64
for i in range(1, 4):
    body = {"seq": i, "table": "objects", "row": f"r{i}", "action": "INSERT", "actor": "u:1", "at": "t",
            "old": None, "new": {"name": f"n{i}"}}
    h = link(prev, body)
    chain.append((body, prev, h))
    prev = h

def verify(rows):
    prev = "0" * 64
    for body, p, h in rows:
        if p != prev or link(prev, body) != h:
            return False
        prev = h
    return True

tampered = list(chain)
body, p, h = tampered[1]
tampered[1] = ({**body, "new": {"name": "forged"}}, p, h)

checks = {
    "untouched chain verifies": verify(chain),
    "an edited entry breaks the chain": not verify(tampered),
    "a removed entry breaks the chain": not verify([chain[0], chain[2]]),
    "the first entry links to zero": chain[0][1] == "0" * 64,
}
for k, v in checks.items():
    print("PASS" if v else "FAIL", k)
print("ALL PASS" if all(checks.values()) else "SOME FAIL")
sys.exit(0 if all(checks.values()) else 1)
