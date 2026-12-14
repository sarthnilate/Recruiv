from app.providers.base import (
    AcquireInput,
    AcquiredContent,
    ContentProvider,
    NotAuthorisedError,
)


class OfficialLinkedInApiProvider(ContentProvider):
    """
    Stub for Official LinkedIn API access.
    Always raises NotAuthorisedError until an approved, tested LinkedIn OAuth
    integration is connected. Never uses unofficial endpoints or returns fake data.
    """

    mode = "api"
    status_label = "Not connected / untested"

    async def acquire(self, data: AcquireInput) -> AcquiredContent:
        raise NotAuthorisedError(
            "Official LinkedIn API is not connected or authorised (Not connected / untested). "
            "Use Paste, Import file, or Screenshot instead."
        )
