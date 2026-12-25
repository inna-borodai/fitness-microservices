# API «Темп»

Базова адреса в Compose — http://127.0.0.1:8080/api/. Тіло запиту та відповіді у JSON. Крім реєстрації і входу, потрібен заголовок Authorization зі значенням Bearer та токеном через пробіл.

| Метод | Шлях | Поля запиту | Успішна відповідь |
|---|---|---|---|
| POST | auth/register | email, password | 201, id |
| POST | auth/login | email, password | 200, token |
| POST | auth/logout | — | 204 |
| GET | auth/profile | — | 200, профіль |
| PUT | auth/profile | name, age, sex, height_cm | 200, профіль і version |
| GET | goals/goals | — | 200, список цілей |
| POST | goals/goals | type, term, title, deadline, start_value, target_value | 201, ціль |
| PUT | goals/goals/{id} | усі поля цілі | 200, ціль |
| DELETE | goals/goals/{id} | — | 204 |
| POST | analytics/measurements | measured_on, weight_kg, необов’язкові neck_cm, chest_cm, waist_cm, hips_cm | 201, id |
| GET | analytics/measurements | — | 200, profile_ready, profile_version, items |

Дати передаються у форматі РРРР-ММ-ДД. Стать — female або male. Тип цілі — weight_loss, muscle_gain або health. Тривалість — short або long. Під час створення та редагування deadline має бути не раніше поточної дати за Києвом. Для weight_loss обов’язкові обидві ваги у кг, 25 ≤ target_value < start_value ≤ 400. Для інших типів start_value не передається або дорівнює null, а target_value необов’язкове. Прогрес враховує останній замір за датою незалежно від дати створення цілі. Числові поля передаються числами.

Приклад створення цілі через POST /api/goals/goals

```json
{"type":"weight_loss","term":"short","title":"Досягти ваги 65 кг","start_value":72,"target_value":65,"deadline":"2027-03-01"}
```

Приклад створення заміру через POST /api/analytics/measurements

```json
{"measured_on":"2026-11-29","weight_kg":68.4,"neck_cm":32,"waist_cm":75.5,"hips_cm":97.5}
```

Коди помилок включають 400 для помилок введення, 401 для недійсної сесії, 404 для відсутньої або чужої цілі, 409 для повторної адреси чи відсутнього профілю, 429 для надто частих спроб входу та 503 для недоступного брокера під час виходу.
