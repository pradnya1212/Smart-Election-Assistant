"""
Public profiles for the "Know Your Candidates" page.

Profiles describe people, so a wrong value can harm someone. Every profile needs
a link to its public source and the date it was checked, a missing value stays
"not available", and all candidates get the same summary sentences.
"""
from datetime import date
from urllib.parse import urlparse

from models import db, Candidate, CandidateProfile

TEXT_FIELDS = ("education", "profession", "contact")
LIST_FIELDS = ("previous_offices", "manifesto")
NUMBER_FIELDS = ("age", "assets", "liabilities", "criminal_cases")
IDENTITY_FIELDS = ("name", "party", "category", "constituency")
SOURCE_FIELDS = ("source_url", "verified_on", "is_sample")
ALL_FIELDS = IDENTITY_FIELDS + TEXT_FIELDS + LIST_FIELDS + NUMBER_FIELDS + SOURCE_FIELDS

MAX_LENGTHS = {
    "name": 100, "party": 100, "category": 100, "constituency": 120,
    "education": 200, "profession": 200, "contact": 200,
}
MAX_LIST_ITEMS = 5
MAX_ITEM_LENGTH = 200


def _is_web_link(value):
    """Return True for a complete http or https link."""
    if not isinstance(value, str) or len(value) > 500:
        return False
    try:
        link = urlparse(value)
        return link.scheme in ("http", "https") and bool(link.hostname)
    except ValueError:
        return False


def _source_errors(entry, today):
    """Check that a real profile says where it comes from and when it was checked."""
    if entry.get("is_sample") is True:
        return []
    errors = []
    if not _is_web_link(entry.get("source_url")):
        errors.append("source_url must be a http or https link to the public source")
    try:
        if date.fromisoformat(entry.get("verified_on")) > today:
            errors.append("verified_on is in the future")
    except (TypeError, ValueError):
        errors.append("verified_on must be a date like 2026-01-31")
    return errors


def validate_entry(entry, today=None):
    """
    Check one profile from an import file.

    Args:
        entry: The profile as a dict.
        today: The current date, only passed in tests.

    Returns:
        A list of messages, empty when the profile can be saved.
    """
    if not isinstance(entry, dict):
        return ["must be an object"]

    errors = [f"unknown field {key!r}" for key in entry if key not in ALL_FIELDS]
    for field in IDENTITY_FIELDS:
        if not isinstance(entry.get(field), str) or not entry[field].strip():
            errors.append(f"{field} is required")
    for field, limit in MAX_LENGTHS.items():
        value = entry.get(field)
        if value is None:
            continue
        if not isinstance(value, str) or len(value) > limit:
            errors.append(f"{field} must be text of at most {limit} characters")
    for field in NUMBER_FIELDS:
        value = entry.get(field)
        # bool is a kind of int in Python, so it needs its own check.
        is_number = isinstance(value, int) and not isinstance(value, bool)
        if value is not None and (not is_number or value < 0):
            errors.append(f"{field} must be a whole number, or left out when it is not known")
    for field in LIST_FIELDS:
        value = entry.get(field)
        if value is None:
            continue
        if not isinstance(value, list) or len(value) > MAX_LIST_ITEMS or not all(
            isinstance(item, str) and item.strip() and len(item) <= MAX_ITEM_LENGTH
            for item in value
        ):
            errors.append(f"{field} must be a list of at most {MAX_LIST_ITEMS} short texts")
    if not isinstance(entry.get("is_sample", False), bool):
        errors.append("is_sample must be true or false")
    return errors + _source_errors(entry, today or date.today())


def import_profiles(entries):
    """
    Save profiles, all of them or none.

    A candidate with the same name, party and category is updated, others are added.

    Args:
        entries: A list of profile dicts.

    Returns:
        The number of saved profiles.

    Raises:
        ValueError: With every problem found, when the list cannot be saved.
    """
    if not isinstance(entries, list):
        raise ValueError("The file must hold a list of candidates.")
    problems = []
    seen = set()
    for number, entry in enumerate(entries, start=1):
        errors = validate_entry(entry)
        if not errors:
            key = tuple(entry[field].strip() for field in ("name", "party", "category"))
            if key in seen:
                errors = ["is in the file twice"]
            seen.add(key)
        problems += [f"Candidate {number}: {error}" for error in errors]
    if problems:
        raise ValueError("\n".join(problems))

    try:
        for entry in entries:
            identity = {field: entry[field].strip() for field in ("name", "party", "category")}
            candidate = Candidate.query.filter_by(**identity).first()
            if candidate is None:
                candidate = Candidate(**identity)
                db.session.add(candidate)
                db.session.flush()
            profile = CandidateProfile.query.filter_by(candidate_id=candidate.id).first()
            if profile is None:
                profile = CandidateProfile(candidate_id=candidate.id)
                db.session.add(profile)
            _fill_profile(profile, entry)
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return len(entries)


def _fill_profile(profile, entry):
    """Copy a checked entry. Fields that are left out are cleared, so old values do not stay."""
    profile.constituency = entry["constituency"].strip()
    for field in TEXT_FIELDS:
        setattr(profile, field, (entry.get(field) or "").strip() or None)
    for field in NUMBER_FIELDS + LIST_FIELDS:
        setattr(profile, field, entry.get(field))
    profile.is_sample = entry.get("is_sample", False)
    profile.source_url = None if profile.is_sample else entry["source_url"]
    profile.verified_on = None if profile.is_sample else date.fromisoformat(entry["verified_on"])


def format_rupees(amount):
    """Write an amount with Indian digit groups, for example 12500000 as Rs 1,25,00,000."""
    digits = str(amount)
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return "Rs " + ",".join(groups + [tail])


def neutral_summary(profile):
    """
    Describe a candidate with fixed sentences, in the same order for everyone.

    No AI model writes this text, so it cannot add a fact or an opinion.
    """
    def names(values):
        return "; ".join(values) if values else "none declared"

    facts = [
        ("Age", profile.age, str),
        ("Education", profile.education, str),
        ("Profession", profile.profession, str),
        ("Previous public offices", profile.previous_offices, names),
        ("Declared assets", profile.assets, format_rupees),
        ("Declared liabilities", profile.liabilities, format_rupees),
        ("Declared criminal cases", profile.criminal_cases, str),
    ]
    candidate = profile.candidate
    sentences = [
        f"{candidate.name} ({candidate.party}) is a candidate for {candidate.category} "
        f"in {profile.constituency}."
    ]
    sentences += [f"{label}: {write(value)}." for label, value, write in facts if value is not None]
    missing = [label.lower() for label, value, _ in facts if value is None]
    if missing:
        sentences.append(f"Not available: {', '.join(missing)}.")
    return " ".join(sentences)


def list_profiles():
    """Return all profiles for the page, in alphabetical order so no candidate is put first."""
    profiles = CandidateProfile.query.join(Candidate).all()
    profiles.sort(key=lambda profile: (profile.candidate.name.casefold(), profile.candidate_id))
    return [dict(profile.to_dict(), summary=neutral_summary(profile)) for profile in profiles]
