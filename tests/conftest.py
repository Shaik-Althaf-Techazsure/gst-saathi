"""Run the tests against a throwaway workspace database, never data/app/saathi.db."""
import os
import tempfile

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="saathi-test-")
os.environ.pop("MODEL_ID", None)
