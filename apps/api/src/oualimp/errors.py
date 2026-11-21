"""Domain errors shared by modules: a rule violation with a stable snake_case code.

Each module subclasses `DomainError` and declares, in `STATUS`, the HTTP status of the codes it
raises (undeclared codes answer `DEFAULT_STATUS`, 422). One handler registered in `main.create_app`
turns any domain error into `{"detail": code}` with that status. Routes do not catch domain errors;
an error raised by one module and surfaced by another module's endpoint keeps its own code and status."""

from typing import ClassVar

DEFAULT_STATUS = 422


class DomainError(Exception):
    STATUS: ClassVar[dict[str, int]] = {}

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code

    @property
    def status(self) -> int:
        return type(self).STATUS.get(self.code, DEFAULT_STATUS)
