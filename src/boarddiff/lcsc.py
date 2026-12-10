"""LCSC 商城器件信息查询（本地缓存 + 离线降级）。"""

import json
import time
from dataclasses import dataclass
from pathlib import Path

from boarddiff.errors import BoarddiffError
from boarddiff.model import Project

try:
    import requests
except ImportError:  # requests 为可选依赖，未安装时功能降级
    requests = None

DETAIL_URL = "https://wmsc.lcsc.com/ftps/wm/product/detail?productCode={lcsc}"
REQUEST_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://www.lcsc.com/",
}
CACHE_TTL_SECONDS = 24 * 60 * 60


@dataclass
class PartInfo:
    lcsc: str
    name: str
    package: str
    in_stock: bool
    price: float | None


def collect_parts(
    project: Project,
    cache_dir: Path,
) -> tuple[dict[str, PartInfo], list[str]]:
    """收集工程中全部 LCSC 器件信息，返回（有货器件，降级/缺货编码）。"""
    if requests is None:
        raise BoarddiffError('未安装 requests 依赖，请先执行: pip install -e ".[lcsc]"')

    codes = sorted(
        {
            component.lcsc.strip()
            for schematic in project.schematics.values()
            for component in schematic.components
            if component.lcsc.strip()
        }
    )
    parts: dict[str, PartInfo] = {}
    degraded: list[str] = []
    for code in codes:
        part = fetch_part(code, cache_dir)
        if part is None or not part.in_stock:
            degraded.append(code)
        else:
            parts[code] = part
    return parts, degraded


def fetch_part(lcsc: str, cache_dir: Path) -> PartInfo | None:
    """获取器件信息；未装依赖/离线/异常/无数据时返回 None。"""
    if requests is None:
        return None

    cache_file = Path(cache_dir) / f"{lcsc}.json"
    cached = _read_cache(cache_file)
    if cached is not None:
        return cached

    data = _request_detail(lcsc)
    if data is None:
        return None

    part = _parse_part(lcsc, data)
    _write_cache(cache_file, part)
    return part


def _request_detail(lcsc: str) -> dict | None:
    try:
        response = requests.get(
            DETAIL_URL.format(lcsc=lcsc),
            timeout=10,
            headers=REQUEST_HEADERS,
        )
        response.raise_for_status()
        payload = response.json()
    except Exception:
        return None

    if not isinstance(payload, dict):
        return None
    result = payload.get("result")
    return result if isinstance(result, dict) else None


def _parse_part(lcsc: str, data: dict) -> PartInfo:
    product_name = _text(data.get("productNameEn")) or _text(data.get("productModel"))
    return PartInfo(
        lcsc=lcsc,
        name=product_name,
        package=_text(data.get("encapStandard")),
        in_stock=_positive_number(data.get("stockNumber")),
        price=_parse_price(data),
    )


def _parse_price(data: dict) -> float | None:
    price_list = data.get("productPriceList")
    if isinstance(price_list, list):
        for item in price_list:
            if not isinstance(item, dict):
                continue
            for key in ("usdPrice", "productPrice", "currencyPrice", "price"):
                value = _to_float(item.get(key))
                if value is not None:
                    return value

    for key in ("productPrice", "price", "usdPrice", "unitPrice"):
        value = _to_float(data.get(key))
        if value is not None:
            return value
    return None


def _read_cache(cache_file: Path) -> PartInfo | None:
    try:
        payload = json.loads(cache_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    if not isinstance(payload, dict):
        return None

    fetched_at = payload.get("fetched_at")
    if not isinstance(fetched_at, (int, float)):
        return None
    if time.time() - fetched_at > CACHE_TTL_SECONDS:
        return None

    return PartInfo(
        lcsc=_text(payload.get("lcsc")),
        name=_text(payload.get("name")),
        package=_text(payload.get("package")),
        in_stock=bool(payload.get("in_stock")),
        price=_to_float(payload.get("price")),
    )


def _write_cache(cache_file: Path, part: PartInfo) -> None:
    try:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "fetched_at": time.time(),
            "lcsc": part.lcsc,
            "name": part.name,
            "package": part.package,
            "in_stock": part.in_stock,
            "price": part.price,
        }
        cache_file.write_text(
            json.dumps(payload, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError:
        pass


def _text(value) -> str:
    if value is None:
        return ""
    return str(value)


def _positive_number(value) -> bool:
    if value is None or isinstance(value, bool):
        return bool(value)
    if isinstance(value, (int, float)):
        return value > 0
    try:
        return float(str(value).replace(",", "").strip()) > 0
    except (TypeError, ValueError):
        return False


def _to_float(value) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
