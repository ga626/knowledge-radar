import pytest
from kr_core.evidence_assets import EvidenceAssets
from runtime.knowledge import read, Inspect, Search, Fetch
from routing.router import _heat_score


def test_omissions_and_scoped_fixed_revision(tmp_path):
    assets=EvidenceAssets(tmp_path/'assets')
    body='# 范围\r\n'+'\n'.join(['松针😀'+'a'*900]*8)+'\n## 更正\n但不含实习生'
    old,new=[assets.put('https://example.org/x',t)['version_id'] for t in [body,body+'。']]
    assets.reference_many([old,new],'q',task_id='q',project_id='p')
    result=read(Search(action='search',query='松针',project_id='p'),assets)
    assert not result['truncated'] and result['items'][0]['reading']['omitted_occurrences']>=5
    args=dict(action='inspect',task_id='q',version_id=new,limit=3)
    first=read(Inspect(**args,query='松针',compare_to=old),assets)
    assert first['count']==8 and first['next_offset']==3
    assert first['comparison']['current_range']==[len(body),len(body)+1]
    page=read(Inspect(**args,query='松针',offset=first['next_offset']),assets)
    assert page['items'][0]['match'][0]>first['items'][-1]['match'][0]
    assert '不含实习生' in read(Inspect(**args),assets)['items'][-1]['text']
    with pytest.raises(ValueError,match='not_in_scope'):
        read(Fetch(action='fetch',version_id=new,project_id='b'),assets)
    with pytest.raises(ValueError,match='not_in_scope'):
        read(Inspect(**args,project_id='b'),assets)


def test_zero_is_not_missing_or_secondary():
    score,stats=_heat_score({'play':0,'stats':{'view':1000000},'like':0})
    assert score==0 and stats['view']==0 and stats['like']==0 and stats['reply'] is None


def test_frozen_finite_roster_keeps_ambiguous_and_unavailable_in_denominator():
    from runtime.knowledge import Cohort
    args=dict(action='cohort',ids=['a','b','c','d','e','f'],duplicates={'f':'e'},
              labels={'a':'yes','b':'no','c':'ambiguous','d':'unreadable'},limit=2)
    result=read(Cohort(**args))
    assert result['denominator']==5 and result['yes_count_bounds']==[1,4] and result['unknown']==3
    page=read(Cohort(**args,offset=result['next_offset'],roster_sha256=result['roster_sha256']))
    assert page['items']==[dict(object_id='e',state='unreviewed')]
    with pytest.raises(ValueError,match='roster_changed'):
        read(Cohort(**{**args,'ids':[*args['ids'],'g']},roster_sha256=result['roster_sha256']))
    with pytest.raises(ValueError,match='invalid_duplicate'):
        read(Cohort(**{**args,'duplicates':{'e':'f','f':'e'}}))


def test_labeling_between_pages_never_skips_unknowns():
    from runtime.knowledge import Cohort,read
    args=dict(action='cohort',ids=list('abcde'),duplicates={'c':'a'},limit=2)
    first=read(Cohort(**args))
    second=read(Cohort(**args,labels={'a':'yes','b':'no'},roster_sha256=first['roster_sha256'],offset=first['next_offset']))
    assert [x['object_id'] for x in second['items']]==['d','e']
    assert second['yes_count_bounds']==[1,3]

def test_excerpt_misses_revision_exception_but_scoped_read_recovers_exact_body(tmp_path):
    assets=EvidenceAssets(tmp_path/'assets')
    lead='通勤补贴面向全员。\r\n'+('交通说明😀。\r\n'*700)
    tail=('示例。\r\n'*900)+'通勤补贴每月发放。'
    exception='但本期不含实习生。'
    body=lead+exception+tail
    old,new=[assets.put('https://example.org/benefits',t)['version_id'] for t in [lead+tail,body]]
    assets.reference_many([old,new],'policy',task_id='policy',project_id='work')
    hits=read(Search(action='search',query='通勤补贴',task_id='policy'),assets)['items']
    hit=next(x for x in hits if x['asset']['version_id']==new)
    assert '实习生' not in hit['excerpt'] and '实习生' not in str(hit['passages'])
    check=read(Inspect(action='inspect',task_id='policy',version_id=new,compare_to=old),assets)
    assert any(exception in item['text'] for item in check['items'])
    assert check['comparison']['current_range']==[len(lead),len(lead)+len(exception)]
    start=0;parts=[]
    while start is not None:
        page=read(Fetch(action='fetch',task_id='policy',version_id=new,start=start,max_chars=2000),assets)
        parts.append(page['text'])
        assert page['next_start'] is None or page['next_start']==start+len(page['text'])>start
        start=page['next_start']
    assert len(parts)>3 and ''.join(parts)==body


def test_project_recall_uses_other_queries_after_restart_and_never_global(tmp_path):
    from runtime.knowledge import prior_candidates
    root=tmp_path/'assets'
    assets=EvidenceAssets(root)
    for project in ('other','mine'):
        v=assets.put('https://example.org/'+project,'松针工资\n仅限正式员工\n更正：不含奖金')
        assets.reference_many([v['version_id']],project,task_id=project,project_id=project)
    reopened=EvidenceAssets(root,read_only=True)
    queries=[dict(query=q) for q in ['待遇','松针工资','松针工资','奖金']]
    assert prior_candidates('',queries,assets=reopened)['status']=='unbound'
    page=prior_candidates('mine',queries,assets=reopened)
    assert page['searched_count']==3 and len(page['versions'])==1
    ref=page['versions'][0]
    assert ref['matched_queries']==[1,2] and ref['version_id']==v['version_id']
    assert read(Inspect(**ref['inspect']),reopened)['count']>=2
    part=read(Fetch(action='fetch',project_id='mine',version_id=v['version_id'],line_start=2,line_end=2),reopened)
    assert not part['truncated'] and not part['reading']['entire_version_returned']
    assert part['reading']['omitted_before'] and part['reading']['omitted_after']
    assert prior_candidates('mine',queries+[dict(query=str(i)) for i in range(9)],assets=reopened)['skipped_count']==4


