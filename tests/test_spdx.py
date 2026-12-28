# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]

CHECKED_SUFFIXES = {
    ".py",
    ".sh",
    ".c",
    ".h",
    ".cpp",
    ".hpp",
    ".js",
    ".ts",
    ".html",
    ".css",
    ".yml",
    ".yaml",
    ".toml",
    ".md",
}

EXCLUDED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    "vendor",
    "third_party",
    "dist",
    "build",
}

EXCLUDED_PATHS = {
    Path("LICENSE"),
    Path("REUSE_CATALOG.private.md"),
}

EXCLUDED_PREFIXES = (
    Path("docs/legal/licenses"),
    # Node-local worktrees and experiment evidence are not project sources.
    # Keep this root-scoped so a similarly named source directory is checked.
    Path(".worktrees"),
)

MAX_HEADER_BYTES = 8192

# Fixtures whose exact bytes are pinned by SHA-256 cannot carry a header. They
# use a REUSE sidecar ("<name>.license") instead; other sources may not.
SIDECAR_PREFIX = Path("tests/data")


def header_source(path: Path) -> Path:
    sidecar = path.with_name(path.name + ".license")

    if SIDECAR_PREFIX in path.relative_to(ROOT).parents and sidecar.is_file():
        return sidecar

    return path


def is_excluded(path: Path) -> bool:
    relative = path.relative_to(ROOT)

    if any(part in EXCLUDED_DIRS for part in relative.parts):
        return True

    if relative in EXCLUDED_PATHS:
        return True

    if any(
        relative == prefix or prefix in relative.parents
        for prefix in EXCLUDED_PREFIXES
    ):
        return True

    return False


def files_requiring_spdx():
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue

        if path.suffix.lower() not in CHECKED_SUFFIXES:
            continue

        if is_excluded(path):
            continue

        yield path


class SPDXTests(unittest.TestCase):

    def test_local_worktree_evidence_is_excluded_but_sources_remain_checked(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            files = [".worktrees/run/report.md", ".worktrees/run/project/source.py",
                     "source.py", "docs/.worktrees/example.md", ".worktrees-source/example.py"]
            for relative in files:
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("Missing SPDX metadata\n", encoding="utf-8")
            with patch.dict(files_requiring_spdx.__globals__, ROOT=root):
                selected = {str(path.relative_to(root)) for path in files_requiring_spdx()}
                self.assertEqual({"source.py", "docs/.worktrees/example.md",
                                  ".worktrees-source/example.py"}, selected)
                with self.assertRaisesRegex(AssertionError, "source.py: missing SPDX"):
                    self.test_project_text_files_have_spdx_metadata()

    def test_sidecar_counts_only_for_pinned_fixtures_and_must_be_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = root / "tests/data/pinned.js"
            fixture.parent.mkdir(parents=True)
            fixture.write_text("run();")
            sidecar = root / "tests/data/pinned.js.license"
            complete = ("SPDX-FileCopyrightText: 2026 Test\n"
                        "SPDX-License-Identifier: MPL-2.0\n")
            with patch(__name__ + ".ROOT", root):
                sidecar.write_text(complete)
                self.test_project_text_files_have_spdx_metadata()
                sidecar.write_text("SPDX-FileCopyrightText: 2026 Test\n")
                with self.assertRaisesRegex(AssertionError, "SPDX-License-Identifier"):
                    self.test_project_text_files_have_spdx_metadata()
                sidecar.write_text(complete)
                (root / "source.js").write_text("run();")
                (root / "source.js.license").write_text(complete)
                with self.assertRaisesRegex(AssertionError, "source.js: missing SPDX"):
                    self.test_project_text_files_have_spdx_metadata()

    def test_project_text_files_have_spdx_metadata(self):
        missing = []

        for path in files_requiring_spdx():
            try:
                with header_source(path).open("r", encoding="utf-8", errors="strict") as handle:
                    header_lines = []

                    for _ in range(100):
                        line = handle.readline()

                        if not line:
                            break

                        header_lines.append(line)

                    header = "".join(header_lines)
            except UnicodeDecodeError:
                self.fail(
                    f"Expected project text file is not valid UTF-8: "
                    f"{path.relative_to(ROOT)}"
                )

            problems = []

            if "SPDX-FileCopyrightText:" not in header:
                problems.append("SPDX-FileCopyrightText")

            if "SPDX-License-Identifier:" not in header:
                problems.append("SPDX-License-Identifier")

            if problems:
                missing.append(
                    f"{path.relative_to(ROOT)}: missing "
                    + ", ".join(problems)
                )

        self.assertFalse(
            missing,
            "Files without required SPDX metadata:\n"
            + "\n".join(f"  - {item}" for item in missing),
        )


if __name__ == "__main__":
    unittest.main()
