import pytest

TICKET_FIELDS = {"id", "title", "status", "category", "author", "created_at", "comments_count"}
CARD_FIELDS = {
    "id", "title", "body", "status", "category", "author", "created_at",
    "closed_at", "reaction_minutes", "norm_violated", "comments",
}


def create_ticket(client, category_id: int = 1) -> dict:
    response = client.post(
        "/api/tickets",
        json={"title": "Не печатает принтер", "body": "Принтер на втором этаже", "category_id": category_id},
    )
    assert response.status_code == 201
    return response.json()


@pytest.mark.parametrize(
    "method, path",
    [
        ("get", "/api/me"),
        ("get", "/api/categories"),
        ("get", "/api/tickets"),
        ("get", "/api/tickets/1"),
        ("post", "/api/tickets"),
        ("post", "/api/tickets/1/comments"),
        ("patch", "/api/tickets/1/status"),
        ("get", "/api/summary"),
    ],
)
def test_operations_require_authorization(client, method, path):
    response = getattr(client, method)(path)
    assert response.status_code == 401


def test_login_with_wrong_password_is_rejected(client):
    response = client.post("/api/login", json={"login": "demo", "password": "wrong"})
    assert response.status_code == 401


def test_login_without_fields_returns_422(client):
    response = client.post("/api/login", json={})
    assert response.status_code == 422


def test_login_and_logout(client):
    response = client.post("/api/login", json={"login": "demo", "password": "demo"})
    assert response.status_code == 200
    assert response.json() == {"id": 1, "login": "demo", "full_name": "Демо Сотрудник", "is_staff": True}
    assert client.get("/api/me").status_code == 200
    assert client.post("/api/logout").status_code == 204
    assert client.get("/api/me").status_code == 401


def test_categories_are_listed(staff_client):
    response = staff_client.get("/api/categories")
    assert response.status_code == 200
    assert len(response.json()) == 5
    assert set(response.json()[0]) == {"id", "name", "reaction_norm_minutes"}


def test_list_returns_requested_page(staff_client):
    response = staff_client.get("/api/tickets?page=2&size=20")
    assert response.status_code == 200
    data = response.json()
    assert set(data) == {"items", "total", "page", "size"}
    assert data["page"] == 2 and data["size"] == 20
    assert len(data["items"]) == 20
    assert data["total"] >= 300
    assert set(data["items"][0]) == TICKET_FIELDS


def test_list_is_sorted_from_newest(staff_client):
    items = staff_client.get("/api/tickets?size=50").json()["items"]
    dates = [t["created_at"] for t in items]
    assert dates == sorted(dates, reverse=True)


def test_list_filter_by_status_and_category(staff_client):
    data = staff_client.get("/api/tickets?status=closed&category_id=2&size=100").json()
    assert data["total"] > 0
    assert all(t["status"] == "closed" and t["category"]["id"] == 2 for t in data["items"])


@pytest.mark.parametrize("query", ["page=0", "size=0", "size=101", "status=unknown", "category_id=abc"])
def test_list_with_wrong_parameters_returns_422(staff_client, query):
    assert staff_client.get(f"/api/tickets?{query}").status_code == 422


def test_ticket_card_contains_related_entities(staff_client):
    response = staff_client.get("/api/tickets/1")
    assert response.status_code == 200
    data = response.json()
    assert set(data) == CARD_FIELDS
    assert {"id", "name", "reaction_norm_minutes"} == set(data["category"])
    for comment in data["comments"]:
        assert {"id", "author", "body", "created_at"} == set(comment)


def test_missing_ticket_returns_404(staff_client):
    assert staff_client.get("/api/tickets/999999").status_code == 404


def test_create_ticket(user_client):
    ticket = create_ticket(user_client)
    assert ticket["status"] == "new"
    assert ticket["comments"] == []
    assert ticket["reaction_minutes"] is None
    assert user_client.get(f"/api/tickets/{ticket['id']}").status_code == 200


def test_create_ticket_with_unknown_category_returns_404(user_client):
    response = user_client.post("/api/tickets", json={"title": "t", "body": "b", "category_id": 999})
    assert response.status_code == 404


def test_create_ticket_with_empty_title_returns_422(user_client):
    response = user_client.post("/api/tickets", json={"title": "", "body": "b", "category_id": 1})
    assert response.status_code == 422


def test_staff_comment_moves_ticket_to_work_and_sets_reaction(user_client, staff_client):
    ticket = create_ticket(user_client)
    response = staff_client.post(f"/api/tickets/{ticket['id']}/comments", json={"body": "Принято"})
    assert response.status_code == 201
    assert response.json()["ticket_status"] == "in_progress"
    card = staff_client.get(f"/api/tickets/{ticket['id']}").json()
    assert card["reaction_minutes"] is not None
    assert card["norm_violated"] is False


def test_user_comment_keeps_ticket_new(user_client):
    ticket = create_ticket(user_client)
    response = user_client.post(f"/api/tickets/{ticket['id']}/comments", json={"body": "Дополнение"})
    assert response.status_code == 201
    assert response.json()["ticket_status"] == "new"


def test_comment_on_closed_ticket_returns_409(user_client, staff_client):
    ticket = create_ticket(user_client)
    tid = ticket["id"]
    assert staff_client.patch(f"/api/tickets/{tid}/status", json={"status": "in_progress"}).status_code == 200
    assert staff_client.patch(f"/api/tickets/{tid}/status", json={"status": "closed"}).status_code == 200
    response = user_client.post(f"/api/tickets/{tid}/comments", json={"body": "Ещё вопрос"})
    assert response.status_code == 409


def test_status_change_by_user_returns_403(user_client):
    ticket = create_ticket(user_client)
    response = user_client.patch(f"/api/tickets/{ticket['id']}/status", json={"status": "in_progress"})
    assert response.status_code == 403


def test_invalid_status_transition_returns_409(user_client, staff_client):
    ticket = create_ticket(user_client)
    response = staff_client.patch(f"/api/tickets/{ticket['id']}/status", json={"status": "closed"})
    assert response.status_code == 409


def test_unknown_status_returns_422(staff_client):
    assert staff_client.patch("/api/tickets/1/status", json={"status": "done"}).status_code == 422


def test_closing_sets_closed_at(user_client, staff_client):
    ticket = create_ticket(user_client)
    tid = ticket["id"]
    staff_client.patch(f"/api/tickets/{tid}/status", json={"status": "in_progress"})
    response = staff_client.patch(f"/api/tickets/{tid}/status", json={"status": "closed"})
    assert response.status_code == 200
    assert response.json()["closed_at"] is not None


def test_summary_covers_all_tickets(staff_client):
    response = staff_client.get("/api/summary")
    assert response.status_code == 200
    data = response.json()
    assert set(data) == {"categories", "total_open", "total", "violated_share"}
    total = staff_client.get("/api/tickets?size=1").json()["total"]
    assert data["total"] == total
    assert sum(c["total"] for c in data["categories"]) == total
    for row in data["categories"]:
        assert set(row) == {"id", "name", "reaction_norm_minutes", "open", "total", "violated", "violated_share"}
        assert 0 <= row["violated_share"] <= 1


def test_response_contains_database_timing(staff_client):
    response = staff_client.get("/api/tickets")
    assert "db;dur=" in response.headers["Server-Timing"]
    assert int(response.headers["X-DB-Queries"]) > 0
