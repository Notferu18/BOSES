"""Who may do what: students, teachers and admins must stay in their lane."""


def test_student_cannot_create_class(client, student):
    assert client.post("/api/classes", json={"name": "X"}, headers=student[0]).status_code == 403


def test_admin_endpoints_are_admin_only(client, teacher, student):
    for h in (teacher[0], student[0], {}):
        assert client.get("/api/admin/users", headers=h).status_code in (401, 403)
        assert client.get("/api/admin/stats", headers=h).status_code in (401, 403)
    assert client.get("/api/admin/users", headers=teacher[0]).status_code == 403


def test_admin_can_list_users(client, admin, teacher):
    r = client.get("/api/admin/users", headers=admin[0])
    assert r.status_code == 200 and len(r.json()) >= 2


def test_teacher_signup_needs_approval(client, monkeypatch):
    import app.main as m
    monkeypatch.setattr(m, "TEACHER_SIGNUP", "approval")
    r = client.post("/api/register", json={"name": "Tia", "email": "tia@gmail.com", "password": "password123",
                                           "role": "teacher", "agree": True})
    assert r.status_code == 200 and r.json()["pending"] is True and "token" not in r.json()
    assert client.post("/api/login", json={"email": "tia@gmail.com", "password": "password123"}).status_code == 403


def test_signup_off(client, monkeypatch):
    import app.main as m
    monkeypatch.setattr(m, "STUDENT_SIGNUP", "off")
    r = client.post("/api/register", json={"name": "Ana", "email": "ana@gmail.com", "password": "password123",
                                           "role": "student", "agree": True})
    assert r.status_code == 403
