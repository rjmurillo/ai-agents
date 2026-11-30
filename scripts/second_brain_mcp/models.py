"""Tool inputs and stable identifiers for the second-brain MCP."""

from __future__ import annotations

import re
import unicodedata
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, model_validator

PERSONAL_BANK = "hermes"
VAULT_BANK = "obsidian"
BANK_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$"
FactType = Literal["world", "experience", "observation"]
Budget = Literal["low", "mid", "high"]


def nonblank(value: str) -> str:
    if not value.strip():
        raise ValueError("empty text")
    return value


def identifier(value: str) -> str:
    if any(unicodedata.category(char) == "Cc" for char in value):
        raise ValueError("control character in identifier")
    return nonblank(value)


def valid_bank_id(value: str) -> bool:
    return re.fullmatch(BANK_PATTERN, value) is not None


def normalize_bank(value: str) -> str:
    if not valid_bank_id(value):
        raise ValueError("invalid bank")
    alias = value.lower()
    if alias in ("muse", "grok") or alias.startswith("grok-bot::"):
        if alias == "grok-bot::":
            raise ValueError("empty personal alias")
        return PERSONAL_BANK
    return value


def document_path(value: str) -> str:
    identifier(value)
    if (
        len(value) > 1024
        or not value.lower().endswith(".md")
        or "\\" in value
        or re.match(r"^[A-Za-z]:", value)
        or "://" in value
        or any(part in ("", ".", "..") for part in value.split("/"))
    ):
        raise ValueError("invalid document path")
    return value


def canonical_uuid(value: str) -> str:
    return str(UUID(value))


def require_verified(value: object) -> object:
    if value is not True:
        raise ValueError("explicit verification is required")
    return value


def unique_fact_types(value: list[FactType]) -> list[FactType]:
    if len(set(value)) != len(value):
        raise ValueError("duplicate fact types")
    return value


Query = Annotated[str, Field(min_length=1, max_length=1000), AfterValidator(nonblank)]
Bank = Annotated[str, Field(pattern=BANK_PATTERN), AfterValidator(normalize_bank)]
OperationId = Annotated[str, Field(min_length=1, max_length=64), AfterValidator(canonical_uuid)]
FactTypes = Annotated[
    list[FactType], Field(min_length=1, max_length=3), AfterValidator(unique_fact_types)
]
TokenLimit = Annotated[int, Field(ge=1, le=2048)]


class ToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class BankInput(ToolInput):
    bank: Bank


class RetrievalInput(BankInput):
    query: Query
    fact_types: FactTypes = ["world", "experience"]
    budget: Budget = "low"
    max_tokens: TokenLimit = 512


class ReflectInput(RetrievalInput):
    pass


class RecallInput(RetrievalInput):
    limit: Annotated[int, Field(ge=1, le=24)] = 12


class RetainInput(BankInput):
    text: Annotated[str, Field(min_length=1, max_length=2000), AfterValidator(nonblank)]
    source: Annotated[str, Field(min_length=1, max_length=512), AfterValidator(identifier)]
    operation_id: OperationId
    verified: Annotated[Literal[True], BeforeValidator(require_verified)]


class RetainStatusInput(BankInput):
    operation_id: OperationId


class VaultSearchInput(ToolInput):
    query: Query
    limit: Annotated[int, Field(ge=1, le=20)] = 8
    max_tokens: TokenLimit = 512


class VaultReadInput(ToolInput):
    document_id: Annotated[str, Field(min_length=1, max_length=1024), AfterValidator(document_path)]
    offset: Annotated[int, Field(ge=0)] = 0
    max_chars: Annotated[int, Field(ge=1, le=12000)] = 4096
    expected_content_hash: Annotated[str, Field(min_length=1, max_length=256)] | None = None

    @model_validator(mode="after")
    def require_revision(self) -> VaultReadInput:
        if self.offset > 0 and self.expected_content_hash is None:
            raise ValueError("continuation requires the content hash")
        return self
