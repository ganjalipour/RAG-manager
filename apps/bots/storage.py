from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from google.cloud import storage


class GoogleCloudStorage(Storage):
    def __init__(self):
        self.client = storage.Client.from_service_account_json(
            settings.GOOGLE_APPLICATION_CREDENTIALS
        )
        self.bucket = self.client.bucket(
            settings.GCLOUD_STORAGE_BUCKET or "chatbots_files"
        )

    def _save(self, name, content):
        """Save the file to Google Cloud Storage"""
        full_path = f"{name}"
        blob = self.bucket.blob(full_path)
        content.seek(0)
        blob.upload_from_file(
            content, content_type=getattr(content, "content_type", None), rewind=True
        )
        return name

    def _open(self, name, mode="rb"):
        """Retrieve the file from Google Cloud Storage"""
        full_path = f"{name}"
        blob = self.bucket.blob(full_path)
        file_content = blob.download_as_bytes()
        return ContentFile(file_content)

    def url(self, name):
        """Get the public URL for the file"""
        full_path = f"{name}"
        return f"https://storage.googleapis.com/{self.bucket.name}/{full_path}"

    def delete(self, name):
        """Delete the file from Google Cloud Storage"""
        blob = self.bucket.blob(name)
        blob.delete()

    def exists(self, name):
        """Check if the file exists in Google Cloud Storage"""
        blob = self.bucket.blob(name)
        return blob.exists()

    def size(self, name):
        """Get the size of the file"""
        blob = self.bucket.blob(name)
        return blob.size

    def get_accessed_time(self, name):
        """Get the last accessed time of the file"""
        return None  # GCS doesn't track access time

    def get_created_time(self, name):
        """Get the creation time of the file"""
        blob = self.bucket.blob(name)
        return blob.time_created

    def get_modified_time(self, name):
        """Get the last modified time of the file"""
        blob = self.bucket.blob(name)
        return blob.updated
