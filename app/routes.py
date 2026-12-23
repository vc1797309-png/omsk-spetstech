from __future__ import annotations

import json
import os
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import (
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, joinedload
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile as StarletteUploadFile

from .database import get_db
from .demo_data import DEMO_ACCOUNTS
from .models import Bid, Order, User, Vehicle
from .pdf_service import build_invoice_pdf
from .schemas import AIRecommendInput, CompanyLookupInput, OrderInput, VehicleInput
from .security import (
    ensure_csrf_token,
    get_current_user,
    hash_password,
    require_csrf,
    require_user,
    safe_form_value,
    verify_password,
)
from .services.ai_helper import recommend_equipment
from .services.assets import static_asset_version
from .services.dadata_service import find_company_by_inn
from .services.estimator import CATEGORY_FALLBACK_RATE, estimate_price
from .services.seo import (
    LOCAL_BUSINESS_SCHEMA,
    absolute_site_url,
    canonical_url,
    sitemap_xml,
)
from .services.s3_service import (
    PhotoStorageError,
    delete_vehicle_photo,
    save_vehicle_photo,
)
from .services.telegram_service import notify_new_order
from .services.vehicle_catalog import vehicle_map_data, vehicle_photo_url


OMSK_TZ = timezone(timedelta(hours=6))
ARTIFACT_DIR = Path(__file__).resolve().parents[1]
templates = Jinja2Templates(directory=str(ARTIFACT_DIR / "templates"))
BASE_PATH = os.getenv("BASE_PATH", "/").strip()
ROUTE_PREFIX = BASE_PATH.rstrip("/") if BASE_PATH != "/" else ""
router = APIRouter(prefix=ROUTE_PREFIX)

CATEGORIES = list(CATEGORY_FALLBACK_RATE)
DISTRICTS = [
    "Кировский АО",
    "Советский АО",
    "Центральный АО",
    "Октябрьский АО",
    "Ленинский АО",
    "Омский район",
]
VEHICLE_STATUSES = {
    "free": "Свободна",
    "busy": "Занята",
    "repair": "На обслуживании",
}
ORDER_STATUSES = {
    "open": "Открыта",
    "in_progress": "Исполняется",
    "completed": "Завершена",
}


def _flash(request: Request, message: str, kind: str = "success") -> None:
    request.session["flash"] = {"message": message, "kind": kind}


def _render(
    request: Request,
    name: str,
    db: Session,
    status_code: int = 200,
    **context: Any,
) -> HTMLResponse:
    current_user = get_current_user(request, db)
    asset_version = static_asset_version()
    local_now = datetime.now(OMSK_TZ)
    first_available_date = local_now.date()
    if local_now.time().replace(tzinfo=None) >= time(hour=9):
        first_available_date += timedelta(days=1)
    page_context = {
        "request": request,
        "base_path": ROUTE_PREFIX,
        "csrf_token": ensure_csrf_token(request),
        "current_user": current_user,
        "user": current_user,
        "person": current_user,
        "flash": request.session.pop("flash", None),
        "demo_accounts": DEMO_ACCOUNTS,
        "categories": CATEGORIES,
        "districts": DISTRICTS,
        "vehicle_statuses": VEHICLE_STATUSES,
        "order_statuses": ORDER_STATUSES,
        "role_labels": {
            "client": "Заказчик",
            "owner": "Владелец техники",
            "admin": "Администратор",
        },
        "maps_api_key": os.getenv("YANDEX_MAPS_API_KEY", ""),
        "vehicle_photo_url": lambda vehicle: vehicle_photo_url(
            vehicle, ROUTE_PREFIX, asset_version
        ),
        "canonical_url": canonical_url(request, ROUTE_PREFIX),
        "og_image_url": (
            f"{absolute_site_url(request, '/static/images/hero-omsk-equipment.jpg', ROUTE_PREFIX)}"
            f"?v={asset_version}"
        ),
        "static_version": asset_version,
        "local_business_schema": LOCAL_BUSINESS_SCHEMA,
        "today": first_available_date.isoformat(),
        **context,
    }
    if "form_data" not in page_context and "form_values" in page_context:
        page_context["form_data"] = page_context["form_values"]
    page_context.setdefault("next", page_context.get("next_path", ""))
    if "error" in page_context and page_context["error"]:
        page_context.setdefault("errors", [str(page_context["error"])])
        page_context.setdefault("error_message", str(page_context["error"]))
        page_context.setdefault("error_title", "Проверьте данные формы.")
    return templates.TemplateResponse(
        request=request,
        name=name,
        context=page_context,
        status_code=status_code,
    )


def _redirect(path: str, status_code: int = 303) -> RedirectResponse:
    return RedirectResponse(url=f"{ROUTE_PREFIX}{path}", status_code=status_code)


def _parse_datetime(value: str) -> datetime:
    value = value.strip()
    if len(value) == 10:
        parsed = datetime.combine(date.fromisoformat(value), time(hour=9))
    else:
        parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone(timedelta(hours=6)))
    return parsed


def _optional_float(value: str, default: float) -> float:
    return default if not value.strip() else float(value)


