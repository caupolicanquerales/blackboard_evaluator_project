from fastapi import FastAPI

app = FastAPI(title="Ai Chat Assistance")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/")
def root() -> dict:
    return {"message": "Hello from Ai Chat Assistance"}
