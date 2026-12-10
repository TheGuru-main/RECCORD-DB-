"""RECCORD DB E-Voting API routes."""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from uuid import UUID, uuid4
from pydantic import BaseModel, Field
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.authentication import AuthenticatedPrincipal, get_current_principal
from app.core.authorization import require_election_host, require_host, require_voter_election_host
from app.services.grid_service import write_object_placement
from app.services.voting_service import VoterAgeRefusal, ensure_results_released, send_voter_message
from app.core.results import ResultsNotReleased, is_results_released
from app.services.host_inbox_service import list_host_messages
from app.models.candidate import Candidate
from app.services.election_service import (
    add_candidate,
    create_election,
    get_election_by_credential,
    list_host_elections,
    publish_election,
)
from app.services.voting_service import (
    cast_vote,
    get_results,
    get_voter,
    list_election_voters,
    register_voter,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/elections", tags=["elections"])


def _mirror_b2(election, host_phone: str | None = None) -> None:
    try:
        from app.services.election_b2_service import upsert_host_election_on_b2

        phone = host_phone or getattr(election, "host_phone", None)
        if not phone:
            return
        upsert_host_election_on_b2(
            host_phone=phone,
            election={
                "id": str(election.id),
                "election_id": election.election_id,
                "title": election.title,
                "status": election.status,
                "total_candidates": getattr(election, "total_candidates", None),
            },
        )
    except Exception as exc:
        logger.exception("B2 host election mirror failed: %s", exc)


class CreateElectionRequest(BaseModel):
    title: str = Field(min_length=1)
    description: Optional[str] = None
    election_type: str
    level: str
    host_name: str
    host_phone: str
    host_photo_url: Optional[str] = None
    host_identity_number: Optional[str] = None
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None


class AddCandidateRequest(BaseModel):
    election_id: str
    name: str = Field(min_length=1)
    party: Optional[str] = None
    details: Optional[str] = None
    about: Optional[str] = None
    image_url: Optional[str] = None
    position: int = 0
    country: Optional[str] = None
    state: Optional[str] = None
    lga: Optional[str] = None


class RegisterVoterRequest(BaseModel):
    election_credential: str
    full_name: str = Field(min_length=1)
    phone: str = Field(min_length=7)
    identity_number: str = Field(min_length=1)
    date_of_birth: date
    photo_url: Optional[str] = None
    country: Optional[str] = None
    state: Optional[str] = None
    lga: Optional[str] = None


class CastVoteRequest(BaseModel):
    voter_id: str
    candidate_id: str


@router.post("/create")
def create_election_endpoint(payload: CreateElectionRequest, db: Session = Depends(get_db), principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    require_host(principal, payload.host_phone)
    try:
        election = create_election(
            db,
            title=payload.title,
            description=payload.description,
            election_type=payload.election_type,
            level=payload.level,
            host_name=payload.host_name,
            host_phone=payload.host_phone,
            host_photo_url=payload.host_photo_url,
            host_identity_number=payload.host_identity_number,
            starts_at=payload.starts_at,
            ends_at=payload.ends_at,
        )
        db.commit()
        db.refresh(election)
        _mirror_b2(election, payload.host_phone)
        return {
            "id": str(election.id),
            "election_id": election.election_id,
            "title": election.title,
            "status": election.status,
        }
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/candidates")
def add_candidate_endpoint(payload: AddCandidateRequest, db: Session = Depends(get_db), principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    require_election_host(db, principal, payload.election_id)
    try:
        candidate = add_candidate(
            db,
            election_id=payload.election_id,
            name=payload.name,
            party=payload.party,
            details=payload.details,
            about=payload.about or payload.details,
            image_url=payload.image_url,
            position=payload.position,
            country=payload.country,
            state=payload.state,
            lga=payload.lga,
        )
        db.commit()
        db.refresh(candidate)
        return {
            "id": str(candidate.id),
            "name": candidate.name,
            "party": candidate.party,
            "about": getattr(candidate, "about", None) or candidate.details,
            "details": candidate.details,
            "country": candidate.country,
            "state": candidate.state,
            "lga": candidate.lga,
        }
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{election_id}/publish")
def publish_election_endpoint(election_id: str, db: Session = Depends(get_db), principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    require_election_host(db, principal, election_id)
    try:
        election = publish_election(db, election_id=election_id)
        db.commit()
        db.refresh(election)
        _mirror_b2(election)
        return {
            "id": str(election.id),
            "election_id": election.election_id,
            "status": election.status,
        }
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/host/{host_phone}")
def list_host_elections_endpoint(host_phone: str, db: Session = Depends(get_db), principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    require_host(principal, host_phone)
    elections = list_host_elections(db, host_phone=host_phone)
    return {
        "elections": [
            {
                "id": str(e.id),
                "election_id": e.election_id,
                "title": e.title,
                "status": e.status,
                "total_candidates": e.total_candidates,
                "election_type": e.election_type,
                "level": e.level,
            }
            for e in elections
        ]
    }


@router.get("/{election_id}/voters")
def list_voters_endpoint(election_id: str, db: Session = Depends(get_db), principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    require_election_host(db, principal, election_id)
    voters = list_election_voters(db, election_id=election_id)
    return {
        "voters": [
            {
                "id": str(v.id),
                "full_name": v.full_name,
                "phone": v.phone,
                "identity_number": v.identity_number,
                "country": v.country,
                "state": v.state,
                "lga": v.lga,
                "has_voted": v.has_voted,
                "created_at": str(v.created_at) if v.created_at else None,
            }
            for v in voters
        ]
    }


@router.get("/voters/{voter_id}")
def get_voter_endpoint(voter_id: str, db: Session = Depends(get_db), principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    require_voter_election_host(db, principal, voter_id)
    v = get_voter(db, voter_id=voter_id)
    if v is None:
        raise HTTPException(status_code=404, detail="voter not found")
    return {
        "id": str(v.id),
        "election_id": str(v.election_id),
        "full_name": v.full_name,
        "phone": v.phone,
        "identity_number": v.identity_number,
        "country": v.country,
        "state": v.state,
        "lga": v.lga,
        "photo_url": v.photo_url,
        "has_voted": v.has_voted,
        "created_at": str(v.created_at) if v.created_at else None,
    }


@router.get("/{election_id}/results")
def get_results_endpoint(election_id: str, db: Session = Depends(get_db)):
    try:
        ensure_results_released(db, election_id=election_id)
    except ResultsNotReleased as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"results": get_results(db, election_id=election_id)}


@router.get("/credential/{election_credential}")
def get_election_by_credential_endpoint(
    election_credential: str, db: Session = Depends(get_db)
):
    election = get_election_by_credential(db, election_id=election_credential)
    if election is None:
        raise HTTPException(status_code=404, detail="election not found")
    return {
        "id": str(election.id),
        "election_id": election.election_id,
        "title": election.title,
        "election_type": election.election_type,
        "level": election.level,
        "status": election.status,
    }


@router.post("/voters/register")
def register_voter_endpoint(payload: RegisterVoterRequest, db: Session = Depends(get_db)):
    try:
        voter = register_voter(
            db,
            election_credential=payload.election_credential,
            full_name=payload.full_name,
            phone=payload.phone,
            identity_number=payload.identity_number,
            date_of_birth=payload.date_of_birth,
            photo_url=payload.photo_url,
            country=payload.country,
            state=payload.state,
            lga=payload.lga,
        )
        db.commit()
        db.refresh(voter)
        return {
            "voter_id": str(voter.id),
            "full_name": voter.full_name,
            "has_voted": voter.has_voted,
        }
    except VoterAgeRefusal as exc:
        db.rollback()
        try:
            write_object_placement(
                kind="host",
                tenant_id=exc.election_uuid,
                host_phone=exc.host_phone,
                account_phone_uid=exc.voter_phone,
                object_id=str(uuid4()),
                object_name=exc.voter_name,
                description="message: age refusal, contact host",
            )
        except Exception:
            logger.exception("host message for age refusal failed")
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/vote")
def cast_vote_endpoint(payload: CastVoteRequest, db: Session = Depends(get_db)):
    try:
        vote = cast_vote(
            db, voter_id=payload.voter_id, candidate_id=payload.candidate_id
        )
        db.commit()
        db.refresh(vote)
        return {"receipt_secret": vote.receipt_secret}
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{election_id}/candidates")
def list_candidates_endpoint(election_id: str, db: Session = Depends(get_db)):
    candidates = list(
        db.scalars(
            select(Candidate)
            .where(Candidate.election_id == election_id)
            .order_by(Candidate.position)
        )
    )
    return {
        "candidates": [
            {
                "id": str(c.id),
                "name": c.name,
                "party": c.party,
                "about": getattr(c, "about", None) or c.details,
                "details": c.details,
                "image_url": c.image_url,
                "country": c.country,
                "state": c.state,
                "lga": c.lga,
            }
            for c in candidates
        ]
    }


class CloseElectionRequest(BaseModel):
    countdown_minutes: int = Field(default=0, ge=0, le=1440)


@router.post("/{election_id}/close")
def close_election_endpoint(
    election_id: str,
    payload: CloseElectionRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
):
    """Host closes voting now. Results are released after the host's countdown."""
    require_election_host(db, principal, election_id)
    try:
        eid = UUID(str(election_id))
    except ValueError:
        raise HTTPException(status_code=404, detail="election not found") from None
    election = db.get(Election, eid)
    if election is None:
        raise HTTPException(status_code=404, detail="election not found")
    if election.status == "closed":
        raise HTTPException(status_code=409, detail="election is already closed")
    now = datetime.now(timezone.utc)
    election.status = "closed"
    election.ends_at = now
    election.results_countdown_minutes = payload.countdown_minutes
    election.results_release_at = now + timedelta(minutes=payload.countdown_minutes)
    db.commit()
    return {
        "status": election.status,
        "closed_at": now.isoformat(),
        "results_release_at": election.results_release_at.isoformat(),
    }


@router.get("/host/inbox")
def host_inbox_endpoint(
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
):
    if principal.account_type != "host" or not principal.host_phone:
        raise HTTPException(status_code=403, detail="Only an election host can read the inbox")
    return {"messages": list_host_messages(db, host_phone=principal.host_phone)}


@router.get("/{election_id}/status")
def election_status_endpoint(election_id: str, db: Session = Depends(get_db)):
    """Public: status, end time, and when results release. No tallies."""
    try:
        eid = UUID(str(election_id))
    except ValueError:
        raise HTTPException(status_code=404, detail="election not found") from None
    election = db.get(Election, eid)
    if election is None:
        raise HTTPException(status_code=404, detail="election not found")
    released = is_results_released(election.status, election.ends_at, release_at=election.results_release_at)
    return {
        "status": election.status,
        "ends_at": election.ends_at.isoformat() if election.ends_at else None,
        "results_release_at": election.results_release_at.isoformat() if election.results_release_at else None,
        "results_released": released,
    }


class VoterMessageRequest(BaseModel):
    message: str


@router.post("/voters/{voter_id}/message")
def voter_message_endpoint(voter_id: str, payload: VoterMessageRequest, db: Session = Depends(get_db)):
    """A registered voter messages the host of their election."""
    try:
        send_voter_message(db, voter_id=voter_id, text=payload.message)
        db.commit()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "sent"}
