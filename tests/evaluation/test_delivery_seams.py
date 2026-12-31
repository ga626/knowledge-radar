"""交付接缝反例；不访问真实数据、账号或网络。"""
import json
import os
import pytest

from scripts.kr_eval import ci
from scripts.kr_eval.core import Ledger, snapshot


def test_docs_index_ignores_checkout_time_but_detects_changed_entries(tmp_path, monkeypatch):
    from scripts import generate_docs_index as index

    source = tmp_path / "example.md"
    source.write_text("# Example\n", encoding="utf-8")
    monkeypatch.setattr(index, "ROOT", tmp_path)
    monkeypatch.setattr(index, "discover_docs", lambda: [
        {"path": source.name, "title": source.read_text(encoding="utf-8").strip()},
    ])
    before = index.build_index()
    os.utime(source, (100, 100))
    assert index.build_index() == before
    source.write_text("# New title\n", encoding="utf-8")
    assert index.build_index() != before


def test_artifact_gate_rejects_tool_listing_and_skipped_required_candidate():
    source = 'a'*40
    with pytest.raises(ValueError, match='business evidence'):
        ci.check_artifact_business({'status': 'PASS', 'source_commit': source, 'tools': ['read']}, source)
    for row in [('success', '', 'skipped', ''), ('success', 'true', 'success', ''),
                ('success', 'true', 'skipped', ''), ('success', 'false', 'failure', ''),
                ('failure', 'false', 'skipped', '')]:
        with pytest.raises(ValueError, match='runtime did not pass'):
            ci.require_artifact_runtime(*row)
    ci.require_artifact_runtime('success', 'false', 'skipped', '')
    ci.require_artifact_runtime('success', 'true', 'success', 'true')
    evidence = {'status': 'PASS', 'source_commit': source, 'business': {'status': 'PASS',
        **dict.fromkeys(('locked_runtime', 'packaged_modules_only', 'execution_owner_ready',
                       'mcp_fixed_evidence_readback', 'local_and_vault_delivery', 'normal_shutdown'), True)}}
    ci.check_artifact_business(evidence, source)
    with pytest.raises(ValueError, match='mismatched'):
        ci.check_artifact_business(evidence, 'b'*40)


def test_forwarding_contract_uses_portable_contract_without_development_manifest(tmp_path):
    from pathlib import Path
    from runtime.client_contract import forwarding_contract
    root = Path(__file__).resolve().parents[2]
    data = json.loads((root/'config/codex-product/tool-contracts.json').read_text(encoding='utf-8'))
    data['runtime_lifecycle_contract'] = {'client_compatibility_version': 1, 'data_compatibility_version': 1}
    contract = tmp_path/'config/codex-product/tool-contracts.json'
    contract.parent.mkdir(parents=True)
    contract.write_text(json.dumps(data), encoding='utf-8')
    assert len(forwarding_contract(tmp_path)) == 64


def test_full_scope_keeps_all_real_host_seams_without_changed_test_file():
    from pathlib import Path
    from scripts.kr_eval.core import load_suite
    root = Path(__file__).resolve().parents[2]
    scope = ci.select_scope(root, load_suite(root), None, full=True)
    assert 'tests/test_browser_link_host.py' in scope['nodes']


def test_interrupted_run_does_not_hide_complete_history(tmp_path):
    ledger = Ledger(tmp_path)
    run_id, _ = ledger.begin()
    rows = ledger.history()
    assert rows[0]['run_id'] == run_id
    assert rows[0]['counts'] == {'INCOMPLETE': 1}
    assert not rows[0]['results']


def test_snapshot_includes_line_ending_contract(tmp_path):
    path = tmp_path / '.gitattributes'
    path.write_text('* text=auto\n', encoding='utf-8')
    before = snapshot(tmp_path)['content_hash']
    path.write_text('* text eol=lf\n', encoding='utf-8')
    assert snapshot(tmp_path)['content_hash'] != before


def test_ci_partitions_never_duplicate_host_or_scale():
    scope = {'nodes': ['tests/test_browser_link_host.py', 'tests/test_research_archive.py'], 'node_tests': ['tests/test_site.mjs']}
    parts = ci.partition_scope(scope)
    assert 'tests/test_browser_link_host.py' not in parts['offline']['nodes']
    assert 'tests/test_browser_link_host.py' in parts['host']['nodes']
    assert parts['node']['node_tests'] == scope['node_tests']
    assert ci.SCALE_NODES[0] in parts['offline']['deselect']


def test_archive_work_moves_once_and_retains_offline_exclusions():
    archive = 'tests/test_research_archive.py'
    review = 'tests/test_research_review_contracts.py'
    excluded = archive + '::test_private'
    scope = {'nodes': [archive, review, 'tests/test_other.py'], 'deselect': [excluded]}
    parts = ci.partition_scope(scope)
    assert parts['offline']['nodes'] == ['tests/test_other.py']
    assert set(parts['host']['nodes']) == {archive, review}
    assert parts['host']['deselect'] == [excluded]
    # A selected function must not pull in the rest of its file or a scale run.
    single = archive + '::test_storage_reservations_and_quarantine_count'
    parts = ci.partition_scope({'nodes': [single]})
    assert parts['host']['nodes'] == [single] and not parts['offline']['nodes']
    assert not any(ci._covers(h, single) for h in ci.HOST_NODES)


