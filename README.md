# ОмскСпецТех

Демо-портал аренды спецтехники и грузоперевозок в Омске и Омской области. Приложение использует FastAPI, SQLAlchemy, PostgreSQL и Jinja2. Визуальные улучшения работают через Tailwind CDN и Alpine.js.

## Переменные окружения

- `DATABASE_URL` — PostgreSQL, обязателен.
- `SESSION_SECRET` — длинный случайный ключ сессий; обязателен при `APP_ENV=production`.
- `APP_ENV` — `development` или `production`.
- `BASE_PATH` — `/omsk-spetstech/` для превью Replit, `/` для домена на Beget/Yandex Cloud.
- `YANDEX_MAPS_API_KEY` — необязательный браузерный ключ Яндекс.Карт. Без него карта использует Leaflet/OpenStreetMap.
- `DADATA_API_KEY` — необязательный ключ DaData. Без него включается демонстрационный ответ.
- `TELEGRAM_BOT_TOKEN` и `TELEGRAM_CHAT_ID` — необязательные настройки уведомлений.

Не добавляйте реальные ключи в код или репозиторий. На Beget и Yandex Cloud задавайте их в переменных окружения.

## Локальный запуск в Replit

Рабочая область уже использует встроенный PostgreSQL через `DATABASE_URL`.

```bash
cd artifacts/omsk-spetstech
../../.pythonlibs/bin/python seed.py
../../.pythonlibs/bin/uvicorn main:app --host 0.0.0.0 --port 8000
```

`seed.py` запускается отдельно и идемпотентно создаёт таблицы/демо-данные только один раз. Приложение не выполняет DDL при старте.

## Демо-вход

Одинаковый пароль для трёх публичных тестовых учётных записей: `DemoOmsk2026!`.

- Заказчик: `client@omskspetstech.ru`
- Владелец техники: `owner@omskspetstech.ru`
- Администратор: `admin@omskspetstech.ru`

Это общедоступные демо-учётные записи. Не используйте их с реальными данными. Реквизиты в PDF также помечены как демонстрационные.

## Beget и Yandex Cloud

1. Установите зависимости из `requirements.txt` в Python 3.11+ окружение.
2. Создайте PostgreSQL и задайте `DATABASE_URL`, `SESSION_SECRET`, `APP_ENV=production`, `BASE_PATH=/`.
3. Для домена с корневым каталогом укажите Passenger WSGI entry point `passenger_wsgi.py`.
4. Один раз выполните `python seed.py` из каталога приложения.
5. Для локального ASGI-сервера запускайте `uvicorn main:app --host 0.0.0.0 --port $PORT`.

Демо-ООО, банковские реквизиты и аккаунты не являются настоящими. Оплата не проводится.
