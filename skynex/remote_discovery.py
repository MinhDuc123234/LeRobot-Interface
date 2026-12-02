"""LAN discovery only: never exposes a robot-control endpoint."""
import socket
import threading
import uuid

SERVICE_TYPE = '_skynex-find._tcp.local.'
_lock = threading.Lock()
_zc = None
_info = None
_instance = uuid.uuid4().hex[:12]

def start():
    global _zc, _info
    from zeroconf import Zeroconf, ServiceInfo
    import ifaddr
    with _lock:
        if _zc is not None:
            return {'active': True}
        zc = Zeroconf()
        try:
            name = 'SkyNex-' + _instance + '.' + SERVICE_TYPE
            addresses = [socket.inet_aton(ip.ip) for adapter in ifaddr.get_adapters() for ip in adapter.ips if isinstance(ip.ip, str) and not ip.ip.startswith('127.') and not ip.ip.startswith('169.254.') and ip.ip != '0.0.0.0']
            if not addresses: raise ValueError('Không tìm thấy địa chỉ IPv4 mạng LAN trên máy này.')
            info = ServiceInfo(SERVICE_TYPE, name, addresses=addresses, port=8767, properties={'role': 'controller', 'stage': 'discovery-only'}, server='skynex-' + _instance + '.local.')
            zc.register_service(info)
        except Exception:
            zc.close()
            raise
        _zc, _info = zc, info
        return {'active': True}

def stop():
    global _zc, _info
    with _lock:
        zc, info = _zc, _info
        _zc = _info = None
        if zc is not None:
            try: zc.unregister_service(info)
            finally: zc.close()
    return {'active': False}

def status():
    with _lock: return {'active': _zc is not None}

def scan():
    from zeroconf import Zeroconf, ServiceBrowser
    found = {}
    class Listener:
        def add_service(self, zc, kind, name):
            info = zc.get_service_info(kind, name, timeout=800)
            if info and info.properties.get(b'role') == b'controller':
                found[name] = {'name': name.removesuffix('.' + SERVICE_TYPE), 'addresses': info.parsed_addresses()}
        def update_service(self, zc, kind, name): self.add_service(zc, kind, name)
        def remove_service(self, zc, kind, name): found.pop(name, None)
    zc = Zeroconf()
    browser = ServiceBrowser(zc, SERVICE_TYPE, Listener())
    try:
        threading.Event().wait(3)
        return {'hosts': list(found.values())}
    finally:
        browser.cancel()
        zc.close()
