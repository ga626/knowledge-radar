from pathlib import Path

import pytest


def test_new_install_and_explicit_disable(monkeypatch, tmp_path):
    from runtime.search_configuration import current_configuration, CONFIG_KEYS
    for key in CONFIG_KEYS:
        monkeypatch.delenv(key, raising=False)
    for template in ('.env.example','config/package.env.example','config/runtime.env.example'):
        config=current_configuration(path=Path(template))
        assert config.allowed('ddgs') and config.values['DDGS_BACKENDS']=='yahoo'
    old = tmp_path / 'old.env'
    old.write_text('KR_WEB_SEARCH_PROVIDERS=anysearch,tavily', encoding='utf8')
    assert not current_configuration(path=old).allowed('ddgs')


def test_wechat_unknown_or_duplicate_does_not_exhaust_search(tmp_path, monkeypatch):
    from use_cases.wechat_search import execute
    from kr_core.search_cache import SearchCache
    monkeypatch.setenv('KR_RUNTIME_ENV_PATH', str(tmp_path/'test.env'))
    calls = []
    def fetch(request, **kwargs):
        calls.append(request)
        return {'status':'ok','items':[{'url':'https://mp.weixin.qq.com/s/'+str(len(calls)),
                'title':'' if len(calls)==1 else '杭州博物馆 开放时间'}]}
    r = execute('杭州博物馆', cache=SearchCache(), record_evidence=lambda *a: None,
                limit=1, source='web', web_execute=fetch)
    assert r['items'][0]['title'].startswith('杭州博物馆') and len(r['acquired_items'])==2


def test_decided_visual_task_does_not_require_scoring_model(monkeypatch):
    import video_processor as vp
    monkeypatch.setattr(vp, '_score_density', lambda **kw: pytest.fail('extra scoring model'))
    monkeypatch.setattr(vp, 'deep_analyze_video', lambda *a: {'analysis_time_s':0,'core_summary':'seen'})
    result = vp.VideoProcessor().process(vp.VideoInfo(title='Demo', transcript='test'),force_deep=True)
    assert result.deep_analysis['core_summary']=='seen' and result.score is None
    assert result.decision=='FULL_ANALYSIS'


def test_video_frames_are_real_files_and_not_model_results(tmp_path, monkeypatch):
    import hashlib
    import av
    from PIL import Image
    from use_cases import content_detail
    from detail_strategies.video import enhance_video_detail
    from runtime.media_decode import sample_frames
    monkeypatch.setenv('KR_MEDIA_CACHE_DIR', str(tmp_path/'cache'))
    movie = tmp_path/'sample.mp4'
    with av.open(str(movie), 'w') as container:
        video = container.add_stream('mpeg4', rate=10)
        video.width, video.height, video.pix_fmt = 160, 120, 'yuv420p'
        for color in ['white']*10 + ['red']*10 + ['blue']*10:
            frame = av.VideoFrame.from_image(Image.new('RGB',(160,120),color))
            container.mux(video.encode(frame))
        container.mux(video.encode())
    frames = sample_frames(movie, max_frames=3)
    assert len(frames)==3 and frames[1]['pts_s']==pytest.approx(1,abs=.2)
    requests = []
    def submit(request, **kw):
        requests.append(request)
        return {'task_id':'test'},{'status':'running'}
    monkeypatch.setattr(content_detail,'submit_detail_task',submit)
    content_detail.request_content_detail('https://www.bilibili.com/video/BV1GJ411x7h7',
        infer_platform=lambda _: 'B站', execute_sync=lambda _:pytest.fail('expected task'),
        media={'visual_output':'frames','frame_times_s':[0.2,0.5,2.1]})
    request = requests[0]
    assert not request.options['include_ocr'] and not request.options['include_transcript']
    monkeypatch.setattr('runtime.video_analysis.analyze_video_evidence',lambda *a,**k:pytest.fail('unrequested cloud model'))
    monkeypatch.setattr('runtime.media_acquisition.acquire_media_ref',lambda ref:{'path':str(movie),'download_s':0,
                        'sha256':hashlib.sha256(movie.read_bytes()).hexdigest()})
    data = enhance_video_detail(request, {'title':'demo','content':'demo','media_manifest':[
        {'type':'video','url':request.url}]}).data
    assert data['status']=='completed'
    refs = data['media_execution']['host_frames']
    assert 'frames' not in data['media_execution'] and 'deep_analysis' not in data
    assert [row['pts_s'] for row in refs] == pytest.approx([.2,.5,2.1], abs=.05)
    for row in refs:
        path = Path(row['path'])
        assert path.is_relative_to(tmp_path) and hashlib.sha256(path.read_bytes()).hexdigest()==row['sha256']
        with Image.open(path) as img:
            img.verify()
    from kr_core.evidence_coverage import content_coverage
    assert 'frames' not in content_coverage(data,request.options)['required_gaps']
    refs.pop()
    assert 'frames' in content_coverage(data,request.options)['required_gaps']


