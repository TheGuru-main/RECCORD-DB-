"""RECCORD DB E-Voting voter signup and vote casting service."""

from __future__ import annotations

import hashlib
import secrets

from datetime import date
from app.core.age import election_min_age, years_on
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.candidate import Candidate
from app.models.election import Election
from app.models.election_voter import ElectionVoter
from app.models.user import User
from app.models.vote import Vote
from app.services.grid_service import write_object_placement


def _phone_exists_in_main_reccord(db: Session, phone: str) -> bool:
    return db.scalar(select(User).where(User.phone == phone)) is not None


class VoterAgeRefusal(ValueError):
    """Voter is below the election's minimum age. Carries the host and voter for the host message."""

    def __init__(self, message: str, *, host_phone: str, election_uuid: str, voter_name: str, voter_phone: str):
        super().__init__(message)
        self.host_phone = host_phone
        self.election_uuid = election_uuid
        self.voter_name = voter_name
        self.voter_phone = voter_phone


def register_voter(
    db: Session,
    *,
    election_credential: str,
    full_name: str,
    phone: str,
    identity_number: str,
    photo_url: str | None = None,
    country: str | None = None,
    state: str | None = None,
    lga: str | None = None,
    date_of_birth: date | None = None,
) -> ElectionVoter:
    phone = phone.strip()
    full_name = full_name.strip()
    identity_number = identity_number.strip()

    if _phone_exists_in_main_reccord(db, phone):
        raise ValueError("this phone number is already registered on RECCORD DB")

    election = db.scalar(select(Election).where(Election.election_id == election_credential))
    if election is None:
        raise ValueError("invalid election ID")
    if election.status not in ("published", "active"):
        raise ValueError("election is not open for registration")
    if date_of_birth is None:
        raise ValueError("date of birth is required")
    if election.starts_at is None:
        raise ValueError("This election's voting start has not been set by the host. Ask the host to set the election timeframe.")
    min_age = election_min_age(election.election_type)
    if years_on(date_of_birth, election.starts_at.date()) < min_age:
        raise VoterAgeRefusal(
            f"Not eligible for this election. Minimum age is {min_age}. Contact the host.",
            host_phone=election.host_phone,
            election_uuid=str(election.id),
            voter_name=full_name,
            voter_phone=phone,
        )

    existing_voter = db.scalar(
        select(ElectionVoter).where(
            ElectionVoter.election_id == election.id,
            ElectionVoter.phone == phone,
        )
    )
    if existing_voter is not None:
        raise ValueError("this phone number has already registered for this election")

    voter = ElectionVoter(
        election_id=election.id,
        full_name=full_name,
        phone=phone,
        identity_number=identity_number,
        photo_url=photo_url,
        country=country,
        state=state,
        lga=lga,
        has_voted=False,
    )
    db.add(voter)
    db.flush()
    return voter


def list_election_voters(db: Session, *, election_id: str) -> list[ElectionVoter]:
    return list(
        db.scalars(
            select(ElectionVoter)
            .where(ElectionVoter.election_id == election_id)
            .order_by(ElectionVoter.created_at.desc())
        )
    )


def get_voter(db: Session, *, voter_id: str) -> ElectionVoter | None:
    return db.get(ElectionVoter, voter_id)


