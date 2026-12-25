# «Темп» — фітнес-план

## Архітектура

```mermaid
flowchart LR
  U[Браузер] --> F[frontend / nginx :8080]
  F --> A[auth]
  F --> G[goals]
  F --> N[analytics]
  A --> DA[(БД auth)]
  G --> DG[(БД goals)]
  N --> DN[(БД analytics)]
  A -- події --> R{{RabbitMQ}}
  R -- user.logged_out --> G
  R -- user.logged_out, user.profile_updated --> N
  P[Prometheus] -- /metrics --> A & G & N
  Gr[Grafana :3000] --> P
```

Три БД розміщені в одному контейнері PostgreSQL, у кожної окремий користувач.

## Перший запуск

Потрібні Docker Desktop із Compose v2, Python 3.9+ та вільні порти 8080, 3000 і 15672. Розпакуйте архів і відкрийте термінал у папці з docker-compose.yml. Під час першого збирання потрібен доступ до інтернету.

```sh
python3 setup_env.py
docker compose up -d --build --wait
docker compose ps
```

Сценарій створює локальний файл .env за переліком ключів у .env.example і не змінює наявний файл. Не публікуйте .env або .local. Збережіть .env для повторного запуску з наявним томом PostgreSQL.

- Застосунок — http://127.0.0.1:8080. На новій інсталяції створіть обліковий запис.
- Grafana — http://127.0.0.1:3000. Логін admin, пароль зі змінної GRAFANA_PASSWORD.
- RabbitMQ — http://127.0.0.1:15672. Дані для входу задають RABBITMQ_USER і RABBITMQ_PASSWORD.

## Secure-by-Design

- паролі зберігаються лише як хеш із сіллю;
- JWT живе 1 годину; вихід відкликає токен у всіх сервісах (подія в RabbitMQ);
- кожен запит обмежений даними власника токена, SQL параметризований, вхідні дані перевіряються;
- секрети лише у `.env`; контейнери власних сервісів працюють не від root;
- обмеження частоти спроб входу, заголовок CSP, назовні відкриті тільки локальні порти у Compose.

Обмеження навчальної версії: без HTTPS, спільний секрет JWT (HS256).

## Скріншоти

Знімки інтерфейсу — у `docs/screenshots/` (вхід, профіль, цілі, фізична форма).

## Перевірка та демонстрація

Коли контейнери готові, запустіть інтеграційний тест. У разі успіху буде чотири рядки OK.

```sh
python3 tests/integration.py
```

Тести створюють два нові облікові записи з випадковими адресами в домені example.org. Потрібен Python 3.9+. Для зупинки без видалення даних виконайте `docker compose stop`. Повторний запуск — `docker compose up -d --wait`. Команда з прапорцем -v видаляє дані, тому не використовуйте її для звичайного перезапуску.

1. Зареєструйтесь і заповніть профіль. Дочекайтесь передачі параметрів до analytics.
2. Додайте два заміри за різні дні. Для оцінки складу тіла заповніть обхвати шиї, талії та стегон.
3. Виберіть початковий і кінцевий заміри. Графік показує послідовні заміри з однаковим кроком між точками.
4. Створіть ціль схуднення. Наприклад, при початковій вазі 80 кг, цільовій 70 кг і останньому замірі 76 кг результат становить 40%. Інші типи цілей не мають автоматичного розрахунку.
5. Відкрийте Grafana → Dashboards → Fitness: сервіси. Перевірте стан трьох сервісів. У RabbitMQ → Queues and Streams є черги analytics.events і goals.events.

Збереження профілю створює запис у profile_events у тій самій транзакції. Фоновий потік повторює публікацію до підтвердження брокером. Analytics застосовує лише новіші версії. Для нових замірів зберігається копія параметрів профілю. Для давніх записів без копії використовується поточний профіль. Відкликання JWT асинхронне. Сховище RabbitMQ у Kubernetes тимчасове, тому повної гарантії доставки після втрати вузла немає.

## Локальний Kubernetes через kind

На комп’ютері для захисту конфігурація кластера fitness-study вже збережена у .local/config. Після запуску Docker Desktop виконайте в корені проєкту:

```sh
export KUBECONFIG="$PWD/.local/config"
kubectl config current-context
kubectl get pods
```

Має відображатися kind-fitness-study. Дочекайтеся 1/1 Running для всіх восьми подів. Під час холодного старту 40-wait-services.sh перевіряє auth/health, goals/ready та analytics/ready на порту 8000 і чекає готовності сервісів до запуску Nginx. Якщо кластер уже працює, перейдіть до перевірки через порт 18080.

### Новий кластер або оновлення образів

Для нового комп’ютера встановіть kubectl та kind. Перевірено з kind v0.27.0 на Apple Silicon. Виконайте перший запуск вище. На навчальному Mac локальна утиліта розміщена у .local/kind-darwin-arm64. В архів локальні утиліти не входять.

```sh
mkdir -p .local
export KUBECONFIG="$PWD/.local/config"
KIND=kind
if [ -x .local/kind-darwin-arm64 ]; then KIND=./.local/kind-darwin-arm64; fi
# Лише для створення нового кластера
"$KIND" create cluster --name fitness-study --kubeconfig "$KUBECONFIG"
```

Для завантаження образів і конфігурації використовуйте лише контекст kind-fitness-study. Для x86-64 замініть linux/arm64 на linux/amd64.

```sh
export KUBECONFIG="$PWD/.local/config"
docker compose build
docker save --platform linux/arm64 fitness-auth:1.0 fitness-goals:1.1 fitness-analytics:1.0 fitness-frontend:1.1 | docker exec -i fitness-study-control-plane ctr -n k8s.io images import -
kubectl --context kind-fitness-study apply -k .
kubectl --context kind-fitness-study get pods
```

Якщо образи зібрано повторно з тими самими тегами, після імпорту виконайте `kubectl --context kind-fitness-study rollout restart deployment/auth deployment/goals deployment/analytics deployment/frontend`.

### Перевірка через порт 18080

```sh
export KUBECONFIG="$PWD/.local/config"
kubectl --context kind-fitness-study wait --for=condition=Ready pod --all --timeout=180s
kubectl --context kind-fitness-study port-forward svc/frontend 18080:8080
```

Відкрийте http://127.0.0.1:18080. У другому терміналі з каталогу проєкту виконайте `BASE_URL=http://127.0.0.1:18080 python3 tests/integration.py`. Кластер і Compose мають різні бази. Ctrl+C у першому терміналі завершує перенаправлення порту.
