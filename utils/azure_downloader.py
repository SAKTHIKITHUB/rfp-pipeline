"""
Optional Azure Blob Storage downloader.
Downloads PDF files from an Azure container to the local data/ folder.
Silently skips if azure-storage-blob is not installed or credentials are missing.
"""

import os
from pathlib import Path

try:
    from azure.storage.blob import BlobServiceClient
    AZURE_AVAILABLE = True
except ImportError:
    AZURE_AVAILABLE = False

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent.parent / ".env")
except ImportError:
    pass


def download_pdfs_from_azure(download_dir: str = None):
    """
    Download PDF files from Azure Blob Storage to the local data/ folder.

    Required environment variables:
        AZURE_STORAGE_ACCOUNT_NAME
        AZURE_STORAGE_ACCOUNT_KEY
        AZURE_CONTAINER_NAME

    Args:
        download_dir: Local directory to save downloaded PDFs.
                     Defaults to data/ in the project root.
    """
    if not AZURE_AVAILABLE:
        print("[Azure] azure-storage-blob not installed -- skipping download")
        return []

    account_name = os.getenv("AZURE_STORAGE_ACCOUNT_NAME")
    account_key = os.getenv("AZURE_STORAGE_ACCOUNT_KEY")
    container_name = os.getenv("AZURE_CONTAINER_NAME")

    if not all([account_name, account_key, container_name]):
        print("[Azure] Azure credentials not configured in .env -- skipping download")
        return []

    if download_dir is None:
        download_dir = Path(__file__).parent.parent / "data"
    else:
        download_dir = Path(download_dir)

    download_dir.mkdir(parents=True, exist_ok=True)

    downloaded_files = []

    try:
        connection_string = (
            f"DefaultEndpointsProtocol=https;"
            f"AccountName={account_name};"
            f"AccountKey={account_key};"
            f"EndpointSuffix=core.windows.net"
        )
        blob_service = BlobServiceClient.from_connection_string(connection_string)
        container_client = blob_service.get_container_client(container_name)

        blobs = container_client.list_blobs()
        for blob in blobs:
            if blob.name.lower().endswith(".pdf"):
                local_path = download_dir / blob.name
                print(f"[Azure] Downloading: {blob.name}")
                blob_client = container_client.get_blob_client(blob.name)
                with open(local_path, "wb") as f:
                    data = blob_client.download_blob()
                    f.write(data.readall())
                downloaded_files.append(str(local_path))
                print(f"[Azure] [OK] Saved: {local_path}")

        print(f"[Azure] Downloaded {len(downloaded_files)} PDF(s)")

    except Exception as e:
        print(f"[Azure] Download failed: {e}")

    return downloaded_files
