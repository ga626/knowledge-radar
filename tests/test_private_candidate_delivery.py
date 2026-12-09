"""私有交付权限与制品身份；全部HTTP替身，不向GitHub写入。"""
import hashlib
import importlib.util
import json
from pathlib import Path
import httpx
import pytest

spec=importlib.util.spec_from_file_location('private_candidate_delivery',Path(__file__).parents[1]/'scripts/private_candidate_delivery.py')
delivery=importlib.util.module_from_spec(spec)
spec.loader.exec_module(delivery)
SHA='a'*40
TAG='internal-v0.1.0a20-r12345.1'

def test_observer_ignores_identical_observations_and_wrong_attempt(tmp_path):
    seen = []
    rows = iter([{'run_attempt': 1, 'status': 'queued'},
                 {'run_attempt': 1, 'status': 'queued'},
                 {'run_attempt': 2, 'status': 'completed', 'conclusion': 'success'}])
    with pytest.raises(ValueError, match='attempt'):
        delivery.wait_for_run(lambda: next(rows), 1, timeout=10, pause=lambda _: None,
                              record=seen.append)
    assert len(seen) == 1


def test_range_receipt_refuses_full_response_at_nonzero_offset(tmp_path):
    output = tmp_path/'original.zip'
    partial = output.with_suffix('.zip.part')
    partial.write_bytes(b'abc')
    expected = hashlib.sha256(b'abcdef').hexdigest()

    def invalid(request):
        assert request.headers['Range'] == 'bytes=3-'
        return httpx.Response(200, content=b'abcdef')

    with httpx.Client(transport=httpx.MockTransport(invalid)) as client:
        with pytest.raises(ValueError, match='range'):
            delivery.transfer_wrapper(client, 'https://example.test/artifact', output, 6, expected)
    assert partial.read_bytes() == b'abc'
    assert not output.exists()


def test_range_resume_checks_digest_before_promotion(tmp_path):
    output = tmp_path/'original.zip'
    output.with_suffix('.zip.part').write_bytes(b'abc')
    transport = httpx.MockTransport(lambda req: httpx.Response(206, headers={'Content-Range':'bytes 3-5/6'},
                                                               stream=httpx.ByteStream(b'def')))
    with httpx.Client(transport=transport) as client:
        delivery.transfer_wrapper(client, 'https://example.test/artifact', output, 6,
                                  hashlib.sha256(b'abcdef').hexdigest())
    assert output.read_bytes() == b'abcdef'
    assert not output.with_suffix('.zip.part').exists()


def test_short_transfer_is_resumable_but_wrong_digest_never_promoted(tmp_path):
    output = tmp_path/'original.zip'
    transport = httpx.MockTransport(lambda req: httpx.Response(200, stream=httpx.ByteStream(b'abc')))
    with httpx.Client(transport=transport) as client, pytest.raises(httpx.ReadError):
        delivery.transfer_wrapper(client, 'https://example.test/artifact', output, 6, '0'*64)
    assert output.with_suffix('.zip.part').read_bytes() == b'abc'
    assert not output.exists()
    with pytest.raises(ValueError, match='digest'), httpx.Client(transport=transport) as client:
        delivery.transfer_wrapper(client, 'https://example.test/artifact', output, 3, '0'*64)
    assert not output.exists()


def test_pr_run_identity_and_single_timeline(tmp_path):
    run = {'event': 'pull_request', 'head_sha': SHA, 'pull_requests': [{'number': 59}],
           'path': '.github/workflows/ci.yml'}
    assert delivery.checked_pr_run(run, 59, SHA) is run
    for pr, sha in ((60, SHA), (59, 'b'*40)):
        with pytest.raises(ValueError, match='not bound'):
            delivery.checked_pr_run(run, pr, sha)
    with pytest.raises(ValueError, match='not bound'):
        delivery.checked_pr_run({**run, 'path': '.github/workflows/other.yml'}, 59, SHA)
    path = delivery.timeline(tmp_path, 'authorized', at='2026-11-18T13:00:00+00:00', pr=59)
    assert delivery.timeline(tmp_path, 'pr_ci', pr=59, run_id=10, attempt=1) == path
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert [(r['pr'], r['stage']) for r in rows] == [(59, 'authorized'), (59, 'pr_ci')]


