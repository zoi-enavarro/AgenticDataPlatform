from collections.abc import Mapping

from google.cloud import storage
from google.oauth2.credentials import Credentials as UserCredentials

from sgb_mcp_core.auth import extract_security_context, get_delegated_user_token


class GCSStorage:
    def __init__(self, bucket_name, credentials=None):
        self.client = storage.Client(credentials=credentials)
        self.bucket_name = bucket_name
        self.bucket = self.client.bucket(bucket_name)

    def upload_file(self, local_path, destination_blob_name):
        """Uploads a local file to the GCS bucket."""
        if not self.bucket_name:
            raise ValueError("GCS_BUCKET environment variable is not set.")
        
        blob = self.bucket.blob(destination_blob_name)
        blob.upload_from_filename(local_path)
        return blob

    def get_authenticated_url(self, blob_name: str) -> str:
        """Returns the clean, short authenticated Google Cloud Storage URL (Option A).

        Zero query parameters (~70 chars), never expires. Works directly for any
        authenticated Google user with bucket access.
        """
        clean_blob = blob_name.lstrip("/")
        return f"https://storage.cloud.google.com/{self.bucket_name}/{clean_blob}"


def delegated_storage(bucket_name: str, headers: Mapping[str, str] | None) -> GCSStorage:
    """Storage acting as the calling user (`X-Delegated-Authorization`).

    Raises AuthenticationRequiredError without that header: never falls back to the
    runtime service account's ambient credentials (ADR-010 §10).
    """
    token = get_delegated_user_token(extract_security_context(dict(headers or {})))
    return GCSStorage(bucket_name, credentials=UserCredentials(token=token))
