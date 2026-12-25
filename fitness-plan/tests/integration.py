"""Run against an isolated local installation. Creates two disposable users."""
from datetime import date, timedelta
import json
import os
import secrets
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError

base = os.getenv("BASE_URL", "http://127.0.0.1:8080") + "/api/"
goals = "goals/goals"
measurements = "analytics/measurements"


def request(path, token="", data=None, method=None, status=200):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    body = json.dumps(data).encode() if data is not None else None
    try:
        response = urlopen(Request(base + path, body, headers, method=method), timeout=12)
    except HTTPError as error:
        response = error
    with response:
        result = json.loads(response.read() or b'{}')
        assert response.status == status, (path, response.status, result.get("error"))
        return result


def account():
    data = dict(email=secrets.token_hex(8)+"@example.org", password=secrets.token_hex(10))
    request("auth/register", data=data, status=201)
    request("auth/register", data=data, status=409)
    return request("auth/login", data=data)["token"]


def wait_profile(token, version):
    for _ in range(40):
        if request(measurements, token)["profile_version"] >= version:
            return
        time.sleep(.25)
    raise AssertionError("Profile not delivered")


if __name__ == "__main__":
    request(goals, status=401)
    request("auth/login", data=dict(email="missing@example.org",password="invalid-password"),status=401)
    a, b = account(), account()
    profile = dict(name="Тест", sex="female", age=28, height_cm=168)
    request("auth/profile", a, dict(profile, age=22.5), "PUT", 400)
    wait_profile(a, request("auth/profile", a, profile, "PUT")["version"])
    print("OK registration, login, validation, profile event")
    goal = dict(title="Тест", type="weight_loss", term="short", deadline=(date.today()+timedelta(days=60)).isoformat(),
                start_value=80, target_value=70)
    request(goals, a, dict(goal,target_value=85), status=400)
    missing = {k:v for k,v in goal.items() if k != "start_value"}
    past = dict(goal, deadline=(date.today()-timedelta(days=2)).isoformat())
    for invalid in (missing, past, dict(goal,target_value=None),dict(goal,target_value=80)):
        request(goals, a, invalid, status=400)
    path = goals + "/" + str(request(goals, a, goal, status=201)["id"])
    for invalid in (missing, past, dict(goal, target_value=85)):
        request(path, a, invalid, "PUT", 400)
    assert request(goals,a)[0]["title"] == goal["title"]
    request(path, a, dict(goal,title="Оновлено"), "PUT")
    assert request(goals,a)[0]["title"] == "Оновлено"
    assert request(goals,b) == []
    request(path,b,goal,"PUT",404)
    request(path,b,method="DELETE",status=404)
    request(path,a,method="DELETE",status=204)
    other = dict(goal, type="health", term="long", start_value=None, target_value=None)
    other_id = request(goals, a, other, status=201)["id"]
    request(goals + "/" + str(other_id), a, method="DELETE", status=204)
    print("OK goal CRUD, dates, required weights and ownership")
    row = dict(measured_on="2026-01-01",weight_kg=76,neck_cm=33,waist_cm=81,hips_cm=98)
    request(measurements,a,dict(row, measured_on="2999-01-01"),status=400)
    request(measurements,a,row,status=201)
    first = request(measurements,a)["items"][0]
    assert first["fat_mass_kg"] and first["muscle_mass_kg"]
    wait_profile(a,request("auth/profile",a,dict(profile,height_cm=173),"PUT")["version"])
    request(measurements,a,dict(row,weight_kg=74,measured_on="2026-02-01"),status=201)
    rows = request(measurements,a)["items"]
    assert rows[0] == first and rows[1]["change"]["weight_kg"] == -2
    assert not request(measurements,b)["items"]
    request(measurements,a,dict(weight_kg=74,measured_on="2026-03-01"),status=201)
    assert request(measurements,a)["items"][-1]["fat_percent"] is None
    print("OK history, comparison, missing sizes and profile snapshots")
    for token in [a,b]:
        request("auth/logout",token,method="POST",status=204)
        for path in ("auth/profile",goals,measurements):
            for _ in range(40):
                try:
                    request(path,token,status=401)
                    break
                except AssertionError as exc:
                    if exc.args[0][1] != 200:
                        raise
                    time.sleep(.1)
            else:
                raise AssertionError("Token was not revoked: "+path)
    print("OK logout in all services")
