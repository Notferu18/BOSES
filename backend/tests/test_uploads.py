import io


def _upload(client, headers, cid, data=b"RIFF....fake audio", name="lesson.wav"):
    return client.post("/api/sessions", data={"classroom_id": cid, "title": "Lesson 1"},
                       files={"file": (name, io.BytesIO(data), "audio/wav")}, headers=headers)


def test_upload_ok(client, teacher, classroom):
    r = _upload(client, teacher[0], classroom["id"])
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "recorded"


def test_upload_rejects_wrong_type(client, teacher, classroom):
    assert _upload(client, teacher[0], classroom["id"], name="evil.exe").status_code == 400


def test_upload_rejects_empty(client, teacher, classroom):
    assert _upload(client, teacher[0], classroom["id"], data=b"").status_code == 400


def test_upload_rejects_oversize(client, teacher, classroom):
    assert _upload(client, teacher[0], classroom["id"], data=b"0" * (1024 * 1024 + 1)).status_code == 413   # limit is 1 MB in tests


def test_student_and_other_teacher_cannot_upload(client, student, teacher2, classroom):
    assert _upload(client, student[0], classroom["id"]).status_code == 403
    assert _upload(client, teacher2[0], classroom["id"]).status_code == 404


def test_upload_needs_login(client, classroom):
    assert _upload(client, {}, classroom["id"]).status_code == 401


def test_student_cannot_see_unprocessed_session(client, teacher, student, classroom):
    _upload(client, teacher[0], classroom["id"])
    client.post("/api/classes/join", json={"code": classroom["code"]}, headers=student[0])
    assert client.get(f"/api/classes/{classroom['id']}", headers=student[0]).json()["sessions"] == []
    assert len(client.get(f"/api/classes/{classroom['id']}", headers=teacher[0]).json()["sessions"]) == 1
