"""Isolate the database and model files before any test imports storage."""

import os
import tempfile

os.environ["STATE"] = tempfile.mkdtemp()
if "TEST_DATABASE_URL" in os.environ:
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
else:
    os.environ.pop("DATABASE_URL", None)
