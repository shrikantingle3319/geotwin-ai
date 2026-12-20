from abc import ABC, abstractmethod
from typing import Any, Dict, List

import httpx

TIMEOUT = httpx.Timeout(20.0, connect=8.0)
HEADERS = {"User-Agent": "GeoTwin-AI/0.4 (https://github.com/shrikantingle3319/geotwin-ai)"}


class SatelliteProvider(ABC):
    provider_id: str
    license: str
    attribution: str

    @abstractmethod
    async def search_scenes(self, *, lat: float, lon: float, collection: str, limit: int = 5) -> List[Dict[str, Any]]:
        raise NotImplementedError


class CopernicusPublicProvider(SatelliteProvider):
    provider_id = "copernicus_catalog"
    license = "Copernicus Open Access"
    attribution = "ESA / Copernicus Data Space Ecosystem (OData Public Search)"
    base_url = "https://catalogue.dataspace.copernicus.eu/odata/v1/Products"

    async def search_scenes(self, *, lat: float, lon: float, collection: str = "SENTINEL-2", limit: int = 5) -> List[Dict[str, Any]]:
        col = collection.upper()
        if col not in ("SENTINEL-1", "SENTINEL-2", "SENTINEL-3", "SENTINEL-5P"):
            raise ValueError(f"Unsupported collection: {collection}")

        params = {
            "$filter": (
                f"Collection/Name eq '{col}' and "
                f"OData.CSC.Intersects(area=geography'SRID=4326;POINT({lon:.4f} {lat:.4f})')"
            ),
            "$orderby": "ContentDate/Start desc",
            "$top": str(limit),
        }
        async with httpx.AsyncClient(timeout=TIMEOUT, headers=HEADERS) as client:
            res = await client.get(self.base_url, params=params)
            res.raise_for_status()
            payload = res.json()

        products: List[Dict[str, Any]] = []
        for item in payload.get("value") or []:
            content_date = item.get("ContentDate") or {}
            products.append(
                {
                    "id": item.get("Id"),
                    "name": item.get("Name"),
                    "collection": col,
                    "acquired_start": content_date.get("Start"),
                    "acquired_end": content_date.get("End"),
                    "published_at": item.get("PublicationDate"),
                    "online": item.get("Online"),
                    "size_bytes": item.get("ContentLength"),
                    "provider": self.provider_id,
                    "cloud_cover_pct": None,
                }
            )
        return products
