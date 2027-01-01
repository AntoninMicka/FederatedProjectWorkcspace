# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Opt-in in-process desktop HTTPS connectivity backend; no remote accounts."""
import ipaddress
import json
import os
from pathlib import Path
import tempfile
import threading

from spikes import platform_ops
from spikes.administration import Administration
from spikes.configuration import parse_node, read_config, overlap
from spikes.federation_accounts import openssl
from spikes.federation_probe import PATH, reply_probe
from spikes.journal import sync_dir
from spikes.peer_transport import origin, private_address, private_lan
from spikes.project_creation import ProjectCreation
from spikes.web_server import WebHandler, WebServer


class _PrivateNetworkAccess:
    """Keep the federation probe on its separately configured LAN boundary."""

    def __init__(self, network):
        self.network = network

    def allows(self, peer):
        return peer.is_loopback or (peer.version == self.network.version and peer in self.network)


class ProbeHandler(WebHandler):
    def do_POST(self):
        from spikes.sync_fingerprint import PATH as STATE_PATH, reply as reply_state
        if self.path == STATE_PATH:
            return reply_state(self)
        if self.path == PATH:
            return reply_probe(self)
        from spikes.project_replication import PATH as REPLICATION_PATH, reply
        if self.path == REPLICATION_PATH:
            return reply(self)
        from spikes.federation_sync import PATH as SYNC_PATH, reply as reply_sync
        if self.path == SYNC_PATH:
            return reply_sync(self)
        from spikes.content_parts import PATH as PART_PATH, reply as reply_part
        if self.path == PART_PATH:
            return reply_part(self)
        return self.send_error(404)

    def do_GET(self):
        return self.send_error(405)


def private_root(node):
    node = Path(node).absolute()
    root = node.parent / ('.' + node.name + '.network')
    if root != root.resolve():
        raise ValueError('Network configuration must not use symlinks')
    try:
        data = read_config(node)
    except FileNotFoundError:
        pass  # The network root may precede node initialization.
    else:
        config = parse_node(data, location=node)
        for project in config['projects']:
            if any(overlap(root, Path(project[key])) for key in ('root', 'state_dir')):
                raise ValueError('Network configuration must remain outside projects and their state')
    return platform_ops.private_directory(root, create=True)


def publish(root, path, data):
    root, path = Path(root), Path(path)
    if path.parent != root:
        raise ValueError('Network file must be directly inside the private directory')
    platform_ops.private_directory(root)
    platform_ops.check_private_file(path, missing_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.publish-', dir=root)
    try:
        with os.fdopen(fd, 'wb') as handle:
            platform_ops.check_private_fd(fd)
            handle.write(data); handle.flush(); os.fsync(handle.fileno())
        platform_ops.replace_file(temporary, path)
        platform_ops.check_private_file(path)
        sync_dir(root)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def trust_ca(node, node_id, certificate):
    from spikes.administration import identifier
    identifier(node_id)
    root = private_root(node)
    publish(root, root / (node_id + '-ca.pem'), certificate)


class NetworkBackend:
    def __init__(self, node):
        self.node, self.server, self.thread, self.config = node, None, None, None

    @property
    def endpoint(self):
        return origin(self.config['bind'], self.config['port']) if self.server else ''

    def load(self):
        root = Path(self.node).absolute().parent / ('.' + Path(self.node).name + '.network')
        path = root / 'settings.json'
        if not os.path.lexists(path):
            return None
        private_root(self.node)
        with platform_ops.private_file(path) as handle:
            value = json.load(handle)
        self.validate(value)
        return value

    def validate(self, config):
        if not isinstance(config, dict) or set(config) != {'bind', 'port', 'lan', 'cert', 'key', 'ca', 'enabled'}:
            raise ValueError('Invalid network configuration')
        message = 'Vyberte konkrétní privátní IP adresu desktopu (IPv4 nebo IPv6) v povolené LAN.'
        if not isinstance(config['bind'], str) or not isinstance(config['lan'], str):
            raise ValueError(message)
        try:
            address = ipaddress.ip_address(config['bind'])
            network = ipaddress.ip_network(config['lan'])
        except (TypeError, ValueError):
            raise ValueError(message) from None
        if (not private_address(address) or address.is_loopback or not private_lan(network)
                or address.version != network.version or address not in network):
            raise ValueError(message)
        if type(config['port']) is not int or not 1024 <= config['port'] <= 65535 or type(config['enabled']) is not bool:
            raise ValueError('Port musí být 1024–65535.')
        for key in ('cert', 'key', 'ca'):
            if not isinstance(config[key], str):
                raise ValueError('Invalid TLS path')

    def generate(self, bind, port, lan):
        root = private_root(self.node)
        folder = Path(tempfile.mkdtemp(prefix='tls-', dir=root))
        (folder / 'ca.cnf').write_text('[req]\ndistinguished_name=dn\nx509_extensions=ca\nprompt=no\n[dn]\nCN=Desktop Workspace Local CA\n[ca]\nbasicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n')
        openssl('req', '-x509', '-nodes', '-newkey', 'rsa:3072', '-sha256', '-days', '3650',
                '-config', str(folder / 'ca.cnf'), '-keyout', str(folder / 'ca.key'), '-out', str(folder / 'ca.pem'))
        (folder / 'server.ext').write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=IP:' + str(ipaddress.ip_address(bind)) + ',IP:127.0.0.1,IP:::1\n')
        openssl('req', '-new', '-nodes', '-newkey', 'rsa:3072', '-keyout', str(folder / 'tls.key'),
                '-out', str(folder / 'tls.csr'), '-subj', '/CN=Desktop Workspace')
        openssl('x509', '-req', '-in', str(folder / 'tls.csr'), '-CA', str(folder / 'ca.pem'),
                '-CAkey', str(folder / 'ca.key'), '-CAcreateserial', '-out', str(folder / 'tls.crt'),
                '-days', '825', '-sha256', '-extfile', str(folder / 'server.ext'))
        for path in folder.iterdir():
            path.chmod(0o600)
            with path.open('rb') as handle:
                os.fsync(handle.fileno())
        sync_dir(folder); sync_dir(root)
        return dict(bind=bind, port=port, lan=lan, cert=str(folder / 'tls.crt'), key=str(folder / 'tls.key'),
                    ca=str(folder / 'ca.pem'), enabled=True)

    def start(self, config):
        import ssl
        self.validate(config)
        if not config['enabled']:
            self.config = config; return
        service = Administration(self.node, deployment='desktop')
        if not os.path.lexists(service.node) and service.repo.exists():
            raise ValueError('Restore original node.json before enabling the backend')
        ProjectCreation(self.node).initialize_node()
        with service.locked():
            pass
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.minimum_version = ssl.TLSVersion.TLSv1_2
        tls.load_cert_chain(config['cert'], config['key'])
        server = WebServer((config['bind'], config['port']), ProbeHandler)
        server.tls = tls
        server.application_access = _PrivateNetworkAccess(ipaddress.ip_network(config['lan']))
        server.administration = service
        server.node = self.node
        thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.1}, daemon=True)
        thread.start()
        self.server, self.thread, self.config = server, thread, config

    def stop(self):
        if self.server:
            self.server.shutdown(); self.thread.join(); self.server.server_close()
            self.server, self.thread = None, None

    def configure(self, config):
        previous = self.config
        self.stop()
        try:
            self.start(config)
            root = private_root(self.node)
            publish(root, root / 'settings.json', json.dumps(config).encode() + b'\n')
        except Exception:
            self.stop()
            if previous:
                self.start(previous)
            raise
