from app.security import hash_password, needs_rehash, verify_password


def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"


def test_register_and_login(client):
    r = client.post("/api/register", json={"name": "Ana", "email": "Ana@Gmail.com", "password": "password123",
                                           "role": "student", "agree": True})
    assert r.status_code == 200 and r.json()["token"]
    r = client.post("/api/login", json={"email": "ana@gmail.com", "password": "password123"})
    assert r.status_code == 200
    me = client.get("/api/me", headers={"Authorization": "Bearer " + r.json()["token"]})
    assert me.json()["email"] == "ana@gmail.com"


def test_register_rejects_bad_input(client):
    base = {"name": "Ana", "email": "ana@gmail.com", "password": "password123", "role": "student", "agree": True}
    assert client.post("/api/register", json={**base, "role": "admin"}).status_code == 400      # cannot self-register as admin
    assert client.post("/api/register", json={**base, "password": "short"}).status_code == 400
    assert client.post("/api/register", json={**base, "agree": False}).status_code == 400
    assert client.post("/api/register", json={**base, "email": "ana@notarealprovider.xyz"}).status_code == 400
    assert client.post("/api/register", json={**base, "email": "not-an-email"}).status_code == 400


def test_duplicate_email(client):
    body = {"name": "Ana", "email": "ana@gmail.com", "password": "password123", "role": "student", "agree": True}
    assert client.post("/api/register", json=body).status_code == 200
    assert client.post("/api/register", json=body).status_code == 409


def test_wrong_password_and_unknown_user_look_the_same(client, student):
    a = client.post("/api/login", json={"email": "sam@gmail.com", "password": "wrong-password"})
    b = client.post("/api/login", json={"email": "nobody@gmail.com", "password": "wrong-password"})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_login_rate_limit(client, student):
    for _ in range(6):
        assert client.post("/api/login", json={"email": "sam@gmail.com", "password": "bad-password"}).status_code == 401
    assert client.post("/api/login", json={"email": "sam@gmail.com", "password": "bad-password"}).status_code == 429
    # even the right password is blocked while locked out
    assert client.post("/api/login", json={"email": "sam@gmail.com", "password": "password123"}).status_code == 429


def test_requires_token(client):
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_password_change_invalidates_old_token(client, student):
    old = student[0]
    r = client.post("/api/me/password", json={"current": "password123", "new": "newpassword456"}, headers=old)
    assert r.status_code == 200
    assert client.get("/api/me", headers=old).status_code == 401
    new = {"Authorization": "Bearer " + r.json()["token"]}
    assert client.get("/api/me", headers=new).status_code == 200


def test_disabled_account_is_blocked(client, admin, student):
    r = client.patch(f"/api/admin/users/{student[1]['id']}", json={"is_active": False}, headers=admin[0])
    assert r.status_code == 200, r.text
    assert client.get("/api/me", headers=student[0]).status_code == 403


def test_password_hashing():
    h = hash_password("secret-pass")
    assert verify_password("secret-pass", h)
    assert not verify_password("other", h)
    assert not verify_password("x", "garbage")
    assert not needs_rehash(h)
    assert needs_rehash("pbkdf2$1000$00$00")
