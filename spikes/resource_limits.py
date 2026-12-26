# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Bounded resource policy selected by the node owner at process startup.

Project content and remote requests cannot change this policy. It is not a
disk quota: readers and writers apply it to the same materialized snapshot.
"""
from dataclasses import dataclass
import os
import re

MIB = 1024 * 1024


@dataclass(frozen=True)
class ResourceLimits:
    project_snapshot_bytes: int
    publication_release_bytes: int


def load_limits(environ=None):
    env = os.environ if environ is None else environ

    def mib(name, default, minimum, maximum):
        value = env.get(name, str(default))
        if (not isinstance(value, str) or not re.fullmatch(r'[1-9][0-9]{0,3}', value)
                or not minimum <= int(value) <= maximum):
            raise ValueError(f'{name} must be a whole number from {minimum} to {maximum} MiB')
        return int(value) * MIB

    project = mib('FPW_PROJECT_SNAPSHOT_MIB', 256, 64, 1024)
    release = mib('FPW_PUBLICATION_RELEASE_MIB', 64, 25, 256)
    if release > project:
        raise ValueError('FPW_PUBLICATION_RELEASE_MIB must not exceed FPW_PROJECT_SNAPSHOT_MIB')
    return ResourceLimits(project, release)


LIMITS = load_limits()
