from google.cloud import secretmanager
import os

_client = secretmanager.SecretManagerServiceClient()
_PROJECT = os.environ["GCP_PROJECT_ID"]

def get_secret(name: str) -> str:
    path = f"projects/{_PROJECT}/secrets/{name}/versions/latest"
    return _client.access_secret_version(name=path).payload.data.decode("utf-8")
