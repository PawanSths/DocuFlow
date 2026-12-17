"""Registry of document types, keyed by documents.doc_type. Only "invoice" exists today;
receipts are the planned next type (add extraction/schemas/receipt.py and register it here)."""
from dataclasses import dataclass, field
from types import ModuleType

from app.extraction.flat_schema import flat_schema
from app.extraction.schemas import invoice


@dataclass(frozen=True)
class DocTypeSpec:
    name: str
    module: ModuleType
    schema: dict = field(default_factory=dict)

    @property
    def prompt_version(self) -> str:
        return self.module.PROMPT_VERSION


REGISTRY: dict[str, DocTypeSpec] = {
    "invoice": DocTypeSpec("invoice", invoice, flat_schema(invoice.InvoiceExtraction)),
}


def get_spec(doc_type: str) -> DocTypeSpec:
    if doc_type not in REGISTRY:
        raise KeyError(f"Unsupported document type: {doc_type}")
    return REGISTRY[doc_type]
