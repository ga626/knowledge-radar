"""main 实验包仅交付本人私有仓库；不创建仓库、不公开发布。"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
from urllib.parse import urlsplit
import httpx


def wait_for_run(read, attempt, *, timeout, pause, record, interval=10):
    end = time.monotonic() + timeout
    previous = None
    while time.monotonic() < end:
        row = read()
        if row.get('run_attempt') != attempt:
            raise ValueError('run attempt changed; reconcile before continuing')
        state = (row.get('status'), row.get('conclusion'))
        if state != previous:
            record({'status': state[0], 'conclusion': state[1], 'attempt': attempt})
            previous = state
        if state[0] == 'completed':
            return row
        pause(max(0, min(interval, end - time.monotonic())))
    raise TimeoutError('workflow observation deadline reached')


def transfer_wrapper(client, url, output, size, sha256, *, deadline=None):
    """Resume only a pinned artifact. No promotion until length and digest match."""
    partial = output.with_suffix(output.suffix + '.part')
    if not re.fullmatch('[a-f0-9]{64}', sha256) or type(size) is not int or size <= 0:
        raise ValueError('missing GitHub artifact size or digest')
    if deadline is None:
        deadline = time.monotonic() + 360

    def verify(path):
        with path.open('rb') as data:
            return path.stat().st_size == size and hashlib.file_digest(data, 'sha256').hexdigest() == sha256

    if output.exists():
        if not verify(output):
            raise ValueError('existing artifact digest mismatch')
        return 'reused'
    offset = partial.stat().st_size if partial.exists() else 0
    if offset > size:
        raise ValueError('partial artifact exceeds declared size')
    if offset < size:
        if time.monotonic() >= deadline:
            raise TimeoutError('artifact transfer deadline reached')
        headers = {'Accept-Encoding': 'identity'}
        if offset:
            headers['Range'] = f'bytes={offset}-'
        with client.stream('GET', url, headers=headers) as response:
            if offset and (response.status_code != 206 or
                           response.headers.get('Content-Range') != f'bytes {offset}-{size-1}/{size}'):
                raise ValueError('artifact range mismatch')
            if not offset and response.status_code != 200:
                response.raise_for_status()
                raise ValueError('unexpected artifact response')
            if response.headers.get('Content-Encoding', 'identity') != 'identity':
                raise ValueError('artifact range cannot use content encoding')
            with partial.open('ab' if offset else 'wb') as stream:
                for chunk in response.iter_raw():
                    if time.monotonic() >= deadline:
                        raise TimeoutError('artifact transfer deadline reached')
                    offset += len(chunk)
                    if offset > size:
                        raise ValueError('artifact exceeds declared size')
                    stream.write(chunk)
        if offset < size:
            raise httpx.ReadError('incomplete artifact stream')
    if not verify(partial):
        raise ValueError('artifact length or digest mismatch')
    partial.rename(output)
    return 'downloaded'


def timeline(folder, stage, *, at=None, **values):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder/'delivery-events.jsonl'
    with path.open('a', encoding='utf-8') as log:
        log.write(json.dumps({'at': at or datetime.now(timezone.utc).isoformat(),
                              'stage': stage, **values})+'\n')
    return path


def github_client(proxy):
    token = subprocess.check_output(['gh', 'auth', 'token', '--hostname', 'github.com'],
                                    text=True, timeout=10, stderr=subprocess.DEVNULL).strip()
    if not token:
        raise ValueError('GitHub credential unavailable')
    return httpx.Client(headers={'Authorization': 'Bearer '+token}, proxy=proxy, trust_env=False, timeout=20)


def github_json(client, url, params=None):
    response = client.get(url, params=params)
    response.raise_for_status()
    return response.json()


def checked_pr_run(run, pr, source):
    if (run.get('event') != 'pull_request' or run.get('head_sha') != source
            or (run.get('path') or '').split('@', 1)[0] != '.github/workflows/ci.yml'
            or not any(p.get('number') == pr for p in run.get('pull_requests', []))):
        raise ValueError('workflow is not bound to this PR and source')
    return run


def failed_jobs(client, base, attempt):
    jobs = github_json(client, f'{base}/attempts/{attempt}/jobs', {'per_page': 100})
    return [{'name': job['name'], 'conclusion': job['conclusion'],
             'failed_steps': [s['name'] for s in job.get('steps', []) if s.get('conclusion') == 'failure']}
            for job in jobs['jobs'] if job['conclusion'] not in ('success', 'skipped')]


def observe_pr(args):
    def record(stage, **value):
        timeline(args.folder, stage, repository=args.repository, pr=args.pr, run_id=args.run,
                 attempt=args.attempt, source_commit=args.source, **value)

    base = f'https://api.github.com/repos/{args.repository}/actions/runs/{args.run}'
    try:
        with github_client(args.proxy) as client:
            run = wait_for_run(lambda: checked_pr_run(github_json(client, base), args.pr, args.source),
                args.attempt, timeout=args.wait_seconds, pause=time.sleep,
                record=lambda value: record('pr_ci', status=value['status'], conclusion=value['conclusion']))
            if run.get('conclusion') != 'success':
                record('pr_ci_failed', jobs=failed_jobs(client, base, args.attempt))
                raise ValueError('PR CI did not pass')
    except Exception as exc:
        record('stopped', error=type(exc).__name__)
        raise
    print(json.dumps({'status': 'PASS', 'pr': args.pr, 'run': args.run, 'attempt': args.attempt,
                      'events': str(args.folder/'delivery-events.jsonl')}))


def read_proof(z, name):
    info = z.getinfo(name)
    if info.file_size > 1024 * 1024:
        raise ValueError('artifact metadata too large')
    return json.loads(z.read(info))


def receive(args):
    """Maintainer-only observer and downloader. Never retries remote jobs or activates."""
    import zipfile

    if not re.fullmatch(r'[a-f0-9]{40}', args.source):
        raise ValueError('an exact merged source SHA is required')
    repo = args.repository
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo):
        raise ValueError('invalid repository')
    args.folder.mkdir(parents=True, exist_ok=True)
    events = args.folder/'delivery-events.jsonl'
    def record(stage, **value):
        timeline(args.folder, stage, repository=repo, pr=args.pr, run_id=args.run,
                 attempt=args.attempt, source_commit=args.source, **value)

    phase = 'private_run'

    def download(client, transfer, artifact, path):
        deadline = time.monotonic() + 360
        digest = artifact.get('digest') or ''
        if not digest.startswith('sha256:') or artifact.get('expired'):
            raise ValueError('artifact digest missing or expired')
        for attempt in range(2):
            try:
                url = ''
                if not path.exists():
                    redirect = client.get(f'https://api.github.com/repos/{repo}/actions/artifacts/{artifact["id"]}/zip')
                    if redirect.status_code != 302:
                        redirect.raise_for_status()
                        raise ValueError('artifact redirect missing')
                    url = redirect.headers['Location']
                    u = urlsplit(url)
                    if (u.scheme != 'https' or u.username or u.password or u.port not in (None, 443)
                            or not (u.hostname or '').endswith(('.blob.core.windows.net','.actions.githubusercontent.com','.githubusercontent.com'))):
                        raise ValueError('unexpected artifact download host')
                result = transfer_wrapper(transfer, url, path, artifact['size_in_bytes'], digest[7:], deadline=deadline)
                record('artifact_transfer', artifact_id=artifact['id'], status=result, bytes=artifact['size_in_bytes'])
                return
            except (httpx.TransportError, TimeoutError) as exc:
                record('artifact_transport_failure', artifact_id=artifact['id'], error=type(exc).__name__)
                if attempt or time.monotonic() >= deadline:
                    raise

    with github_client(args.proxy) as client, httpx.Client(proxy=args.proxy, trust_env=False, timeout=20) as transfer:
        base = f'https://api.github.com/repos/{repo}/actions/runs/{args.run}'
        def get(url, params=None):
            response = client.get(url, params=params)
            response.raise_for_status()
            return response.json()
        try:
            verify_owner_only(client, repo, repo.split('/')[0])
            run = wait_for_run(lambda:get(base), args.attempt, timeout=args.wait_seconds, pause=time.sleep,
                               record=lambda value:record('private_run', status=value['status'], conclusion=value['conclusion']))
            if (run.get('event') != 'workflow_dispatch' or run.get('head_branch') != 'main'
                    or (run.get('path') or '').split('@', 1)[0] != '.github/workflows/candidate.yml'):
                raise ValueError('unexpected private candidate workflow identity')
            if run.get('conclusion') != 'success':
                record('private_run_failed', jobs=failed_jobs(client, base, args.attempt))
                raise ValueError('private workflow did not pass; see delivery events')
            listing = get(f'{base}/artifacts', {'per_page':100})
            if listing['total_count'] != len(listing['artifacts']):
                raise ValueError('artifact listing incomplete')
            def exact(name):
                matches = [item for item in listing['artifacts'] if item['name'] == name]
                if len(matches) != 1:
                    raise ValueError('missing unique artifact')
                return matches[0]
            proof = exact(f'kr-install-proof-{args.run}-{args.attempt}')
            proof_path = args.folder/f'{proof["id"]}.zip'
            phase = 'proof_transfer'
            download(client, transfer, proof, proof_path)
            phase = 'proof_validation'
            with zipfile.ZipFile(proof_path) as z:
                handoff = read_proof(z, 'install-handoff.json')
                consumer = read_proof(z, 'consumer-verification.json')
            archive_sha = handoff['archive_sha256']
            production = int(handoff['production_attempt'])
            producer = exact(f'kr-transfer-{args.run}-{production}')
            business = consumer.get('business', {})
            if (handoff['status'] != 'PASS' or consumer['status'] != 'PASS'
                    or int(handoff['consumer_attempt']) != args.attempt or int(handoff['artifact_id']) != producer['id']
                    or any(x.get('source_commit') != args.source or x.get('archive_sha256') != archive_sha for x in (handoff,consumer))
                    or business.get('status') != 'PASS'
                    or not all(business.get(k) is True for k in (
                        'locked_runtime','packaged_modules_only','execution_owner_ready','mcp_fixed_evidence_readback',
                        'local_and_vault_delivery','normal_shutdown'))):
                raise ValueError('private consumer proof mismatch')
            wrapper = args.folder/f'{producer["id"]}.zip'
            phase = 'candidate_transfer'
            download(client, transfer, producer, wrapper)
            phase = 'candidate_validation'
            with zipfile.ZipFile(wrapper) as z:
                receipt = read_proof(z, 'candidate-receipt.json')
                with z.open('KnowledgeRadar.zip') as payload:
                    actual = hashlib.file_digest(payload, 'sha256').hexdigest()
            identity = receipt.get('ci', {})
            if (receipt.get('source_commit') != args.source or receipt.get('source_dirty') is not False
                    or identity.get('repository') != repo or str(identity.get('run_id')) != str(args.run)
                    or int(identity.get('run_attempt', 0)) != production
                    or identity.get('event_name') != 'workflow_dispatch' or identity.get('ref') != 'refs/heads/main'
                    or receipt.get('archive_sha256') != archive_sha or actual != archive_sha):
                raise ValueError('private candidate identity mismatch')
            record('candidate_verified', archive_sha256=archive_sha, artifact_id=producer['id'],
                   proof_id=proof['id'], production_attempt=production)
            print(json.dumps({'status':'PASS', 'wrapper':str(wrapper), 'archive_sha256':archive_sha,
                              'artifact_id':producer['id'], 'events':str(events)}))
        except Exception as exc:
            record('stopped', phase=phase, error=type(exc).__name__,
                   http_status=getattr(getattr(exc,'response',None),'status_code',None))
            raise


def verify_owner_only(client, repository, owner):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("private delivery repository is not configured")
    identity = client.get("https://api.github.com/user")
    identity.raise_for_status()
    if identity.json().get("login", "").lower() != owner.lower():
        raise ValueError("private delivery token does not belong to the owner")
    response = client.get(f"https://api.github.com/repos/{repository}")
    response.raise_for_status()
    repo = response.json()
    if repo.get("private") is not True or repo.get("owner", {}).get("type") != "User" or repo["owner"].get("login", "").lower() != owner.lower():
        raise ValueError("experimental packages require the user's personal private repository")
    for page in range(1, 101):
        response = client.get(f"https://api.github.com/repos/{repository}/collaborators", params={"per_page": 100, "page": page})
        response.raise_for_status()
        rows = response.json()
        if not isinstance(rows, list) or any(row.get("login", "").lower() != owner.lower() for row in rows):
            raise ValueError("private delivery repository grants access to another user")
        if len(rows) < 100:
            return repo
    raise ValueError("cannot verify complete private access list")


def deliver(candidate, *, client, repository, owner, source_commit):
    receipt_path = candidate / "candidate-receipt.json"
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    archive = candidate / "KnowledgeRadar.zip"
    if not re.fullmatch(r"[0-9a-f]{40}", source_commit) or receipt.get("source_commit") != source_commit or receipt.get("source_dirty") is not False:
        raise ValueError("candidate source identity mismatch")
    if hashlib.sha256(archive.read_bytes()).hexdigest() != receipt.get("archive_sha256"):
        raise ValueError("candidate archive identity mismatch")
    ci = receipt.get('ci', {})
    version = receipt.get('version', '')
    if (not re.fullmatch(r'[0-9][0-9A-Za-z.+-]{0,99}', version)
            or ci.get('event_name') != 'push' or ci.get('ref') != 'refs/heads/main'
            or not re.fullmatch(r'[1-9][0-9]*', str(ci.get('run_id', '')))
            or not re.fullmatch(r'[1-9][0-9]*', str(ci.get('run_attempt', '')))
            or not re.fullmatch(re.escape(owner) + r'/[A-Za-z0-9_.-]+', ci.get('repository', ''), re.I)):
        raise ValueError('candidate main CI identity missing')
    tag = f"internal-v{version}-r{ci['run_id']}.{ci['run_attempt']}"
    checksum = candidate / f'KnowledgeRadar-{version}-SHA256SUMS.txt'
    contents = ''.join(hashlib.sha256(p.read_bytes()).hexdigest() + '  ' + p.name + '\n'
                       for p in (archive, receipt_path))
    if checksum.exists() and checksum.read_text(encoding='utf-8') != contents:
        raise ValueError('candidate checksum identity mismatch')
    if not checksum.exists():
        checksum.write_text(contents, encoding='utf-8', newline='\n')
    verify_owner_only(client, repository, owner)
    response = client.get(f"https://api.github.com/repos/{repository}/releases/tags/{tag}")
    if response.status_code == 404:
        response = client.post(f"https://api.github.com/repos/{repository}/releases", json={
            'tag_name': tag, 'target_commitish': 'main',
            'name': f"内部试用 v{version} · 构建 r{ci['run_id']}.{ci['run_attempt']}",
            'prerelease': True, 'draft': True,
            'body': f"仅本人试用；不代表允许公开发布。\n源码：{source_commit}\nZIP SHA-256：{receipt['archive_sha256']}\n"
                    f"CI：https://github.com/{ci['repository']}/actions/runs/{ci['run_id']} (attempt {ci['run_attempt']})"})
    response.raise_for_status()
    release = response.json()
    if release.get("tag_name") != tag or release.get("prerelease") is not True or type(release.get('draft')) is not bool:
        raise ValueError("existing experimental release identity mismatch")
    release_id = release.get("id")
    if type(release_id) is not int or release_id <= 0:
        raise ValueError("invalid experimental release id")
    upload = str(release.get("upload_url", "")).split("{", 1)[0]
    parsed = urlsplit(upload)
    if parsed.scheme != "https" or parsed.hostname != "uploads.github.com" or parsed.path != f"/repos/{repository}/releases/{release_id}/assets" or parsed.query or parsed.fragment or parsed.username:
        raise ValueError("unexpected GitHub upload host")
    # 上传前再次核权限；不回退为公开Actions artifact或公开prerelease。
    verify_owner_only(client, repository, owner)
    assets = []
    for page in range(1, 101):
        response = client.get(f"https://api.github.com/repos/{repository}/releases/{release_id}/assets", params={"per_page":100,"page":page})
        response.raise_for_status()
        rows = response.json()
        if not isinstance(rows,list):
            raise ValueError("invalid experimental assets")
        assets.extend(rows)
        if len(rows) < 100:
            break
    else:
        raise ValueError("cannot verify complete asset list")
    for path in (archive, receipt_path, checksum):
        expected = "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
        existing = [asset for asset in assets if asset.get("name") == path.name]
        if existing:
            if len(existing) != 1 or existing[0].get("digest") != expected or existing[0].get("size") != path.stat().st_size:
                raise ValueError("existing experimental asset identity mismatch")
            continue
        if not release['draft']:
            raise ValueError('published internal release is incomplete; will not append or overwrite assets')
        with path.open("rb") as stream:
            response = client.post(upload, params={"name": path.name}, content=stream,
                headers={"Content-Type": "application/zip" if path.suffix == ".zip" else "application/json" if path.suffix == '.json' else 'text/plain'})
        response.raise_for_status()
        uploaded = response.json()
        if uploaded.get("digest") != expected or uploaded.get("size") != path.stat().st_size:
            raise ValueError("uploaded experimental asset identity mismatch")
    verify_owner_only(client, repository, owner)
    if release['draft']:
        response = client.patch(f'https://api.github.com/repos/{repository}/releases/{release_id}', json={'draft': False})
        response.raise_for_status()
        published = response.json()
        if published.get('draft') is not False or published.get('tag_name') != tag or published.get('prerelease') is not True:
            raise ValueError('internal release publish identity mismatch')
    return {"status": "private_experiment_delivered", "source_commit": source_commit,
            "archive_sha256": receipt["archive_sha256"], "repository": repository, "public_release": False,
            'tag': tag, 'version': version, 'ci': ci}


def main():
    import time
    from datetime import datetime, timezone
    started_at, clock = datetime.now(timezone.utc).isoformat(), time.monotonic()
    parser = argparse.ArgumentParser()
    import sys
    if sys.argv[1:2] and sys.argv[1] in ('receive', 'observe-pr', 'record'):
        command = sys.argv[1]
        parser.add_argument('command', choices=[command])
        parser.add_argument('--source', required=True)
        parser.add_argument('--folder', type=Path, required=True)
        parser.add_argument('--pr', type=int, required=command == 'observe-pr')
        if command == 'record':
            parser.add_argument('--stage', required=True, choices=(
                'authorized','preflight','rework','merge','user_wait_start','user_wait_end',
                'activation','native','rollback','finished','stopped'))
            parser.add_argument('--at', required=True, help='ISO-8601 timestamp with timezone')
            parser.add_argument('--status', required=True,
                                choices=('started','passed','failed','blocked','pending','not_required'))
            parser.add_argument('--previous-source')
            parser.add_argument('--evidence', type=Path)
        else:
            parser.add_argument('--repository', required=command == 'observe-pr',
                                default='ga626/knowledge-radar-internal-builds')
            parser.add_argument('--run', type=int, required=True)
            parser.add_argument('--attempt', type=int, required=True)
            parser.add_argument('--proxy', default=os.environ.get('HTTPS_PROXY'),
                                help='approved HTTPS proxy; defaults to HTTPS_PROXY for this process')
            parser.add_argument('--wait-seconds', type=int, choices=range(1,3601), metavar='1..3600', default=600)
        local = parser.parse_args()
        if (not re.fullmatch('[a-f0-9]{40}', local.source)
                or (local.pr is not None and local.pr <= 0)):
            parser.error('an exact source SHA and positive PR number (if supplied) are required')
        if command == 'record':
            if datetime.fromisoformat(local.at).utcoffset() is None:
                parser.error('timestamp must include a timezone')
            if local.previous_source and not re.fullmatch('[a-f0-9]{40}', local.previous_source):
                parser.error('invalid previous source SHA')
            evidence_sha = None
            if local.evidence:
                with local.evidence.open('rb') as f:
                    evidence_sha = hashlib.file_digest(f, 'sha256').hexdigest()
            if local.status == 'passed' and not evidence_sha:
                parser.error('passed requires an evidence file; recording does not validate that file')
            print(timeline(local.folder, local.stage, at=local.at, pr=local.pr,
                           source_commit=local.source, previous_source_commit=local.previous_source,
                           status=local.status, evidence_sha256=evidence_sha))
        else:
            if not re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]*/[A-Za-z0-9_-][A-Za-z0-9_.-]*', local.repository):
                parser.error('invalid GitHub repository')
            if min(local.run, local.attempt) < 1 or not local.proxy:
                parser.error('positive run and attempt plus the approved GitHub proxy are required')
            (receive if command == 'receive' else observe_pr)(local)
        return
    parser.add_argument("--candidate", type=Path, required=True)
    args = parser.parse_args()
    if os.environ.get("GITHUB_EVENT_NAME") != "push" or os.environ.get("GITHUB_REF") != "refs/heads/main":
        raise ValueError("only main push can deliver an experimental package")
    owner = os.environ.get("KR_DELIVERY_OWNER", "")
    repository = os.environ.get("KR_PRIVATE_DELIVERY_REPOSITORY", "")
    token = os.environ.get("KR_PRIVATE_DELIVERY_TOKEN", "")
    if not owner or not repository or not token:
        raise ValueError("owner-only private delivery is not configured; package not distributed")
    receipt = json.loads((args.candidate/'candidate-receipt.json').read_text(encoding='utf-8'))
    for key, variable in [('repository', 'GITHUB_REPOSITORY'), ('run_id', 'GITHUB_RUN_ID'), ('run_attempt', 'GITHUB_RUN_ATTEMPT')]:
        if receipt.get('ci', {}).get(key) != os.environ.get(variable):
            raise ValueError('candidate CI identity differs from delivery workflow')
    with httpx.Client(headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28"}, follow_redirects=False, timeout=120) as client:
        result = deliver(args.candidate, client=client, repository=repository, owner=owner, source_commit=os.environ.get("GITHUB_SHA", ""))
    result['timing'] = {'started_at':started_at, 'finished_at':datetime.now(timezone.utc).isoformat(), 'elapsed_s':time.monotonic()-clock}
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, httpx.HTTPError, KeyError, subprocess.SubprocessError) as exc:
        # 不把含认证请求头的异常对象、响应正文打印到公开CI日志。
        raise SystemExit("private delivery blocked: " + type(exc).__name__)
