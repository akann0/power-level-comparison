# Server backend

This folder hosts the FastAPI service that uses the THX-01 decision model to score Wikipedia extracts and return supporting citations.

## Setup

1. From the project root, install dependencies: `python -m pip install -r server/requirements.txt`.
2. No Hugging Face API token is required. The public model weights are downloaded on the first comparison; set `THX01_MODEL` to override the default `doofz/THX-01` model ID if needed.

## Running locally

```bash
python -m uvicorn server.app:app --host 127.0.0.1 --port 8080 --reload
```

The service exposes `POST /compare` and expects JSON `{ "page_a": 123, "page_b": 456 }`.