def test_receive_uses_original_production_after_consumer_retry(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import zipfile

    repo = 'owner/private'
    source_zip = b'fixture archive'
    inner = hashlib.sha256(source_zip).hexdigest()
    receipt = {'source_commit': SHA, 'source_dirty': False, 'archive_sha256': inner,
               'ci': {'repository': repo, 'run_id': '10', 'run_attempt': '1', 'event_name': 'workflow_dispatch',
                      'ref': 'refs/heads/main'}}
    with zipfile.ZipFile(tmp_path/'20.zip', 'w') as wrapper:
        wrapper.writestr('KnowledgeRadar.zip', source_zip)
        wrapper.writestr('candidate-receipt.json', json.dumps(receipt))
    identity = {'status': 'PASS', 'source_commit': SHA, 'archive_sha256': inner}
    handoff = {**identity, 'consumer_attempt': '2', 'production_attempt': '1', 'artifact_id': '20'}
    business = {'status': 'PASS', **dict.fromkeys(('locked_runtime', 'packaged_modules_only',
        'execution_owner_ready', 'mcp_fixed_evidence_readback', 'local_and_vault_delivery', 'normal_shutdown'), True)}

    def proof(consumer):
        with zipfile.ZipFile(tmp_path/'21.zip', 'w') as wrapper:
            wrapper.writestr('install-handoff.json', json.dumps(handoff))
            wrapper.writestr('consumer-verification.json', json.dumps(consumer))

    run = {'status': 'completed', 'conclusion': 'success', 'run_attempt': 2, 'event': 'workflow_dispatch',
           'head_branch': 'main', 'path': '.github/workflows/candidate.yml'}

    def api(request):
        assert request.method == 'GET'
        path = request.url.path
        if path.endswith('/artifacts'):
            artifacts = []
            for name, id_ in [('kr-install-proof-10-2', 21), ('kr-transfer-10-1', 20)]:
                raw = (tmp_path/f'{id_}.zip').read_bytes()
                artifacts.append({'name': name, 'id': id_, 'size_in_bytes': len(raw), 'expired': False,
                                  'digest': 'sha256:'+hashlib.sha256(raw).hexdigest()})
            return httpx.Response(200, json={'total_count': 2, 'artifacts': artifacts})
        assert path.endswith('/runs/10')
        return httpx.Response(200, json=run)

    monkeypatch.setattr(delivery, 'github_client', lambda _: httpx.Client(transport=httpx.MockTransport(api)))
    monkeypatch.setattr(delivery, 'verify_owner_only', lambda *args: None)
    args = SimpleNamespace(source=SHA, repository=repo, folder=tmp_path, run=10,
                           attempt=2, pr=59, wait_seconds=1, proxy=None)
    proof(identity)
    with pytest.raises(ValueError, match='proof mismatch'):
        delivery.receive(args)
    proof({**identity, 'business': business})
    for key, other in (('head_branch', 'preview'), ('path', '.github/workflows/other.yml')):
        expected = run[key]
        run[key] = other
        with pytest.raises(ValueError, match='workflow identity'):
            delivery.receive(args)
        run[key] = expected
    delivery.receive(args)
    events = (tmp_path/'delivery-events.jsonl').read_text().splitlines()
    assert json.loads(events[-1])['production_attempt'] == 1
    assert json.loads(events[-1])['attempt'] == 2
    assert json.loads(events[-1])['artifact_id'] == 20


def candidate(root):
    archive=root/'KnowledgeRadar.zip';archive.write_bytes(b'fixture immutable archive')
    (root/'candidate-receipt.json').write_text(json.dumps({'source_commit':SHA,'source_dirty':False,
        'version':'0.1.0a20', 'ci':{'repository':'owner/source','event_name':'push','ref':'refs/heads/main',
                                  'run_id':'12345','run_attempt':'1'},
        'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest()}),encoding='utf-8')
    return root

def transport(root,*,public=False,other=False,token_owner='owner',existing=False,wrong_asset=False,wrong_digest=False,
              draft=False, incomplete=False):
    calls=[]
    def handle(request):
        calls.append((request.method,request.url.path))
        path=request.url.path
        release={'id':7,'tag_name':TAG,'prerelease':True,'draft':draft if existing else True,
                 'upload_url':'https://uploads.github.com/repos/owner/private/releases/7/assets{?name,label}'}
        if path=='/user': data={'login':token_owner}
        elif path.endswith('/collaborators'): data=[{'login':'other' if other else 'owner'}]
        elif path.endswith('/releases/7') and request.method=='PATCH':
            assert json.loads(request.content) == {'draft':False}
            data={**release,'draft':False}
        elif path.endswith('/releases/7/assets') and request.method=='GET':
            data=[{'name':p.name,'digest':'sha256:'+('bad' if wrong_asset else hashlib.sha256(p.read_bytes()).hexdigest()),'size':p.stat().st_size}
                  for p in root.iterdir() if not (incomplete and p.suffix=='.txt')] if existing else []
        elif path.endswith('/releases/7/assets'):
            content=request.read();data={'digest':'sha256:'+('bad' if wrong_digest else hashlib.sha256(content).hexdigest()),'size':len(content)}
        elif '/releases/tags/' in path:
            return httpx.Response(200 if existing else 404,json=release if existing else {})
        elif path.endswith('/releases'):
            assert json.loads(request.content)['draft'] is True
            data=release
        elif path=='/repos/owner/private':data={'private':not public,'owner':{'login':'owner','type':'User'}}
        else:raise AssertionError(path)
        return httpx.Response(200,json=data)
    return httpx.MockTransport(handle),calls

@pytest.mark.parametrize('problem',['public','other','token'])
def test_permissions_block_before_writes(tmp_path,problem):
    root=candidate(tmp_path)
    mock,calls=transport(root,public=problem=='public',other=problem=='other',token_owner='stranger' if problem=='token' else 'owner')
    with httpx.Client(transport=mock) as client,pytest.raises(ValueError):
        delivery.deliver(root,client=client,repository='owner/private',owner='owner',source_commit=SHA)
    assert not any(method!='GET' for method,_ in calls)

def test_wrong_source_or_archive_blocks_before_network(tmp_path):
    root=candidate(tmp_path);mock,calls=transport(root)
    with httpx.Client(transport=mock) as client:
        with pytest.raises(ValueError):delivery.deliver(root,client=client,repository='owner/private',owner='owner',source_commit='b'*40)
        (root/'KnowledgeRadar.zip').write_bytes(b'changed')
        with pytest.raises(ValueError):delivery.deliver(root,client=client,repository='owner/private',owner='owner',source_commit=SHA)
    assert not calls

def test_private_uploads_verify_digest_and_access(tmp_path):
    root=candidate(tmp_path);mock,calls=transport(root)
    with httpx.Client(transport=mock) as client:
        result=delivery.deliver(root,client=client,repository='owner/private',owner='owner',source_commit=SHA)
    assert result['public_release'] is False
    assert sum(method=='POST' for method,_ in calls)==4
    assert calls[-1]==('PATCH','/repos/owner/private/releases/7')
    assert result['tag']==TAG

def test_identical_rerun_reuses_assets_without_writing(tmp_path):
    root=candidate(tmp_path);mock,calls=transport(root,existing=True)
    with httpx.Client(transport=mock) as client:
        delivery.deliver(root,client=client,repository='owner/private',owner='owner',source_commit=SHA)
    assert all(method=='GET' for method,_ in calls)


def test_partial_draft_resumes_before_publish_but_published_missing_asset_is_rejected(tmp_path):
    root=candidate(tmp_path)
    mock,calls=transport(root,existing=True,draft=True,incomplete=True)
    with httpx.Client(transport=mock) as client:
        delivery.deliver(root,client=client,repository='owner/private',owner='owner',source_commit=SHA)
    assert sum(method=='POST' for method,_ in calls)==1
    assert calls[-1][0]=='PATCH'
    mock,calls=transport(root,existing=True,incomplete=True)
    with httpx.Client(transport=mock) as client,pytest.raises(ValueError,match='incomplete'):
        delivery.deliver(root,client=client,repository='owner/private',owner='owner',source_commit=SHA)
    assert all(method=='GET' for method,_ in calls)


def test_missing_ci_identity_blocks_before_network(tmp_path):
    root=candidate(tmp_path);p=root/'candidate-receipt.json'
    value=json.loads(p.read_text());value['ci']['run_attempt']='';p.write_text(json.dumps(value))
    mock,calls=transport(root)
    with httpx.Client(transport=mock) as client,pytest.raises(ValueError,match='CI identity'):
        delivery.deliver(root,client=client,repository='owner/private',owner='owner',source_commit=SHA)
    assert not calls

@pytest.mark.parametrize('existing',[False,True])
def test_wrong_remote_digest_never_overwritten(tmp_path,existing):
    root=candidate(tmp_path);mock,calls=transport(root,existing=existing,wrong_asset=existing,wrong_digest=not existing)
    with httpx.Client(transport=mock) as client,pytest.raises(ValueError):
        delivery.deliver(root,client=client,repository='owner/private',owner='owner',source_commit=SHA)
    assert not any(method in {'DELETE','PATCH'} for method,_ in calls)

def test_main_requires_private_configuration(monkeypatch,tmp_path):
    monkeypatch.setenv('GITHUB_EVENT_NAME','push');monkeypatch.setenv('GITHUB_REF','refs/heads/main')
    for key in ('KR_DELIVERY_OWNER','KR_PRIVATE_DELIVERY_REPOSITORY','KR_PRIVATE_DELIVERY_TOKEN'):monkeypatch.delenv(key,raising=False)
    monkeypatch.setattr('sys.argv',['delivery','--candidate',str(tmp_path)])
    with pytest.raises(ValueError,match='not configured'):delivery.main()
