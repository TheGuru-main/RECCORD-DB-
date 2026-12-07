"""Authorization checks for organisation, host, and election routes."""

from __future__ import annotations

import uuid

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.authentication import AuthenticatedPrincipal
from app.core.phone import canonical_phone
from app.models.election import Election
from app.models.election_voter import ElectionVoter


def _forbidden() -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed for this account")


def _digits(phone: object) -> str:
    return canonical_phone(phone)


def require_org_admin(principal: AuthenticatedPrincipal, organisation_id: object) -> None:
    if principal.account_type != "organisation" or principal.organisation is None:
        raise _forbidden()
    if str(principal.organisation.id) != str(organisation_id):
        raise _forbidden()


def require_org_member(principal: AuthenticatedPrincipal, organisation_id: object) -> None:
    org = principal.organisation_id
    if org is None or str(org) != str(organisation_id):
        raise _forbidden()


def require_host(principal: AuthenticatedPrincipal, host_phone: object) -> None:
    if principal.account_type != "host" or principal.host_phone != _digits(host_phone):
        raise _forbidden()


def require_election_host(db: Session, principal: AuthenticatedPrincipal, election_id: object) -> None:
    try:
        eid = uuid.UUID(str(election_id))
    except ValueError:
        raise _forbidden() from None
    election = db.get(Election, eid)
    if election is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="election not found")
    if principal.account_type != "host" or principal.host_phone != _digits(election.host_phone):
        raise _forbidden()


def require_voter_election_host(db: Session, principal: AuthenticatedPrincipal, voter_id: object) -> None:
    try:
        vid = uuid.UUID(str(voter_id))
    except ValueError:
        raise _forbidden() from None
    voter = db.get(ElectionVoter, vid)
    if voter is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="voter not found")
    require_election_host(db, principal, voter.election_id)
