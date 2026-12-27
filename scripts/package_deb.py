# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
#
"""Build an installable desktop PoC using system runtime dependencies."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

if __package__:
    from .license_files import license_files
    from .package_desktop import extension_files
    from .release_version import read_version, validate_version
else:
    from license_files import license_files
    from package_desktop import extension_files
    from release_version import read_version, validate_version

ROOT = Path(__file__).resolve().parents[1]
NAME = 'federated-workspace-poc'


def build(output, version=None):
    version = read_version(ROOT) if version is None else validate_version(version)
    packaged_version = (version + '\n').encode('ascii')
    legal_sources = license_files(ROOT)
    output = Path(output).absolute()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.deb-', dir=output.parent) as tmp:
        stage = Path(tmp) / 'root'
        maintainer = 'Federated workspace contributors <federated-workspace-poc@users.noreply.github.com>'
        def write(name, data, mode=0o644):
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            path.chmod(mode)
        # All extension modules: the desktop builds its VSIX from this directory.
        for name in extension_files(ROOT / 'extensions/workspace-bridge'):
            write(f'usr/lib/{NAME}/extensions/workspace-bridge/{name}',
                  (ROOT / 'extensions/workspace-bridge' / name).read_bytes())
        for source in sorted((ROOT / 'spikes').glob('*.py')):
            if source.is_symlink() or not source.is_file():
                raise ValueError('Expected regular source')
            write(f'usr/lib/{NAME}/spikes/{source.name}', source.read_bytes())
        for source in sorted((ROOT / 'modules').glob('*.json')):
            if source.is_symlink() or not source.is_file():
                raise ValueError('Expected regular module declaration')
            write(f'usr/lib/{NAME}/modules/{source.name}', source.read_bytes())
        for source in legal_sources:
            write(f'usr/share/doc/{NAME}/{source.relative_to(ROOT)}', source.read_bytes())
            # Desktop deployment builds the same source/legal allowlist as CLI deployment.
            write(f'usr/lib/{NAME}/{source.relative_to(ROOT)}', source.read_bytes())
        write(f'usr/lib/{NAME}/requirements.txt', (ROOT / 'requirements.txt').read_bytes())
        write(f'usr/lib/{NAME}/VERSION', packaged_version)
        for name in ('TODO.md', 'BACKLOG.md', 'WORK_LOG.md',
                     'Federovaný projektový LLM workspace – Master Checklist - základní roadmapa.md'):
            write(f'usr/lib/{NAME}/{name}', (ROOT / name).read_bytes())
        write(f'usr/lib/{NAME}/docs/roadmap-graph.json',
              (ROOT / 'docs/roadmap-graph.json').read_bytes())
        from spikes.manuals import manual_paths
        for name in (*manual_paths(), 'docs/publication-model-a-contract.md',
                     'docs/publication-model-a-verification.md', 'docs/publication-model-a-design-handoff.md',
                     'docs/publication-reference-comparison.md'):
            write(f'usr/lib/{NAME}/{name}', (ROOT / name).read_bytes())
        write(f'usr/share/doc/{NAME}/julia-runner.md',
              (ROOT / 'docs/julia-runner.md').read_bytes())
        write(f'usr/share/doc/{NAME}/VERSION', packaged_version)
        write(f'usr/share/doc/{NAME}/CHANGELOG.md', (ROOT / 'CHANGELOG.md').read_bytes())
        for script in ('deploy_omnia.py', 'install_web.py', 'license_files.py',
                       'julia_runtime_binding.py'):
            source = ROOT / 'scripts' / script
            if source.is_symlink() or not source.is_file():
                raise ValueError('Expected regular deployment source')
            write(f'usr/lib/{NAME}/scripts/{script}', source.read_bytes())
        write(f'usr/lib/{NAME}/scripts/__init__.py', b'')
        write(f'usr/share/doc/{NAME}/copyright', (
            'Workspace original sources: Copyright 2026 Antonín Mička\n'
            'License: MPL-2.0. Third-party notices and license documents retain\n'
            'their respective ownership and terms; see THIRD_PARTY_NOTICES.md.\n\n'
        ).encode() + (ROOT / 'LICENSE').read_bytes())
        write(f'usr/share/doc/{NAME}/README', b'Desktop PoC: create local projects and read committed artifacts. Close before upgrading.\nRuntime dependencies are supplied by the OS, not bundled.\nSee THIRD_PARTY_NOTICES.md and docs/legal/RELINKING.md for licenses and library replacement.\n')
        write(f'usr/bin/{NAME}', b'#!/bin/sh\n# SPDX-FileCopyrightText: 2026 Anton\xc3\xadn Mi\xc4\x8dka\n# SPDX-License-Identifier: MPL-2.0\nset -eu\ncd -- "$(dirname -- "$(readlink -f -- "$0")")/../lib/federated-workspace-poc"\nexec /usr/bin/python3 -I -c \'import sys; sys.path.insert(0, "."); from spikes.desktop import main; raise SystemExit(main())\' "$@"\n', 0o755)
        write(f'usr/bin/{NAME}-julia', b'#!/bin/sh\n# SPDX-FileCopyrightText: 2026 Anton\xc3\xadn Mi\xc4\x8dka\n# SPDX-License-Identifier: MPL-2.0\nset -eu\ncd -- "$(dirname -- "$(readlink -f -- "$0")")/../lib/federated-workspace-poc"\nFPW_JULIA_ENTRYPOINT=installed exec /usr/bin/python3 -I -c \'import sys; sys.path.insert(0, "."); from spikes.julia_cli import main; raise SystemExit(main())\' "$@"\n', 0o755)
        write(f'usr/share/applications/{NAME}.desktop', f'# SPDX-FileCopyrightText: 2026 Antonín Mička\n# SPDX-License-Identifier: MPL-2.0\n[Desktop Entry]\nType=Application\nName=Projektový workspace PoC\nExec={NAME}\nTerminal=false\nCategories=Office;\n'.encode())
        write('DEBIAN/control', (
            f'Package: {NAME}\n'
            f'Version: {version}\n'
            f'Architecture: all\n'
            f'Maintainer: {maintainer}\n'
            'Depends: python3 (>= 3.11), python3-pyside6.qtwebenginewidgets, python3-yaml (>= 6.0.3), python3-yaml (<< 6.0.4), python3-segno (>= 1.6.6), git, coreutils, poppler-utils, openssh-client, openssl, bubblewrap\n'
            'Section: utils\n'
            'Priority: optional\n'
            'Homepage: https://github.com/AntoninMicka/FederatedProjectWorkcspace\n'
            'Description: Experimental project workspace desktop\n'
            ' Local project creation, registration and committed artifact listing.\n'
        ).encode())
        for directory in stage.rglob('*'):
            if directory.is_dir():
                directory.chmod(0o755)
        stage.chmod(0o755)
        candidate = Path(tmp) / 'candidate.deb'
        subprocess.run(['dpkg-deb', '--root-owner-group', '--build', str(stage), str(candidate)], check=True)
        with candidate.open('rb') as stream:
            os.fsync(stream.fileno())
        os.link(candidate, output)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--version')
    args = parser.parse_args()
    version = read_version(ROOT) if args.version is None else validate_version(args.version)
    output = args.output or ROOT / 'dist' / f'{NAME}_{version}_all.deb'
    print(build(output, version))


if __name__ == '__main__':
    main()
