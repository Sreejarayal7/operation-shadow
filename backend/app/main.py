from fastapi import FastAPI

app = FastAPI(title="Operation Shadow API")


@app.get("/health")
def health():
    return {"status": "ok"}