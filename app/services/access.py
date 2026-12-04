"""Who is allowed to create an account.

Resmara is live on a real domain while it is still being built, so "anyone can sign up" is
the wrong default: a stranger registering is a stranger holding a login to a product that is
not finished, and an open signup page is the first thing a crawler finds.

Two ways in, either is enough:

* the address is on the allowlist (the people running the beta), or
* the caller knows the invite code (share it with one partner, no deploy to add an address).

Both empty means open signup, so a local checkout and the test suite behave exactly as
before. The decision is a pure function so it can be tested without a request or a database.
"""

from __future__ import annotations

import hmac


def parse_allowlist(raw: str | None) -> set[str]:
    """Read a comma/space separated list of addresses, lowercased."""
    out: set[str] = set()
    for chunk in (raw or "").replace(";", ",").replace("\n", ",").split(","):
        for piece in chunk.split():
            value = piece.strip().strip('"').lower()
            if value:
                out.add(value)
    return out


def gate_state(allowlist: str | None, expected_code: str | None) -> dict:
    """The two facts the sign-up screen needs, for the page to inject at load.

    ``gated`` is "this deploy will not create an account for a stranger"; ``code_required``
    is the narrower "and a code is what gets them in", which is the only case where the
    invite-code field is worth showing. Both unset = open signup, so the form has no field
    to fill and nothing to explain.
    """
    code = (expected_code or "").strip()
    invited = bool(parse_allowlist(allowlist))
    return {"gated": bool(code or invited), "code_required": bool(code)}


def signup_block_reason(email: str, invite_code: str | None, allowlist: str | None,
                        expected_code: str | None, admins: str | None = None) -> str | None:
    """None when this signup may proceed, otherwise the message to show the person.

    A configured code is compared in constant time; an unset code never blocks, which keeps
    a fresh environment usable. An allowlisted address skips the code entirely, so losing the
    code does not lock the owners out of their own product. Owners (ADMIN_EMAILS) are always
    allowed: locking the operator out of their own signup page is never the right answer.
    ADMIN_EMAILS is an exception list, not a gate: a deploy that lists only its operators is
    still open signup for everyone else, so clearing SIGNUP_CODE really does open the door.
    """
    who = (email or "").strip().lower()
    invited = parse_allowlist(allowlist)
    owners = parse_allowlist(admins)
    code = (expected_code or "").strip()

    if who in invited or who in owners:
        return None
    if not invited and not code:
        return None
    if code:
        given = (invite_code or "").strip()
        if given and hmac.compare_digest(given, code):
            return None
        if invited:
            return ("Resmara is in private beta. Sign up with an invited address, or enter the "
                    "invite code you were sent.")
        return "Resmara is in private beta. Enter the invite code you were sent."
    return ("Resmara is in private beta. This address is not on the invite list yet — reply to "
            "the invitation email and we will add it.")
