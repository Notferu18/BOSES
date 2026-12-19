def test_create_and_list(client, teacher, classroom):
    assert len(classroom["code"]) >= 4
    r = client.get("/api/classes", headers=teacher[0])
    assert [c["id"] for c in r.json()] == [classroom["id"]]


def test_student_joins_with_code(client, student, classroom):
    h = student[0]
    assert client.get("/api/classes", headers=h).json() == []
    r = client.post("/api/classes/join", json={"code": classroom["code"].lower()}, headers=h)
    assert r.status_code == 200
    assert len(client.get("/api/classes", headers=h).json()) == 1
    # joining twice is harmless
    assert client.post("/api/classes/join", json={"code": classroom["code"]}, headers=h).status_code == 200


def test_bad_and_closed_code(client, teacher, student, classroom):
    assert client.post("/api/classes/join", json={"code": "NOPE"}, headers=student[0]).status_code == 404
    client.patch(f"/api/classes/{classroom['id']}", json={"is_open": False}, headers=teacher[0])
    assert client.post("/api/classes/join", json={"code": classroom["code"]}, headers=student[0]).status_code == 404


def test_join_code_guessing_is_rate_limited(client, student):
    for _ in range(10):
        assert client.post("/api/classes/join", json={"code": "WRONG"}, headers=student[0]).status_code == 404
    assert client.post("/api/classes/join", json={"code": "WRONG"}, headers=student[0]).status_code == 429


def test_other_teacher_cannot_see_or_edit(client, teacher2, classroom):
    h = teacher2[0]
    assert client.get(f"/api/classes/{classroom['id']}", headers=h).status_code == 404
    assert client.patch(f"/api/classes/{classroom['id']}", json={"name": "Hijack"}, headers=h).status_code == 404
    assert client.get("/api/classes", headers=h).json() == []


def test_unenrolled_student_cannot_see_class(client, student, classroom):
    assert client.get(f"/api/classes/{classroom['id']}", headers=student[0]).status_code == 404


def test_teacher_removes_student(client, teacher, student, classroom):
    client.post("/api/classes/join", json={"code": classroom["code"]}, headers=student[0])
    r = client.delete(f"/api/classes/{classroom['id']}/students/{student[1]['id']}", headers=teacher[0])
    assert r.status_code == 200
    assert client.get("/api/classes", headers=student[0]).json() == []


def test_only_admin_deletes_class(client, teacher, admin, classroom):
    assert client.delete(f"/api/classes/{classroom['id']}", headers=teacher[0]).status_code == 403
    assert client.delete(f"/api/classes/{classroom['id']}", headers=admin[0]).status_code == 200
