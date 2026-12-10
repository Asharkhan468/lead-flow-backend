"""Database repository abstractions."""

from backend.database.repositories.base_repository import BaseRepository
from backend.database.repositories.organization_repository import OrganizationRepository

__all__ = ["BaseRepository", "OrganizationRepository"]
