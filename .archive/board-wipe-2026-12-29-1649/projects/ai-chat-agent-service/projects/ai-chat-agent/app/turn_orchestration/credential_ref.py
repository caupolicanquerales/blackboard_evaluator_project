import os
from pathlib import Path
from pydantic import SecretStr
def resolve_credential(ref: str) -> SecretStr:
    provider, sep, name = ref.partition(":")
    if not sep:
        provider, name = "env", ref
    if provider == "env":
        value = os.environ.get(name)
    elif provider == "file":
        path = Path(name)
        value = path.read_text().strip() if path.is_file() else None
    else:
        raise LookupError(f"unknown credential provider: {provider}")
    if not value:
        raise LookupError(f"credential reference not found: {ref}")
    return SecretStr(value)