# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Bounded working file reads with native link and identity checks."""
from spikes import platform_ops
from spikes.metadata import MAX_FILE, safe_path


def read_working_file(root, path, limit=MAX_FILE):
    return platform_ops.read_owned_file(root, safe_path(path), limit)
