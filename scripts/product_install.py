"""Install, activate, roll back, or inspect a local KnowledgeRadar product copy.

This command is intentionally local-only.  It never uploads, prints, or
overwrites user configuration.  Source-checkout installation remains in
``install.bat``; this is the public package lifecycle entry point.
"""

from __future__ import annotations

import argparse
from contextlib import nullcontext, contextmanager
from functools import wraps
import inspect
import importlib.util
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
import zipfile
from typing import Any
from uuid import uuid4


PACKAGE_ROOT = Path(__file__).resolve().parents[1]
PLUGIN_NAME = "knowledgeradar-research"
ACTIVE_SCHEMA = "knowledgeradar-active-install/v1"
CAPABILITY_STATE_SCHEMA = "knowledgeradar-capability-state/v1"
CAPABILITY_IDS = ("browser", "xhs_bridge", "media_downloader", "transcription_model", "docling")
MODEL_CAPABILITIES = {
    "transcription_model": "qwen3-asr-0.6b",
    "docling": "docling",
}


def _read_helper(name, path):
    """纯检查不让 import loader 往候选目录写入字节码。"""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    exec(compile(path.read_bytes(), str(path), 'exec'), module.__dict__)
    return module


def browser_link_lifecycle():
    return _read_helper('kr_browser_link_install', Path(__file__).with_name('browser_link_install.py'))


def browser_host_plan(install_root):
    active=load_active(install_root)
    if not active:raise RuntimeError('installed_product_required')
    lifecycle=browser_link_lifecycle()
    return {**lifecycle.handoff_plan(install_root),'scope':'native_host_registration_only'}


def cli_lifecycle():
    return _read_helper('kr_product_cli', Path(__file__).with_name('product_cli_launcher.py'))


def installation_maintenance(function):
    @wraps(function)
    def guarded(*args, **kwargs):
        values = inspect.signature(function).bind(*args, **kwargs).arguments
        install_root = Path(values['install_root'])
        active = load_active(install_root) if (install_root/'active.json').is_file() else None
        result = None
        handoff_error = None
        try:
            with runtime_handoff(active, install_root):
                with cli_lifecycle().maintenance(active, package_root=PACKAGE_ROOT) if active else nullcontext():
                    result = function(*args, **kwargs)
        except (OSError, RuntimeError) as exc:
            if result is None:
                raise
            handoff_error = type(exc).__name__
        current = load_active(install_root) if (install_root/'active.json').is_file() else result.get('active')
        if current:
            readiness = ({'status': 'unavailable', 'reason': 'runtime_user_session_handoff_failed',
                          'error_type': handoff_error} if handoff_error else complete_runtime_handoff(install_root, current))
            result['runtime_readiness'] = readiness
            result['native_host_binding'] = {'status': 'pending_host_refresh' if active != current else 'not_revalidated'}
            if readiness.get('status') != 'ready' and result.get('status') in {'APPLIED', 'ROLLED_BACK'}:
                result['status'] += '_RUNTIME_NOT_READY'
            if function.__name__ in {'apply_install', '_apply_install'}:
                recovery = values.get('recovery')
                with recovery.step() if recovery else nullcontext():
                    write_json_atomic(Path(current['data_root'])/'receipts/activation.json', result)
        return result
    return guarded


def runtime_handoff(active, install_root):
    return cli_lifecycle().runtime_manager_handoff(active, install_root=install_root, package_root=PACKAGE_ROOT)


