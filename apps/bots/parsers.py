import base64
import io
from tempfile import NamedTemporaryFile

import magic
from django.core.exceptions import ValidationError
from langchain_community.document_loaders import (
    PyPDFLoader,
    TextLoader,
    UnstructuredHTMLLoader,
    UnstructuredMarkdownLoader,
)
from langchain_core.documents import Document
from langchain_openai import ChatOpenAI
from pdf2image import convert_from_path

from logger import LOG


class FileParser:
    HANDLERS = {
        "application/pdf": PyPDFLoader,
        "text/plain": TextLoader,
        "text/html": UnstructuredHTMLLoader,
        "text/markdown": UnstructuredMarkdownLoader,
    }
    EXTENSIONS = {
        "application/pdf": ".pdf",
        "text/plain": ".txt",
        "text/html": ".html",
        "text/markdown": ".md",
    }

    def __init__(self):
        self.magic = magic.Magic(mime=True)  # MIME type detection tool

    def infer_mime_type(self, file_data):
        """
        Infer MIME type from binary file content.
        """
        return self.magic.from_buffer(file_data)

    def validate_mime_type(self, mime_type):
        """
        Validate if the MIME type is allowed.
        """
        if mime_type not in self.HANDLERS:
            raise ValidationError(
                f"Unsupported file type: {mime_type}. Allowed types are PDF, TXT, HTML, and Markdown."
            )

    def parse_file(self, file):
        """
        Process an uploaded file:
        1. Infer the MIME type.
        2. Validate the MIME type.
        3. Save to a temporary file and parse it with the corresponding LangChain loader.
        """
        # Read file data for MIME detection
        file_data = file.read()
        mime_type = self.infer_mime_type(file_data)
        file.seek(0)  # Reset the file pointer

        # Validate MIME type
        self.validate_mime_type(mime_type)

        # Use the appropriate LangChain loader with a temporary file
        loader_class = self.HANDLERS[mime_type]
        with NamedTemporaryFile(
            delete=False, suffix=self._get_file_extension(mime_type)
        ) as temp_file:
            temp_file.write(file_data)  # Write file content to temporary file
            temp_file.flush()  # Ensure all data is written
            if mime_type == "application/pdf":
                # Use pdf2image + OpenAI approach for PDFs
                documents = self._process_pdf_with_images(temp_file.name)
            else:
                loader = loader_class(temp_file.name)  # Original loader
                documents = loader.load()

            # try:
            #     os.remove(temp_path)
            # except Exception as e:
            #     LOG.warning(f"Couldn't delete temp file: {temp_path}, error: {e}")
        return documents

    def _process_pdf_with_images(self, pdf_path):
        """
        Process PDF by converting pages to images and extracting text with OpenAI.
        """
        # Convert PDF pages to images
        pages = convert_from_path(pdf_path=pdf_path, poppler_path="C:\\poppler\\poppler-25.07.0\\Library\\bin", dpi=500)  # 500 DPI for good quality

        # Initialize OpenAI model
        model = ChatOpenAI(model="gpt-4o", max_tokens=2048, temperature=0.1)

        documents = []

        for page_num, page_image in enumerate(pages):
            # Convert PIL image to base64
            buffer = io.BytesIO()
            page_image.save(buffer, format="JPEG")
            img_base64 = base64.b64encode(buffer.getvalue()).decode()

            # Create message for OpenAI
            messages = [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": (
                                "Extract all text content from this image in plain text format. Titles are most important, pay attention to them.\n\n"
                                "Instructions:\n"
                                "- If the image contains normal text paragraphs, extract them verbatim.\n"
                                "- If the image contains tables, output each row in the following format:\n"
                                "  Header 1: Row Value 1 - Header 2: Row Value 2 - ... each row should br paired with the header as key:value \n"
                                "  For example, a table:\n"
                                "    Header 1 | Header 2\n"
                                "    Row11    | Row12\n"
                                "    Row21    | Row22\n"
                                "  Should be output as:\n"
                                "    | Header 1: Row11 - Header 2: Row12 |\n"
                                "    | Header 1: Row21 - Header 2: Row22 |\n"
                                "- If the image contains charts or graphs, describe the data clearly in text, including any labels, legends, and values, so that the content can be easily processed by an LLM.\n"
                                "- Do not preserve spacing, tabs, or layout beyond what is needed for clarity.\n"
                                "- The goal is to make the content structured, clear, and easy to read as text.\n"
                                "- Return only the extracted text, with no additional explanations or descriptions about the extraction process."
                            ),
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{img_base64}"
                            },
                        },
                    ],
                }
            ]

            # Get text from OpenAI
            try:
                response = model.invoke(messages)
                extracted_text = response.content.strip()

                # Create document for this page
                # print(f"{extracted_text=}")
                doc = Document(
                    page_content=extracted_text,
                    metadata={"page": page_num + 1, "source": pdf_path},
                )
                documents.append(doc)

            except Exception as e:
                LOG.exception(f"Error processing page {page_num + 1}: {e}")
                # Create empty document for failed pages
                doc = Document(
                    page_content="",
                    metadata={
                        "page": page_num + 1,
                        "source": pdf_path,
                        "error": str(e),
                    },
                )
                documents.append(doc)

        return documents

    @classmethod
    def _get_file_extension(cls, mime_type):
        """
        Return file extensions for specific MIME types.
        """
        return cls.EXTENSIONS.get(mime_type, ".tmp")
