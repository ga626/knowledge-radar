"""Public catalog adapters. Object identity and terminal markers belong to each site."""
from html import unescape
import re
from urllib.parse import quote, urlencode, urlsplit
from bs4 import BeautifulSoup


def require(value, pattern=r'[1-9][0-9]{0,17}'):
    if not re.fullmatch(pattern, value):
        raise ValueError('invalid_catalog_identifier')
    return value


def plain(value):
    return BeautifulSoup(value or '', 'lxml').get_text('\n', strip=True) if value else ''


def item(key, title='', url='', body='', **fields):
    if not key:
        raise ValueError('missing_object_identity')
    return dict(object_id=str(key), title=unescape(str(title or key))[:500], url=url or '', body=body or '', **fields)


def checked(result, name, expected):
    if str(result.get(name)) != expected:
        raise ValueError('object_identity_mismatch')
    return result


def catalog(req, position, get):
    site, action, key, query, size = req.platform,req.action,req.object_id,req.query,req.limit
    if site=='youtube':
        from .youtube import channel_directory
        return channel_directory(action,key,size,position)
    page = int(position or 1) if site!='reddit' else 1
    if action=='search' and not query.strip():
        raise ValueError('query_required')
    if site=='hn':
        root='https://hacker-news.firebaseio.com/v0/'
        def post(k, **fields):
            return item(k,url=f'https://news.ycombinator.com/item?id={k}',**fields)
        if action in ('latest','popular','jobs'):
            ids=get(root+{'latest':'new','popular':'top','jobs':'job'}[action]+'stories.json')
            return [post(i) for i in ids], None, 'listed_ids'
        if action=='search':
            data=get('https://hn.algolia.com/api/v1/search?'+urlencode(dict(query=query,page=page-1,hitsPerPage=size)))
            return [post(x['objectID'],title=x.get('title') or x.get('story_title'),author=x.get('author')) for x in data['hits']], page+1 if page<data['nbPages'] else None,'index_only'
        if action=='author':
            data=checked(get(root+'user/'+require(key,r'[\w-]{1,40}')+'.json'),'id',key)
            return [post(i) for i in data['submitted']],None,'author_submissions'
        if action in ('detail','replies'):
            data=get(root+'item/'+require(key)+'.json')
            if not data:return [],None,'not_found'
            checked(data,'id',key)
            if action=='replies' and (data.get('dead') or data.get('deleted')) and not data.get('kids'):
                return [],None,'parent_unavailable'
            if action=='replies':return [post(k,parent=key) for k in data.get('kids',[])],None,'immediate_children_only'
            return [post(key,title=data.get('title'),body=plain(data.get('text')),external_url=data.get('url'),
                parent=data.get('parent'),author=data.get('by'),published=data.get('time'),deleted=bool(data.get('deleted')),dead=bool(data.get('dead')))],None,'discussion_not_external_article'
    if site=='stackoverflow' and action in ('latest','search','detail','answers','replies','history'):
        params=dict(site='stackoverflow',page=page,pagesize=size,filter='withbody')
        if action in ('search','latest'):
            path='search/advanced' if action=='search' else 'questions'
            if query:params['q']=query
            if key:params['tagged']=key
            params['sort']='creation'
        else:
            require(key)
            path={'detail':f'questions/{key}','answers':f'questions/{key}/answers',
                  'replies':f'posts/{key}/comments','history':f'posts/{key}/revisions'}[action]
        data=get('https://api.stackexchange.com/2.3/'+path+'?'+urlencode(params))
        rows=[]
        for x in data['items']:
            if action in ('answers','detail'):checked(x,'question_id',key)
            if action in ('replies','history'):checked(x,'post_id',key)
            ident=x.get('revision_guid') or x.get('comment_id') or x.get('answer_id') or x.get('question_id')
            rows.append(item(ident,x.get('title'),x.get('link') or f'https://stackoverflow.com/questions/{key}#{ident}',
                plain(x.get('body')),score=x.get('score'),accepted=x.get('is_accepted'),accepted_answer_id=x.get('accepted_answer_id'),
                author=x.get('owner',{}).get('user_id'),published=x.get('creation_date'),parent=x.get('question_id') if action=='answers' else None))
        return rows,page+1 if data['has_more'] else None,'site_page'
    if site=='npm':
        if action=='search':
            offset=(page-1)*size
            data=get('https://registry.npmjs.org/-/v1/search?'+urlencode({'text':query,'from':offset,'size':size}))
            return [item(x['package']['name'],x['package']['name'],x['package']['links'].get('npm'),version=x['package']['version']) for x in data['objects']],page+1 if offset+len(data['objects'])<data['total'] else None,'registry_search'
        if action in ('detail','history'):
            require(key,r'(?:@[a-z0-9_-][\w.-]*/)?[a-z0-9_-][\w.-]*')
            data=checked(get('https://registry.npmjs.org/'+quote(key,safe='@')),'name',key)
            url='https://www.npmjs.com/package/'+key
            if action=='history':
                return [item(v,key+' '+v,url+'/v/'+v,published=data.get('time',{}).get(v),source_commit=x.get('gitHead'),engines=x.get('engines')) for v,x in data['versions'].items()],None,'published_versions'
            return [item(key,key,url,data.get('readme'),tags=data.get('dist-tags'),owners=[x.get('name') for x in data.get('maintainers',[])],repository=data.get('repository'))],None,'package_readme'
    if site=='github' and action in ('history','compare','releases','replies'):
        require(key,r'[\w-]+/[\w.-]+')
        root='https://api.github.com/repos/'+key
        if action=='compare':
            require(query,r'[a-fA-F0-9]{40}\.\.\.[a-fA-F0-9]{40}')
            data=get(root+'/compare/'+query+f'?per_page={size}&page={page}')
            checked(data['base_commit'],'sha',query[:40]);rows=data['commits']
            more=page+1 if page*size<data['total_commits'] else None
        else:
            part='issues/'+require(query)+'/comments' if action=='replies' else ('releases' if action=='releases' else 'commits')
            rows=get(root+'/'+part+f'?per_page={size}&page={page}')
            more=page+1 if get.has_next else None
        return [item(x.get('sha') or x.get('id'),x.get('tag_name') or x.get('name'),x['html_url'],x.get('body') or x.get('commit',{}).get('message'),
                 published=x.get('published_at') or x.get('created_at'),prerelease=x.get('prerelease')) for x in rows],more,'commit_messages' if action in ('history','compare') else action
    if site=='openalex' and action in ('citations','references','detail'):
        require(key,r'W\d{1,18}')
        root='https://api.openalex.org/works'
        if action=='citations':
            d=get(root+f'?filter=cites:{key}&per_page={size}&page={page}')
            return [item(x['id'].split('/')[-1],x.get('title'),x['id'],doi=x.get('doi'),retracted=x.get('is_retracted')) for x in d['results']],page+1 if d['meta']['count']>page*size else None,'citing_not_endorsement'
        d=get(root+'/'+key);checked(d,'id','https://openalex.org/'+key)
        if action=='references':return [item(x.split('/')[-1],url=x) for x in d['referenced_works']],None,'references'
        return [item(key,d.get('title'),d['id'],doi=d.get('doi'),retracted=d.get('is_retracted'),oa=d.get('open_access'))],None,'metadata_only'
    return more_catalog(req,position,get)


