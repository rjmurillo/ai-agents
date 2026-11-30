"""Second-brain operations over the existing Hindsight REST API."""

from __future__ import annotations

from urllib.parse import quote

from .client import HindsightClient, ServiceError, bank_path, invalid_upstream, unknown_write
from .models import (
    VAULT_BANK,
    RecallInput,
    ReflectInput,
    RetainInput,
    RetainStatusInput,
    VaultReadInput,
    VaultSearchInput,
    canonical_uuid,
)
from .policy import prohibited_retention
from .results import (
    recall_result,
    reference,
    reflect_result,
    vault_read_result,
    vault_search_result,
)


def matching_uuid(value: object, expected: str) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return canonical_uuid(value) == expected
    except ValueError:
        return False


class SecondBrain:
    """The same operations serve all MCP clients and transports."""

    def __init__(self, client: HindsightClient) -> None:
        self.client = client

    async def recall(self, args: RecallInput) -> dict[str, object]:
        deadline = self.client.deadline()
        bank = await self.client.resolve_bank(args.bank, deadline)
        result = await self.client.request(
            "POST",
            bank_path(bank, "memories/recall"),
            deadline,
            body={
                "query": args.query,
                "types": args.fact_types,
                "budget": args.budget,
                "max_tokens": args.max_tokens,
                "include": {"entities": None, "chunks": None, "source_facts": None},
            },
        )
        with result.checked() as data:
            return recall_result(data, bank, args.fact_types, args.limit)

    async def reflect(self, args: ReflectInput) -> dict[str, object]:
        deadline = self.client.deadline()
        bank = await self.client.resolve_bank(args.bank, deadline)
        result = await self.client.request(
            "POST",
            bank_path(bank, "reflect"),
            deadline,
            body={
                "query": args.query,
                "fact_types": args.fact_types,
                "budget": args.budget,
                "max_tokens": args.max_tokens,
                "include": {"facts": {}},
            },
        )
        with result.checked() as data:
            return reflect_result(data, bank, args.fact_types)

    async def retain(self, args: RetainInput) -> dict[str, object]:
        if args.bank == VAULT_BANK or prohibited_retention(
            args.text, args.source, self.client.settings.api_key
        ):
            raise ServiceError("policy_rejected", "Retention violates the second-brain policy")
        deadline = self.client.deadline()
        bank = await self.client.resolve_bank(args.bank, deadline)
        if bank == VAULT_BANK:
            raise ServiceError("policy_rejected", "The remote vault bank is read-only")
        operation_id = args.operation_id
        document_id = f"second-brain:{operation_id}"
        result = await self.client.request(
            "POST",
            bank_path(bank, "memories"),
            deadline,
            body={
                "items": [
                    {
                        "content": args.text,
                        "document_id": document_id,
                        "context": "second-brain",
                        "metadata": {"source": args.source},
                    }
                ],
                "async": True,
                "operation_id": operation_id,
            },
            write_id=operation_id,
        )
        data = result.data
        if (
            data.get("bank_id") != bank
            or not matching_uuid(data.get("operation_id"), operation_id)
            or data.get("success") is not True
            or data.get("async") is not True
            or type(data.get("items_count")) is not int
            or data["items_count"] != 1
        ):
            raise unknown_write(operation_id, result.status, result.retry_after)
        return {
            "bank": bank,
            "document_id": document_id,
            "operation_id": operation_id,
            "state": "accepted",
        }

    async def retain_status(self, args: RetainStatusInput) -> dict[str, object]:
        deadline = self.client.deadline()
        bank = await self.client.resolve_bank(args.bank, deadline)
        operation_id = args.operation_id
        response = await self.client.request(
            "GET", bank_path(bank, f"operations/{operation_id}"), deadline
        )
        with response.checked() as data:
            state = data.get("status")
            if not matching_uuid(data.get("operation_id"), operation_id) or state not in (
                "pending",
                "processing",
                "completed",
                "failed",
                "cancelled",
                "not_found",
            ):
                raise invalid_upstream()
            if state != "not_found" and data.get("operation_type") != "batch_retain":
                raise ServiceError("invalid_input", "Operation is not a retain task")
            result: dict[str, object] = {"bank": bank, "operation_id": operation_id, "state": state}
            if state == "pending":
                result["next_retry_at"] = reference(data.get("next_retry_at"))
            if state == "failed":
                result["error_code"] = "retain_failed"
            return result

    async def vault_search(self, args: VaultSearchInput) -> dict[str, object]:
        deadline = self.client.deadline()
        bank = await self.client.resolve_bank(VAULT_BANK, deadline)
        result = await self.client.request(
            "POST",
            bank_path(bank, "memories/recall"),
            deadline,
            body={
                "query": args.query,
                "types": ["world", "experience", "observation"],
                "budget": "low",
                "max_tokens": args.max_tokens,
                "include": {"entities": None, "chunks": None, "source_facts": None},
            },
        )
        with result.checked() as data:
            return vault_search_result(data, bank, args.limit)

    async def vault_read(self, args: VaultReadInput) -> dict[str, object]:
        deadline = self.client.deadline()
        bank = await self.client.resolve_bank(VAULT_BANK, deadline)
        path = bank_path(bank, f"documents/{quote(args.document_id, safe='')}")
        result = await self.client.request("GET", path, deadline)
        with result.checked() as data:
            return vault_read_result(data, bank, args)
