import os


class Settings:
    def __init__(self) -> None:
        self.env: str = os.getenv("MENDRO_ENV", "development")
        self.sandbox_root: str | None = os.getenv("MENDRO_SANDBOX_ROOT", None)

    def is_sandbox_configured(self) -> bool:
        return bool(self.sandbox_root and self.sandbox_root.strip())

    def assert_sandbox_configured(self) -> None:
        if not self.is_sandbox_configured():
            msg = (
                "Sandbox root is not configured. "
                "Destructive actions refuse to run on un-sandboxed systems."
            )
            raise RuntimeError(msg)


settings = Settings()
