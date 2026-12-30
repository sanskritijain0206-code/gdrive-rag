"""Decides whether a request may see restricted documents."""
import secrets

from fastapi import Header, HTTPException, Request


def is_admin(request: Request, x_admin_key: str | None = Header(default=None)) -> bool:
    """No key: normal user. Correct key: admin. Wrong key: error."""
    if x_admin_key is None:
        return False
    correct_key = request.app.state.container.settings.admin_api_key
    if correct_key and secrets.compare_digest(x_admin_key.encode(), correct_key.encode()):
        return True
    raise HTTPException(status_code=403, detail="Invalid admin key")