def test_reuse_requires_trusted_complete_tree_environment_and_intact_evidence(tmp_path):
    from scripts.kr_eval.core import file_hash
    evidence = tmp_path / 'junit.xml'
    evidence.write_text('<testsuite tests="1"/>', encoding='utf-8')
    report = {'schema': 'kr-ci-batch/v1', 'status': 'PASS', 'tree': 'tree', 'environment': {'id': 'env'},
              'source_snapshot':'bytes-A',
              'scope': {'mode': 'full'}, 'jobs': {'offline': 'PASS', 'host': 'PASS', 'node': 'PASS'},
              'evidence': [{'path': 'junit.xml', 'sha256': file_hash(evidence)}]}
    trusted = {'repository': 'owner/repo', 'head_repository': 'owner/repo', 'event': 'pull_request',
               'actor': 'owner', 'allowed_actors': ['owner'], 'head_branch': 'codex/fix',
               'conclusion': 'success', 'run_id': 42, 'run_attempt': 1, 'tree': 'tree'}
    assert ci.reuse_batch(report, report, trusted, tmp_path)['reusable']
    assert not ci.reuse_batch(report, {**report, 'source_snapshot':'bytes-B'}, trusted, tmp_path)['reusable']
    for field, value in [('head_repository', 'fork/repo'), ('conclusion', 'failure'), ('tree', 'other')]:
        identity = {**trusted, field: value}
        assert not ci.reuse_batch(report, report, identity, tmp_path)['reusable']
    for key, value in [('environment', {'id': 'other'}), ('jobs', {'offline': 'PASS', 'host': 'SKIPPED'})]:
        bad = {**report, key: value}
        assert not ci.reuse_batch(bad, report, trusted, tmp_path)['reusable']
    bad = {**report, 'evidence': [{'path': 'missing', 'sha256': 'bad'}]}
    assert not ci.reuse_batch(bad, report, trusted, tmp_path)['reusable']


def test_ci_aggregation_rejects_skipped_job_and_keeps_successful_attempts(tmp_path):
    import pytest
    for group in ('offline','host','node'):
        folder = tmp_path/f'ci-{group}-42-1'
        folder.mkdir()
        (folder/'ci-outcome.json').write_text(json.dumps({'status':'PASS','group':group,'tree':'T',
            'source_snapshot':'bytes','environment':{'id':group},'scope':{'mode':'full'}}), encoding='utf-8')
    assert ci.aggregate_jobs(tmp_path, dict.fromkeys(('offline','host','node'), 'success'))['status'] == 'PASS'
    with pytest.raises(ValueError, match='missing_or_failed'):
        ci.aggregate_jobs(tmp_path, {'offline':'success','host':'success','node':'skipped'})
    # 原生只重跑 Node：其余组保留原始成功证据，不必复制/伪造新 attempt。
    second = tmp_path/'ci-node-42-2'
    second.mkdir()
    (second/'ci-outcome.json').write_bytes((tmp_path/'ci-node-42-1/ci-outcome.json').read_bytes())
    assert ci.aggregate_jobs(tmp_path, dict.fromkeys(('offline','host','node'), 'success'))['status']=='PASS'


def test_node_executor_distinguishes_skipped_tests_from_pass(tmp_path):
    node = tmp_path/'test_skip.mjs'
    node.write_text("import {test} from 'node:test'; test.skip('not run',()=>{});", encoding='utf-8')
    folder = tmp_path/'result'
    folder.mkdir()
    assert ci._node_tests(tmp_path, ['test_skip.mjs'], folder)['verdict']=='SKIPPED'


def test_shared_boundary_selects_temporary_package():
    for path in ('browser_link/host/BrowserLinkHost.cs', 'src/runtime/client_contract.py',
                 'config/browser-components.json', 'scripts/browser_link_install.py'):
        assert ci.requires_artifact_runtime([path]), path
    assert ci.requires_artifact_runtime(None)
    assert not ci.requires_artifact_runtime(['docs/example.md'])
    assert not ci.requires_artifact_runtime(['src/adapters/example_parser.py'])


def test_changed_paths_explicitly_decodes_git_utf8_on_non_utf8_windows(monkeypatch, tmp_path):
    from types import SimpleNamespace
    def git(*args, **kwargs):
        assert kwargs.get('encoding') == 'utf-8'
        return SimpleNamespace(returncode=0,stdout='docs/脚本清单.md\n')
    monkeypatch.setattr(ci.subprocess,'run',git)
    assert ci.changed_paths(tmp_path,'base') == ['docs/脚本清单.md']


def test_offline_policy_blocks_ddgs_before_native_transport():
    import subprocess
    import sys
    from pathlib import Path
    # Exercise the process-wide policy in a child. A null client cannot send
    # anything even if the guard is missing.
    subprocess.run([sys.executable, '-c', """
import sys
sys.path.insert(0, sys.argv[1])
from scripts.kr_eval.offline_guard import install_network_policy
from ddgs.http_client import HttpClient
install_network_policy()
try:
    HttpClient.request(None, 'GET', 'https://example.invalid/')
except RuntimeError as exc:
    assert 'EVAL_OFFLINE_POLICY' in str(exc)
else:
    raise AssertionError('DDGS request not blocked')
""", str(Path(__file__).resolve().parents[2])], check=True, timeout=20)
