from abc import ABC, abstractmethod
from contextlib import AbstractAsyncContextManager
from typing import Any, Protocol


class ITransactionManager(ABC):
    @abstractmethod
    def transaction(self) -> AbstractAsyncContextManager[Any]:
        pass


class IAdminRepository(ABC):
    @abstractmethod
    async def get_by_email(self, email: str) -> dict | None: pass
    @abstractmethod
    async def get_by_id(self, admin_id: int) -> dict | None: pass


class ICategoryRepository(ABC):
    @abstractmethod
    async def get_all(self) -> list[dict]: pass
    @abstractmethod
    async def get_by_id(self, category_id: int) -> dict | None: pass
    @abstractmethod
    async def get_by_slug(self, slug: str) -> dict | None: pass
    @abstractmethod
    async def create(self, data: dict) -> dict: pass
    @abstractmethod
    async def delete(self, category_id: int) -> None: pass


class ITemplateRepository(ABC):
    @abstractmethod
    async def get_all(self) -> list[dict]: pass
    @abstractmethod
    async def get_by_id(self, template_id: int) -> dict | None: pass
    @abstractmethod
    async def create(self, data: dict) -> dict: pass
    @abstractmethod
    async def delete(self, template_id: int) -> None: pass


class IDraftRepository(ABC):
    @abstractmethod
    async def get_all(self, category_id: int | None = None) -> list[dict]: pass
    @abstractmethod
    async def get_by_id(self, draft_id: int) -> dict | None: pass
    @abstractmethod
    async def get_by_id_for_update(self, draft_id: int) -> dict | None: pass
    @abstractmethod
    async def get_by_slug(self, slug: str) -> dict | None: pass
    @abstractmethod
    async def create(self, data: dict) -> dict: pass
    @abstractmethod
    async def update(self, draft_id: int, data: dict) -> dict: pass
    @abstractmethod
    async def delete(self, draft_id: int) -> None: pass


class IPublicationRepository(ABC):
    @abstractmethod
    async def get_all(self, status: str | None = None, category_id: int | None = None) -> list[dict]: pass
    @abstractmethod
    async def get_all_ordered_by_id(self) -> list[dict]: pass
    @abstractmethod
    async def get_by_id(self, publication_id: int) -> dict | None: pass
    @abstractmethod
    async def get_by_id_for_update(self, publication_id: int) -> dict | None: pass
    @abstractmethod
    async def get_by_slug(self, slug: str) -> dict | None: pass
    @abstractmethod
    async def create(self, data: dict) -> dict: pass
    @abstractmethod
    async def update_status(self, publication_id: int, status: str, archived_at=None) -> dict: pass
    @abstractmethod
    async def update_public_url(self, publication_id: int, public_url: str) -> dict: pass


class EditorialMetadataRepository(Protocol):
    async def get_metadata_by_slugs(self, slugs: list[str]) -> list[dict]: ...


class ILandingRepository(ABC):
    @abstractmethod
    async def get_profile(self) -> dict: pass
    @abstractmethod
    async def update_profile(self, data: dict, admin_id: int | None = None) -> dict: pass
    @abstractmethod
    async def save_publish_metadata(
        self,
        public_url: str,
        checksum_sha256: str,
        published_at: Any,
        admin_id: int | None = None,
    ) -> dict: pass

    @abstractmethod
    async def list_tools(self) -> list[dict]: pass
    @abstractmethod
    async def get_tool(self, tool_id: int) -> dict | None: pass
    @abstractmethod
    async def create_tool(self, data: dict) -> dict: pass
    @abstractmethod
    async def update_tool(self, tool_id: int, data: dict) -> dict | None: pass
    @abstractmethod
    async def delete_tool(self, tool_id: int) -> bool: pass
    @abstractmethod
    async def reorder_tools(self, ids: list[int]) -> list[dict]: pass

    @abstractmethod
    async def list_experiences(self) -> list[dict]: pass
    @abstractmethod
    async def get_experience(self, experience_id: int) -> dict | None: pass
    @abstractmethod
    async def create_experience(self, data: dict) -> dict: pass
    @abstractmethod
    async def update_experience(self, experience_id: int, data: dict) -> dict | None: pass
    @abstractmethod
    async def delete_experience(self, experience_id: int) -> bool: pass
    @abstractmethod
    async def reorder_experiences(self, ids: list[int]) -> list[dict]: pass

    @abstractmethod
    async def list_presentations(self) -> list[dict]: pass
    @abstractmethod
    async def get_presentation(self, presentation_id: int) -> dict | None: pass
    @abstractmethod
    async def create_presentation(self, data: dict) -> dict: pass
    @abstractmethod
    async def update_presentation(self, presentation_id: int, data: dict) -> dict | None: pass
    @abstractmethod
    async def delete_presentation(self, presentation_id: int) -> bool: pass
    @abstractmethod
    async def reorder_presentations(self, ids: list[int]) -> list[dict]: pass
