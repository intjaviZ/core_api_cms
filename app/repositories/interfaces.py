from abc import ABC, abstractmethod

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
    async def get_by_id(self, publication_id: int) -> dict | None: pass
    @abstractmethod
    async def get_by_slug(self, slug: str) -> dict | None: pass
    @abstractmethod
    async def create(self, data: dict) -> dict: pass
    @abstractmethod
    async def update_status(self, publication_id: int, status: str, archived_at=None) -> dict: pass