def settle_terminal_recording_conflicts(active):
    """兼容旧内核的退出合同；只分类已证实的永久冲突，不执行任务或改写固定证据。"""
    data_root = Path(active['data_root'])
    if not (data_root / 'logs' / 'knowledgeradar-tasks.sqlite3').is_file():
        return []
    environment = dict(os.environ)
    environment.update(cli_lifecycle().active_environment(active))
    # Use this installer's code, not the old owner's implementation. Data paths
    # still come from the selected active installation, never the checkout.
    environment.update(PYTHONPATH=str(PACKAGE_ROOT/'src'), KR_SOURCE_ROOT=str(PACKAGE_ROOT/'src'),
                       KR_PROJECT_ROOT=str(PACKAGE_ROOT))
    command = [str(quiet_runtime_python(_active_runtime(Path(active['program_root']).parents[1], active))),
        '-X', 'utf8', '-c', 'import json,sys; sys.path.insert(0,sys.argv[1]); '
        'from runtime.tasks import TaskStore; '
        'print(json.dumps(TaskStore(sys.argv[2]).quarantine_recording_conflicts()))',
        str(PACKAGE_ROOT/'src'),
        str(data_root/'logs'/'knowledgeradar-tasks.sqlite3')]
    try:
        process = subprocess.run(command, env=environment, cwd=PACKAGE_ROOT,
            capture_output=True, text=True, encoding='utf-8', timeout=30, check=False,
            **({'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}))
        result = json.loads(process.stdout) if process.returncode == 0 else None
        if not isinstance(result, list) or not all(isinstance(item, str) for item in result):
            raise RuntimeError('terminal_recording_conflict_classification_failed')
        return result
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError('terminal_recording_conflict_classification_failed') from exc


def _query_runtime(install_root, active, *, start):
    """核内核真实身份；不宣称Codex当前session已重新绑定。"""
    try:
        executable = quiet_runtime_python(_active_runtime(Path(install_root), active))
        environment = dict(os.environ)
        environment.update(cli_lifecycle().active_environment(active))
        for key in ('KR_OWNER_ROOT', 'KR_RUNTIME_ROLE'):
            environment.pop(key, None)
        if not start:
            environment['PYTHONDONTWRITEBYTECODE'] = '1'
        operation = 'start(timeout=35)' if start else 'status()'
        command = [str(executable), '-X', 'utf8', '-c',
            'import json; from runtime.execution_owner import OwnerClient; print(json.dumps(OwnerClient().'+operation+'))']
        result = subprocess.run(command, env=environment, cwd=active['program_root'],
            capture_output=True, text=True, encoding='utf-8', timeout=45 if start else 6, check=False,
            **({'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}))
        value = json.loads(result.stdout) if result.returncode == 0 else {'status':'unavailable', 'reason':'runtime_start_failed', 'exit_code': result.returncode}
        return {key: value[key] for key in ('status', 'reason', 'exit_code', 'pid', 'generation', 'source_identity', 'protocol', 'layer') if key in value}
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        return {'status': 'unavailable', 'reason': type(exc).__name__}


def complete_runtime_handoff(install_root, active):
    return _query_runtime(install_root, active, start=True)


@installation_maintenance
def browser_host_apply(install_root, confirmation):
    active=load_active(install_root)
    if not confirmation:raise RuntimeError('explicit_host_handoff_required')
    lifecycle=browser_link_lifecycle()
    if lifecycle.handoff_plan(install_root)['confirmation_token']!=confirmation:
        raise RuntimeError('browser_link_handoff_plan_stale')
    result=lifecycle.apply(Path(active['program_root']),install_root,Path(active['data_root']),handoff_confirmation=confirmation)
    active['browser_link']=result
    write_json_atomic(install_root/'active.json',active)
    write_json_atomic(Path(active['data_root'])/'receipts/browser-host-handoff.json',result)
    return result


@installation_maintenance
def bundled_component_apply(install_root, component):
    active=load_active(install_root)
    if not active:raise RuntimeError('installed_product_required')
    return _prepare_bundled_component(Path(active['program_root']),install_root,Path(active['data_root']),component)


def _prepare_bundled_component(program_root, install_root, data_root, component):
    """Use the same drain boundary for upgrades and console preparation."""
    sys.path.insert(0,str(program_root/'src'))
    from runtime.browser_components import prepare_component,component_status
    arguments={'program':program_root,'install':install_root,'state':data_root/'state'}
    status=component_status(component,**arguments)
    if status['status']=='prepared':return status
    if status['status']=='version_collision':raise ValueError('component_same_version_different_bundle_preserved')
    if component=='opencli':_quiesce_data_bridges(data_root)
    lifecycle=browser_link_lifecycle()
    state=None;drained={}
    if component=='browser_link':
        registered=lifecycle.read_registration()
        # Preparing our extension files does not authorize touching another
        # installation's Host. Registration handoff remains a separate action.
        if registered and Path(registered).resolve().is_relative_to((install_root/'components/browser_link').resolve()):
            state=lifecycle._registered_state(registered,install_root)
            drained=lifecycle._drain_idle(state,'component_update')
    try:
        result=prepare_component(component,**arguments)
    finally:
        if state and drained.get('connected',True):lifecycle._control(state,'resume')
    return result


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def path_hash(path: Path) -> str:
    return hashlib.sha256(str(path.resolve()).encode("utf-8")).hexdigest()[:24]


def default_install_root() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "KnowledgeRadar"


def runtime_python(runtime_root: Path) -> Path:
    return runtime_root / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def quiet_runtime_python(executable):
    # GUI入口要贯穿venv/base转发链；仅给python.exe加NO_WINDOW不够。
    spec = importlib.util.spec_from_file_location('kr_install_process', PACKAGE_ROOT/'src/runtime/process.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.background_python_executable(executable)


def require_python_312(python_exe: Path) -> None:
    result = subprocess.run(
        [str(python_exe), "-c", "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"],
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        check=False,
    )
    if result.returncode or result.stdout.strip() != "3.12":
        raise RuntimeError("KnowledgeRadar requires an available Python 3.12 interpreter")


def run_runtime_check(command: list[str], *, cwd: Path, action: str, env: dict[str, str] | None = None) -> None:
    result = subprocess.run(
        command, cwd=cwd, env=env, text=True, encoding="utf-8", errors="replace", capture_output=True, check=False
    )
    if result.returncode:
        detail = (result.stderr or result.stdout).strip().splitlines()
        suffix = f": {detail[-1][:240]}" if detail else ""
        raise RuntimeError(f"runtime bootstrap failed while {action}{suffix}")


def ensure_runtime(program_root: Path, install_root: Path, version: str, base_python: Path) -> Path:
    require_python_312(base_python)
    lock = program_root / "config/runtime-win-py312.lock"
    artifacts = program_root / "config/runtime-artifacts.json"
    if not lock.is_file() or not artifacts.is_file():
        raise RuntimeError("locked runtime inputs are missing")
    artifact_identity = json.loads(artifacts.read_text(encoding="utf-8"))
    if artifact_identity.get("lock_sha256") != sha256_file(lock) or artifact_identity.get(
        "pyproject_sha256"
    ) != sha256_file(program_root / "pyproject.toml"):
        raise RuntimeError("runtime lock identity mismatch")
    wheels = program_root / "runtime-wheelhouse"
    for row in artifact_identity["wheels"]:
        path = wheels / row["file"]
        if path.name != row["file"] or not path.is_file() or sha256_file(path) != row["sha256"]:
            raise RuntimeError("runtime wheel identity mismatch")
    runtime_root = install_root / "runtime" / version
    executable = runtime_python(runtime_root)
    runtime_env = dict(os.environ)
    runtime_env["PYTHONPATH"] = str(program_root / "src")
    runtime_env["KR_DATA_ROOT"] = str(install_root / "runtime-check-data")
    runtime_env["KR_STATE_DIR"] = str(install_root / "runtime-check-data/state")
    runtime_env["KR_DESKTOP_NOTIFICATIONS_DISABLED"] = "1"
    runtime_env["PYTHONDONTWRITEBYTECODE"] = "1"
    receipt_identity = {
        "schema": "knowledgeradar-locked-runtime/v1",
        "lock_sha256": sha256_file(lock),
        "artifacts_sha256": sha256_file(artifacts),
        "python_target": "3.12",
    }
    runtime_receipt = runtime_root / "runtime-receipt.json"
    if executable.is_file():
        if not runtime_receipt.is_file() or json.loads(runtime_receipt.read_text(encoding="utf-8")) != receipt_identity:
            raise RuntimeError("existing runtime has a different or unrecorded dependency identity")
        run_runtime_check(
            [str(executable), "-c", "import mcp; import server"],
            cwd=program_root,
            action="checking the existing runtime",
            env=runtime_env,
        )
        return executable
    runtime_parent = runtime_root.parent
    runtime_parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".runtime-staging-", dir=runtime_parent))
    try:
        run_runtime_check(
            [str(base_python), "-m", "venv", str(staging)], cwd=program_root, action="creating the product runtime"
        )
        staged_python = runtime_python(staging)
        run_runtime_check(
            [
                str(staged_python),
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                "--no-input",
                "--no-index",
                "--find-links",
                str(wheels),
                "--require-hashes",
                "-r",
                str(lock),
            ],
            cwd=program_root,
            action="installing product dependencies",
        )
        # setuptools的元数据/构建输出只写临时副本，程序目录始终保留制品原字节。
        with tempfile.TemporaryDirectory(prefix=".source-build-", dir=runtime_parent) as source_temp:
            build_input = Path(source_temp) / "payload"
            shutil.copytree(
                program_root,
                build_input,
                ignore=shutil.ignore_patterns("runtime-wheelhouse", "__pycache__", "*.pyc", "*.egg-info"),
            )
            run_runtime_check(
                [
                    str(staged_python),
                    "-m",
                    "pip",
                    "install",
                    "--no-index",
                    "--no-deps",
                    "--no-build-isolation",
                    str(build_input),
                ],
                cwd=build_input,
                action="installing the bound product source",
            )
        run_runtime_check(
            [str(staged_python), "-c", "import mcp; import server"],
            cwd=program_root,
            action="checking the product runtime",
            env=runtime_env,
        )
        if runtime_root.exists():
            raise RuntimeError("existing product runtime is incomplete; remove it explicitly before retrying")
        write_json_atomic(staging / "runtime-receipt.json", receipt_identity)
        staging.replace(runtime_root)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return executable


def version_for(package_root: Path) -> str:
    with (package_root / "pyproject.toml").open("rb") as handle:
        return str(tomllib.load(handle)["project"]["version"])


def safe_child(root: Path, path: Path) -> Path:
    root = root.resolve()
    path = path.resolve()
    if path != root and root not in path.parents:
        raise ValueError(f"path escapes install root: {path}")
    return path


def load_active(install_root: Path) -> dict[str, Any]:
    path = install_root / "active.json"
    if not path.is_file():
        raise RuntimeError("no active KnowledgeRadar installation")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema") != ACTIVE_SCHEMA:
        raise RuntimeError("unsupported active-install record")
    program_root = safe_child(install_root / "app", Path(str(payload.get("program_root") or "")))
    if not (program_root / "src" / "server.py").is_file():
        raise RuntimeError("active program is incomplete")
    return payload


def select_data_root(install_root: Path, requested: str = '', *, first_install_required=False) -> Path:
    """升级继承唯一active记录；首次安装须显式选择，不猜另一份空数据。"""
    active_path=install_root/'active.json'
    current=load_active(install_root) if active_path.exists() else None
    if requested:return Path(requested).expanduser().resolve()
    if current:
        selected=Path(str(current.get('data_root') or '')).expanduser()
        if not selected.is_absolute() or not selected.is_dir():raise RuntimeError('selected data root unavailable; restore it or use explicit data migration')
        return selected.resolve()
    if first_install_required:raise RuntimeError('first installation requires an explicitly selected --data-root')
    return install_root/'data'


def choose_data_root():
    """安装界面只选择目录；取消不会产生安装或数据变更。"""
    if os.name!='nt':raise RuntimeError('use --data-root on this operating system')
    sys.path.insert(0,str(PACKAGE_ROOT/'src'))
    from runtime.process import silent_subprocess_run
    script=("Add-Type -AssemblyName System.Windows.Forms; "
        "$dialog=New-Object System.Windows.Forms.FolderBrowserDialog; "
        "$dialog.Description='KnowledgeRadar: choose your data directory'; "
        "if($dialog.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK){"
        "[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false); "
        "[Console]::Write($dialog.SelectedPath)}else{exit 2}")
    selected=silent_subprocess_run(['powershell.exe','-NoProfile','-STA','-Command',script],
        capture_output=True,text=True,encoding='utf-8',timeout=1800)
    if selected.returncode or not selected.stdout.strip():raise RuntimeError('data directory selection cancelled; installation not started')
    return selected.stdout.strip()


def write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False, suffix=".tmp") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        temporary = Path(handle.name)
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def _write_text_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=path.parent,delete=False,suffix='.tmp') as handle:
        temporary=Path(handle.name)
        handle.write(text);handle.flush();os.fsync(handle.fileno())
    try:temporary.replace(path)
    finally:temporary.unlink(missing_ok=True)


def replace_mcp_block(text: str, block: str) -> str:
    headings = {"[mcp_servers.knowledgeradar]", "[mcp_servers.knowledgeradar.env]"}
    lines = text.splitlines(keepends=True)
    output: list[str] = []
    inserted = False
    index = 0
    while index < len(lines):
        if lines[index].strip() not in headings:
            output.append(lines[index])
            index += 1
            continue
        if not inserted:
            output.append(block + "\n")
            inserted = True
        index += 1
        while index < len(lines) and not (lines[index].strip().startswith("[") and lines[index].strip().endswith("]")):
            index += 1
    return "".join(output) if inserted else (text.rstrip() + "\n\n" + block + "\n")


def ensure_mcp_catalog_wait(text: str) -> str:
    """Render the Codex MCP catalog wait as an explicit product policy.

    The server's own startup timeout is 30 seconds. Leaving Codex's optional
    MCP grace at its short default makes cold starts race the first tool
    catalog, especially immediately after a Desktop or computer restart. Codex
    interprets zero as "use this server's startup_timeout_sec", so the policy
    follows the installed server's explicit 30-second startup budget instead
    of the short optional-server default.
    """

    lines = [line for line in text.splitlines() if not line.strip().startswith("mcp_optional_startup_grace_ms")]
    insert_at = next((index for index, line in enumerate(lines) if line.lstrip().startswith("[")), len(lines))
    lines.insert(insert_at, "mcp_optional_startup_grace_ms = 0")
    return "\n".join(lines).rstrip() + "\n"


def active_mcp_block(active: dict[str, Any], python_exe: Path) -> str:
    program = Path(str(active["program_root"])).resolve()
    fields = cli_lifecycle().active_environment(active)

    lines = [
        "[mcp_servers.knowledgeradar]",
        f"command = {json.dumps(str(python_exe), ensure_ascii=False)}",
        f'args = ["-X", "utf8", {json.dumps(str(program / "src" / "server.py"), ensure_ascii=False)}]',
        f"cwd = {json.dumps(str(program), ensure_ascii=False)}",
        "startup_timeout_sec = 30",
        "enabled = true",
        "",
        "[mcp_servers.knowledgeradar.env]",
    ]
    lines.extend(f"{key} = {json.dumps(value, ensure_ascii=False)}" for key, value in fields.items())
    return "\n".join(lines)


def plugin_bundle_sha256(plugin_root: Path) -> str:
    """Fingerprint every Skill resource and stable manifest metadata.

    The derived version is excluded to avoid changing identity on every copy.
    Relative paths and content hashes make rename/add/delete changes visible.
    """
    manifest = json.loads((plugin_root / '.codex-plugin/plugin.json').read_text(encoding='utf-8-sig'))
    manifest.pop('version', None)
    entries = {'.codex-plugin/plugin.json': hashlib.sha256(
        json.dumps(manifest, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')).hexdigest()}
    for path in sorted((plugin_root / 'skills').rglob('*')):
        if path.is_symlink():
            raise RuntimeError('plugin_resource_symlink_not_supported')
        if path.is_file():
            entries[path.relative_to(plugin_root).as_posix()] = sha256_file(path)
    return hashlib.sha256(json.dumps(entries, sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()


def copy_plugin(program_root: Path, codex_home: Path) -> dict[str, str]:
    source = program_root / "config" / "codex-product" / "plugin" / PLUGIN_NAME
    destination = codex_home / "plugins" / PLUGIN_NAME
    if not (source / ".codex-plugin" / "plugin.json").is_file():
        raise RuntimeError("product plugin manifest is missing")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source, destination, dirs_exist_ok=True)
    skill = destination / "skills" / "research" / "SKILL.md"
    manifest = destination / ".codex-plugin" / "plugin.json"
    payload = json.loads(manifest.read_text(encoding="utf-8-sig"))
    bundle_hash = plugin_bundle_sha256(destination)
    payload["version"] = f"{str(payload.get('version') or '0.0.0').split('+', 1)[0]}+codex.{bundle_hash[:12]}"
    manifest.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    marketplace = codex_home / ".agents" / "plugins" / "marketplace.json"
    existing = (
        json.loads(marketplace.read_text(encoding="utf-8-sig"))
        if marketplace.is_file()
        else {"name": "personal", "interface": {"displayName": "Personal"}, "plugins": []}
    )
    rows = [row for row in existing.get("plugins", []) if not isinstance(row, dict) or row.get("name") != PLUGIN_NAME]
    rows.append(
        {
            "name": PLUGIN_NAME,
            "source": {"source": "local", "path": f"./plugins/{PLUGIN_NAME}"},
            "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
            "category": "Productivity",
        }
    )
    existing["plugins"] = rows
    write_json_atomic(marketplace, existing)
    return {
        "plugin_version": str(payload["version"]),
        "plugin_skill_sha256": sha256_file(skill),
        "plugin_bundle_sha256": bundle_hash,
        "plugin_manifest_sha256": sha256_file(manifest),
    }


def write_product_wizard_launcher(active: dict[str, Any], python_exe: Path) -> Path:
    """Write version-neutral console entry points beside ``active.json``.

    The helper belongs to the installation root, rather than an app version, so
    a rollback can still configure a pre-wizard product version.  It resolves
    the active program and data roots at launch time; no user value is embedded
    in either generated file.
    """
    program = Path(str(active["program_root"])).resolve()
    install_root = program.parents[1]
    helper = install_root / "console_product.py"
    shutil.copyfile(PACKAGE_ROOT / "scripts" / "product_console_launcher.py", helper)
    launcher_text = (
        "@echo off\r\n"
        "setlocal\r\n"
        'set "PYTHONUTF8=1"\r\n'
        'set "PYTHONIOENCODING=utf-8"\r\n'
        f'"{python_exe}" "{helper}" %*\r\n'
    )
    launcher = install_root / "configure.cmd"
    launcher.write_text(launcher_text, encoding="utf-8")
    (install_root / "console.cmd").write_text(launcher_text, encoding="utf-8")
    cli_helper = install_root / 'cli_product.py'
    shutil.copyfile(PACKAGE_ROOT/'scripts/product_cli_launcher.py', cli_helper)
    cli_text = launcher_text.replace(str(helper), str(cli_helper))
    (install_root/'knowledgeradar.cmd').write_text(cli_text, encoding='utf-8')
    return launcher


def console_autostart_path() -> Path:
    appdata = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    return (
        appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "KnowledgeRadar Local Console.cmd"
    )


def write_console_autostart(install_root: Path, python_exe: Path) -> Path:
    """Register the stable supervisor and retire the legacy Startup entry."""
    helper = install_root / "console_product.py"
    result = subprocess.run(
        [quiet_runtime_python(python_exe), str(helper), "--role", "stable", "--port", "18882", "--enable-autostart"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        **({'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}),
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"unable to register stable console supervisor: {result.stderr.strip() or result.stdout.strip()}"
        )
    startup = console_autostart_path()
    startup.unlink(missing_ok=True)
    marker = install_root / "console-autostart.task"
    marker.write_text(
        json.dumps(
            {"schema": "knowledgeradar-console-autostart/v1", "task_name": "KnowledgeRadar Stable Local Console"}
        )
        + "\n",
        encoding="utf-8",
    )
    return marker


def write_runtime_autostart(install_root: Path, python_exe: Path) -> Path:
    """同一个用户会话任务始终管理内核；控制台自启仍可独立关闭。"""
    marker = install_root/'runtime-autostart.task'
    if not (install_root/'console-autostart.task').is_file():
        result = subprocess.run([quiet_runtime_python(python_exe), str(install_root/'console_product.py'),
            '--role', 'stable', '--port', '18882', '--enable-autostart', '--runtime-only'],
            capture_output=True, text=True, encoding='utf-8', check=False,
            **({'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}))
        if result.returncode:
            raise RuntimeError('runtime_user_session_task_registration_failed')
    write_json_atomic(marker, {'schema':'knowledgeradar-runtime-autostart/v1',
        'task_name':'KnowledgeRadar Stable Local Console', 'console_enabled':(install_root/'console-autostart.task').is_file()})
    return marker


def refresh_console_autostart(install_root: Path, python_exe: Path) -> Path | None:
    """Refresh a prior explicit Task Scheduler opt-in without probing global Startup."""
    marker = install_root / "console-autostart.task"
    if marker.is_file():
        return write_console_autostart(install_root, python_exe)
    if (install_root/'runtime-autostart.task').is_file():
        write_runtime_autostart(install_root, python_exe)
    return None


def initialize_data(data_root: Path, package_root: Path) -> None:
    for relative in (
        "config",
        "browser_data",
        "state",
        "logs",
        "cache",
        "media",
        "models",
        "playwright",
        "capabilities",
        "receipts",
    ):
        (data_root / relative).mkdir(parents=True, exist_ok=True)
    runtime_env = data_root / "config" / "runtime.env"
    if not runtime_env.exists():
        shutil.copyfile(package_root / ".env.example", runtime_env)
    registry = data_root / "config" / "profile_registry.json"
    template = package_root / "config" / "profile_registry.example.json"
    if not registry.exists() and template.is_file():
        shutil.copyfile(template, registry)


def capability_state_path(data_root: Path) -> Path:
    return data_root / "state" / "capabilities.json"


# Upgrade cleanup only: remove obsolete controls while retaining credentials and rollback.
_RETIRED_MODEL_CONTROLS = {
    "KR_L2_VIDEO_MODEL_VERSION", "KR_IMAGE_MODELS", "KR_VIDEO_MODELS",
    "KR_BASIC_TEXT_MODELS",
    "KR_COMMENT_FILTER_MODELS", "KR_ENABLE_SILICONFLOW_FALLBACK", "KR_ENABLE_MIMO_FALLBACK",
    "KR_WHISPER_MODEL_DIR", "KR_ASR_BATCH_SIZE", "KR_ASR_BEAM_SIZE", "KR_ASR_VAD",
    "KR_ASR_COMPUTE_TYPE", "KR_ASR_LIFECYCLE", "KR_ASR_PREWARM_TRIGGER",
    "KR_ASR_GPU_HOT_TTL_SECONDS", "KR_ASR_WORKER_KEEPALIVE_SECONDS",
    "KR_ASR_GPU_UNLOAD_POLICY", "KR_ASR_ENABLE_CTRANSLATE2_UNLOAD", "KR_ASR_GPU_MIN_FREE_MB",
}


def migrate_model_configuration(data_root: Path, program_root: Path) -> dict[str, Any]:
    """激活新版本时迁移模型控制项；凭据和其他来源设置逐字保留。"""
    import importlib.util

    source = program_root / "src/runtime/model_roles.py"
    spec = importlib.util.spec_from_file_location("kr_install_model_roles", source)
    if spec is None or spec.loader is None:
        raise RuntimeError("product model role registry is unavailable")
    roles = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(roles)
    path = data_root / "config/runtime.env"
    before = path.read_bytes()
    defaults = roles.MODEL_ENVIRONMENT
    controls = set(defaults) | _RETIRED_MODEL_CONTROLS
    lines, changed, found = [], set(), set()
    for line in before.decode("utf-8-sig").splitlines():
        key, separator, value = line.partition("=")
        key = key.strip().removeprefix("export ").strip()
        if separator and key in controls:
            if key in defaults and key not in found:
                lines.append(key + "=" + defaults[key])
                if value.strip() != defaults[key]:
                    changed.add(key)
                found.add(key)
            else:
                changed.add(key)
        else:
            lines.append(line)
    for key, value in defaults.items():
        if key not in found:
            lines.append(key + "=" + value)
            changed.add(key)
    if not changed:
        return {"status": "UNCHANGED", "changed_keys": []}
    digest = hashlib.sha256(before).hexdigest()
    backup = data_root / "receipts" / ("model-roles-before-" + digest[:16] + ".env")
    backup.parent.mkdir(parents=True, exist_ok=True)
    if not backup.exists():
        backup.write_bytes(before)
    if sha256_file(backup) != digest:
        raise RuntimeError("model configuration backup identity mismatch")
    after = ("\n".join(lines) + "\n").encode("utf-8")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, suffix=".pending") as handle:
        temporary = Path(handle.name)
        handle.write(after)
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    receipt = {"schema": "knowledgeradar-model-config-migration/v1", "status": "APPLIED",
               "changed_keys": sorted(changed), "before_sha256": digest,
               "after_sha256": sha256_file(path), "backup_name": backup.name,
               "applied_values": {key: defaults.get(key) for key in sorted(changed)},
               "credentials_preserved": True}
    write_json_atomic(data_root / "receipts/model-roles-migration.json", receipt)
    return receipt


def restore_model_configuration(data_root: Path, migration: dict[str, Any]) -> dict[str, Any]:
    """仅回滚本次迁移且用户未再改动的模型项，保留新凭据和其他配置。"""
    if migration.get("status") != "APPLIED":
        return {"status": "NOT_REQUIRED", "restored_keys": []}
    backup_name = migration.get("backup_name", "")
    if not backup_name or Path(backup_name).name != backup_name:
        raise RuntimeError("unsafe model configuration backup")
    backup = data_root / "receipts" / backup_name
    if not backup.is_file() or sha256_file(backup) != migration.get("before_sha256"):
        raise RuntimeError("model configuration backup identity mismatch")
    path = data_root / "config/runtime.env"
    original = backup.read_text(encoding="utf-8-sig").splitlines()
    current = path.read_text(encoding="utf-8-sig").splitlines()

    def entry(line):
        key, separator, value = line.partition("=")
        return (key.strip().removeprefix("export ").strip(), value.strip()) if separator else (None, None)

    restored, conflicts = [], []
    for key, expected in migration.get("applied_values", {}).items():
        values = [value for line in current for name, value in [entry(line)] if name == key]
        if values != ([] if expected is None else [expected]):
            conflicts.append(key)
            continue
        previous = [line for line in original if entry(line)[0] == key]
        position = next((i for i, line in enumerate(current) if entry(line)[0] == key), len(current))
        current = [line for line in current if entry(line)[0] != key]
        current[position:position] = previous
        restored.append(key)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, suffix=".pending") as handle:
        temporary = Path(handle.name)
        handle.write(("\n".join(current) + "\n").encode("utf-8"))
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return {"status": "RESTORED_WITH_USER_CHANGES" if conflicts else "RESTORED",
            "restored_keys": sorted(restored), "preserved_user_keys": sorted(conflicts),
            "credentials_preserved": True}


def load_capability_state(data_root: Path) -> dict[str, Any]:
    path = capability_state_path(data_root)
    if not path.is_file():
        return {"schema": CAPABILITY_STATE_SCHEMA, "capabilities": {}}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"schema": CAPABILITY_STATE_SCHEMA, "capabilities": {}}
    if payload.get("schema") != CAPABILITY_STATE_SCHEMA or not isinstance(payload.get("capabilities"), dict):
        return {"schema": CAPABILITY_STATE_SCHEMA, "capabilities": {}}
    return payload


def _capability_enabled(data_root: Path, capability: str) -> bool:
    row = load_capability_state(data_root).get("capabilities", {}).get(capability, {})
    return isinstance(row, dict) and row.get("status") == "APPLIED"


def restore_selected_runtime_components(program: Path, runtime: Path, data_root: Path) -> list[str]:
    """Preserve explicitly installed components across a versioned venv upgrade."""
    restored = []
    env = dict(os.environ)
    env["PLAYWRIGHT_BROWSERS_PATH"] = str(data_root / "playwright")
    packages = {
        "media_downloader": ("import yt_dlp; from importlib.metadata import version; assert tuple(map(int,version('yt-dlp').split('.')[:2])) >= (2025,1)", ("yt-dlp>=2025.1",)),
    }
    for capability, (check_code, requirements) in packages.items():
        if not _capability_enabled(data_root, capability):
            continue
        check = subprocess.run([str(runtime), "-c", check_code], cwd=program, env=env, capture_output=True, check=False)
        if check.returncode:
            _run_optional_download(
                [
                    str(runtime),
                    "-m",
                    "pip",
                    "install",
                    "--disable-pip-version-check",
                    "--no-input",
                    "--prefer-binary",
                    *requirements,
                ],
                cwd=program,
                env=env,
                action=f"restoring {capability}",
            )
        restored.append(capability)
    if _capability_enabled(data_root, "browser"):
        code = (
            "from playwright.sync_api import sync_playwright\n"
            "with sync_playwright() as p:\n"
            "    for options in ({'headless': True}, {'headless': True, 'channel': 'chromium'}):\n"
            "        browser = p.chromium.launch(**options)\n"
            "        browser.close()\n"
        )
        check = subprocess.run([str(runtime), "-c", code], cwd=program, env=env, capture_output=True, check=False)
        if check.returncode:
            _run_optional_download(
                [str(runtime), "-m", "playwright", "install", "chromium"],
                cwd=program,
                env=env,
                action="restoring the selected Playwright browser",
            )
        restored.append("browser")
    # 组件目录随数据保留；存在旧receipt不能证明它符合新版职责/依赖。
    # 必须在写active/MCP注册之前，用新产品解释器核验真实数据根。
    receipts = (data_root / "state" / "optional_components").resolve()
    selected = sorted(component for capability, component in MODEL_CAPABILITIES.items()
                      if _capability_enabled(data_root, capability) or (receipts / (component + ".json")).is_file())
    if selected:
        check_env = dict(env, KR_PROJECT_ROOT=str(program.resolve()),
                         KR_SOURCE_ROOT=str((program / "src").resolve()),
                         PYTHONPATH=str((program / "src").resolve()),
                         KR_DATA_ROOT=str(data_root.resolve()), KR_STATE_DIR=str((data_root / "state").resolve()),
                         KR_OPTIONAL_COMPONENT_RECEIPTS_DIR=str(receipts))
        code = ("import json,sys\nfrom runtime.optional_media import component_plan\n"
                "print(json.dumps([{k:p.get(k) for k in ('component','ready','failure_type')} "
                "for p in (component_plan(c) for c in json.loads(sys.argv[1]))]))")
        try:
            check = subprocess.run([str(runtime), "-c", code, json.dumps(selected)], cwd=program,
                                   env=check_env, capture_output=True, text=True, encoding="utf-8", timeout=90,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            plans = json.loads(check.stdout) if check.returncode == 0 else None
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            raise RuntimeError("selected_optional_component_probe_failed") from error
        if (not isinstance(plans, list) or len(plans) != len(selected)
                or any(not isinstance(row, dict) for row in plans)
                or sorted(row.get("component", "") for row in plans) != selected):
            raise RuntimeError("selected_optional_component_probe_failed")
        for row in plans:
            if row.get("ready") is not True:
                raise RuntimeError("selected_optional_component_not_ready:" + row["component"])
        restored.extend(selected)
    return restored


def _capability_token(active: dict[str, Any], capability: str, source: Path) -> str:
    package_lock = source / "package-lock.json"
    payload = {
        "capability": capability,
        "version": str(active.get("installation_id") or active.get("version") or ""),
        "data_root": str(Path(str(active["data_root"])).resolve()),
        "source_hash": sha256_file(package_lock) if package_lock.is_file() else path_hash(source),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:24]


def capability_plan(install_root: Path, capability: str) -> dict[str, Any]:
    """Describe an optional download without changing a product installation."""
    if capability not in CAPABILITY_IDS:
        raise RuntimeError("unsupported optional capability")
    active = load_active(install_root.resolve())
    program = Path(str(active["program_root"])).resolve()
    data_root = Path(str(active["data_root"])).resolve()
    if not data_root.is_dir():
        raise RuntimeError("active data root is unavailable")
    if capability == "browser":
        target = data_root / "playwright"
        source = program
        command = ["python", "-m", "playwright", "install", "chromium"]
        summary = {
            "label": "Playwright Chromium 浏览器",
            "network_download": True,
            "login_required": False,
            "may_use_paid_api": False,
            "restart_required": False,
            "target": tree_summary(target),
            "command": command,
        }
    elif capability == "xhs_bridge":
        raise RuntimeError("小红书已固定OpenCLI；请使用日常Chrome扩展连接引导，旧bridge安装已退役。")
    elif capability == "media_downloader":
        source = program
        target = install_root / "runtime" / str(active.get("installation_id") or active.get("version") or "")
        summary = {
            "label": "媒体下载器",
            "network_download": True,
            "login_required": False,
            "may_use_paid_api": False,
            "restart_required": False,
            "target": tree_summary(target),
            "command": ["python", "-m", "pip", "install", "yt-dlp>=2025.1"],
            "boundary": "只安装本地媒体下载运行时；实际任务仍遵守内容访问规则，不会自动发起下载。",
        }
    else:
        previous_path = list(sys.path)
        sys.path.insert(0, str(program / "src"))
        try:
            from runtime.model_roles import COMPONENTS
        finally:
            sys.path[:] = previous_path

        component = MODEL_CAPABILITIES[capability]
        role = COMPONENTS[component]
        source = program
        target = data_root / "state" / "optional_components"
        summary = {
            "label": role["label"],
            "network_download": True,
            "login_required": False,
            "may_use_paid_api": False,
            "restart_required": False,
            "target": tree_summary(target),
            "command": [
                "python",
                "scripts/kr_optional_media.py",
                "prepare",
                "--component",
                component,
                "--acknowledge-download",
            ],
            "boundary": "将精确依赖和固定版本权重下载到本地隔离目录，再按 hash 离线安装；任务运行时不下载、不上传私人文件。",
        }

    return {
        "schema": "knowledgeradar-capability-plan/v1",
        "status": "PLAN",
        "capability": capability,
        "version": str(active.get("version") or "unknown"),
        "data_root_hash": path_hash(data_root),
        "details": summary,
        "confirmation_token": _capability_token(active, capability, source),
        "apply_is_explicit": True,
    }


def _run_optional_download(command: list[str], *, cwd: Path, env: dict[str, str], action: str) -> None:
    result = subprocess.run(
        command, cwd=cwd, env=env, text=True, encoding="utf-8", errors="replace", capture_output=True, check=False
    )
    if result.returncode:
        detail = (result.stderr or result.stdout).strip().splitlines()
        suffix = f": {detail[-1][:240]}" if detail else ""
        raise RuntimeError(f"optional capability failed while {action}{suffix}")


def _record_capability(data_root: Path, capability: str, plan: dict[str, Any]) -> None:
    state = load_capability_state(data_root)
    capabilities = state.setdefault("capabilities", {})
    capabilities[capability] = {
        "status": "APPLIED",
        "version": plan["version"],
        "applied_at": int(time.time()),
        "plan_token": plan["confirmation_token"],
    }
    write_json_atomic(capability_state_path(data_root), state)
    receipt = {
        "schema": "knowledgeradar-capability-receipt/v1",
        "status": "APPLIED",
        "capability": capability,
        "version": plan["version"],
        "data_root_hash": plan["data_root_hash"],
        "network_download": plan["details"]["network_download"],
    }
    write_json_atomic(data_root / "receipts" / f"capability-{capability}-{int(time.time())}.json", receipt)


def _refresh_active_mcp_block(install_root: Path, active: dict[str, Any]) -> None:
    runtime = _active_runtime(install_root, active)
    codex_home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).resolve()
    config = codex_home / "config.toml"
    config.parent.mkdir(parents=True, exist_ok=True)
    _write_text_atomic(config,
        ensure_mcp_catalog_wait(
            replace_mcp_block(
                config.read_text(encoding="utf-8") if config.is_file() else "", active_mcp_block(active, runtime)
            )
        ),
    )


def capability_apply(install_root: Path, capability: str, confirmation: str) -> dict[str, Any]:
    """Install an optional local capability only after a fresh matching plan."""
    plan = capability_plan(install_root, capability)
    if confirmation != plan["confirmation_token"]:
        raise RuntimeError("confirmation token does not match the current optional capability plan")
    active = load_active(install_root.resolve())
    program = Path(str(active["program_root"])).resolve()
    data_root = Path(str(active["data_root"])).resolve()
    if capability == "browser":
        env = dict(os.environ)
        env["PLAYWRIGHT_BROWSERS_PATH"] = str(data_root / "playwright")
        _run_optional_download(
            [str(_active_runtime(install_root, active)), "-m", "playwright", "install", "chromium"],
            cwd=program,
            env=env,
            action="installing Playwright Chromium",
        )
    elif capability == "xhs_bridge":
        raise RuntimeError("旧小红书bridge安装已退役；使用日常Chrome的OpenCLI扩展连接。")
    elif capability == "media_downloader":
        _run_optional_download(
            [
                str(_active_runtime(install_root, active)),
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                "--no-input",
                "--prefer-binary",
                "yt-dlp>=2025.1",
            ],
            cwd=program,
            env=dict(os.environ),
            action="installing the media downloader",
        )
    else:
        component = MODEL_CAPABILITIES[capability]
        env = dict(os.environ, KR_OPTIONAL_COMPONENT_RECEIPTS_DIR=str(data_root / "state" / "optional_components"))
        runtime = _active_runtime(install_root, active)
        prepared = subprocess.run(
            [
                str(runtime),
                str(program / "scripts/kr_optional_media.py"),
                "prepare",
                "--component",
                component,
                "--acknowledge-download",
            ],
            cwd=program,
            env=env,
            text=True,
            encoding="utf-8",
            capture_output=True,
            check=False,
            timeout=3600,
        )
        if prepared.returncode:
            raise RuntimeError("optional_component_preparation_failed")
        specification = json.loads(prepared.stdout)["spec_path"]
        _run_optional_download(
            [
                str(runtime),
                str(program / "scripts/kr_optional_media.py"),
                "install",
                "--component",
                component,
                "--payload-file",
                specification,
            ],
            cwd=program,
            env=env,
            action="installing isolated " + component,
        )
    _record_capability(data_root, capability, plan)
    _refresh_active_mcp_block(install_root, active)
    return {
        "schema": "knowledgeradar-capability-apply/v1",
        "status": "APPLIED",
        "capability": capability,
        "restart_required": plan["details"]["restart_required"],
    }


def tree_summary(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"exists": False, "files": 0, "bytes": 0, "path_hash": path_hash(path)}
    files = [item for item in path.rglob("*") if item.is_file() and not _owner_ephemeral(item.relative_to(path))] if path.is_dir() else [path]
    return {
        "exists": True,
        "files": len(files),
        "bytes": sum(item.stat().st_size for item in files),
        "path_hash": path_hash(path),
    }


def _owner_ephemeral(relative: Path) -> bool:
    # 选主锁与进程描述符不是用户资料；维护接管不能改变迁移确认令牌。
    return ((relative.parent.as_posix() == 'state/execution_owner' and (relative.suffix in {'.lock', '.tmp'} or relative.name in {'owner.json', 'startup.log', 'bootstrap-failure.json', 'supervision.json', 'stop.json', 'start.request.json'}))
        or relative.as_posix() in {'runtime/browser_link/host.json','state/xhs_opencli/daemon.json','state/xhs_opencli/daemon.log'})


def _tree_manifest(path: Path) -> dict[str, str]:
    """Hash a migration tree without reading any file content into receipts."""
    if not path.is_dir():
        raise RuntimeError("data root is unavailable")
    rows: dict[str, str] = {}
    for item in path.rglob('*'):
        if item.is_symlink() or (hasattr(item,'is_junction') and item.is_junction()):raise RuntimeError('data migration links require explicit resolution; source preserved')
    for item in sorted((entry for entry in path.rglob("*") if entry.is_file()), key=lambda entry: entry.as_posix()):
        relative = item.relative_to(path).as_posix()
        if _owner_ephemeral(Path(relative)):
            continue
        rows[relative] = f"{item.stat().st_size}:{sha256_file(item)}"
    return rows


def _quiesce_data_bridges(source):
    """只停止已登记且无任务/租约的KR daemon；从不终止日常Chrome。"""
    descriptor=source/'state/xhs_opencli/daemon.json'
    if descriptor.is_file():
        from runtime.process_identity import process_identity
        record=json.loads(descriptor.read_text(encoding='utf-8'))
        if type(record.get('pid')) is not int or record['pid']<=0 or not record.get('identity'):
            raise RuntimeError('opencli daemon descriptor invalid; existing process preserved')
        if record.get('identity') and process_identity(record.get('pid'))==record['identity']:
            import httpx
            with httpx.Client(trust_env=False,timeout=3) as client:
                status=client.get('http://127.0.0.1:19825/status',headers={'X-OpenCLI':'1'}).json()
                if status.get('pid')!=record['pid'] or status.get('daemonVersion')!='2.0.2':raise RuntimeError('opencli daemon identity changed; data migration stopped')
                if status.get('pending') or status.get('sessionLeases'):raise RuntimeError('wait for OpenCLI tasks and session leases before data migration')
                client.post('http://127.0.0.1:19825/shutdown',headers={'X-OpenCLI':'1'}).raise_for_status()
            until=time.monotonic()+5
            while time.monotonic()<until and process_identity(record['pid'])==record['identity']:time.sleep(.05)
            if process_identity(record['pid'])==record['identity']:raise RuntimeError('opencli daemon shutdown incomplete')


def _migration_token(source: Path, target: Path, source_summary: dict[str, Any]) -> str:
    payload = json.dumps(
        {
            "source": str(source.resolve()),
            "target": str(target.resolve()),
            "files": source_summary["files"],
            "bytes": source_summary["bytes"],
            "content_manifest": _tree_manifest(source),
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def _active_runtime(install_root: Path, active: dict[str, Any]) -> Path:
    runtime = runtime_python(install_root / "runtime" / str(active.get("installation_id") or active.get("version") or ""))
    if not runtime.is_file():
        raise RuntimeError("active product runtime is unavailable")
    return runtime


def data_root_move_plan(install_root: Path, target_root: Path) -> dict[str, Any]:
    """Create a no-write plan to copy the active data root to another volume.

    The source is intentionally retained after activation.  That makes the
    operation recoverable and prevents an interrupted migration from deleting
    browser profiles, credentials, or user backups.
    """
    install_root = install_root.resolve()
    active = load_active(install_root)
    pending=install_root/'backup/data-move-pending.json'
    if pending.is_file():
        journal=json.loads(pending.read_text(encoding='utf-8'))
        if Path(journal['target'])!=target_root.resolve():raise RuntimeError('resume the existing data-root migration first')
        if _tree_manifest(Path(journal['source']))!=journal['source_files']:
            raise RuntimeError('migration source changed; preserve both roots and inspect')
        if journal.get('phase')=='copying':
            if active!=journal['previous']:raise RuntimeError('active installation changed during data migration')
            return {**journal['plan'],'resume':True}
        if journal.get('phase')=='binding':raise RuntimeError('data binding interrupted; use data-move-rollback to restore the retained source before retrying')
        target_files=_tree_manifest(Path(journal['target']))
        for name in journal.get('generated_receipts',[]):target_files.pop(name,None)
        if _tree_manifest(Path(journal['source']))!=journal['source_files'] or target_files!=journal['target_files']:
            raise RuntimeError('migration files changed; preserve both roots and inspect')
        if active not in (journal['previous'],journal['active']):raise RuntimeError('active installation changed during data migration')
        return {**journal['plan'],'resume':True}
    source = Path(str(active["data_root"])).resolve()
    target = target_root.resolve()
    if source == target or source in target.parents or target in source.parents:
        raise RuntimeError("new data root must be a distinct sibling location")
    if (install_root / "app") in (target, *target.parents):
        raise RuntimeError("data root must not be inside the immutable app directory")
    if target.exists() and any(target.iterdir()):
        raise RuntimeError("new data root must be empty; existing data is never merged automatically")
    source_summary = tree_summary(source)
    if not source_summary["exists"]:
        raise RuntimeError("active data root is unavailable")
    volume = shutil.disk_usage(target.parent if target.parent.exists() else target.anchor)
    locked = sorted(str(item.relative_to(source)) for item in source.rglob("Singleton*") if item.exists())
    return {
        "schema": "knowledgeradar-data-root-move-plan/v1",
        "status": "PLAN",
        "source_data_root_hash": path_hash(source),
        "target_data_root_hash": path_hash(target),
        "source": {"files": source_summary["files"], "bytes": source_summary["bytes"]},
        "target": {"exists": target.exists(), "free_bytes": volume.free},
        "required_free_bytes": source_summary["bytes"] + max(5 * 1024**3, source_summary["bytes"] // 5),
        "browser_lock_relative_paths": locked,
        "confirmation_token": hashlib.sha256((_migration_token(source, target, source_summary)+json.dumps(active,sort_keys=True)).encode()).hexdigest()[:24],
        "copy_verify_switch": True,
        "keeps_source_for_rollback": True,
        "will_not_modify_development_source": True,
    }


@installation_maintenance
def data_root_move_apply(install_root: Path, target_root: Path, confirmation: str) -> dict[str, Any]:
    plan = data_root_move_plan(install_root, target_root)
    if plan["browser_lock_relative_paths"]:
        raise RuntimeError("close managed browsers before migration; active profile locks were detected")
    if confirmation != plan["confirmation_token"]:
        raise RuntimeError("confirmation token does not match the current migration plan")
    if plan["target"]["free_bytes"] < plan["required_free_bytes"]:
        raise RuntimeError("target volume does not have the required free space")
    install_root = install_root.resolve()
    active = load_active(install_root)
    pending=install_root/'backup/data-move-pending.json'
    journal=json.loads(pending.read_text(encoding='utf-8')) if pending.is_file() else None
    source = Path(journal['source'] if journal else str(active["data_root"])).resolve()
    target = target_root.resolve()
    staging_parent = target.parent
    staging_parent.mkdir(parents=True, exist_ok=True)
    started = journal['started'] if journal else int(time.time())
    sys.path.insert(0,str(PACKAGE_ROOT/'src'))
    previous = dict(journal['previous'] if journal else active)
    active["data_root"] = str(target)
    active["data_root_hash"] = path_hash(target)
    active["previous_data_root"] = str(source)
    active["data_root_migration_token"] = plan["confirmation_token"]
    if not journal:
        staging=staging_parent/('.data-root-staging-'+uuid4().hex)
        journal={'phase':'copying','staging':str(staging),'source':str(source),'target':str(target),'source_files':_tree_manifest(source),
            'previous':previous,'active':active,'plan':plan,'started':started,
            'generated_receipts':[f'receipts/codex-config.before-data-move-{started}.toml',f'receipts/data-root-move-{started}.json']}
        write_json_atomic(pending,journal)
    if journal.get('phase')=='copying':
        _quiesce_data_bridges(source)
        lifecycle=browser_link_lifecycle();registration=lifecycle.read_registration() if (Path(active['program_root'])/'config/browser-link.json').is_file() else None
        if registration:
            old_state=lifecycle._registered_state(registration,install_root)
            lifecycle._drain_idle(old_state,'data_migration')
        staging=Path(journal['staging'])
        if staging.parent!=staging_parent or not staging.name.startswith('.data-root-staging-'):raise RuntimeError('data migration staging identity invalid')
        copied=staging/'payload'
        if target.is_dir() and any(target.iterdir()):
            if _tree_manifest(target)!=journal['source_files']:raise RuntimeError('migration target changed; preserve and inspect')
        else:
            if copied.exists():
                existing=_tree_manifest(copied)
                if any(journal['source_files'].get(name)!=digest for name,digest in existing.items()):raise RuntimeError('migration staging changed; preserve and inspect')
            def copy_missing(src,dest):
                if Path(dest).exists():
                    if sha256_file(Path(src))!=sha256_file(Path(dest)):raise RuntimeError('migration staging changed')
                    return dest
                return shutil.copy2(src,dest)
            shutil.copytree(source,copied,dirs_exist_ok=True,copy_function=copy_missing,
                ignore=lambda directory,names:[name for name in names if _owner_ephemeral((Path(directory)/name).relative_to(source))])
            if _tree_manifest(source)!=journal['source_files'] or _tree_manifest(copied)!=journal['source_files']:raise RuntimeError('copied data does not match source manifest')
            if target.exists():target.rmdir()  # 计划指定且仍为空的目标目录。
            copied.replace(target)
        journal['phase']='binding';write_json_atomic(pending,journal)
        from runtime.data_relocation import relocate_owned_state
        relocate_owned_state(source,target)
        journal.update(phase='switching',target_files=_tree_manifest(target));write_json_atomic(pending,journal)
        if staging.exists():staging.rmdir()
    if (Path(active['program_root'])/'config/browser-link.json').is_file():
        host=browser_link_lifecycle().apply(Path(active['program_root']),install_root,target)
        if host.get('status')=='registration_conflict':raise RuntimeError('resolve the existing Browser Link Host registration before data migration')
        active['browser_link']=host;journal['active']=active;write_json_atomic(pending,journal)
    runtime = _active_runtime(install_root, active)
    codex_home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).resolve()
    config = codex_home / "config.toml"
    config.parent.mkdir(parents=True, exist_ok=True)
    if config.is_file():
        config_backup=target / "receipts" / f"codex-config.before-data-move-{started}.toml"
        if not config_backup.exists():shutil.copyfile(config,config_backup)
    _write_text_atomic(config,
        ensure_mcp_catalog_wait(
            replace_mcp_block(
                config.read_text(encoding="utf-8") if config.is_file() else "", active_mcp_block(active, runtime)
            )
        ),
    )
    write_json_atomic(install_root / "backup" / "active.before-data-move.json", previous)
    write_json_atomic(install_root / "active.json", active)
    launcher = write_product_wizard_launcher(active, runtime)
    refresh_console_autostart(install_root, runtime)
    receipt = {
        "schema": "knowledgeradar-data-root-move-receipt/v1",
        "status": "APPLIED",
        "plan": plan,
        "active": active,
        "source_retained_for_rollback": True,
        "wizard_launcher": str(launcher),
    }
    write_json_atomic(target / "receipts" / f"data-root-move-{started}.json", receipt)
    write_json_atomic(install_root/'backup/data-move-rollback-guard.json',{'target':str(target),'files':_tree_manifest(target),
        'source':str(source),'source_files':_tree_manifest(source)})
    pending.unlink()
    return receipt


@installation_maintenance
def data_root_move_rollback(install_root: Path) -> dict[str, Any]:
    install_root = install_root.resolve()
    pending=install_root/'backup/data-move-pending.json'
    if pending.is_file():
        journal=json.loads(pending.read_text(encoding='utf-8'))
        if load_active(install_root)!=journal['previous'] or _tree_manifest(Path(journal['source']))!=journal['source_files']:
            raise RuntimeError('migration has switched or source changed; preserve both roots and resume the transaction')
        if (Path(journal['previous']['program_root'])/'config/browser-link.json').is_file():
            host=browser_link_lifecycle().apply(Path(journal['previous']['program_root']),install_root,Path(journal['source']))
            if host.get('status')=='registration_conflict':raise RuntimeError('resolve Browser Link Host conflict before restoring data root')
        previous=journal['previous']
        runtime=_active_runtime(install_root,previous)
        codex_home=Path(os.environ.get('CODEX_HOME',Path.home()/'.codex')).resolve()
        config=codex_home/'config.toml';config.parent.mkdir(parents=True,exist_ok=True)
        _write_text_atomic(config,ensure_mcp_catalog_wait(replace_mcp_block(
            config.read_text(encoding='utf-8') if config.is_file() else '',active_mcp_block(previous,runtime))))
        write_product_wizard_launcher(previous,runtime)
        refresh_console_autostart(install_root,runtime)
        write_json_atomic(install_root/'backup/data-move-aborted.json',journal)
        pending.unlink()
        return {'status':'ROLLED_BACK','target_preserved':True,'source_restored':True}
    backup = install_root / "backup" / "active.before-data-move.json"
    if not backup.is_file():
        raise RuntimeError("no data-root migration rollback record is available")
    guard=install_root/'backup/data-move-rollback-guard.json'
    if not guard.is_file():raise RuntimeError('data-root rollback requires a verified post-migration manifest')
    guard_value=json.loads(guard.read_text(encoding='utf-8'))
    if _tree_manifest(Path(guard_value['target']))!=guard_value['files']:
        raise RuntimeError('new data has changed after migration; preserve and reconcile before rollback')
    if _tree_manifest(Path(guard_value['source']))!=guard_value['source_files']:
        raise RuntimeError('retained source changed after migration; reconcile before rollback')
    previous = json.loads(backup.read_text(encoding="utf-8"))
    previous_root = Path(str(previous.get("data_root") or "")).resolve()
    if not previous_root.is_dir():
        raise RuntimeError("previous data root is unavailable")
    if (Path(previous['program_root'])/'config/browser-link.json').is_file():
        host=browser_link_lifecycle().apply(Path(previous['program_root']),install_root,previous_root)
        if host.get('status')=='registration_conflict':raise RuntimeError('resolve Browser Link Host conflict before restoring data root')
    runtime = _active_runtime(install_root, previous)
    codex_home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).resolve()
    config = codex_home / "config.toml"
    _write_text_atomic(config,
        ensure_mcp_catalog_wait(
            replace_mcp_block(
                config.read_text(encoding="utf-8") if config.is_file() else "", active_mcp_block(previous, runtime)
            )
        ),
    )
    write_json_atomic(install_root / "active.json", previous)
    launcher = write_product_wizard_launcher(previous, runtime)
    refresh_console_autostart(install_root, runtime)
    return {
        "schema": "knowledgeradar-data-root-move-rollback/v1",
        "status": "ROLLED_BACK",
        "active": previous,
        "wizard_launcher": str(launcher),
    }


def migration_plan(legacy_root: Path, data_root: Path) -> dict[str, Any]:
    legacy_root = legacy_root.resolve()
    data_root = data_root.resolve()
    if legacy_root == data_root or legacy_root in data_root.parents:
        raise RuntimeError("legacy source must stay outside the product data root")
    mappings = [
        (legacy_root / ".env", data_root / "config" / "runtime.env", "runtime_config"),
        (
            legacy_root / "config" / "profile_registry.json",
            data_root / "config" / "profile_registry.json",
            "profile_registry",
        ),
        (legacy_root / "browser_data", data_root / "browser_data", "browser_data"),
        (legacy_root / "local", data_root / "local", "local_profiles"),
        (legacy_root / "runtime", data_root / "state" / "legacy-runtime", "runtime_state"),
    ]
    return {
        "schema": "knowledgeradar-legacy-migration-plan/v1",
        "legacy_root_hash": path_hash(legacy_root),
        "data_root_hash": path_hash(data_root),
        "mappings": [
            {"category": category, "source": tree_summary(source), "destination": tree_summary(destination)}
            for source, destination, category in mappings
        ],
        "copy_only": True,
        "does_not_modify_legacy_source": True,
        "conflicts_require_manual_review": True,
    }


def copy_without_overwrite(source: Path, destination: Path) -> tuple[int, int, list[str]]:
    if not source.exists():
        return 0, 0, []
    copied = 0
    skipped = 0
    conflicts: list[str] = []
    sources = [source] if source.is_file() else [item for item in source.rglob("*") if item.is_file()]
    for item in sources:
        relative = Path(item.name) if source.is_file() else item.relative_to(source)
        target = destination if source.is_file() else destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            skipped += 1
            if sha256_file(item) != sha256_file(target):
                conflicts.append(relative.as_posix())
            continue
        shutil.copy2(item, target)
        copied += 1
    return copied, skipped, conflicts


def env_values(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line or line.lstrip().startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.strip():
            values[key.strip()] = value.strip()
    return values


_PRODUCT_OWNERSHIP_ENV_KEYS = frozenset({
    "KR_DATA_ROOT", "KR_PROJECT_ROOT", "KR_SOURCE_ROOT", "KR_INSTALL_ROOT",
    "KR_RUNTIME_ENV_PATH", "KR_PROFILE_REGISTRY_PATH", "KR_BROWSER_DATA_DIR",
    "KR_STATE_DIR", "KR_LOG_DIR", "KR_MEDIA_CACHE_DIR", "KR_RUNTIME_MEDIA_DIR",
    "PLAYWRIGHT_BROWSERS_PATH",
})


def _migrated_profile_registry(source: Path, legacy_root: Path) -> dict[str, Any]:
    """Rebase copied legacy profiles without changing an existing destination."""
    data = json.loads(source.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not isinstance(data.get("profiles", []), list):
        raise ValueError("invalid legacy profile registry")
    for row in data.get("profiles", []):
        if not isinstance(row, dict):
            raise ValueError("invalid legacy profile entry")
        for key in ("profile_dir", "user_data_dir"):
            value = row.get(key)
            if not isinstance(value, str) or not value:
                continue
            path = Path(os.path.expandvars(os.path.expanduser(value)))
            if not path.is_absolute():
                continue
            try:
                relative = path.resolve().relative_to(legacy_root.resolve())
            except ValueError:
                continue  # Explicit external paths are not silently relocated.
            row[key] = relative.as_posix()
    return data


def merge_runtime_env(source: Path, destination: Path) -> tuple[int, int, list[str]]:
    source_values = env_values(source)
    if not source_values:
        return 0, 0, []
    source_values = {
        key: value for key, value in source_values.items()
        if key not in _PRODUCT_OWNERSHIP_ENV_KEYS and not key.endswith("_CHROME_USER_DATA_DIR")
    }
    existing = destination.read_text(encoding="utf-8-sig") if destination.is_file() else ""
    destination_values = env_values(destination)
    additions = {key: value for key, value in source_values.items() if value and not destination_values.get(key)}
    conflicts = sorted(
        key
        for key, value in source_values.items()
        if value and destination_values.get(key) and destination_values[key] != value
    )
    if additions:
        lines = existing.splitlines()
        for index, line in enumerate(lines):
            key = line.split("=", 1)[0].strip() if "=" in line else ""
            if key in additions:
                lines[index] = f"{key}={additions.pop(key)}"
        if additions:
            lines.extend(["", "# Migrated local configuration"])
            lines.extend(f"{key}={value}" for key, value in sorted(additions.items()))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return len([value for value in source_values.values() if value]), 0, conflicts


def migrate_profile_registry(source: Path, destination: Path, *, legacy_root: Path | None = None) -> tuple[int, int, list[str]]:
    if not source.is_file():
        return 0, 0, []
    if not destination.exists():
        destination.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(destination, _migrated_profile_registry(source, legacy_root or source.parent.parent))
        return 1, 0, []
    try:
        current = json.loads(destination.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError:
        return 0, 1, ["profile_registry.json"]
    if isinstance(current, dict) and current.get("version") == "example":
        write_json_atomic(destination, _migrated_profile_registry(source, legacy_root or source.parent.parent))
        return 1, 0, []
    return 0, 1, [] if sha256_file(source) == sha256_file(destination) else ["profile_registry.json"]


def migrate_apply(legacy_root: Path, data_root: Path) -> dict[str, Any]:
    plan = migration_plan(legacy_root, data_root)
    legacy_root = legacy_root.resolve()
    data_root = data_root.resolve()
    migration_id = uuid4().hex
    receipt: dict[str, Any] = {
        "schema": "knowledgeradar-legacy-migration-receipt/v1",
        "migration_id": migration_id,
        "status": "APPLIED",
        "plan": plan,
        "copied": [],
    }
    mapping_paths = [
        (legacy_root / ".env", data_root / "config" / "runtime.env", "runtime_config"),
        (
            legacy_root / "config" / "profile_registry.json",
            data_root / "config" / "profile_registry.json",
            "profile_registry",
        ),
        (legacy_root / "browser_data", data_root / "browser_data", "browser_data"),
        (legacy_root / "local", data_root / "local", "local_profiles"),
        (legacy_root / "runtime", data_root / "state" / "legacy-runtime", "runtime_state"),
    ]
    for source, destination, category in mapping_paths:
        if category == "runtime_config":
            copied, skipped, conflicts = merge_runtime_env(source, destination)
        elif category == "profile_registry":
            copied, skipped, conflicts = migrate_profile_registry(source, destination, legacy_root=legacy_root)
        else:
            copied, skipped, conflicts = copy_without_overwrite(source, destination)
        receipt["copied"].append(
            {
                "category": category,
                "copied_files": copied,
                "skipped_files": skipped,
                "conflict_relative_paths": conflicts[:50],
            }
        )
    receipt["status"] = (
        "NEEDS_REVIEW" if any(item["conflict_relative_paths"] for item in receipt["copied"]) else "APPLIED"
    )
    write_json_atomic(data_root / "receipts" / f"migration-{migration_id}.json", receipt)
    return receipt


def build_plan(package_root: Path, install_root: Path, data_root: Path, python_exe: Path) -> dict[str, Any]:
    version = version_for(package_root)
    # 同版本连续主线实验包并存；安装和回滚均绑定不可变制品元数据。
    identity = sha256_file(package_root / "package-provenance.json")[:16]
    installation_id = version + "-" + identity
    program_root = install_root / "app" / installation_id
    runtime_root = install_root / "runtime" / installation_id
    total_bytes = sum(path.stat().st_size for path in package_root.rglob("*")
        if path.is_file() and '__pycache__' not in path.relative_to(package_root).parts and path.suffix != '.pyc')
    return {
        "schema": "knowledgeradar-product-install-plan/v1",
        "package_root": str(package_root.resolve()),
        "version": version,
        "installation_id": installation_id,
        "program_root": str(program_root.resolve()),
        "runtime_root": str(runtime_root.resolve()),
        "runtime_python": str(runtime_python(runtime_root).resolve()),
        "data_root": str(data_root.resolve()),
        "python": str(python_exe.resolve()),
        "browser_link": browser_link_lifecycle().plan(package_root, install_root, data_root),
        "package_bytes": total_bytes,
        "required_free_bytes": total_bytes * 2,
        "will_preserve_existing_data": True,
        "will_not_touch_development_source": True,
        "will_not_activate_candidate": False,
    }


def scheduled_task_snapshot():
    """只读导出本产品的单个启动任务；失败不能当作任务不存在。"""
    if os.name != 'nt':
        return None
    result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
        "$ErrorActionPreference='Stop'; $t=Get-ScheduledTask -TaskName 'KnowledgeRadar Stable Local Console' -ErrorAction SilentlyContinue; if($t){Export-ScheduledTask -InputObject $t}"],
        capture_output=True, text=True, encoding='utf-8', timeout=10,
        creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise RuntimeError('startup_task_snapshot_failed')
    return result.stdout.strip() or None


def _activation_files(install_root, data_root):
    home = Path(os.environ.get('CODEX_HOME', Path.home()/'.codex')).resolve()
    files = [home/'config.toml', home/'.agents/plugins/marketplace.json',
             data_root/'config/runtime.env', data_root/'config/profile_registry.json',
             data_root/'receipts/activation.json', data_root/'receipts/codex-config.before.toml',
             data_root/'receipts/model-roles-migration.json', console_autostart_path(),
             *(install_root/name for name in ('active.json', 'backup/active.previous.json', 'console_product.py',
                'console.cmd', 'configure.cmd', 'cli_product.py', 'knowledgeradar.cmd',
                'console-autostart.task', 'runtime-autostart.task'))]
    trees = [home/'plugins'/PLUGIN_NAME, data_root/'state/browser_components',
             *(install_root/'components/extensions'/name/'loaded' for name in ('browser_link', 'opencli'))]
    for tree in trees:
        if tree.exists():
            files.extend(p for p in tree.rglob('*') if p.is_file())
    for path in files:
        if any(p.is_symlink() or p.is_junction() for p in (path, *path.parents)):
            raise RuntimeError('activation_mutable_path_link_rejected')
    return {p: p.read_bytes() if p.is_file() else None for p in files}


def _installation_state(install_root, data_root, browser_link):
    files = _activation_files(install_root, data_root)
    registration = browser_link_lifecycle().read_registration() if browser_link.get('registration') else None
    return {'files': {str(p): hashlib.sha256(b).hexdigest() if b is not None else None for p, b in files.items()},
            'registration': registration, 'startup_task': scheduled_task_snapshot()}


def client_handoff_plan(active, package_root):
    if not active:
        return {'requires_host_refresh': False, 'reason': 'first_install'}
    previous = Path(active['program_root'])
    try:
        # 仅加载本安装器自己的纯 helper；不会运行旧包或候选中的启动代码。
        path = PACKAGE_ROOT/'src/runtime/client_contract.py'
        helper = _read_helper('kr_install_client_contract', path)
        old = helper.forwarding_contract(previous)
        new = helper.forwarding_contract(package_root)
        compatible = (previous/'src/runtime/client_contract.py').is_file() and old == new
        old_data = helper.compatibility_versions(previous)['data_compatibility_version']
        new_data = helper.compatibility_versions(package_root)['data_compatibility_version']
        return {'requires_host_refresh': not compatible, 'previous_contract':old,
                'candidate_contract':new, 'data_rollback_compatible':bool(old_data and old_data == new_data),
                'reason':'compatible_forwarding' if compatible else 'client_contract_changed'}
    except (OSError, ValueError, KeyError, TypeError):
        return {'requires_host_refresh': True, 'reason':'legacy_or_unknown_client_contract'}


def rollback_eligibility(active, handoff, receipt_bytes, *, now, owner=None):
    if not active:
        return {'automatic': False, 'reason': 'first_install'}
    if not handoff.get('data_rollback_compatible'):
        return {'automatic': False, 'reason': 'data_contract_not_verified'}
    if (owner and owner.get('status') == 'ready' and owner.get('generation')
            and owner.get('source_identity') and type(owner.get('pid')) is int and owner['pid'] > 0):
        return {'automatic': True, 'reason': 'matching_live_owner',
                'owner': {key: owner[key] for key in ('generation', 'pid', 'source_identity')}}
    try:
        prior = json.loads(receipt_bytes or '{}')
        if prior.get('active') != active or prior.get('runtime_readiness', {}).get('status') != 'ready':
            return {'automatic': False, 'reason': 'prior_active_not_confirmed_ready'}
        confirmed = prior.get('timing', {}).get('finished_at_epoch')
        if type(confirmed) not in (float, int) or not 0 <= now - confirmed <= 300:
            return {'automatic': False, 'reason': 'prior_activation_confirmation_expired'}
        return {'automatic': True, 'reason': 'recent_matching_ready_activation',
                'valid_until_epoch': confirmed + 300}
    except (ValueError, TypeError, AttributeError):
        return {'automatic': False, 'reason': 'prior_activation_invalid'}


def check_packaged_python(python_exe, package_root):
    # A hash-locked distributable must be runnable without the developer Python.
    if not (package_root/'config/runtime-win-py312.lock').is_file():
        return
    try:
        result = subprocess.run([str(python_exe), '-I', '-c',
            'import sys, venv, ensurepip; sys.exit(int(sys.version_info[:2] != (3, 12)))'],
            cwd=package_root, capture_output=True, timeout=10, check=False,
            **({'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}))
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError('installation_python_probe_failed') from exc
    if result.returncode:
        raise RuntimeError('installation_python_requires_full_3_12_with_venv')


def installation_plan(package_root, install_root, data_root, python_exe, *, archive, receipt_path):
    """与 apply 共用校验，完全不初始化数据、不暂停内核、不修历史任务。"""
    install_root, data_root = install_root.resolve(), data_root.resolve()
    receipt = verify_artifact_receipt(package_root, archive, receipt_path)
    plan = build_plan(package_root, install_root, data_root, python_exe)
    if not (package_root/'src/server.py').is_file() or not python_exe.is_file():
        raise RuntimeError('installation_source_or_python_missing')
    check_packaged_python(python_exe, package_root)
    if any(data_root.is_relative_to(install_root/name) for name in ('app', 'runtime')):
        raise RuntimeError('data root must not be inside immutable app or runtime directory')
    active = load_active(install_root) if (install_root/'active.json').is_file() else None
    if active and Path(active['data_root']).resolve() != data_root:
        raise RuntimeError('upgrade cannot change selected data root; use data-move-plan and data-move-apply')
    state = _installation_state(install_root, data_root, plan.get('browser_link', {}))
    if plan.get('browser_link', {}).get('registration'):
        browser_link_lifecycle()._assert_owned(state['registration'], install_root)
    handoff = client_handoff_plan(active, package_root)
    prior_receipt = data_root/'receipts/activation.json'
    prior = prior_receipt.read_bytes() if prior_receipt.is_file() else None
    if state['files'][str(prior_receipt)] != (hashlib.sha256(prior).hexdigest() if prior is not None else None):
        raise RuntimeError('installation_plan_stale')
    payload = {**plan, 'artifact': receipt, 'before': state,
               'read_only': True, 'data_migration': 'not_permitted', 'active_before': active,
               'client_handoff': handoff,
               'rollback': rollback_eligibility(active, handoff, prior, now=time.time(),
                    owner=_query_runtime(install_root, active, start=False)
                    if active and handoff.get('data_rollback_compatible') else None)}
    payload['fingerprint'] = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    return payload


def activation_checkpoint(stage):
    """有界故障注入接缝；正常执行不做额外操作。"""


class _ActivationRecovery:
    """仅本次安装会写的对象；不快照账号库或整个数据目录。"""
    def __init__(self, install_root, data_root, task_before):
        self.install_root, self.data_root = install_root, data_root
        self.before = self.after = _activation_files(install_root, data_root)
        self.task_before = self.task_after = task_before
        self.browser_link = None

    @contextmanager
    def step(self):
        if _activation_files(self.install_root, self.data_root) != self.after:
            raise RuntimeError('activation_state_changed_preserved')
        try:
            yield
        finally:
            self.after = _activation_files(self.install_root, self.data_root)
            self.task_after = scheduled_task_snapshot()

    def restore(self):
        conflicts = []
        if self.browser_link is not None:
            try:
                browser_link_lifecycle().restore(self.browser_link, self.install_root)
            except (OSError, RuntimeError, ValueError) as exc:
                conflicts.append('browser_link_restore:' + type(exc).__name__)
        current = _activation_files(self.install_root, self.data_root)
        for path in self.before.keys() | self.after.keys():
            old, written = self.before.get(path), self.after.get(path)
            if old == written:
                continue
            if current.get(path) != written:
                conflicts.append(str(path))
                continue
            if old is None:
                path.unlink(missing_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(old)
        # 仅移除本次创建且已空的插件目录；有用户新增内容则自然保留。
        plugin = Path(os.environ.get('CODEX_HOME', Path.home()/'.codex'))/'plugins'/PLUGIN_NAME
        if not any(p.is_relative_to(plugin) and b is not None for p, b in self.before.items()) and plugin.is_dir():
            for directory in sorted([*plugin.rglob('*'), plugin], key=lambda p: len(p.parts), reverse=True):
                if directory.is_dir():
                    try:
                        directory.rmdir()
                    except OSError:
                        pass
        if self.task_before != self.task_after:
            if scheduled_task_snapshot() != self.task_after:
                conflicts.append('scheduled_task_changed_preserved')
            else:
                restore_scheduled_task(self.task_before)
        if conflicts:
            raise RuntimeError('activation_recovery_conflict_preserved:' + ','.join(conflicts))


def restore_scheduled_task(xml):
    if os.name != 'nt':
        return
    with tempfile.TemporaryDirectory(prefix='kr-task-restore-') as folder:
        path = Path(folder)/'task.xml'
        if xml:
            path.write_text(xml, encoding='utf-16')
            command = ['schtasks.exe', '/Create', '/TN', 'KnowledgeRadar Stable Local Console', '/XML', str(path), '/F']
        else:
            command = ['schtasks.exe', '/Delete', '/TN', 'KnowledgeRadar Stable Local Console', '/F']
        subprocess.run(command, check=True, capture_output=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)


def verify_product_package(package_root: Path) -> dict[str, Any]:
    if (package_root / ".git").exists():
        raise RuntimeError("product installer refuses a source checkout; use a generated product package")
    provenance_path = package_root / "package-provenance.json"
    if not provenance_path.is_file():
        raise RuntimeError("product package provenance is missing")
    provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
    if provenance.get("source_dirty") is not False or not str(provenance.get("source_commit") or ""):
        raise RuntimeError("product package is not bound to a clean source commit")
    if "source_root" in provenance:
        raise RuntimeError("product package provenance exposes a source path")
    for row in provenance.get("files", []):
        path = safe_child(package_root, package_root / row["path"])
        if not path.is_file() or sha256_file(path) != row["sha256"]:
            raise RuntimeError("product file identity mismatch: " + row["path"])
    listed = [row["path"] for row in provenance.get("files", [])]
    if not listed or len(set(listed)) != len(listed):
        raise RuntimeError("empty or duplicate product inventory")
    expected = set(listed) | {"package-provenance.json", "SBOM.json", "GENERATED_FROM.md"}
    actual = {
        p.relative_to(package_root).as_posix()
        for p in package_root.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and not p.name.endswith(".pyc")
    }
    if actual - set(expected) or set(listed) - actual:
        raise RuntimeError("product file inventory differs from provenance")
    return provenance


def verify_artifact_receipt(package_root: Path, archive: Path, receipt_path: Path) -> dict[str, Any]:
    if not archive.is_file() or not receipt_path.is_file():
        raise RuntimeError("apply requires the downloaded archive and its candidate/release receipt")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    if receipt.get("archive_sha256") != sha256_file(archive):
        raise RuntimeError("archive SHA-256 does not match the supplied receipt")
    provenance = verify_product_package(package_root)
    if receipt.get("source_commit") != provenance.get("source_commit"):
        raise RuntimeError("receipt and extracted package source identity do not match")
    if receipt.get("package_provenance_sha256") != sha256_file(package_root / "package-provenance.json") or receipt.get(
        "sbom_sha256"
    ) != sha256_file(package_root / "SBOM.json"):
        raise RuntimeError("receipt metadata identity mismatch")
    with zipfile.ZipFile(archive) as bundle:
        expected = {
            "KnowledgeRadar/" + p.relative_to(package_root).as_posix(): p
            for p in package_root.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and not p.name.endswith(".pyc")
        }
        members = [n for n in bundle.namelist() if not n.endswith("/")]
        if len(members) != len(set(members)) or set(members) != set(expected):
            raise RuntimeError("archive and extracted file inventory differ")
        for name, path in expected.items():
            if hashlib.sha256(bundle.read(name)).hexdigest() != sha256_file(path):
                raise RuntimeError("archive content differs from extracted package")
    return receipt


def stage_verified_package(
    package_root: Path, install_root: Path, data_root: Path, python_exe: Path, archive: Path, receipt_path: Path
) -> dict[str, Any]:
    """只安装已核验内容；不注册宿主、不写active.json。"""
    install_root = install_root.resolve()
    data_root = data_root.resolve()
    if data_root.is_relative_to(install_root / "app") or data_root.is_relative_to(install_root / "runtime"):
        raise RuntimeError("data root must not be inside immutable app or runtime directory")
    receipt = verify_artifact_receipt(package_root, archive, receipt_path)
    plan = build_plan(package_root, install_root, data_root, python_exe)
    program = Path(plan["program_root"])
    if program.exists():
        if not (program / "package-provenance.json").is_file() or sha256_file(
            program / "package-provenance.json"
        ) != sha256_file(package_root / "package-provenance.json"):
            raise RuntimeError("same-version program identity differs; use a separate install root")
        verify_product_package(program)
    else:
        program.parent.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=".verified-staging-", dir=program.parent))
        try:
            shutil.copytree(
                package_root, staging / "payload", ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.egg-info")
            )
            verify_product_package(staging / "payload")
            (staging / "payload").replace(program)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
    runtime = ensure_runtime(program, install_root, plan["installation_id"], python_exe)
    result = {
        "status": "STAGED",
        "version": plan["version"],
        "installation_id": plan["installation_id"],
        "program_root": str(program),
        "runtime_python": str(runtime),
        "data_root": str(data_root),
        "source_commit": receipt["source_commit"],
        "archive_sha256": receipt["archive_sha256"],
        "activated": False,
        "host_registered": False,
    }
    write_json_atomic(install_root / "staged-install.json", result)
    return result


def apply_install(
    package_root: Path,
    install_root: Path,
    data_root: Path,
    python_exe: Path,
    *,
    channel: str,
    archive: Path | None = None,
    receipt_path: Path | None = None,
    enable_console_autostart: bool = False,
    prepared_plan: dict | None = None,
    allow_host_refresh: bool = False,
    allow_manual_rollback: bool = False,
) -> dict[str, Any]:
    if archive is None or receipt_path is None:
        raise RuntimeError('apply requires --archive and --receipt; use plan to inspect without changes')
    # 过期拒绝发生在任何 maintenance/数据写入之前。
    if prepared_plan is not None:
        current_state = _installation_state(install_root.resolve(), data_root.resolve(), prepared_plan.get('browser_link', {}))
        if current_state != prepared_plan.get('before'):
            raise RuntimeError('installation_plan_stale')
    plan = installation_plan(package_root, install_root, data_root, python_exe, archive=archive, receipt_path=receipt_path)
    if prepared_plan is not None and plan['fingerprint'] != prepared_plan.get('fingerprint'):
        raise RuntimeError('installation_plan_stale')
    if plan['client_handoff']['requires_host_refresh'] and not allow_host_refresh:
        raise RuntimeError('host_refresh_required_before_activation: inspect plan and use --allow-host-refresh')
    if plan['active_before'] and not plan['client_handoff'].get('data_rollback_compatible'):
        raise RuntimeError('activation_data_rollback_contract_unknown_or_changed')
    if plan['active_before'] and not plan['rollback']['automatic'] and not allow_manual_rollback:
        raise RuntimeError('automatic_rollback_confirmation_required: ' + plan['rollback']['reason'])
    recovery = _ActivationRecovery(install_root.resolve(), data_root.resolve(), plan['before']['startup_task'])
    started, clock = time.time(), time.monotonic()
    prior = recovery.before.get(data_root.resolve()/'receipts/activation.json')
    eligibility = plan['rollback']
    if ({str(path): hashlib.sha256(body).hexdigest() if body is not None else None
            for path, body in recovery.before.items()} != plan['before']['files']):
        raise RuntimeError('installation_plan_stale')
    if (eligibility['reason'] == 'recent_matching_ready_activation'
            and rollback_eligibility(plan['active_before'], plan['client_handoff'], prior, now=started) != eligibility):
        raise RuntimeError('installation_plan_stale')
    try:
        result = _apply_install(package_root, install_root, data_root, python_exe, channel=channel,
            archive=archive, receipt_path=receipt_path, enable_console_autostart=enable_console_autostart,
            recovery=recovery, prepared_plan=plan)
        # 只在同一数据合同且上一组合有 ready 回执时自动恢复；外部429不在此判断。
        if result.get('runtime_readiness', {}).get('status') != 'ready' and eligibility['automatic']:
            raise RuntimeError('candidate_internal_readiness_failed')
        result['timing'] = {'started_at_epoch': started, 'finished_at_epoch': time.time(),
                            'elapsed_s': time.monotonic()-clock}
        result['completion'] = 'pending_native_confirmation'
        result['client_handoff'] = plan['client_handoff']
        result['rollback'] = eligibility
        with recovery.step():
            write_json_atomic(data_root/'receipts/activation.json', result)
        return result
    except Exception as exc:
        current = load_active(install_root) if (install_root/'active.json').is_file() else None
        owned = recovery.after.get(install_root.resolve()/'active.json')
        if current and current != plan.get('active_before') and (install_root/'active.json').read_bytes() == owned:
            # 先排空已知新 owner，再恢复绑定；不能只改 active 把新进程留在后台。
            with runtime_handoff(current, install_root):
                with cli_lifecycle().maintenance(current, package_root=PACKAGE_ROOT):
                    recovery.restore()
        else:
            recovery.restore()
        previous = plan.get('active_before')
        if previous:
            readiness = complete_runtime_handoff(install_root, previous)
            exc.add_note('previous_runtime=' + readiness.get('status', 'unknown') + '; desktop_binding_not_revalidated')
        raise


@installation_maintenance
def _apply_install(package_root, install_root, data_root, python_exe, *, channel, archive,
                   receipt_path, enable_console_autostart=False, recovery, prepared_plan):
    if (install_root/'active.json').is_file():
        current=load_active(install_root)
        if Path(current['data_root']).resolve()!=data_root.resolve():
            raise RuntimeError('upgrade cannot change selected data root; use data-move-plan and data-move-apply')
    plan = prepared_plan
    provenance = verify_product_package(package_root)
    if archive is None or receipt_path is None:
        raise RuntimeError("apply requires --archive and --receipt; use plan to inspect without changes")
    artifact_receipt = verify_artifact_receipt(package_root, archive, receipt_path)
    if not (package_root / "src" / "server.py").is_file():
        raise RuntimeError("package root is missing src/server.py")
    if not python_exe.is_file():
        raise RuntimeError("selected Python executable does not exist")
    install_root = install_root.resolve()
    data_root = data_root.resolve()
    app_root = install_root / "app"
    if data_root.resolve() == app_root.resolve() or app_root.resolve() in data_root.resolve().parents:
        raise RuntimeError("data root must not be inside the immutable app directory")
    program_root = Path(plan["program_root"])
    app_root.mkdir(parents=True, exist_ok=True)
    with recovery.step():
        initialize_data(data_root, package_root)
        staged = stage_verified_package(package_root, install_root, data_root, python_exe, archive, receipt_path)
        product_python = Path(staged["runtime_python"])
        restored_components = restore_selected_runtime_components(program_root, product_python, data_root)
        browser_components={}
        if (program_root/'config/browser-components.json').is_file():
            sys.path.insert(0,str(program_root/'src'))
            for component in ('browser_link','opencli'):
                try:
                    prepared = _prepare_bundled_component(program_root,install_root,data_root,component)
                except (OSError, ValueError) as error:
                    raise RuntimeError('component_preparation_failed:'+component) from error
                if prepared.get('status') != 'prepared':
                    raise RuntimeError('component_preparation_failed:'+component)
                browser_components[component]=prepared
    # 已知注册所有权冲突必须在写Codex配置/active之前暴露；不接管别的安装。
    lifecycle=browser_link_lifecycle()
    if plan.get('browser_link',{}).get('registration'):
        lifecycle._assert_owned(lifecycle.read_registration(),install_root)
    with recovery.step():
        model_configuration = migrate_model_configuration(data_root, program_root)
    active = {
        "schema": ACTIVE_SCHEMA,
        "channel": channel,
        "version": plan["version"],
        "installation_id": plan["installation_id"],
        "program_root": str(program_root),
        "data_root": str(data_root),
        "program_root_hash": path_hash(program_root),
        "data_root_hash": path_hash(data_root),
        "archive_sha256": str(artifact_receipt["archive_sha256"]),
        "package_provenance_sha256": sha256_file(package_root/"package-provenance.json"),
        "source_commit": provenance["source_commit"],
        "model_configuration": model_configuration,
        "browser_components": browser_components,
    }
    with recovery.step():
        active_path = install_root / "active.json"
        if active_path.is_file():
            backup_dir = install_root / "backup"
            backup_dir.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(active_path, backup_dir / "active.previous.json")
        codex_home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).resolve()
        config = codex_home / "config.toml"
        config.parent.mkdir(parents=True, exist_ok=True)
        backup = data_root / "receipts" / "codex-config.before.toml"
        if config.is_file():
            shutil.copyfile(config, backup)
        plugin = copy_plugin(program_root, codex_home)
        config.write_text(
            ensure_mcp_catalog_wait(
                replace_mcp_block(
                    config.read_text(encoding="utf-8") if config.is_file() else "", active_mcp_block(active, product_python)
                )
            ),
            encoding="utf-8",
        )
        browser_link = browser_link_lifecycle().apply(program_root, install_root, data_root)
        active['browser_link'] = browser_link
        recovery.browser_link = browser_link
        activation_checkpoint('registration')
        write_json_atomic(active_path, active)
        activation_checkpoint('active')
        wizard_launcher = write_product_wizard_launcher(active, product_python)
        autostart = (
            write_console_autostart(install_root, product_python)
            if enable_console_autostart
            else refresh_console_autostart(install_root, product_python)
        )
        runtime_autostart = write_runtime_autostart(install_root, product_python)
        activation_checkpoint('startup')
    receipt = {
        "schema": "knowledgeradar-activation-receipt/v1",
        "status": "APPLIED",
        "active": active,
        "plugin": plugin,
        "wizard_launcher": str(wizard_launcher),
        "console_launcher": str(install_root / "console.cmd"),
        "cli_launcher": str(install_root / "knowledgeradar.cmd"),
        "console_autostart": str(autostart) if autostart else None,
        "runtime_autostart": str(runtime_autostart),
        "browser_link": browser_link,
        "restored_runtime_components": restored_components,
        "model_configuration": model_configuration,
    }
    with recovery.step():
        write_json_atomic(data_root / "receipts" / "activation.json", receipt)
    return receipt


@installation_maintenance
def rollback(install_root: Path, python_exe: Path) -> dict[str, Any]:
    backup = install_root / "backup" / "active.previous.json"
    if not backup.is_file():
        raise RuntimeError("no previous active installation is available")
    previous = json.loads(backup.read_text(encoding="utf-8"))
    current = load_active(install_root)
    model_env = Path(current["data_root"]) / "config/runtime.env"
    safe_child(install_root / "app", Path(str(previous.get("program_root") or "")))
    codex_home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).resolve()
    config = codex_home / "config.toml"
    previous_runtime = runtime_python(install_root / "runtime" / str(previous.get("installation_id") or previous.get("version") or ""))
    if not previous_runtime.is_file():
        raise RuntimeError("previous product runtime is unavailable")
    verify_product_package(Path(previous["program_root"]))
    # Same inventory and compare-before-restore protection as activation.
    recovery = _ActivationRecovery(install_root.resolve(), Path(current['data_root']).resolve(), scheduled_task_snapshot())
    browser_components = {}
    try:
        with recovery.step():
            program = Path(previous['program_root'])
            if (program/'config/browser-components.json').is_file():
                for component in ('browser_link', 'opencli'):
                    try:
                        prepared = _prepare_bundled_component(program, install_root, Path(previous['data_root']), component)
                    except (OSError, ValueError) as error:
                        raise RuntimeError('component_preparation_failed:'+component) from error
                    if prepared.get('status') != 'prepared':
                        raise RuntimeError('component_preparation_failed:'+component)
                    browser_components[component] = prepared
            copy_plugin(Path(previous["program_root"]), codex_home)
            config.parent.mkdir(parents=True, exist_ok=True)
            config.write_text(
                ensure_mcp_catalog_wait(
                    replace_mcp_block(
                        config.read_text(encoding="utf-8") if config.is_file() else "",
                        active_mcp_block(previous, previous_runtime),
                    )
                ),
                encoding="utf-8",
            )
            wizard_launcher = write_product_wizard_launcher(previous, previous_runtime)
            refresh_console_autostart(install_root, previous_runtime)
            model_configuration = restore_model_configuration(
                Path(current["data_root"]), current.get("model_configuration", {})
            )
            browser_link = browser_link_lifecycle().apply(Path(previous["program_root"]), install_root, Path(previous["data_root"]))
            recovery.browser_link = browser_link
            if not browser_link.get('registration') and current.get('browser_link', {}).get('status') == 'registered':
                lifecycle=browser_link_lifecycle()
                browser_link=lifecycle.uninstall(install_root)
            if browser_components:
                previous['browser_components'] = browser_components
            write_runtime_autostart(install_root, previous_runtime)
            recovery.browser_link = browser_link
            write_json_atomic(install_root / "active.json", previous)
    except Exception:
        recovery.restore()
        raise
    return {"status": "ROLLED_BACK", "active": previous, "wizard_launcher": str(wizard_launcher),
            "model_configuration": model_configuration, "browser_components": browser_components}


def set_developer_view(install_root: Path, enabled: bool) -> dict[str, Any]:
    """同一稳定安装的本机维护者标记；不修改账号、MCP或安装身份。"""
    active = load_active(install_root.resolve())
    marker = Path(active["data_root"]) / "config" / "developer-console.json"
    write_json_atomic(
        marker, {"schema": "knowledgeradar-developer-console/v1", "enabled": enabled, "audience": "maintainer"}
    )
    return {"status": "APPLIED", "developer_view": enabled, "effective": "next_console_page_load", "mcp_changed": False}


def main(argv: list[str] | None = None) -> int:
    started, clock = time.time(), time.monotonic()
    parser = argparse.ArgumentParser(description="Manage a local KnowledgeRadar product installation.")
    parser.add_argument(
        "command",
        choices=(
            "plan",
            "verify-install",
            "apply",
            "status",
            "rollback",
            "migrate-plan",
            "migrate-apply",
            "data-move-plan",
            "data-move-apply",
            "data-move-rollback",
            "capability-plan",
            "capability-apply",
            "developer-view",
            "browser-host-plan",
            "browser-host-apply",
            "component-prepare",
        ),
    )
    parser.add_argument("--package-root", default=str(PACKAGE_ROOT))
    parser.add_argument("--install-root", default=str(default_install_root()))
    parser.add_argument("--data-root", default="")
    parser.add_argument('--choose-data-root',action='store_true',help='show the native Windows data directory picker before installation')
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--channel", choices=("stable", "maintainer-main"), default="stable")
    parser.add_argument("--archive", default="", help="downloaded candidate/release ZIP")
    parser.add_argument("--receipt", default="", help="candidate/release receipt JSON matching --archive")
    parser.add_argument('--prepared-plan', default='', help='read-only plan JSON; reject changes before mutation')
    parser.add_argument('--allow-host-refresh', action='store_true', help='acknowledge the pre-activation client refresh requirement; does not restart Desktop')
    parser.add_argument('--allow-manual-rollback', action='store_true',
                        help='acknowledge the reviewed plan cannot automatically restore prior runtime readiness')
    parser.add_argument(
        "--legacy-root", default="", help="existing private development/runtime root; read only for migration"
    )
    parser.add_argument("--confirmation", default="", help="confirmation token returned by data-move-plan")
    parser.add_argument('--component',choices=('browser_link','opencli'),default='')
    parser.add_argument(
        "--capability", choices=CAPABILITY_IDS, default="", help="optional capability to inspect or install"
    )
    parser.add_argument(
        "--no-console-autostart", action="store_true", help="do not create the per-user local-console startup entry"
    )
    parser.add_argument(
        "--developer-view", choices=("enable", "disable"), help="local maintainer view; no account or MCP changes"
    )
    args = parser.parse_args(argv)
    try:
        package_root = Path(args.package_root).resolve()
        install_root = Path(args.install_root).resolve()
        if args.choose_data_root:
            if args.data_root or args.command not in {'plan','verify-install','apply'}:raise ValueError('choose-data-root is only for installation without --data-root')
            if (install_root/'active.json').exists():raise ValueError('upgrades inherit the selected directory; use the data migration wizard to change it')
            args.data_root=choose_data_root()
        data_root = select_data_root(install_root,args.data_root,first_install_required=args.command in {'plan','verify-install','apply','migrate-plan','migrate-apply'})
        python_exe = Path(args.python).resolve()
        if args.command=='browser-host-plan':
            result=browser_host_plan(install_root)
        elif args.command=='browser-host-apply':
            result=browser_host_apply(install_root,args.confirmation)
        elif args.command=='component-prepare':
            if not args.component:raise ValueError('component-prepare requires --component')
            result=bundled_component_apply(install_root,args.component)
        elif args.command == "developer-view":
            if not args.developer_view:
                raise ValueError("developer-view requires --developer-view enable|disable")
            result = set_developer_view(install_root, args.developer_view == "enable")
        elif args.command == "capability-plan":
            if not args.capability:
                raise RuntimeError("capability-plan requires --capability")
            result = capability_plan(install_root, args.capability)
        elif args.command == "capability-apply":
            if not args.capability or not args.confirmation:
                raise RuntimeError("capability-apply requires --capability and --confirmation")
            result = capability_apply(install_root, args.capability, args.confirmation)
        elif args.command == "migrate-plan":
            if not args.legacy_root:
                raise RuntimeError("migrate-plan requires --legacy-root")
            result = migration_plan(Path(args.legacy_root), data_root)
        elif args.command == "migrate-apply":
            if not args.legacy_root:
                raise RuntimeError("migrate-apply requires --legacy-root")
            result = migrate_apply(Path(args.legacy_root), data_root)
        elif args.command == "data-move-plan":
            if not args.data_root:
                raise RuntimeError("data-move-plan requires --data-root as the new empty data root")
            result = data_root_move_plan(install_root, data_root)
        elif args.command == "data-move-apply":
            if not args.data_root or not args.confirmation:
                raise RuntimeError("data-move-apply requires --data-root and --confirmation")
            result = data_root_move_apply(install_root, data_root, args.confirmation)
        elif args.command == "data-move-rollback":
            result = data_root_move_rollback(install_root)
        elif args.command == "plan":
            result = (installation_plan(package_root, install_root, data_root, python_exe,
                archive=Path(args.archive), receipt_path=Path(args.receipt)) if args.archive and args.receipt
                else {**build_plan(package_root, install_root, data_root, python_exe), 'artifact_verified': False})
        elif args.command == "verify-install":
            if not args.archive or not args.receipt:
                raise RuntimeError("verify-install requires --archive and --receipt")
            result = stage_verified_package(
                package_root, install_root, data_root, python_exe, Path(args.archive), Path(args.receipt)
            )
        elif args.command == "apply":
            result = apply_install(
                package_root,
                install_root,
                data_root,
                python_exe,
                channel=args.channel,
                archive=Path(args.archive).resolve() if args.archive else None,
                receipt_path=Path(args.receipt).resolve() if args.receipt else None,
                enable_console_autostart=not args.no_console_autostart,
                prepared_plan=json.loads(Path(args.prepared_plan).read_text(encoding='utf-8-sig')) if args.prepared_plan else None,
                allow_manual_rollback=args.allow_manual_rollback,
                allow_host_refresh=args.allow_host_refresh,
            )
        elif args.command == "status":
            result = {"status": "ACTIVE", "active": load_active(install_root)}
        else:
            result = rollback(install_root, python_exe)
    except (
        OSError,
        RuntimeError,
        ValueError,
        KeyError,
        TypeError,
        json.JSONDecodeError,
        tomllib.TOMLDecodeError,
    ) as exc:
        result = {"status": "FAIL", "error": str(exc)}
    result.setdefault('timing', {'started_at_epoch':started, 'finished_at_epoch':time.time(),
                                 'elapsed_s':time.monotonic()-clock})
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result.get('status') == 'FAIL' or str(result.get('status', '')).endswith('_RUNTIME_NOT_READY') else 0


if __name__ == "__main__":
    raise SystemExit(main())
