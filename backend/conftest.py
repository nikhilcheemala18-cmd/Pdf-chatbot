import os
import tempfile

# Point the vector store, upload dir, and SQLite DB at throwaway temp
# locations so the test suite never touches the real dev database in
# ./chroma_db, ./uploads, or ./app.db. Must happen before anything imports
# app.services.vector_store_service, app.services.db_service, or app.main,
# since all three read these env vars at module import time.
os.environ.setdefault("CHROMA_PERSIST_DIR", tempfile.mkdtemp(prefix="pdfchat_test_chroma_"))
os.environ.setdefault("UPLOAD_DIR", tempfile.mkdtemp(prefix="pdfchat_test_uploads_"))
os.environ.setdefault(
    "SQLITE_DB_PATH",
    os.path.join(tempfile.mkdtemp(prefix="pdfchat_test_db_"), "app.db"),
)
