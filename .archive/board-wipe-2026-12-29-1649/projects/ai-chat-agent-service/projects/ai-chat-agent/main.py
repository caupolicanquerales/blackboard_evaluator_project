from fastapi import FastAPI

app = FastAPI(title="Ai Chat Agent")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/")
def root() -> dict:
    return {"message": "Hello from Ai Chat Agent"}
