from datetime import timedelta

from google.cloud import storage

from config import settings
from logger import LOG
from rag_flow.config import EmbeddingConfig
from rag_flow.embedding_manager import EmbeddingManager

from .parsers import FileParser


def process_uploaded_files(files, bot_id, resource=None):
    """
    Process multiple uploaded files using the FileParser.
    """
    parser = FileParser()
    parsed_documents = []
    for file in files:
        file_name = file.name
        metadata = {"source": file_name}
        try:
            # Parse the valid file
            documents = parser.parse_file(file)
            for doc in documents:
                doc.metadata.update(metadata)
            parsed_documents.extend(documents)
            LOG.info(f"{file_name} added to parsed_documents")
        except Exception as e:
            print(f"Error processing file {file.name}: {e}")
            raise ValueError(f"Error processing file {file.name}: {str(e)}")
    # metadata = {"bot_id": bot_id, "source": file_name}
    embedding_config = EmbeddingConfig.load_from_env()
    embedding_config.collection_name = f"Bot_{bot_id}"
    embedding_manager = EmbeddingManager(config=embedding_config)
    result = embedding_manager.save_embeddings(parsed_documents)

    # Create Chunk records in Django if resource is provided
    if resource and result.get("status") == "success":
        LOG.info(f"Creating chunk records for resource {resource.id}")
        # Get the split and enhanced documents from the embedding manager
        split_documents = embedding_manager.splitter.split_documents(parsed_documents)
        enhanced_documents = embedding_manager.content_enhancer.enhance_documents(
            split_documents
        )
        create_chunk_records(
            enhanced_documents, resource, result.get("chunk_uuids", [])
        )
    elif resource:
        LOG.warning(
            f"Embedding creation failed for resource {resource.id}, status: {result.get('status')}"
        )

    # For backwards compatibility, don't return anything if no resource provided
    if resource:
        return result


def sanitize_text_for_mysql(text):
    """
    Sanitize text to handle MySQL charset issues
    """
    if not text:
        return text

    # Try to encode/decode to handle charset issues gracefully
    try:
        # First try to encode as utf8mb4
        text.encode("utf-8")
        return text
    except UnicodeEncodeError:
        # If that fails, replace problematic characters
        import re

        # Remove 4-byte UTF-8 characters (like emojis) if they cause issues
        text = re.sub(r"[\U00010000-\U0010FFFF]", "?", text)
        return text


def create_chunk_records(documents, resource, chunk_uuids):
    """
    Create Django Chunk records for the processed documents
    """
    from django.contrib.contenttypes.models import ContentType

    from .models import Chunk

    try:
        content_type = ContentType.objects.get_for_model(resource)

        for idx, (doc, uuid) in enumerate(zip(documents, chunk_uuids)):
            chunk_data = {
                "content_type": content_type,
                "object_id": resource.id,
                "text": sanitize_text_for_mysql(doc.page_content),
                "weaviate_uuid": uuid,
                "chunk_index": doc.metadata.get(
                    "chunk_num", idx
                ),  # Use chunk_num from metadata if available
                "source_page": doc.metadata.get("page"),
                "metadata": doc.metadata,
            }

            Chunk.objects.create(**chunk_data)
            LOG.debug(
                f"Created chunk {idx} with UUID {uuid} for resource {resource.id}"
            )

        LOG.info(f"Created {len(documents)} Chunk records for resource {resource.id}")

    except Exception as e:
        LOG.exception(f"Failed to create Chunk records for resource {resource.id}: {e}")


def get_bot_file_path(bot_id, filename):
    """
    Generate a consistent file path for bot files.
    Pattern: <bot_id>/docs/<filename>

    Args:
        bot_id: Integer or FileResource instance with bot attribute
        filename: Original filename

    Returns:
        str: Path in format '<bot_id>/docs/<clean_filename>'
    """
    # Handle both bot_id as integer and as FileResource instance
    if hasattr(bot_id, "bot"):
        # It's a FileResource instance
        bot_id = bot_id.bot.id
    else:
        # It's already a bot ID
        bot_id = str(bot_id)

    # Get just the filename without any potential path
    clean_filename = filename.split("/")[-1]
    if settings.PROJECT_ENV == "dev":
        return f"chatbots_files/{bot_id}/docs/{clean_filename}"

    return f"{bot_id}/docs/{clean_filename}"


def generate_signed_gcs_url(blob_name: str, expiration_minutes: int = 10) -> str:
    """Generates a temporary signed URL for a file stored in GCS."""
    storage_client = storage.Client.from_service_account_json(
        settings.GOOGLE_APPLICATION_CREDENTIALS
    )
    bucket = storage_client.bucket(settings.GCLOUD_STORAGE_BUCKET)
    blob = bucket.blob(blob_name)

    url = blob.generate_signed_url(
        expiration=timedelta(minutes=expiration_minutes),
        method="GET",
        version="v4",
    )
    return url
