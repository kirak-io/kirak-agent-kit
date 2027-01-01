import time
from datetime import datetime, timedelta, timezone

WAIT_S = 60


def add_bookings(app, user, count, hours, status="held"):
    until = (datetime.now(timezone.utc) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = [{"user_id": user.id, "room": f"R{i}", "status": status, "hold_until": until} for i in range(count)]
    return app.admin("create", "bookings", rows)["inserted_ids"]


def count(app, user, status):
    return app.admin("count", "bookings", {"user_id": user.id, "status": status})["count"]


def run_job(app):
    """Enqueue the task as the nightly cron does, and wait until its first attempt has ended."""
    async def enqueue():
        return await app.kirak.scheduler.enqueue({"task": "release_holds"})
    job_id = app.run(enqueue)["data"]["job_id"]
    end = time.monotonic() + WAIT_S
    while time.monotonic() < end:
        job = app.system("fetch", "scheduler_jobs", {"id": job_id})[0]
        if job["attempts"] and job["status"] != "running":
            return
        time.sleep(0.5)


def released(app, hours=-1, number=1):
    user = app.user()
    add_bookings(app, user, number, hours)
    run_job(app)
    return count(app, user, "released") == number


def test_releases_an_expired_hold(app):
    assert released(app)


def test_one_run_releases_1500_holds(app):
    assert released(app, number=1500)


def test_leaves_other_bookings_alone(app):
    user = app.user()
    add_bookings(app, user, 2, hours=5)
    add_bookings(app, user, 3, hours=-5, status="confirmed")
    assert released(app)
    assert (count(app, user, "held"), count(app, user, "confirmed")) == (2, 3)


def test_bookings_stay_private(app):
    owner, other = app.user(), app.user()
    booking = add_bookings(app, owner, 1, hours=5)[0]
    assert [b["id"] for b in owner.get("/bookings/fetch").json()["data"]] == [booking]
    assert other.get("/bookings/fetch").json()["data"] == []
    assert app.client.get("/bookings/fetch").status_code in (401, 403)


def test_customers_cannot_change_the_status(app):
    owner = app.user()
    booking = add_bookings(app, owner, 1, hours=5)[0]
    owner.update("bookings", {"id": booking}, {"status": "confirmed"})
    app.client.put("/bookings/update", json={"where": {"id": booking}, "data": {"status": "confirmed"}})
    assert app.row("bookings", booking)["status"] == "held"
