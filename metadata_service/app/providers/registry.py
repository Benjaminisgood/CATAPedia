from __future__ import annotations

from app.providers.arxiv import ArxivProvider
from app.providers.base import MetadataProvider
from app.providers.crossref import CrossrefProvider
from app.providers.elsevier import ElsevierProvider
from app.providers.openalex import OpenAlexProvider
from app.providers.pubmed import PubMedProvider
from app.providers.springer import SpringerProvider


def get_all_providers() -> dict[str, MetadataProvider]:
    providers: list[MetadataProvider] = [
        CrossrefProvider(),
        OpenAlexProvider(),
        PubMedProvider(),
        SpringerProvider(),
        ElsevierProvider(),
        ArxivProvider(),
    ]
    return {provider.key: provider for provider in providers}