def test_only_public_note_and_job_links_recorded(monkeypatch):
    from runtime import composition
    from runtime.research_index import identity
    from use_cases import web_search
    note = 'abcdef0123456789abcde123'
    a = 'https://www.xiaohongshu.com/discovery/item/'+note+'?xsec_token=private'
    b = 'https://www.xiaohongshu.com/explore/'+note
    assert identity({'url':a})==identity({'url':b})
    records = []
    monkeypatch.setattr(composition,'_record_search_evidence',lambda p,q,r:records.append(r))
    monkeypatch.setattr(composition,'_cached_search',lambda *a,**kw:pytest.fail('site opened'))
    monkeypatch.setattr(composition,'_with_recruitment_runtime_guards',lambda *a:pytest.fail('browser path'))
    urls = [b,a,'https://www.xiaohongshu.com/explore','https://example.com/'+note,
            'https://www.liepin.com/job/12345.shtml','https://maimai.cn/community/feed-detail/1234',
            'https://www.zhipin.com/job_detail/abc.html','https://maimai.cn/','https://liepin.com.evil/job/1.shtml']
    monkeypatch.setattr(web_search,'execute',lambda *a,**k:{'metadata':{'acquired_items':[{'url':u} for u in urls]}})
    result = composition.search_xiaohongshu('demo',search_type='public_index')
    assert [x['url'] for x in result['items']]==[b]
    for platform in ['liepin','maimai','boss']:
        result = composition.search_recruitment(platform,'demo',public_only=True)
        assert len(result['items'])==1 and not result['items'][0]['salary_claim_allowed']
    assert result['status']=='ok'
    assert len(records)==4 and all(len(r['metadata']['acquired_items'])==1 for r in records)


def test_job_history_tracks_only_readable_observations(tmp_path):
    from runtime.research_index import ResearchIndex
    import json
    index=ResearchIndex(tmp_path)
    for ix,salary in enumerate(['10-15K','','12-18K']):
        index.candidates('task',[{'url':'https://www.zhipin.com/job_detail/abc.html?track='+str(ix),
            'salary':salary,'salary_status':'readable_list','salary_claim_allowed':bool(salary)}],
            'career_recruitment_ecology',str(ix),aliases={})
    with index.connection() as conn:
        rows=conn.execute("select value from current where kind='candidate'").fetchall()
    assert len(rows)==1
    change=json.loads(rows[0][0])['last_job_change']
    assert change['before']['salary']=='10-15K' and change['after']['salary']=='12-18K'


def test_academic_oa_versions_sources_permissions():
    from academic_providers.models import AcademicWork
    from academic_providers.service import _dedupe
    def work(provider,style,version='published',allowed=True):
        url='https://example.org/'+provider
        return AcademicWork('Study',url,doi='10.1234/abc',version=version,source_database=provider,
              raw={'download_allowed':allowed,'full_text_urls':[{'url':url,'documentStyle':style,'availabilityCode':'OA'}]})
    one,two=_dedupe([work('a','pdf'),work('b','xml'),work('c','html','preprint')])
    assert [x['provider_id'] for x in one.raw['full_text_urls']]==['b','a'] and two.version=='preprint'
    assert _dedupe([work('a','html'),work('b','pdf',allowed=False)])[0].raw['download_allowed'] is False


def test_discovery_submission_failure_is_local(monkeypatch):
    from runtime import composition, research_index, task_service
    from types import SimpleNamespace
    def submit(name,payload,**kw):
        if payload['family']['source_ecology']=='generic_web_ecology':
            raise RuntimeError('fixture')
        return {'status':'queued','task_id':'ok'}
    monkeypatch.setattr(research_index,'ResearchIndex',lambda:SimpleNamespace(query=lambda *a,**k:None))
    monkeypatch.setattr(task_service,'TaskService',lambda:SimpleNamespace(submit=submit))
    plan={'selected_source_ecologies':['generic_web_ecology','bilibili_video_ecology'],
          'query_families':[{'family_id':'q','source_ecology':'*','query':'demo'}]}
    assert [r['status'] for r in composition._research_first_wave(plan,2,'id')]==['failed','queued']