async def _read_vehicle_photo(form: Any) -> tuple[bytes, str] | None:
    upload = form.get("photo_file")
    if not isinstance(upload, StarletteUploadFile) or not upload.filename:
        return None

    content = await upload.read(8 * 1024 * 1024 + 1)
    if not content:
        raise ValueError("Выберите непустой файл фотографии.")
    if len(content) > 8 * 1024 * 1024:
        raise ValueError("Размер фотографии не должен превышать 8 МБ.")

    signatures = (
        (b"\xff\xd8\xff", ".jpg", "image/jpeg"),
        (b"\x89PNG\r\n\x1a\n", ".png", "image/png"),
    )
    for signature, extension, mime_type in signatures:
        if content.startswith(signature):
            if upload.content_type not in {None, "", mime_type}:
                raise ValueError("Тип файла не совпадает с содержимым фотографии.")
            return content, extension
    if content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        if upload.content_type not in {None, "", "image/webp"}:
            raise ValueError("Тип файла не совпадает с содержимым фотографии.")
        return content, ".webp"
    raise ValueError("Разрешены только фотографии JPG, PNG или WebP.")


def _require_page_user(request: Request, db: Session, role: str | None = None) -> User:
    user = get_current_user(request, db)
    if not user:
        raise HTTPException(status_code=401, detail="Для продолжения войдите в аккаунт.")
    if role and user.role != role:
        raise HTTPException(status_code=403, detail="У этой учётной записи нет нужных прав.")
    return user


@router.get("/healthz")
def health_check(db: Session = Depends(get_db)) -> JSONResponse:
    db.execute(text("SELECT 1"))
    return JSONResponse({"status": "ok", "database": "ok", "service": "omsk-spetstech"})


@router.get("/health")
def container_health_check() -> JSONResponse:
    return JSONResponse({"status": "ok"})


@router.get("/robots.txt", response_class=PlainTextResponse, name="robots")
def robots_txt(request: Request) -> PlainTextResponse:
    sitemap = absolute_site_url(request, "/sitemap.xml", ROUTE_PREFIX)
    return PlainTextResponse(
        "User-agent: *\n"
        "Allow: /\n"
        f"Disallow: {ROUTE_PREFIX}/admin\n"
        f"Disallow: {ROUTE_PREFIX}/cabinet\n"
        f"Sitemap: {sitemap}\n"
    )


@router.get("/sitemap.xml", name="sitemap")
def sitemap(request: Request, db: Session = Depends(get_db)) -> Response:
    urls = [
        absolute_site_url(request, "/", ROUTE_PREFIX),
        absolute_site_url(request, "/catalog", ROUTE_PREFIX),
        absolute_site_url(request, "/market", ROUTE_PREFIX),
    ]
    vehicle_ids = db.scalars(
        select(Vehicle.id)
        .where(Vehicle.is_approved.is_(True))
        .order_by(Vehicle.id.asc())
    ).all()
    urls.extend(
        absolute_site_url(request, f"/vehicles/{vehicle_id}", ROUTE_PREFIX)
        for vehicle_id in vehicle_ids
    )
    return Response(content=sitemap_xml(urls), media_type="application/xml")