def cast_vote(db: Session, *, voter_id: str, candidate_id: str) -> Vote:
    import uuid as _uuid
    try:
        vid = _uuid.UUID(str(voter_id))
    except ValueError:
        raise ValueError("voter not found") from None
    voter = db.scalar(select(ElectionVoter).where(ElectionVoter.id == vid).with_for_update())
    if voter is None:
        raise ValueError("voter not found")
    if voter.has_voted:
        raise ValueError("voter has already voted")

    election = db.get(Election, voter.election_id)
    if election is None:
        raise ValueError("election not found")
    if election.status not in ("published", "active"):
        raise ValueError("election is not open for voting")

    candidate = db.scalar(
        select(Candidate).where(
            Candidate.id == candidate_id,
            Candidate.election_id == election.id,
        )
    )
    if candidate is None:
        raise ValueError("candidate not found in this election")

    polling_unit = None  # captured with the polling unit on the roll; None until then
    receipt_secret = secrets.token_urlsafe(16)
    receipt_hash = hashlib.sha256(
        f"{receipt_secret}|{candidate.id}|{polling_unit or ''}".encode("utf-8")
    ).hexdigest()
    vote = Vote(
        election_id=election.id,
        candidate_id=candidate.id,
        polling_unit=polling_unit,
        receipt_hash=receipt_hash,
    )
    db.add(vote)
    voter.has_voted = True
    db.flush()
    # Roll status only on the host grid: voter detail, no candidate, no party.
    write_object_placement(
        kind="host",
        tenant_id=str(election.id),
        host_phone=election.host_phone,
        account_phone_uid=voter.phone,
        object_id=str(voter.id),
        object_name=voter.full_name,
        description="roll: voted",
        session=db,
    )
    vote.receipt_secret = receipt_secret  # returned once to the voter, never stored
    return vote


def get_results(db: Session, *, election_id: str) -> list[dict]:
    rows = db.execute(
        select(
            Candidate.id,
            Candidate.name,
            Candidate.party,
            func.count(Vote.id).label("votes"),
        )
        .outerjoin(Vote, Vote.candidate_id == Candidate.id)
        .where(Candidate.election_id == election_id)
        .group_by(Candidate.id, Candidate.name, Candidate.party)
        .order_by(func.count(Vote.id).desc())
    ).all()
    return [
        {
            "candidate_id": str(row.id),
            "name": row.name,
            "party": row.party,
            "votes": row.votes,
        }
        for row in rows
    ]


def ensure_results_released(db: Session, *, election_id: str) -> None:
    """Raise unless the election's results may be shown."""
    import uuid as _uuid

    from app.core.results import ResultsNotReleased, is_results_released

    try:
        eid = _uuid.UUID(str(election_id))
    except ValueError:
        raise ValueError("invalid election ID") from None
    election = db.get(Election, eid)
    if election is None:
        raise ValueError("invalid election ID")
    if not is_results_released(election.status, election.ends_at, release_at=election.results_release_at):
        raise ResultsNotReleased("results are not released until voting closes")


def send_voter_message(db: Session, *, voter_id: object, text: str) -> None:
    """A voter messages their election's host. Lands in the host inbox."""
    import uuid as _uuid

    from app.core.messages import MESSAGE_LIMIT_PER_VOTER, validate_message
    from app.core.tenant_paths import host_election_prefix
    from app.models.grid import GridEntry, GridInstance
    from app.services.grid_service import write_object_placement

    body = validate_message(text)
    try:
        vid = _uuid.UUID(str(voter_id))
    except ValueError:
        raise ValueError("invalid voter") from None
    voter = db.get(ElectionVoter, vid)
    if voter is None:
        raise ValueError("invalid voter")
    election = db.get(Election, voter.election_id)
    if election is None:
        raise ValueError("invalid voter")

    prefix = host_election_prefix(election.host_phone, str(election.id))
    sent = db.scalar(
        select(func.count(GridEntry.id))
        .join(GridInstance, GridEntry.instance_id == GridInstance.id)
        .where(
            GridInstance.tenant_key == prefix,
            GridEntry.object_name == voter.full_name,
            GridEntry.description.startswith("message:"),
            GridEntry.replica_k == 0,
        )
    ) or 0
    if sent >= MESSAGE_LIMIT_PER_VOTER:
        raise ValueError(f"message limit reached ({MESSAGE_LIMIT_PER_VOTER} per election)")

    write_object_placement(
        kind="host",
        tenant_id=str(election.id),
        host_phone=election.host_phone,
        account_phone_uid=voter.phone,
        object_id=str(_uuid.uuid4()),
        object_name=voter.full_name,
        description=f"message: {body}",
    )
    from app.core.phone import canonical_phone
    from app.services.notification_service import notify
    notify(db, recipients=[f"host:{canonical_phone(election.host_phone)}"], kind="message",
           params={"who": voter.full_name, "text": body})
