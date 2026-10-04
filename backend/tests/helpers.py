PASSWORD = "Test-pass-12345"


def register(client, email="ana@example.com", name="Ana Lee"):
    return client.post(
        "/auth/register", json={"email": email, "full_name": name, "password": PASSWORD}
    )


def login(client, email="ana@example.com", password=PASSWORD):
    return client.post("/auth/login", json={"email": email, "password": password})


def refresh_cookie(response) -> str:
    """Read the raw refresh token from a Set-Cookie header."""
    for header in response.headers.get_list("set-cookie"):
        if header.startswith("refresh_token="):
            return header.split(";", 1)[0].split("=", 1)[1]
    raise AssertionError("no refresh cookie in response")


def cookie_header(token: str) -> dict:
    return {"Cookie": f"refresh_token={token}"}


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}