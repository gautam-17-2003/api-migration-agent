"""Tests for the file operations tools."""

import os

import pytest
# pyrefly: ignore [missing-import]
from src.tools.file_ops import read_file, write_file, set_workspace


class TestFileOps:
    @pytest.fixture(autouse=True)
    def setup_workspace(self, tmp_path):
        """Create a temp workspace with a test file."""
        self.workspace = str(tmp_path)
        set_workspace(self.workspace)

        # Create a sample file
        sample = tmp_path / "sample.py"
        sample.write_text("print('hello')\n", encoding="utf-8")

        # Create a tests directory with a file
        tests_dir = tmp_path / "tests"
        tests_dir.mkdir()
        test_file = tests_dir / "test_sample.py"
        test_file.write_text("def test_hello(): pass\n", encoding="utf-8")

    def test_read_file(self):
        result = read_file.invoke({"filepath": "sample.py"})
        assert "print('hello')" in result

    def test_read_nonexistent_file(self):
        result = read_file.invoke({"filepath": "nonexistent.py"})
        assert "ERROR" in result

    def test_write_file(self):
        result = write_file.invoke({
            "filepath": "new_file.py",
            "content": "x = 1\n",
        })
        assert "Successfully" in result
        # Verify the file was written
        content = (
            open(os.path.join(self.workspace, "new_file.py"), encoding="utf-8").read()
        )
        assert content == "x = 1\n"

    def test_write_to_tests_rejected(self):
        result = write_file.invoke({
            "filepath": "tests/test_sample.py",
            "content": "modified",
        })
        assert "REJECTED" in result

    def test_path_traversal_blocked(self):
        with pytest.raises(ValueError, match="Path traversal"):
            # pyrefly: ignore [missing-import]
            from src.tools.file_ops import _validate_path
            _validate_path("../../etc/passwd")
