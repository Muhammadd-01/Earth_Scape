"""Small authenticated API helper for operators: `python -m scripts.api_call METHOD PATH [JSON]`.

Signs in with the seeded administrator from .env (SEED_ADMIN_EMAIL / SEED_ADMIN_PASSWORD) and prints the JSON
response. Useful for smoke tests and scripted operations without the UI.
"""
import json
import sys

import httpx

from app.core.config import get_settings


def main() -> None:
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(2)
    method, path = sys.argv[1].upper(), sys.argv[2]
    body = json.loads(sys.argv[3]) if len(sys.argv) > 3 else None
    s = get_settings()
    base = "http://127.0.0.1:8000"
    with httpx.Client(base_url=base, timeout=120) as c:
        r = c.post("/api/auth/login", json={"email": s.seed_admin_email, "password": s.seed_admin_password})
        r.raise_for_status()
        token = r.json()["access_token"]
        r = c.request(method, path, json=body, headers={"Authorization": f"Bearer {token}"})
        try:
            print(json.dumps(r.json(), indent=2, default=str)[:20000])
        except ValueError:
            print(r.status_code, r.text[:2000])
        if r.status_code >= 400:
            sys.exit(1)


if __name__ == "__main__":
    main()
