"""pytest 子进程禁用外网和真实浏览器启动；用例只能使用隔离替身。"""
import socket
import subprocess
import weakref
import os
import sys
import pytest


def drain_fixture_maintenance():
    """先停止夹具定时器并排空归档，再让pytest恢复环境及临时目录。"""
    service = sys.modules.get('runtime.task_service')
    if service is None:
        return
    with service._MAINTENANCE_LOCK:
        workers = list(service._MAINTENANCE.values())
        for worker in workers:
            worker['stop'].set()
    for worker in workers:
        worker['thread'].join(timeout=30)
        if worker['thread'].is_alive():
            raise RuntimeError('EVAL_OFFLINE_POLICY: fixture maintenance did not stop')
    with service._MAINTENANCE_LOCK:
        futures = list(service._ARCHIVE_FUTURES.values())
    for future in futures:
        future.result(timeout=30)


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_teardown(item, nextitem):
    drain_fixture_maintenance()
    yield


def install_network_policy(owned_host_process=False):
    def blocked(*args, **kwargs):
        raise RuntimeError("EVAL_OFFLINE_POLICY: real network access is forbidden in fixture runs")
    # DDGS uses primp's native HTTP transport, outside Python's socket hooks.
    # Tests can still substitute a deterministic HttpClient.request fixture.
    from ddgs.http_client import HttpClient
    HttpClient.request = blocked
    original_bind=socket.socket.bind
    original_listen=socket.socket.listen
    original_connect=socket.socket.connect
    original_connect_ex=socket.socket.connect_ex
    original_resolve=socket.getaddrinfo
    listeners=weakref.WeakValueDictionary()
    def bind(sock,address):
        if not isinstance(address,tuple) or address[0] not in {'127.0.0.1','::1'} or address[1] in {18882,18883} or (address[1]!=0 and not owned_host_process):
            return blocked()
        return original_bind(sock,address)
    def listen(sock,*args):
        result=original_listen(sock,*args)
        host,port=sock.getsockname()[:2]
        listeners[(host,port)]=sock
        return result
    def allowed(address):
        if not isinstance(address,tuple) or len(address)<2:
            return False
        host='127.0.0.1' if address[0]=='localhost' else address[0]
        if owned_host_process and host in {'127.0.0.1','::1'} and int(address[1]) not in {18882,18883}:
            return True
        listener=listeners.get((host,int(address[1])))
        return listener is not None and listener.fileno()>=0
    def connect(sock,address):
        return original_connect(sock,address) if allowed(address) else blocked()
    def connect_ex(sock,address):
        return original_connect_ex(sock,address) if allowed(address) else blocked()
    def resolve(host,port,*args,**kwargs):
        if not allowed((host,port)):
            return blocked()
        return original_resolve('127.0.0.1' if host=='localhost' else host,port,*args,**kwargs)
    socket.socket.bind=bind
    socket.socket.listen=listen
    socket.socket.connect=connect
    socket.socket.connect_ex=connect_ex
    socket.getaddrinfo=resolve


def pytest_addoption(parser):
    parser.addoption('--kr-owned-host-process', action='store_true', default=False)


@pytest.fixture(autouse=True)
def restore_test_environment():
    # 部分旧安装测试会直接写os.environ；合批后不能把配置带到后续用例。
    previous = dict(os.environ)
    yield
    # Background maintenance and archive I/O may still hold paths from this
    # fixture.  Stop and drain them before pytest restores the next fixture's
    # environment or removes its temporary directory.
    drain_fixture_maintenance()
    os.environ.clear()
    os.environ.update(previous)


def pytest_configure(config):
    config._kr_collection_environment = dict(os.environ)
    install_network_policy(config.getoption('--kr-owned-host-process'))
    original = subprocess.Popen
    class GuardedPopen(original):
        def __init__(self, args, *rest, **kwargs):
            text = str(args).lower()
            if any(name in text for name in ["chrome.exe", "msedge.exe", "firefox.exe", "curl", "wget", "playwright install", "yt-dlp", "powershell", "cmd.exe"]):
                raise RuntimeError("EVAL_OFFLINE_POLICY: external helper/browser launch forbidden")
            super().__init__(args, *rest, **kwargs)
    subprocess.Popen = GuardedPopen


def pytest_collection_finish(session):
    # 导入旧验收脚本也会setdefault关闭ASR；收集阶段的副作用不能改变待测默认值。
    os.environ.clear()
    os.environ.update(session.config._kr_collection_environment)
