from __future__ import annotations

import os
from typing import Any
from xml.etree.ElementTree import Element, SubElement, register_namespace, tostring


LOCAL_BUSINESS_SCHEMA: dict[str, Any] = {
    "@context": "https://schema.org",
    "@type": "Service",
    "name": "Аренда спецтехники и грузоперевозки в Омске",
    "serviceType": ["Аренда спецтехники", "Грузоперевозки"],
    "areaServed": [
        {"@type": "City", "name": "Омск"},
        {"@type": "AdministrativeArea", "name": "Омская область"},
    ],
    "provider": {
        "@type": "LocalBusiness",
        "name": "ОмскСпецТех",
        "address": {
            "@type": "PostalAddress",
            "addressLocality": "Омск",
            "addressRegion": "Омская область",
            "addressCountry": "RU",
        },
    },
}


def _site_origin(request: Any) -> str:
    configured_origin = os.getenv("PUBLIC_SITE_URL", "").strip().rstrip("/")
    if configured_origin:
        return configured_origin
    return str(request.base_url).rstrip("/")


def absolute_site_url(request: Any, route_path: str, base_path: str = "") -> str:
    prefix = (base_path or "").strip().rstrip("/")
    suffix = (route_path or "/").strip()
    if not suffix.startswith("/"):
        suffix = f"/{suffix}"
    path = f"{prefix}{suffix}"
    return f"{_site_origin(request)}{path}"


def canonical_url(request: Any, base_path: str = "") -> str:
    path = request.url.path or "/"
    root_path = (base_path or "").rstrip("/")
    if root_path and path.rstrip("/") == root_path:
        path = f"{root_path}/"
    elif path != "/":
        path = path.rstrip("/")
    return f"{_site_origin(request)}{path}"


def sitemap_xml(urls: list[str]) -> bytes:
    namespace = "http://www.sitemaps.org/schemas/sitemap/0.9"
    register_namespace("", namespace)
    root = Element(f"{{{namespace}}}urlset")
    for url in urls:
        entry = SubElement(root, f"{{{namespace}}}url")
        SubElement(entry, f"{{{namespace}}}loc").text = url
    return tostring(root, encoding="utf-8", xml_declaration=True)