def more_catalog(req,position,get):
    site,action,key,q,n=req.platform,req.action,req.object_id,req.query,req.limit
    page=int(position or 1) if site!='reddit' else 1
    if site=='reddit':
        root='https://www.reddit.com/'
        if action in ('latest','popular','search','author'):
            prefix='r/'+require(key,r'[A-Za-z0-9_]{2,32}')+'/' if key and action!='author' else ''
            path='user/'+require(key,r'[\w-]{1,32}')+'/submitted' if action=='author' else prefix+{'latest':'new','popular':'hot','search':'search'}[action]
            params={'limit':n,'raw_json':1}
            if position:params['after']=position
            if action=='search':params.update(q=q,restrict_sr=int(bool(prefix)))
            data=get(root+path+'.json?'+urlencode(params))['data']
            return [reddit_row(x['data']) for x in data['children'] if x['kind']=='t3'],data.get('after'),'public_listing'
        if action in ('detail','replies'):
            data=get(root+'comments/'+require(key,r'[a-z0-9]{2,12}')+'.json?raw_json=1')
            story=checked(data[0]['data']['children'][0]['data'],'id',key)
            if action=='detail':return [reddit_row(story)],None,'discussion_not_external_article'
            stack=list(reversed(data[1]['data']['children']));rows=[];partial=False
            while stack:
                child=stack.pop();x=child['data']
                if child['kind']!='t1':partial=True;continue
                rows.append(reddit_row(x))
                if x.get('replies'):stack.extend(reversed(x['replies']['data']['children']))
            return rows,None,'visible_replies_more_unread' if partial else 'visible_replies'
    if site=='apple_podcasts':
        if action in ('search','episodes','detail'):
            if action=='search':
                url='https://itunes.apple.com/search?'+urlencode(dict(media='podcast',entity='podcast',term=q,limit=200))
            else:
                url='https://itunes.apple.com/lookup?id='+require(key)+'&entity=podcastEpisode&limit=200'
            results=get(url)['results']
            if action!='search' and results:checked(results[0],'collectionId',key)
            rows=[]
            for x in results:
                if action=='episodes' and x.get('kind')!='podcast-episode':continue
                if action=='detail' and x.get('kind')!='podcast':continue
                if action=='episodes' and str(x.get('collectionId'))!=key:continue
                rows.append(item(x.get('trackId') or x.get('collectionId'),x.get('trackName'),x.get('trackViewUrl') or x.get('collectionViewUrl'),
                    guid=x.get('episodeGuid'),feed=x.get('feedUrl'),media=x.get('episodeUrl'),published=x.get('releaseDate'),parent=x.get('collectionId')))
            return rows,None,'directory_first_200_not_transcript'
        if action=='popular':
            country=require(key or 'us',r'[a-z]{2}')
            data=get(f'https://rss.marketingtools.apple.com/api/v2/{country}/podcasts/top/100/podcasts.json')
            return [item(x['id'],x['name'],x['url']) for x in data['feed']['results']],None,'chart_top_100'
    if site=='wayback' and action=='history':
        url=urlsplit(key)
        if url.scheme not in ('https','http') or not url.hostname or url.username or url.password or url.query or url.fragment:
            raise ValueError('public_url_without_query_required')
        params={'url':key}
        if q:params['timestamp']=require(q,r'\d{8}(?:\d{6})?')
        d=get('https://archive.org/wayback/available?'+urlencode(params))['archived_snapshots'].get('closest')
        if not d or not d.get('available'):return [],None,'no_closest_snapshot'
        return [item(d['timestamp'],key,d['url'],http_status=d['status'])],None,'closest_snapshot_pointer_only'
    if site=='sec' and action in ('history','detail'):
        cik=require(key,r'\d{1,10}').zfill(10)
        if action=='detail':
            require(q,r'\d{10}-\d{2}-\d{6}/[A-Za-z0-9_-][A-Za-z0-9_.-]*\.htm[l]?')
            accession,name=q.split('/')
            link=f'https://www.sec.gov/Archives/edgar/data/{int(cik)}/'+accession.replace('-','')+'/'+name
            html=get(link,html=True)
            if re.search(r'undeclared automated tool|request rate threshold exceeded|access denied', plain(html)[:1000], re.I):
                raise ValueError('platform_denied_or_unavailable')
            return [item(q,name,link,plain(html))],None,'filing_html'
        if q:
            require(q,'CIK'+cik+r'-submissions-\d+\.json')
            rows=get('https://data.sec.gov/submissions/'+q);segments=[]
        else:
            d=get('https://data.sec.gov/submissions/CIK'+cik+'.json')
            if str(d['cik']).zfill(10)!=cik:raise ValueError('object_identity_mismatch')
            rows=d['filings']['recent'];segments=d['filings']['files']
        result=[item(x['name'],kind='older_segment',start=x.get('filingFrom'),end=x.get('filingTo')) for x in segments]
        result.extend(item(a+'/'+rows['primaryDocument'][i],rows['form'][i],published=rows['filingDate'][i],cik=cik) for i,a in enumerate(rows['accessionNumber']))
        return result,None,'filing_catalog'
    if site=='bilibili' and action in ('popular','author','series','replies'):
        base='https://api.bilibili.com/x/'
        if action=='popular':part='web-interface/popular';params=dict(pn=page,ps=n)
        if action=='author':part='space/arc/search';params=dict(mid=require(key),pn=page,ps=n)
        if action=='series':part='series/archives';params=dict(mid=require(key),series_id=require(q),pn=page,ps=n)
        if action=='replies':part='v2/reply/reply';params=dict(type=1,oid=require(key),root=require(q),pn=page,ps=n)
        d=get(base+part+'?'+urlencode(params))
        if d.get('code')!=0:raise ValueError('platform_denied_or_unavailable')
        data=d['data']
        if action=='popular':rows=data['list'];more=not data['no_more']
        else:
            rows=data['list']['vlist'] if action=='author' else data['archives'] if action=='series' else data['replies']
            total=data['page'].get('count',data['page'].get('total'))
            more=total is not None and int(total)>page*n
            if action=='replies' and any(str(x.get('root',q))!=q or str(x.get('oid',key))!=key for x in rows or []):
                raise ValueError('reply_parent_mismatch')
            if action=='author' and any(str(x.get('mid',key))!=key for x in rows or []):
                raise ValueError('author_identity_mismatch')
        if action=='replies':
            return [item(x['rpid'],body=x['content']['message'],url=f'https://www.bilibili.com/video/av{key}#reply{x["rpid"]}',parent=x.get('parent'),root=q,aid=key,author=x.get('mid'),published=x.get('ctime')) for x in rows or []],page+1 if more else None,'child_replies'
        return [item(x['bvid'],x['title'],'https://www.bilibili.com/video/'+x['bvid'],aid=x.get('aid'),published=x.get('pubdate',x.get('created')),author=x.get('mid') or x.get('owner',{}).get('mid')) for x in rows],page+1 if more else None,'video_cards'
    if site=='v2ex' and action in ('replies','author'):
        if action=='replies':
            url='https://www.v2ex.com/api/replies/show.json?topic_id='+require(key)
            return [item(x['id'],url=f'https://www.v2ex.com/t/{key}#r{x["id"]}',body=x['content'],author=x['member']['username'],parent=key) for x in get(url)],None,'returned_replies'
        return [item(x['id'],x['title'],x['url'],x['content'],published=x['created']) for x in get('https://www.v2ex.com/api/topics/show.json?username='+require(key,r'[\w-]{1,50}'))],None,'returned_posts'
    from .public_pages import visible_page
    return visible_page(req,page,get)


def reddit_row(x):
    text=x.get('selftext') or x.get('body') or ''
    deleted=text.strip() in ('[removed]', '[deleted]')
    return item(x['id'],x.get('title'),'https://www.reddit.com'+x['permalink'],'' if deleted else text,deleted=deleted,
                parent=x.get('parent_id'),author=x.get('author'),published=x.get('created_utc'),external_url=x.get('url'))
