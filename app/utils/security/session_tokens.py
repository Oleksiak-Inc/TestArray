import hashlib
import secrets

def generate_secret() -> str: 
    return secrets.token_urlsafe(32)

def hash_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()