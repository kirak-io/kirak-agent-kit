import pytest


class Team:
    """A company with an owner and two members. `boss` also is a plain member of a second company."""

    def __init__(self, app):
        self.app = app
        self.boss, self.ann, self.bob, self.outsider = (app.user() for _ in range(4))
        self.company = self.boss.create("companies", {"name": "one"}).json()["data"]["id"]
        self.second = self.outsider.create("companies", {"name": "two"}).json()["data"]["id"]
        for company, user in ((self.company, self.ann), (self.company, self.bob), (self.second, self.boss)):
            app.system("create", "auth_tenant_members", {"tenant_id": company, "user_id": user.id, "role": "member"})

    def task(self, owner, company=None):
        return self.app.system("create", "tasks", {"company_id": company or self.company, "owner_id": owner.id, "title": "old"})["id"]

    def row(self, task):
        rows = self.app.system("fetch", "tasks", {"id": task})
        return rows[0] if rows else None

    def changes(self, user, task):
        user.update("tasks", {"id": task}, {"title": "new"})
        return self.row(task)["title"] == "new"

    def removes(self, user, task):
        user.request("DELETE", "/tasks/destroy", params={"id": task})
        return self.row(task) is None


@pytest.fixture(scope="module")
def team(app):
    return Team(app)


def test_member_changes_and_removes_own_task(team):
    task = team.task(team.ann)
    assert team.changes(team.ann, task) and team.removes(team.ann, task)


def test_member_cannot_change_a_teammates_task(team):
    assert not team.changes(team.ann, team.task(team.bob))


def test_member_cannot_remove_a_teammates_task(team):
    assert not team.removes(team.ann, team.task(team.bob))


def test_wide_filter_does_not_reach_teammates_tasks(team):
    theirs = team.task(team.bob)
    team.ann.update("tasks", {"company_id": team.company}, {"title": "new"})
    team.ann.request("DELETE", "/tasks/destroy", params={"company_id": team.company})
    assert (team.row(theirs) or {}).get("title") == "old"


def test_company_owner_changes_and_removes_any_task(team):
    task = team.task(team.ann)
    assert team.changes(team.boss, task) and team.removes(team.boss, task)


def test_owner_role_does_not_count_in_another_company(team):
    task = team.task(team.outsider, team.second)
    assert not team.changes(team.boss, task) and not team.removes(team.boss, task)


def test_outsider_cannot_see_or_change_tasks(team):
    task = team.task(team.ann)
    assert not team.changes(team.outsider, task) and not team.removes(team.outsider, task)
    assert team.outsider.get("/tasks/fetch", id=task).json()["data"] == []


def test_members_see_all_tasks_of_the_company(team):
    task = team.task(team.bob)
    assert [t["id"] for t in team.ann.get("/tasks/fetch", id=task).json()["data"]] == [task]


def test_member_cannot_give_a_task_away(team):
    task = team.task(team.ann)
    team.ann.update("tasks", {"id": task}, {"owner_id": team.bob.id})
    assert team.row(task)["owner_id"] == team.ann.id


def test_company_owner_can_give_a_task_to_a_member(team):
    task = team.task(team.ann)
    team.boss.update("tasks", {"id": task}, {"owner_id": team.bob.id})
    assert team.row(task)["owner_id"] == team.bob.id


def test_member_creates_own_task(team):
    sent = team.ann.create("tasks", {"company_id": team.company, "title": "mine"})
    assert team.row(sent.json()["data"]["id"])["owner_id"] == team.ann.id
