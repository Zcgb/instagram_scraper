import os
import json
import time

from curl_cffi import requests as curl_requests

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

IG_USERNAME = os.getenv("IG_USERNAME")
IG_PASSWORD = os.getenv("IG_PASSWORD")
IG_SESSION_ID = os.getenv("IG_SESSION_ID")

if not IG_SESSION_ID and not (IG_USERNAME and IG_PASSWORD):
    raise ValueError(
        "Missing Instagram credentials: set either IG_SESSION_ID, "
        "or both IG_USERNAME and IG_PASSWORD environment variables."
    )

_BASE_HEADERS = {
    "x-ig-app-id": "936619743392459",
    "x-asbd-id": "129477",
    "x-requested-with": "XMLHttpRequest",
    "accept": "*/*",
    "accept-language": "en-US,en;q=0.9",
    "origin": "https://www.instagram.com",
    "referer": "https://www.instagram.com/",
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-origin",
}

# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------


class UserNotFoundError(Exception):
    def __init__(self, username: str):
        super().__init__(f"Instagram user '{username}' not found")
        self.username = username


# ---------------------------------------------------------------------------
# Session
# ---------------------------------------------------------------------------

_session = curl_requests.Session(impersonate="chrome120")


def _get_csrf_token() -> str:
    """Fetch a fresh CSRF token from the Instagram homepage."""
    _session.get("https://www.instagram.com/", headers={"accept": "text/html"})
    token = _session.cookies.get("csrftoken")
    if not token:
        raise RuntimeError("Could not obtain CSRF token from Instagram.")
    return token


def _do_login() -> None:
    """Login with username + password via Instagram's web login endpoint."""
    csrf = _get_csrf_token()
    resp = _session.post(
        "https://www.instagram.com/api/v1/web/accounts/login/ajax/",
        data={
            "username": IG_USERNAME,
            "enc_password": f"#PWD_INSTAGRAM_BROWSER:0:{int(time.time())}:{IG_PASSWORD}",
            "queryParams": "{}",
            "optIntoOneTap": "false",
            "trustedDeviceRecords": "{}",
        },
        headers={
            **_BASE_HEADERS,
            "x-csrftoken": csrf,
            "content-type": "application/x-www-form-urlencoded",
            "referer": "https://www.instagram.com/accounts/login/",
        },
    )
    data = resp.json()
    if not data.get("authenticated"):
        raise RuntimeError(
            f"Instagram login failed: {data.get('message', 'unknown error')}. "
            "Check IG_USERNAME and IG_PASSWORD in your .env file."
        )


def _inject_session_cookie() -> None:
    """Inject the IG_SESSION_ID cookie directly — no API call at startup."""
    # Fetch homepage anonymously first to obtain csrftoken, THEN inject
    # the session cookie. When sessionid is already present Instagram does
    # not re-issue csrftoken, so the order matters.
    _get_csrf_token()
    _session.cookies.set("sessionid", IG_SESSION_ID, domain=".instagram.com")


def _init_client() -> None:
    """Initialise the HTTP session."""
    if IG_SESSION_ID:
        _inject_session_cookie()
    else:
        _do_login()


# Initialize on module import.
try:
    _init_client()
except Exception as exc:
    raise RuntimeError(f"Failed to initialize Instagram client: {exc}") from exc


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def _get_user_id(username: str) -> str:
    """Resolve a username to a numeric user_id via the web profile info endpoint."""
    resp = _session.get(
        f"https://i.instagram.com/api/v1/users/web_profile_info/",
        params={"username": username},
        headers={
            **_BASE_HEADERS,
            "x-csrftoken": _session.cookies.get("csrftoken", ""),
            "referer": f"https://www.instagram.com/{username}/",
        },
    )
    if resp.status_code == 404:
        raise UserNotFoundError(username)
    if resp.status_code != 200:
        raise RuntimeError(f"Failed to fetch profile for '{username}': HTTP {resp.status_code}")
    data = resp.json()
    user = data.get("data", {}).get("user")
    if not user:
        raise UserNotFoundError(username)
    return str(user["id"])


def get_followers(username: str) -> list[dict]:
    """
    Return a list of dicts with 'username' and 'user_id' for every follower
    of the given Instagram *username*.

    Raises
    ------
    UserNotFoundError
        If the target account does not exist.
    RuntimeError
        On any other Instagram / network error.
    """
    try:
        user_id = _get_user_id(username)
        followers = []
        after = None

        while True:
            variables = {"id": user_id, "first": 50}
            if after:
                variables["after"] = after

            resp = _session.get(
                "https://www.instagram.com/graphql/query",
                params={
                    "query_hash": "37479f2b8209594dde7facb0d904896a",
                    "variables": json.dumps(variables, separators=(",", ":")),
                },
                headers={
                    **_BASE_HEADERS,
                    "x-csrftoken": _session.cookies.get("csrftoken", ""),
                    "referer": f"https://www.instagram.com/{username}/followers/",
                },
            )

            if resp.status_code == 401:
                raise RuntimeError(
                    "Instagram rate-limited the follower request. "
                    "Wait a few minutes and try again."
                )
            if resp.status_code != 200:
                raise RuntimeError(f"Follower fetch failed: HTTP {resp.status_code}")

            data = resp.json()
            edge = data["data"]["user"]["edge_followed_by"]
            for node in edge["edges"]:
                u = node["node"]
                followers.append({"username": u["username"], "user_id": str(u["id"])})

            page_info = edge["page_info"]
            if not page_info["has_next_page"]:
                break
            after = page_info["end_cursor"]
            time.sleep(0.5)  # polite pause between pages

        return followers

    except UserNotFoundError:
        raise
    except RuntimeError:
        raise
    except Exception as e:
        raise RuntimeError(f"Instagram error: {e}") from e


def keepalive() -> None:
    """Ping Instagram lightly to keep the session warm."""
    try:
        _session.get(
            "https://www.instagram.com/",
            headers={"accept": "text/html"},
        )
    except Exception:
        pass  # Non-fatal