def test_public_to_site_receipt_retains_note_association(tmp_path, monkeypatch):
    from runtime.research_ledger import open_task,submit_tool_result
    from kr_core.evidence_assets import EvidenceAssets
    monkeypatch.setenv('KR_STATE_DIR',str(tmp_path))
    tid=open_task(objective='sample',budget='balanced',considered=[])['research_task_id']
    note='abcdef0123456789abcd1234'
    url='https://www.xiaohongshu.com/explore/'+note
    signed='https://www.xiaohongshu.com/discovery/item/'+note+'?xsec_token=fixture'
    a=submit_tool_result(task_id=tid,trace_id='discovery',tool='kr_web_search',status='ok',result={'items':[{'url':url}]})
    assert a['status']=='recorded'
    ref=EvidenceAssets().put(url,'sample body',title='sample')
    b=submit_tool_result(task_id=tid,trace_id='detail',tool='get_content_detail',status='ok',result={
        'platform':'小红书','url':signed,'evidence_assets':[ref]})
    assert b['candidate_association']['status']=='recorded' and 'xsec_token' not in str(b)


def test_header_preserves_source_specific_scope():
    from runtime.research_archive import asset_header
    import json
    def render(kind,**meta):
        return asset_header({'kind':kind,'metadata':json.dumps(meta),'source_url':'https://example.org/test'})
    assert 'DOI：10.1234/a' in render('document_text',source_platform='academic',provenance={'doi':'10.1234/a'})
    assert '分P数：3' in render('transcript',part_count=3)
    assert '部分或未核实' in render('comments')


def test_failed_second_wechat_query_preserves_first(tmp_path,monkeypatch):
    from use_cases.wechat_search import execute
    from kr_core.search_cache import SearchCache
    monkeypatch.setenv('KR_RUNTIME_ENV_PATH',str(tmp_path/'env'))
    def fetch(request,**kwargs):
        if 'qq.com/s' in request.query:
            return {'items':[{'url':'https://mp.weixin.qq.com/s/first','title':'museum hours'}]}
        raise ValueError('bad format')
    r=execute('museum',cache=SearchCache(),limit=3,source='web',web_execute=fetch,record_evidence=lambda *a:None)
    assert r['status']=='partial' and r['items'][0]['title']=='museum hours'


def test_keyless_video_search_and_metadata_independence(monkeypatch):
    from collectors.platform import youtube
    from kr_core.models import DetailRequest
    monkeypatch.setattr(youtube,'youtube_api_key',lambda:'')
    monkeypatch.setattr(youtube,'public_search',lambda keyword,limit:{'items':[keyword]})
    assert youtube.search_youtube('demo')['items']==['demo']
    assert youtube.search_youtube('demo',page_token='cursor')['error']['type']=='not_configured'
    detail=youtube.collect_video_detail(DetailRequest(url='https://www.youtube.com/watch?v=abcdefghijk',
                                   options={'media':{'visual_output':'frames'}}))
    assert not detail.get('error') and detail['metadata_error']['type']=='not_configured' and detail['media_manifest']


def test_danmaku_uses_exact_part_and_skips_untrusted_identifiers(monkeypatch):
    import httpx
    from contextlib import contextmanager
    from collectors.platform import bilibili as b
    monkeypatch.setattr(b,'get_bilibili_info',lambda _: {'title':'sample','parts':[{'page':2,'cid':555}]})
    @contextmanager
    def feed(method,url,**kw):
        assert url=='https://comment.bilibili.com/555.xml'
        yield httpx.Response(200,request=httpx.Request(method,url),content=b'<i><d p="1,private">a</d><d p="4.5,private">b</d></i>')
    monkeypatch.setattr(b.httpx,'stream',feed)
    r=b.discover_feed('danmaku','https://www.bilibili.com/video/BV1GJ411x7h7?p=2',3,start_s=3)
    assert r['total']==1 and r['items'][0]['pts_s']==4.5 and 'private' not in str(r)
    assert b.discover_feed('danmaku','https://example.org/video/BV1GJ411x7h7',3)['status']=='failed'


def test_explicit_public_candidate_only_one_research_receipt(monkeypatch,tmp_path):
    from runtime import composition,research_ledger
    monkeypatch.setenv('KR_STATE_DIR',str(tmp_path))
    tid=research_ledger.open_task(objective='fixture',budget='balanced',considered=[])['research_task_id']
    monkeypatch.setattr('use_cases.web_search.execute',lambda *a,**kw:{'items':[{'url':'https://www.liepin.com/job/1234.shtml'}]})
    monkeypatch.setattr(composition,'_record_search_evidence',lambda *a:None)
    r=composition.search_recruitment(platform='liepin',keyword='demo',public_only=True,research_task_id=tid)
    assert r['research_receipt']['candidate_association']['count']==1
    ledger=research_ledger._read(tid)
    assert len(ledger['tool_receipts'])==1 and ledger['candidate_pool'][0]['seen_count']==1