@router.get("/", response_class=HTMLResponse, name="home")
def home(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    vehicles = db.scalars(
        select(Vehicle)
        .options(joinedload(Vehicle.owner))
        .where(Vehicle.is_approved.is_(True))
        .order_by(Vehicle.price_per_hour.asc())
        .limit(8)
    ).all()
    free_vehicles = [vehicle for vehicle in vehicles if vehicle.status == "free"]
    available_vehicle_count = db.scalar(
        select(func.count(Vehicle.id)).where(
            Vehicle.status == "free",
            Vehicle.is_approved.is_(True),
        )
    ) or 0
    open_orders = db.scalars(
        select(Order)
        .options(joinedload(Order.client))
        .where(Order.status == "open")
        .order_by(Order.created_at.desc())
        .limit(4)
    ).all()
    rates = {
        category: {
            "rate": float(CATEGORY_FALLBACK_RATE[category]),
            "min_hours": 4,
        }
        for category in CATEGORIES
    }
    for category in CATEGORIES:
        vehicle = db.scalar(
            select(Vehicle)
            .where(
                Vehicle.category == category,
                Vehicle.status == "free",
                Vehicle.is_approved.is_(True),
            )
            .order_by(Vehicle.price_per_hour.asc())
            .limit(1)
        )
        if vehicle:
            rates[category] = {
                "rate": float(vehicle.price_per_hour),
                "min_hours": vehicle.min_hours,
            }
    return _render(
        request,
        "home.html",
        db,
        vehicles=vehicles,
        calculator_vehicles=free_vehicles,
        catalog_vehicles=vehicles,
        open_orders=open_orders,
        orders=open_orders,
        vehicle_map_data=vehicle_map_data(vehicles, ROUTE_PREFIX),
        calculator_rates=rates,
        map_data={
            "center": {"lat": 54.9893, "lon": 73.3682},
            "vehicles": vehicle_map_data(vehicles, ROUTE_PREFIX),
            "orders": [],
        },
        open_order_count=db.scalar(select(func.count(Order.id)).where(Order.status == "open")) or 0,
        active_order_count=db.scalar(
            select(func.count(Order.id)).where(Order.status.in_(("open", "in_progress")))
        ) or 0,
        available_vehicle_count=available_vehicle_count,
        active_district_count=db.scalar(
            select(func.count(func.distinct(Vehicle.district))).where(
                Vehicle.is_approved.is_(True)
            )
        ) or 0,
    )


@router.get("/catalog", response_class=HTMLResponse, name="catalog")
def catalog(
    request: Request,
    category: str = "",
    district: str = "",
    db: Session = Depends(get_db),
) -> HTMLResponse:
    query = (
        select(Vehicle)
        .options(joinedload(Vehicle.owner))
        .where(Vehicle.is_approved.is_(True))
    )
    if category in CATEGORIES:
        query = query.where(Vehicle.category == category)
    if district in DISTRICTS:
        query = query.where(Vehicle.district == district)
    vehicles = db.scalars(query.order_by(Vehicle.status.asc(), Vehicle.price_per_hour.asc())).all()
    return _render(
        request,
        "catalog.html",
        db,
        vehicles=vehicles,
        vehicle_map_data=vehicle_map_data(vehicles, ROUTE_PREFIX),
        selected_category=category,
        selected_district=district,
    )


@router.get("/vehicles/{vehicle_id:int}", response_class=HTMLResponse, name="vehicle_detail")
def vehicle_detail(
    vehicle_id: int,
    request: Request,
    db: Session = Depends(get_db),
) -> HTMLResponse:
    vehicle = db.scalar(
        select(Vehicle)
        .options(joinedload(Vehicle.owner))
        .where(Vehicle.id == vehicle_id, Vehicle.is_approved.is_(True))
    )
    if not vehicle:
        raise HTTPException(status_code=404, detail="Карточка техники не найдена.")
    return _render(
        request,
        "vehicle_detail.html",
        db,
        vehicle=vehicle,
        vehicle_schema={
            "@context": "https://schema.org",
            "@type": "Service",
            "name": vehicle.title,
            "serviceType": f"Аренда: {vehicle.category}",
            "areaServed": {"@type": "City", "name": "Омск"},
            "provider": {"@type": "LocalBusiness", "name": "ОмскСпецТех"},
            "offers": {
                "@type": "Offer",
                "price": float(vehicle.price_per_hour),
                "priceCurrency": "RUB",
                "availability": (
                    "https://schema.org/InStock"
                    if vehicle.status == "free"
                    else "https://schema.org/LimitedAvailability"
                ),
                "url": canonical_url(request, ROUTE_PREFIX),
            },
        },
    )


@router.get("/market", response_class=HTMLResponse, name="market")
def market(
    request: Request,
    category: str = "",
    district: str = "",
    db: Session = Depends(get_db),
) -> HTMLResponse:
    return market_filtered(request=request, category=category, district=district, db=db)


def market_filtered(
    request: Request,
    category: str,
    district: str,
    db: Session,
) -> HTMLResponse:
    query = (
        select(Order)
        .options(joinedload(Order.client), joinedload(Order.bids))
        .where(Order.status == "open")
    )
    if category in CATEGORIES:
        query = query.where(Order.category == category)
    if district in DISTRICTS:
        query = query.where(Order.district == district)
    orders = db.scalars(query.order_by(Order.created_at.desc())).unique().all()
    return _render(
        request,
        "market.html",
        db,
        orders=orders,
        selected_category=category,
        selected_district=district,
    )


@router.get("/orders/new", response_class=HTMLResponse, name="order_form")
def order_form(
    request: Request,
    category: str = "",
    description: str = "",
    hours: int = 4,
    db: Session = Depends(get_db),
) -> HTMLResponse:
    user = get_current_user(request, db)
    if not user or user.role not in {"client", "admin"}:
        return _redirect("/login?next=/orders/new")
    return _render(
        request,
        "order_form.html",
        db,
        form_values={
            "category": category if category in CATEGORIES else "",
            "description": description[:2000],
            "hours": min(max(hours, 1), 24),
            "company_name": user.company_name,
            "inn": user.inn,
            "kpp": user.kpp,
            "legal_address": user.legal_address,
        },
    )


@router.post("/orders/new", response_class=HTMLResponse, name="create_order")
async def create_order(request: Request, db: Session = Depends(get_db)) -> Response:
    try:
        form = await request.form()
        require_csrf(request, safe_form_value(form, "csrf_token"))
        user = _require_page_user(request, db)
        if user.role not in {"client", "admin"}:
            raise HTTPException(status_code=403, detail="Заявку может создать заказчик.")
        payload = OrderInput.model_validate(
            {
                "category": safe_form_value(form, "category"),
                "district": safe_form_value(form, "district", "Центральный АО"),
                "description": safe_form_value(form, "description"),
                "address": safe_form_value(form, "address"),
                "lat": _optional_float(safe_form_value(form, "lat"), 54.9893),
                "lon": _optional_float(safe_form_value(form, "lon"), 73.3682),
                "work_date": _parse_datetime(safe_form_value(form, "work_date")),
                "hours": safe_form_value(form, "hours", "4"),
                "distance_km": safe_form_value(form, "distance_km", "0"),
            }
        )
        hourly_rate, total = estimate_price(
            db,
            payload.category,
            payload.hours,
            payload.distance_km,
        )
        order = Order(
            client_id=user.id,
            category=payload.category,
            district=payload.district,
            description=payload.description,
            address=payload.address,
            lat=payload.lat,
            lon=payload.lon,
            work_date=payload.work_date,
            hours=payload.hours,
            distance_km=payload.distance_km,
            estimated_price=total,
            status="open",
            company_name=safe_form_value(form, "company_name", user.company_name)[:200],
            inn=safe_form_value(form, "inn", user.inn)[:12],
            kpp=safe_form_value(form, "kpp", user.kpp)[:12],
            legal_address=safe_form_value(
                form, "legal_address", user.legal_address
            )[:255],
        )
        db.add(order)
        db.commit()
        db.refresh(order)
        notification = notify_new_order(order, user)
        request.session["order_notice"] = notification["status"]
        _flash(
            request,
            f"Заявка №{order.id} опубликована. Ориентир — {total:,.0f} ₽ "
            f"(ставка {hourly_rate:,.0f} ₽/ч, минимум учтён).",
        )
        return _redirect(f"/orders/{order.id}")
    except ValueError as exc:
        return _render(
            request,
            "order_form.html",
            db,
            status_code=422,
            form_values=dict(form) if "form" in locals() else {},
            error=str(exc),
        )
    except HTTPException:
        raise


@router.get("/orders/{order_id}", response_class=HTMLResponse, name="order_detail")
def order_detail(
    order_id: int,
    request: Request,
    db: Session = Depends(get_db),
) -> HTMLResponse:
    order = db.scalar(
        select(Order)
        .options(
            joinedload(Order.client),
            joinedload(Order.bids).joinedload(Bid.owner),
            joinedload(Order.bids).joinedload(Bid.vehicle),
        )
        .where(Order.id == order_id)
    )
    if not order:
        raise HTTPException(status_code=404, detail="Заявка не найдена.")
    user = get_current_user(request, db)
    if not user:
        return _redirect(f"/login?next=/orders/{order_id}")
    if user and user.role == "client" and order.client_id != user.id:
        raise HTTPException(status_code=403, detail="Это заявка другого заказчика.")
    return _render(
        request,
        "order_detail.html",
        db,
        order=order,
        bids=order.bids,
        vehicles=(
            db.scalars(
                select(Vehicle).where(
                    Vehicle.owner_id == user.id,
                    Vehicle.status == "free",
                    Vehicle.is_approved.is_(True),
                )
            ).all()
            if user and user.role == "owner"
            else []
        ),
        selected_bid=next((bid for bid in order.bids if bid.id == order.selected_bid_id), None),
        invoice_url=(
            f"{ROUTE_PREFIX}/orders/{order.id}/invoice.pdf"
            if order.selected_bid_id and user and (user.role == "admin" or order.client_id == user.id)
            else ""
        ),
        telegram_status=request.session.pop("order_notice", ""),
    )


@router.post("/orders/{order_id}", response_class=HTMLResponse, name="order_action")
async def order_action(order_id: int, request: Request, db: Session = Depends(get_db)) -> Response:
    form = await request.form()
    require_csrf(request, safe_form_value(form, "csrf_token"))
    order = db.scalar(
        select(Order).where(Order.id == order_id).with_for_update()
    )
    if not order:
        raise HTTPException(status_code=404, detail="Заявка не найдена.")

    selected_bid_id = safe_form_value(form, "selected_bid_id")
    if selected_bid_id:
        client = _require_page_user(request, db, role="client")
        if order.client_id != client.id:
            raise HTTPException(status_code=403, detail="Это заявка другого заказчика.")
        try:
            bid_id = int(selected_bid_id)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Некорректный номер отклика.") from exc
        bid = db.scalar(
            select(Bid)
            .options(joinedload(Bid.vehicle))
            .where(Bid.id == bid_id, Bid.order_id == order_id)
        )
        if not bid:
            raise HTTPException(status_code=404, detail="Отклик не найден.")
        if order.status != "open" or bid.vehicle.status != "free" or not bid.vehicle.is_approved:
            raise HTTPException(status_code=409, detail="Отклик или техника больше недоступны.")
        order.selected_bid_id = bid.id
        order.status = "in_progress"
        bid.vehicle.status = "busy"
        db.commit()
        _flash(request, "Исполнитель выбран. Счёт доступен в деталях заявки.")
        return _redirect(f"/orders/{order.id}")

    owner = _require_page_user(request, db, role="owner")
    if order.status != "open":
        raise HTTPException(status_code=409, detail="Заявка уже не открыта.")
    try:
        vehicle_id = int(safe_form_value(form, "vehicle_id"))
        price = Decimal(safe_form_value(form, "price"))
    except Exception as exc:
        raise HTTPException(status_code=422, detail="Проверьте цену и выбранную технику.") from exc
    vehicle = db.scalar(
        select(Vehicle).where(
            Vehicle.id == vehicle_id,
            Vehicle.owner_id == owner.id,
            Vehicle.status == "free",
            Vehicle.is_approved.is_(True),
        )
    )
    if not vehicle:
        raise HTTPException(status_code=403, detail="Выберите свободную и подтверждённую технику из своего гаража.")
    if price <= 0:
        raise HTTPException(status_code=422, detail="Цена должна быть больше нуля.")
    db.add(
        Bid(
            order_id=order.id,
            owner_id=owner.id,
            vehicle_id=vehicle.id,
            price=price,
            comment=safe_form_value(form, "comment"),
        )
    )
    db.commit()
    _flash(request, "Отклик отправлен заказчику.")
    return _redirect(f"/orders/{order.id}")


@router.post("/bids", response_class=HTMLResponse, name="create_bid")
async def create_bid(request: Request, db: Session = Depends(get_db)) -> Response:
    form = await request.form()
    require_csrf(request, safe_form_value(form, "csrf_token"))
    owner = _require_page_user(request, db, role="owner")
    try:
        order_id = int(safe_form_value(form, "order_id"))
        vehicle_id = int(safe_form_value(form, "vehicle_id"))
        price = Decimal(safe_form_value(form, "price"))
        comment = safe_form_value(form, "comment")
    except Exception as exc:
        raise HTTPException(status_code=422, detail="Проверьте цену и выбранную технику.") from exc
    order = db.get(Order, order_id)
    vehicle = db.get(Vehicle, vehicle_id)
    if not order or order.status != "open":
        raise HTTPException(status_code=404, detail="Открытая заявка не найдена.")
    if not vehicle or vehicle.owner_id != owner.id:
        raise HTTPException(status_code=403, detail="Выберите технику из своего гаража.")
    if vehicle.status != "free" or not vehicle.is_approved:
        raise HTTPException(status_code=409, detail="Для отклика нужна свободная и подтверждённая техника.")
    if price <= 0:
        raise HTTPException(status_code=422, detail="Цена должна быть больше нуля.")
    db.add(Bid(order_id=order.id, owner_id=owner.id, vehicle_id=vehicle.id, price=price, comment=comment))
    db.commit()
    _flash(request, "Отклик отправлен заказчику.")
    return _redirect(f"/orders/{order.id}")


@router.post("/orders/{order_id}/select-bid/{bid_id}", response_class=HTMLResponse)
async def select_bid(
    order_id: int,
    bid_id: int,
    request: Request,
    db: Session = Depends(get_db),
) -> Response:
    form = await request.form()
    require_csrf(request, safe_form_value(form, "csrf_token"))
    client = _require_page_user(request, db, role="client")
    order = db.scalar(select(Order).where(Order.id == order_id, Order.client_id == client.id))
    bid = db.scalar(
        select(Bid)
        .options(joinedload(Bid.vehicle))
        .where(Bid.id == bid_id, Bid.order_id == order_id)
    )
    if not order or not bid:
        raise HTTPException(status_code=404, detail="Заявка или отклик не найдены.")
    if order.status != "open":
        raise HTTPException(status_code=409, detail="Эта заявка уже обрабатывается.")
    if bid.vehicle.status != "free" or not bid.vehicle.is_approved:
        raise HTTPException(status_code=409, detail="Выбранная техника больше недоступна.")
    order.selected_bid_id = bid.id
    order.status = "in_progress"
    bid.vehicle.status = "busy"
    db.commit()
    _flash(request, "Исполнитель выбран. Счёт доступен в деталях заявки.")
    return _redirect(f"/orders/{order.id}")


@router.get("/orders/{order_id}/invoice.pdf", name="invoice")
def invoice_pdf(
    order_id: int,
    request: Request,
    db: Session = Depends(get_db),
) -> Response:
    user = _require_page_user(request, db)
    order = db.scalar(
        select(Order)
        .options(joinedload(Order.client), joinedload(Order.bids).joinedload(Bid.vehicle))
        .where(Order.id == order_id)
    )
    if not order or (user.role != "admin" and order.client_id != user.id):
        raise HTTPException(status_code=404, detail="Счёт для этой заявки недоступен.")
    selected_bid = next((bid for bid in order.bids if bid.id == order.selected_bid_id), None)
    if not selected_bid:
        raise HTTPException(status_code=409, detail="Сначала выберите отклик исполнителя.")
    pdf = build_invoice_pdf(order, order.client, selected_bid, selected_bid.vehicle)
    return StreamingResponse(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="omsk-spetstech-invoice-{order.id}.pdf"'},
    )


@router.get("/login", response_class=HTMLResponse, name="login")
def login_page(request: Request, next: str = "/", db: Session = Depends(get_db)) -> HTMLResponse:
    return _render(request, "login.html", db, next_path=next)


@router.post("/login", response_class=HTMLResponse, name="login_submit")
async def login_submit(request: Request, db: Session = Depends(get_db)) -> Response:
    form = await request.form()
    require_csrf(request, safe_form_value(form, "csrf_token"))
    demo_role = safe_form_value(form, "demo_role")
    if demo_role in {"client", "owner", "admin"}:
        account = next((item for item in DEMO_ACCOUNTS if item["role"] == demo_role), None)
        demo_user = (
            db.scalar(select(User).where(User.email == account["email"]))
            if account
            else None
        )
        if demo_user and demo_user.is_active:
            request.session.clear()
            request.session["user_id"] = demo_user.id
            _flash(request, f"Демо-вход: {demo_user.full_name}.")
            next_path = safe_form_value(form, "next", "")
            if next_path.startswith("/") and not next_path.startswith("//"):
                if ROUTE_PREFIX and not next_path.startswith(ROUTE_PREFIX):
                    return _redirect(next_path)
                return RedirectResponse(next_path, status_code=303)
            return _redirect(
                "/admin"
                if demo_user.role == "admin"
                else "/cabinet/owner"
                if demo_user.role == "owner"
                else "/cabinet/client"
            )
        return _render(
            request,
            "login.html",
            db,
            status_code=503,
            error="Демо-данные не найдены. Сначала запустите seed.py.",
            next_path=safe_form_value(form, "next", ""),
        )
    email = safe_form_value(form, "email").lower()
    password = safe_form_value(form, "password")
    user = db.scalar(select(User).where(User.email == email))
    if not user or not user.is_active or not verify_password(password, user.password_hash):
        return _render(
            request,
            "login.html",
            db,
            status_code=401,
            error="Не удалось войти. Проверьте email и пароль.",
            next_path=safe_form_value(form, "next", "/"),
        )
    request.session.clear()
    request.session["user_id"] = user.id
    _flash(request, f"Здравствуйте, {user.full_name}.")
    next_path = safe_form_value(form, "next", "")
    if not next_path.startswith("/") or next_path.startswith("//"):
        next_path = ""
    if next_path:
        if ROUTE_PREFIX and not next_path.startswith(ROUTE_PREFIX):
            return _redirect(next_path)
        return RedirectResponse(next_path, status_code=303)
    return _redirect("/admin" if user.role == "admin" else "/cabinet/owner" if user.role == "owner" else "/cabinet/client")


@router.get("/register", response_class=HTMLResponse, name="register")
def register_page(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    return _render(request, "register.html", db)


@router.post("/register", response_class=HTMLResponse, name="register_submit")
async def register_submit(request: Request, db: Session = Depends(get_db)) -> Response:
    form = await request.form()
    require_csrf(request, safe_form_value(form, "csrf_token"))
    email = safe_form_value(form, "email").lower()
    password = safe_form_value(form, "password")
    role = safe_form_value(form, "role", "client")
    full_name = safe_form_value(form, "full_name")
    phone = safe_form_value(form, "phone")
    if role not in {"client", "owner"}:
        role = "client"
    if len(password) < 8 or len(full_name) < 2 or "@" not in email:
        return _render(
            request,
            "register.html",
            db,
            status_code=422,
            error="Укажите имя, корректный email и пароль не короче 8 символов.",
            form_values=dict(form),
        )
    if db.scalar(select(User.id).where(User.email == email)):
        return _render(
            request,
            "register.html",
            db,
            status_code=409,
            error="Этот email уже зарегистрирован.",
            form_values=dict(form),
        )
    user = User(
        role=role,
        full_name=full_name,
        phone=phone,
        email=email,
        password_hash=hash_password(password),
        company_name=safe_form_value(form, "company_name"),
        inn=safe_form_value(form, "inn"),
        balance=Decimal("1000.00"),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    request.session.clear()
    request.session["user_id"] = user.id
    _flash(request, "Аккаунт создан. Добро пожаловать в ОмскСпецТех.")
    return _redirect("/cabinet/owner" if role == "owner" else "/cabinet/client")


@router.post("/logout", response_class=HTMLResponse, name="logout")
async def logout(request: Request) -> Response:
    form = await request.form()
    require_csrf(request, safe_form_value(form, "csrf_token"))
    request.session.clear()
    return _redirect("/")


@router.get("/cabinet/client", response_class=HTMLResponse, name="client_dashboard")
def client_dashboard(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    user = _require_page_user(request, db, role="client")
    orders = db.scalars(
        select(Order)
        .options(joinedload(Order.bids).joinedload(Bid.owner), joinedload(Order.bids).joinedload(Bid.vehicle))
        .where(Order.client_id == user.id)
        .order_by(Order.created_at.desc())
    ).unique().all()
    return _render(request, "client_dashboard.html", db, orders=orders)


@router.post("/profile/company", response_class=HTMLResponse, name="company_profile_update")
async def company_profile_update(request: Request, db: Session = Depends(get_db)) -> Response:
    form = await request.form()
    require_csrf(request, safe_form_value(form, "csrf_token"))
    user = _require_page_user(request, db)
    if user.role not in {"client", "owner"}:
        raise HTTPException(status_code=403, detail="Профиль компании доступен участникам.")

    company_name = safe_form_value(form, "company_name")[:200]
    inn = "".join(character for character in safe_form_value(form, "inn") if character.isdigit())
    kpp = "".join(character for character in safe_form_value(form, "kpp") if character.isdigit())
    legal_address = safe_form_value(form, "legal_address")[:255]
    dashboard_path = "/cabinet/client" if user.role == "client" else "/cabinet/owner"
    if inn and len(inn) not in {10, 12}:
        _flash(request, "ИНН должен содержать 10 или 12 цифр.", "error")
        return _redirect(dashboard_path)
    if kpp and len(kpp) != 9:
        _flash(request, "КПП должен содержать 9 цифр.", "error")
        return _redirect(dashboard_path)

    user.company_name = company_name
    user.inn = inn
    user.kpp = kpp
    user.legal_address = legal_address
    db.commit()
    _flash(request, "Реквизиты компании сохранены.")
    return _redirect(dashboard_path)


@router.get("/cabinet/owner", response_class=HTMLResponse, name="owner_dashboard")
def owner_dashboard(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    owner = _require_page_user(request, db, role="owner")
    vehicles = db.scalars(select(Vehicle).where(Vehicle.owner_id == owner.id).order_by(Vehicle.created_at.desc())).all()
    bids = db.scalars(
        select(Bid)
        .options(joinedload(Bid.order).joinedload(Order.client), joinedload(Bid.vehicle))
        .where(Bid.owner_id == owner.id)
        .order_by(Bid.created_at.desc())
    ).all()
    open_orders = db.scalars(
        select(Order)
        .where(Order.status == "open")
        .order_by(Order.created_at.desc())
        .limit(12)
    ).all()
    return _render(
        request,
        "owner_dashboard.html",
        db,
        vehicles=vehicles,
        owner_vehicles=vehicles,
        orders=open_orders,
        open_orders=open_orders,
        bids=bids,
    )


@router.get("/vehicles/new", response_class=HTMLResponse, name="vehicle_form")
def vehicle_form(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    _require_page_user(request, db, role="owner")
    return _render(request, "vehicle_form.html", db, form_values={})


@router.post("/vehicles/new", response_class=HTMLResponse, name="vehicle_create")
async def vehicle_create(request: Request, db: Session = Depends(get_db)) -> Response:
    form = await request.form()
    require_csrf(request, safe_form_value(form, "csrf_token"))
    owner = _require_page_user(request, db, role="owner")
    photo: tuple[bytes, str] | None = None
    try:
        photo = await _read_vehicle_photo(form)
        specs: dict[str, str] = {}
        raw_specs = safe_form_value(form, "specs_json")
        if raw_specs:
            try:
                parsed_specs = json.loads(raw_specs)
                if not isinstance(parsed_specs, dict):
                    raise ValueError("Характеристики должны быть JSON-объектом.")
                specs = {str(key)[:80]: str(value)[:250] for key, value in parsed_specs.items()}
            except json.JSONDecodeError:
                for line in raw_specs.splitlines():
                    if ":" in line:
                        key, value = line.split(":", 1)
                        if key.strip() and value.strip():
                            specs[key.strip()[:80]] = value.strip()[:250]
                if not specs:
                    specs["Описание"] = raw_specs[:500]
        payload = VehicleInput.model_validate(
            {
                "category": safe_form_value(form, "category"),
                "title": safe_form_value(form, "title"),
                "specs_json": specs,
                "price_per_hour": safe_form_value(form, "price_per_hour"),
                "min_hours": safe_form_value(form, "min_hours", "4"),
                "district": safe_form_value(form, "district"),
                "lat": _optional_float(safe_form_value(form, "lat"), 54.9893),
                "lon": _optional_float(safe_form_value(form, "lon"), 73.3682),
                "photo_url": safe_form_value(form, "photo_url"),
            }
        )
    except Exception as exc:
        return _render(
            request,
            "vehicle_form.html",
            db,
            status_code=422,
            error=str(exc),
            form_values=dict(form),
        )
    try:
        photo_url = (
            await run_in_threadpool(save_vehicle_photo, photo[0], photo[1])
            if photo
            else payload.photo_url
        )
    except PhotoStorageError as exc:
        return _render(
            request,
            "vehicle_form.html",
            db,
            status_code=503,
            error=str(exc),
            form_values=dict(form),
        )
    vehicle = Vehicle(
        owner_id=owner.id,
        category=payload.category,
        title=payload.title,
        specs_json=payload.specs_json,
        price_per_hour=payload.price_per_hour,
        min_hours=payload.min_hours,
        district=payload.district,
        lat=payload.lat,
        lon=payload.lon,
        status="free",
        photo_url=photo_url,
        is_approved=False,
    )
    db.add(vehicle)
    try:
        db.commit()
    except Exception:
        db.rollback()
        if photo:
            await run_in_threadpool(delete_vehicle_photo, photo_url)
        raise
    _flash(request, "Техника добавлена и отправлена на модерацию.")
    return _redirect("/cabinet/owner")


@router.post("/vehicles/{vehicle_id}/photo", response_class=HTMLResponse, name="vehicle_photo_upload")
async def vehicle_photo_upload(
    vehicle_id: int,
    request: Request,
    db: Session = Depends(get_db),
) -> Response:
    form = await request.form()
    require_csrf(request, safe_form_value(form, "csrf_token"))
    owner = _require_page_user(request, db, role="owner")
    vehicle = db.scalar(
        select(Vehicle).where(Vehicle.id == vehicle_id, Vehicle.owner_id == owner.id)
    )
    if not vehicle:
        raise HTTPException(status_code=404, detail="Техника не найдена.")
    try:
        photo = await _read_vehicle_photo(form)
        if not photo:
            raise ValueError("Выберите файл фотографии.")
        new_photo_url = await run_in_threadpool(save_vehicle_photo, photo[0], photo[1])
    except (ValueError, PhotoStorageError) as exc:
        _flash(request, str(exc), "error")
        return _redirect("/cabinet/owner")

    old_photo_url = vehicle.photo_url
    vehicle.photo_url = new_photo_url
    try:
        db.commit()
    except Exception:
        db.rollback()
        await run_in_threadpool(delete_vehicle_photo, new_photo_url)
        raise
    if old_photo_url != new_photo_url:
        await run_in_threadpool(delete_vehicle_photo, old_photo_url)
    _flash(request, "Фотография техники обновлена.")
    return _redirect("/cabinet/owner")


@router.post("/vehicles/{vehicle_id}/status", response_class=HTMLResponse)
async def vehicle_status(
    vehicle_id: int,
    request: Request,
    db: Session = Depends(get_db),
) -> Response:
    form = await request.form()
    require_csrf(request, safe_form_value(form, "csrf_token"))
    owner = _require_page_user(request, db, role="owner")
    vehicle = db.scalar(select(Vehicle).where(Vehicle.id == vehicle_id, Vehicle.owner_id == owner.id))
    if not vehicle:
        raise HTTPException(status_code=404, detail="Техника не найдена.")
    new_status = safe_form_value(
        form,
        "status",
        "busy" if vehicle.status == "free" else "free",
    )
    if new_status not in VEHICLE_STATUSES:
        raise HTTPException(status_code=422, detail="Недопустимый статус техники.")
    if new_status == "free" and not vehicle.is_approved:
        raise HTTPException(status_code=409, detail="Сначала дождитесь модерации техники.")
    vehicle.status = new_status
    db.commit()
    _flash(request, f"Статус «{vehicle.title}» обновлён.")
    return _redirect("/cabinet/owner")


@router.get("/admin", response_class=HTMLResponse, name="admin_dashboard")
def admin_dashboard(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    _require_page_user(request, db, role="admin")
    users = db.scalars(select(User).order_by(User.created_at.desc())).all()
    vehicles = db.scalars(
        select(Vehicle).options(joinedload(Vehicle.owner)).order_by(Vehicle.is_approved.asc(), Vehicle.created_at.desc())
    ).all()
    orders = db.scalars(
        select(Order)
        .options(joinedload(Order.client))
        .order_by(Order.created_at.desc())
        .limit(100)
    ).all()
    district_counts = db.execute(
        select(Vehicle.district, func.count(Vehicle.id))
        .group_by(Vehicle.district)
        .order_by(func.count(Vehicle.id).desc())
    ).all()
    status_counts = db.execute(
        select(Order.status, func.count(Order.id)).group_by(Order.status)
    ).all()
    order_count = db.scalar(select(func.count(Order.id))) or 0
    open_count = db.scalar(select(func.count(Order.id)).where(Order.status == "open")) or 0
    return _render(
        request,
        "admin.html",
        db,
        users=users,
        vehicles=vehicles,
        orders=orders,
        district_counts=district_counts,
        status_counts=status_counts,
        order_count=order_count,
        open_count=open_count,
        pending_vehicle_count=sum(1 for vehicle in vehicles if not vehicle.is_approved),
    )


@router.post("/admin/vehicles/{vehicle_id}/moderate", response_class=HTMLResponse)
async def moderate_vehicle(
    vehicle_id: int,
    request: Request,
    db: Session = Depends(get_db),
) -> Response:
    form = await request.form()
    require_csrf(request, safe_form_value(form, "csrf_token"))
    _require_page_user(request, db, role="admin")
    vehicle = db.get(Vehicle, vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="Техника не найдена.")
    action = safe_form_value(form, "action")
    if action not in {"approve", "reject"}:
        raise HTTPException(status_code=422, detail="Неизвестное действие модерации.")
    vehicle.is_approved = action == "approve"
    if action == "reject":
        vehicle.status = "repair"
    db.commit()
    _flash(request, "Модерация техники завершена.")
    return _redirect("/admin")


@router.post("/admin/users/{user_id}/toggle", response_class=HTMLResponse)
async def toggle_user(
    user_id: int,
    request: Request,
    db: Session = Depends(get_db),
) -> Response:
    form = await request.form()
    require_csrf(request, safe_form_value(form, "csrf_token"))
    admin = _require_page_user(request, db, role="admin")
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Пользователь не найден.")
    if user.id == admin.id:
        raise HTTPException(status_code=409, detail="Нельзя отключить собственную учётную запись.")
    user.is_active = not user.is_active
    db.commit()
    _flash(request, "Статус пользователя обновлён.")
    return _redirect("/admin")


@router.post("/api/ai-recommend")
def ai_recommend(payload: AIRecommendInput, db: Session = Depends(get_db)) -> JSONResponse:
    return JSONResponse(
        recommend_equipment(
            payload.description,
            db,
            hours=payload.hours,
            base_path=ROUTE_PREFIX,
            asset_version=static_asset_version(),
        )
    )


@router.get("/api/dadata/company/{inn}")
def dadata_company_lookup(inn: str) -> JSONResponse:
    try:
        return JSONResponse(find_company_by_inn(inn))
    except (ValueError, LookupError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/api/company-lookup")
def company_lookup(payload: CompanyLookupInput) -> JSONResponse:
    try:
        return JSONResponse(find_company_by_inn(payload.inn))
    except (ValueError, LookupError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
