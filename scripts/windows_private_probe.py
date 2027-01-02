# SPDX-FileCopyrightText: 2027 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Owner side of the two-session NTFS check in docs/windows-native.md."""
from contextlib import contextmanager, ExitStack
import os
from pathlib import Path
import sys
from uuid import uuid4

from spikes import platform_ops


@contextmanager
def fixture(parent):
    import win32security
    from spikes.platform_windows import _user_sid

    run = uuid4().hex
    directory = parent / ('fpw-' + run)
    control = parent / ('fpw-' + run + '.txt')
    sample = directory / 'sample.txt'
    data = (run + ' ' + win32security.ConvertSidToStringSid(_user_sid())).encode('ascii')
    # Never reuse an existing directory or recursively remove shared content.
    if os.path.lexists(directory):
        raise FileExistsError(directory)
    with ExitStack() as cleanup:
        platform_ops.private_directory(directory, create=True)
        cleanup.callback(directory.rmdir)

        def remove_sample():
            platform_ops.private_directory(directory)
            sample.unlink()

        for path in (sample, control):
            with path.open('xb') as handle:
                cleanup.callback(remove_sample if path == sample else control.unlink)
                handle.write(data)

        def verify():
            with platform_ops.private_file(sample) as handle, control.open('rb') as public:
                if handle.read(len(data) + 1) != data or public.read(len(data) + 1) != data:
                    raise ValueError('Probe files changed')

        verify()
        yield run
        verify()


def main():
    if sys.platform != 'win32':
        raise SystemExit('This probe requires Windows')
    parent = Path(os.environ['PUBLIC']) / 'Documents'
    with fixture(parent) as run:
        print('WIN-04 run:', run)
        print('Keep this session open. Follow docs/windows-native.md in the second session.')
        input('After recording the second account result, press Enter to verify and clean up. ')
    print('Owner check complete. Record the second session result separately.')


if __name__ == '__main__':
    main()
