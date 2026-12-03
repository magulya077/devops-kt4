# КТ4. «Бюро находок» — API и PostgreSQL

Сервис хранит заявления о потерянных вещах. В записи есть номер заявителя `applicant_id`, название вещи `item`, место потери `place`, число дней с момента потери `days_ago` и признак находки `found`. PostgreSQL назначает каждой записи `id`.

## Запуск

Нужны Docker с Linux-контейнерами и Compose v2. Maven и Java 21 используются внутри двухэтапной сборки. Скопируйте `.env.example` в `.env` и заполните `POSTGRES_PASSWORD` для локальной базы.

```bash
docker --version
docker compose version
docker run --rm hello-world
docker compose config --quiet
docker compose up -d --build
docker compose ps
docker compose logs api db
```

API доступно на `http://localhost:8080`. Если порт 8080 занят, укажите другой через `API_PORT` и замените порт в запросах ниже. В статусе Compose должны быть запущены оба сервиса и у PostgreSQL должен появиться статус `healthy`.

## Маршруты

| Метод | Путь | Результат |
| --- | --- | --- |
| GET | `/health` | `200` при доступной базе, `503` при ошибке соединения или запроса |
| GET | `/lost-items` | `200`, список заявлений |
| GET | `/lost-items/{id}` | `200`, заявление по номеру |
| POST | `/lost-items` | `201`, созданное заявление и заголовок `Location` |
| PUT | `/lost-items/{id}` | `200`, изменённое заявление |
| DELETE | `/lost-items/{id}` | `204`, заявление удалено |

Запрос записи, которой нет, возвращает `404`. Некорректные данные при создании и обновлении дают `400`. Все значения в SQL передаются параметрами.

## Проверка CRUD

Команды рассчитаны на Bash. В примере база пустая. В существующей базе замените `1` и `2` на идентификаторы из ответов POST.

```bash
curl -i http://localhost:8080/health
curl -i -H 'Content-Type: application/json' -d '{"applicant_id":1,"item":"Ключи","place":"Библиотека","days_ago":2,"found":false}' http://localhost:8080/lost-items
curl -i -H 'Content-Type: application/json' -d '{"applicant_id":2,"item":"Зонт","place":"Аудитория","days_ago":1,"found":false}' http://localhost:8080/lost-items
curl -i http://localhost:8080/lost-items
curl -i http://localhost:8080/lost-items/1
curl -i -X PUT -H 'Content-Type: application/json' -d '{"applicant_id":1,"item":"Ключи","place":"Библиотека","days_ago":2,"found":true}' http://localhost:8080/lost-items/1
curl -i -X DELETE http://localhost:8080/lost-items/2
curl -i http://localhost:8080/lost-items
```

После DELETE ожидается `204 No Content`. Список должен содержать первое заявление с `found: true`, второе заявление должно исчезнуть.

## Проверка сохранения данных

```bash
docker compose down
docker compose ps
docker volume ls --filter label=com.docker.compose.volume=db_data
docker compose up -d
curl --retry 20 --retry-connrefused --retry-delay 2 -fsS http://localhost:8080/lost-items
docker compose exec -T db psql -U postgres -d app -c 'SELECT id, applicant_id, item, place, days_ago, found FROM lost_items ORDER BY id;'
```

Один и тот же обновлённый объект должен появиться в REST-ответе и результате запроса PostgreSQL. Команда `down` сохраняет именованный том. Флаг `--volumes` удаляет том вместе с данными, поэтому при проверке сохранения его не используют.

## Как работает Compose

- В сети `backend` имя `db` разрешается во внутренний адрес PostgreSQL. `localhost` внутри API указывал бы на контейнер самого API.
- `depends_on: service_healthy` откладывает запуск API до готовности PostgreSQL по `pg_isready`. База использует образ `postgres:16` и остаётся доступной из внутренней сети, у неё нет опубликованного порта.
- Том `db_data` смонтирован в `/var/lib/postgresql/data`. API получает параметры подключения из переменных окружения. Файл `.env` исключён из Git и контекста сборки.
- Первый этап Dockerfile компилирует JAR в образе Maven с JDK 21. Второй этап запускает готовый JAR в образе JRE 21 от непривилегированного пользователя.

## Автоматическая проверка

`python3 verify.py` выполняет полный сценарий в отдельном Compose-проекте. Проверка записывает исходный вывод команд и HTTP-ответов в `evidence/`. По завершении удаляются только её собственные контейнеры, сеть и тестовый том. На GitHub тот же сценарий запускает workflow **Verify Docker Compose**. Его материалы доступны в артефакте `kt4-evidence` на странице запуска в Actions.

Локальная проверка JAR с PostgreSQL 16.16 подтвердила все CRUD-маршруты, ответы `400` и `404` и сохранение записи после перезапуска API и базы. [Протокол локальной проверки](evidence/local-postgresql.txt).

## Результаты Docker Compose

[Проверка GitHub Actions №2](https://github.com/magulya077/devops-kt4/actions/runs/47086979212) завершилась успешно. Сервис `api` запустился на порту 8080, PostgreSQL получил статус `healthy`. Проверка подтвердила все операции CRUD, HTTP 204 после удаления и сохранение обновлённой записи после `docker compose down` и `docker compose up -d`.

[Изображения с выводом проверки](screenshots/README.md) · [Исходные журналы](evidence/)
