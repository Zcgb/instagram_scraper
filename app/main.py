import asyncio
from contextlib import asynccontextmanager
from dotenv import load_dotenv

# Load .env BEFORE importing the instagram module so that IG_USERNAME /
# IG_PASSWORD are available when instagram.py is first imported.
load_dotenv()

from fastapi import FastAPI, HTTPException  # noqa: E402
from pydantic import BaseModel  # noqa: E402

import app.instagram as instagram  # noqa: E402
from app.instagram import UserNotFoundError  # noqa: E402

# ---------------------------------------------------------------------------
# Keepalive background task
# ---------------------------------------------------------------------------

KEEPALIVE_INTERVAL_SECONDS = 3 * 60 * 60  # 3 hours


async def _keepalive_loop():
    """Periodically ping Instagram to keep the session from expiring."""
    while True:
        await asyncio.sleep(KEEPALIVE_INTERVAL_SECONDS)
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, instagram.keepalive)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(_keepalive_loop())
    yield
    task.cancel()


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Instagram Followers Scraper",
    description="Scrapes Instagram follower lists (username + user_id) via instagrapi.",
    version="1.0.0",
    lifespan=lifespan,
)

# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------


class FollowersRequest(BaseModel):
    username: str


class FollowerItem(BaseModel):
    username: str
    user_id: str


class FollowersResponse(BaseModel):
    username: str
    count: int
    followers: list[FollowerItem]


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@app.get("/health")
def health_check():
    """Simple liveness probe."""
    return {"status": "ok"}


@app.post("/followers", response_model=FollowersResponse)
def get_followers(request: FollowersRequest):
    """
    Fetch all followers of the given Instagram username.

    Returns a list of { username, user_id } objects together with a total count.
    """
    try:
        result = instagram.get_followers(request.username)
        return FollowersResponse(
            username=request.username,
            count=len(result),
            followers=result,
        )
    except UserNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception:
        raise HTTPException(status_code=500, detail="Internal server error")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)
