# Instagram Scraper API

## Overview
A FastAPI-based REST API that scrapes Instagram follower lists (username + user_id) using curl-cffi. Designed to integrate with n8n workflows for "say hi to new follower" automation.

## Architecture
- Single scraper Instagram account (credentials in .env)
- In-memory curl_cffi session — no session file needed, re-initialized on startup
- Stateless HTTP API - caller is responsible for diffing follower lists

## Status: [DONE]

## Stack
- Python 3.11+
- FastAPI 0.115.6
- curl-cffi 0.14.0 (impersonates Chrome TLS fingerprint to avoid bot detection)
- uvicorn 0.34.0

## API Endpoints
- `GET /health` — health check
- `POST /followers` — fetch followers list for a given username

## Request/Response
POST /followers
Body: { "username": "target_account" }
Response: { "username": "...", "count": 123, "followers": [{ "username": "...", "user_id": "..." }] }

## Auth
Single service account using a curl_cffi session with Chrome impersonation. On startup, the app fetches the Instagram homepage to obtain a fresh csrftoken, then injects the IG_SESSION_ID cookie (set in .env) into the session. All subsequent API requests are made with this authenticated session, which presents a real Chrome TLS fingerprint to Instagram's servers.

## Running locally
1. Copy .env.example to .env and fill in credentials
2. pip install -r requirements.txt
3. python -m app.main

## Future considerations
- Cloud deployment: curl_cffi Chrome impersonation bypasses IP-based fingerprinting checks, making cloud deployment viable without a residential proxy; only IG_SESSION_ID is required
- Scale: if scraping many accounts at high frequency, may need account pool
