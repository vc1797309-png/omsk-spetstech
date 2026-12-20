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
- `YC_S3_BUCKET`, `YC_S3_ACCESS_KEY`, `YC_S3_SECRET_KEY` — необязательные ключи Yandex Object Storage. Если они полностью заданы, новые фото загружаются в S3; иначе файлы сохраняются локально в `static/uploads/`.
- `YC_S3_PREFIX` — необязательная переменная, по умолчанию `spetstech`.

Не добавляйте реальные ключи в код или репозиторий. На Beget и Yandex Cloud задавайте их в переменных окружения.

## Локальный запуск в Replit

Рабочая область уже использует встроенный PostgreSQL через `DATABASE_URL`.

```bash
cd artifacts/omsk-spetstech
../../.pythonlibs/bin/python seed.py
../../.pythonlibs/bin/uvicorn main:app --host 0.0.0.0 --port 8000
```

`seed.py` запускается отдельно и идемпотентно добавляет демо-данные. При старте приложение создаёт отсутствующие таблицы и применяет безопасные расширения схемы с колонками по умолчанию; демо-данные автоматически не загружаются.

## Возможности интерфейса

- На главной доступен AI-подбор техники с ориентировочным бюджетом и предзаполнением заявки. Ответ демонстрационный, он не заменяет консультацию диспетчера.
- Карта связывает округ, карточку техники, маркер, цену и переход к заявке. Координаты и время проезда показаны как примеры для Омска.
- Владельцы могут загружать JPG, PNG и WebP размером до 8 МБ. Сервер проверяет сигнатуру файла, меняет имя и сохраняет фото в `static/uploads/`.
- ИНН-компании можно подставить в форме заявки и в профиле владельца/заказчика. Без ключа DaData используется помеченный пример организации.
- PDF-счёт содержит реквизиты заказчика, отметку «Без НДС», сумму прописью, пример печати и подписи; документ явно помечен как демонстрационный и не предназначен для оплаты.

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

## Деплой в Yandex Cloud (Docker + Serverless + S3)

В репозитории есть `Dockerfile`, `.dockerignore` и GitHub Actions workflow
`.github/workflows/deploy-yandex-cloud.yml`. Он запускается при push в `main`
или вручную из вкладки **Actions**. Workflow собирает образ, отправляет его в
Yandex Container Registry и создаёт новую ревизию существующего Serverless Container.

### Что подготовить в Yandex Cloud

1. Создайте Container Registry и существующий Serverless Container.
2. Создайте сервисный аккаунт для запуска контейнера с доступом к базе данных и
   чтению публичных объектов из бакета.
3. Создайте сервисный аккаунт для GitHub Actions. Назначьте ему роли
   `container-registry.images.pusher`, `serverless.containers.editor` и
   `iam.serviceAccounts.user` для сервисного аккаунта запуска. Создайте для него
   авторизованный ключ в формате JSON.
4. Создайте PostgreSQL базу данных и задайте доступ к ней из Serverless Container.
5. Для загрузки фотографий создайте бакет Object Storage и статический ключ доступа.
   В бакет отправляются только изображения, загружаемые владельцами техники.

### GitHub Actions secrets и variables

Добавьте в настройках репозитория **Settings → Secrets and variables → Actions**:

Обязательные **Repository secrets**:

- `YC_CLOUD_ID` — идентификатор облака.
- `YC_FOLDER_ID` — идентификатор каталога облака.
- `YC_REGISTRY_ID` — идентификатор Container Registry.
- `YC_CONTAINER_ID` — идентификатор уже созданного Serverless Container.
- `YC_SERVICE_ACCOUNT_ID` — идентификатор сервисного аккаунта, от имени которого работает приложение.
- `YC_SA_JSON_CREDENTIALS` — полный JSON-ключ сервисного аккаунта GitHub Actions.
- `DATABASE_URL` — строка подключения к PostgreSQL.
- `SESSION_SECRET` — длинный случайный секрет для сессий.

Необязательные **Repository secrets**:

- `YC_S3_BUCKET`, `YC_S3_ACCESS_KEY`, `YC_S3_SECRET_KEY` — бакет и ключи Object Storage.
- `YANDEX_MAPS_API_KEY` — ключ Яндекс.Карт.
- `DADATA_API_KEY` — ключ DaData.
- `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` — Telegram-уведомления.

Необязательная **Repository variable**:

- `YC_S3_PREFIX` — префикс объектов в бакете; по умолчанию `spetstech`.

Не задавайте ключи и пароли в коде, Docker-образе или обычных GitHub variables.
Для публичной работы фотографий включите чтение загружаемых объектов; приложение
отправляет их с ACL `public-read`. Без ключей S3 остаётся локальное хранилище
`static/uploads/`, подходящее для Replit и совместимого виртуального хостинга.
Для Yandex Serverless Containers настройте все три ключа S3: локальные файлы
в контейнере не являются постоянным хранилищем и после перезапуска могут пропасть.

После успешного деплоя проверьте `https://<адрес-контейнера>/health`: ответ должен
быть `{"status":"ok"}`. PDF-счета формируются в памяти и передаются потоком,
временные файлы в каталоге приложения не создаются.