def test_distinct_media_positions_not_distinct_works(tmp_path):
    assets=EvidenceAssets(tmp_path/'assets')
    def load(key):
        v=assets.put('https://example.org/post','见下文',metadata={'catalog_object_key':key})
        return read(Fetch(action='fetch',version_id=v['version_id']),assets)['origin']
    a,b=load('frame:1'),load('subtitle:5')
    assert a['source_id']!=b['source_id'] and a['work_key']==b['work_key']
    assert a['independence']=='not_established'


def test_notebook_counts_sibling_frames_and_copies_without_claiming_independence(tmp_path,monkeypatch):
    from runtime.research_index import ResearchIndex, ResearchWrite
    from runtime.research_ledger import open_task
    monkeypatch.setenv('KR_STATE_DIR',str(tmp_path))
    index=ResearchIndex(); assets=EvidenceAssets(tmp_path/'assets')
    task=open_task(objective='核对作者更正',budget='fast',considered=[])['research_task_id']
    index.annotate(ResearchWrite(action='question',task_id=task,question_id='q',text='这是三份独立证据吗'))
    refs=[]
    for key,url in [('frame:1','post'),('caption:1','post'),('copy','repost')]:
        v=assets.put('https://example.org/'+url,'这是同一段更正',metadata={'catalog_object_key':key})
        assets.reference_many([v['version_id']],task,task_id=task)
        refs.append(dict(version_id=v['version_id'],start=0,end=6))
    index.annotate(ResearchWrite(action='assessment',task_id=task,question_id='q',claim_id='c',
                   relation='supports_with_limits',evidence_refs=refs,basis='同一段',applicability='样本'),assets=assets)
    card=index.read(task,view='notebook',assets=assets)['items'][0]['citation_scope']
    assert card['scoped_versions']==3 and card['distinct_work_urls']==2
    assert card['repeated_text_versions']==2 and card['independent_sources'] is None


def test_question_subject_is_a_scoped_hint_not_a_resolved_identity(tmp_path):
    from runtime.knowledge import prior_candidates
    assets=EvidenceAssets(tmp_path/'assets')
    versions=[]
    for project,body in [('other','天穹旧记录'),('mine','天穹旧记录'),('mine','天穹同名产品')]:
        v=assets.put('https://example.org/'+str(len(versions)),body)['version_id']
        assets.reference_many([v],project,task_id=project,project_id=project)
        versions.append(v)
    def ask(q):return prior_candidates('mine',[dict(query=q)],assets=assets)
    for q in ('天穹现在还能用吗？','请问“天穹”有调整吗？','天穹订阅费用后来变了吗？'):
        page=ask(q)
        assert page['queries']==[q,'天穹'] and page['query_checks'][0]['candidates']==0
        assert {v['version_id'] for v in page['versions']}==set(versions[1:])
        assert all(v['requires_identity_check'] and v['matched_queries']==[1] for v in page['versions'])
    for q in ('它现在还能用吗','这个作者的后续呢','天穹旧记录'):
        assert ask(q)['searched_count']==1
    assert ask('它现在还能用吗')['next_action']=='supply_subject_or_clarify_scope'
    assert ask('天穹旧记录')['versions'][0]['version_id']==versions[1]


def test_subject_recall_keeps_conflicting_candidates_and_limits_scope(tmp_path):
    from runtime.knowledge import prior_candidates
    assets = EvidenceAssets(tmp_path/'evidence')
    for i, (title, project) in enumerate([('北斗航海服务', 'a'), ('北斗同名游戏', 'a'), ('北斗航海服务公告', 'b')]):
        ref = assets.put('https://example.org/'+str(i),title+'，仅限首月。',title=title)
        assets.reference_many([ref['version_id']],project,project_id=project,task_id='t')
    page = prior_candidates('a',[dict(query='上回北斗那个航海服务从哪天起扣钱？')],assets=assets)
    assert [x['title'] for x in page['versions']] == ['北斗航海服务', '北斗同名游戏']
    assert all(x['requires_identity_check'] and x['inspect']['project_id']=='a' for x in page['versions'])
    assert not prior_candidates('c',[dict(query='北斗航海服务')],assets=assets)['versions']


def test_weak_recall_paginates_without_broadening_exact_terms_or_project(tmp_path):
    assets = EvidenceAssets(tmp_path/'evidence')
    for i, project in enumerate(['a','b','a']):
        ref = assets.put('https://example.org/'+str(i),'保留域名专供文档示例',title='保留域名'+str(i))
        assets.reference_many([ref['version_id']],project,project_id=project,task_id='t')
    def query(**kw):
        return read(Search(action='search',query='示例域名',project_id='a',limit=1,**kw), assets)
    assert not query(match='phrase')['items'] and not query(task_id='other')['items']
    first = query()
    assert first['truncated'] and 'verify_identity' in first['items'][0]['match_reason']
    last = query(cursor=first['next_cursor'])
    assert not last['truncated'] and {p['items'][0]['asset']['title'] for p in [first,last]} == {'保留域名0','保留域名2'}
