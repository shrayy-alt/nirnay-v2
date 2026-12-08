"""DomainPack registry for Nirnay."""

from __future__ import annotations

from src.domains.base import DomainPack
from src.domains.loans import LoansPack
from src.domains.recruitment import RecruitmentPack

_DOMAIN_PACKS: dict[str, DomainPack] = {}


def register_domain_pack(pack: DomainPack) -> None:
    """Register a DomainPack instance by its domain_id."""
    _DOMAIN_PACKS[pack.domain_id] = pack


def get_domain_pack(domain_id: str) -> DomainPack:
    """Retrieve a registered DomainPack by domain_id."""
    if domain_id not in _DOMAIN_PACKS:
        raise KeyError(f"Unknown domain_id: {domain_id}")
    return _DOMAIN_PACKS[domain_id]


def list_domain_packs() -> list[DomainPack]:
    """Return all registered DomainPack instances."""
    return list(_DOMAIN_PACKS.values())


register_domain_pack(LoansPack())
register_domain_pack(RecruitmentPack())

__all__ = [
    "DomainPack",
    "LoansPack",
    "RecruitmentPack",
    "get_domain_pack",
    "list_domain_packs",
    "register_domain_pack",
]
