"""Visible public pages only. No guessing results inside client applications."""
from urllib.parse import quote, urljoin, urlsplit, parse_qs
import json
import time
import re
from bs4 import BeautifulSoup
from .public_catalog import require, item

# Site-owned routes: directory, search, canonical detail, object ID, content container.
PAGES = {
    'nowcoder': ('https://www.nowcoder.com','/?type=recommend&page={page}','/search/all?query={q}&type=all&page={page}',
        '/discuss/{id}',r'/discuss/(\d+)','.post-content-box .nc-slate-editor-content,article,.post-topic-des,.post-content,.question-content'),
    'nowcoder_feed': ('https://www.nowcoder.com','/?type=recommend&page={page}','/search/all?query={q}&type=all&page={page}',
        '/feed/main/detail/{id}',r'/feed/main/detail/([a-z0-9]+)','.feed-content-text,article,.feed-content,.post-content'),
    'nowcoder_jobs': ('https://www.nowcoder.com','/jobs/school/jobs','/jobs/school/jobs?query={q}&page={page}',
        '/jobs/detail/{id}',r'/jobs/detail/(\d+)','.job-detail-infos,.job-detail,.job-description'),
    'linkedin': ('https://www.linkedin.com','/jobs/','/jobs/search/?keywords={q}&location={region}&start={offset}',
        '/jobs/view/{id}',r'/jobs/view/(?:[\w%-]+-)?(\d+)','.show-more-less-html__markup,.description__text'),
    'linkedin_posts': ('https://www.linkedin.com','','/search/results/content/?keywords={q}',
        '/posts/{id}',r'/posts/([\w%-]+)','.attributed-text-segment-list__content,.main-feed-activity-card__commentary'),
    'douyin': ('https://www.douyin.com','/','/search/{q}', '/video/{id}',r'/video/(\d+)','.video-info-detail,[data-e2e=video-desc]'),
    'douyin_note': ('https://www.douyin.com','/','/search/{q}', '/note/{id}',r'/note/(\d+)','.note-detail,[data-e2e=note-desc]'),
    'xiaoyuzhou': ('https://www.xiaoyuzhoufm.com','/','/search/{q}', '/episode/{id}',r'/episode/([a-f0-9]{24})','article,.show-notes,.episode-description'),
}


def _school_cards(soup,root,query):
    # The school page renders a recommendation window, not a server-filtered
    # search result. Parse inert JSON only and keep only public vacancy fields.
    prefix='window.__INITIAL_STATE__='
    for tag in soup.select('script:not([src])'):
        text=(tag.string or '').strip()
        if not text.startswith(prefix):continue
        data,_=json.JSONDecoder().raw_decode(text[len(prefix):].lstrip())
        for section in data['app'].values():
            if not isinstance(section,dict) or 'jobListData' not in section:continue
            rows=[]
            for card in section['jobListData']:
                key=str(card.get('id',''))
                if not re.fullmatch(r'[1-9][0-9]{0,17}',key) or not card.get('jobName'):continue
                fields=[card.get(k) for k in ('jobName','companyNameText','jobCity','salaryText')]
                title=' · '.join(x.strip() for x in fields if isinstance(x,str) and x.strip())
                if query.casefold() not in title.casefold():continue
                rows.append(item(key,title,root+'/jobs/detail/'+key))
            return rows
    return None


async def _school_search(page, deadline, blocked, query):
    """Use the visible school job search once, in the existing anonymous GET-only renderer."""
    import asyncio
    def budget():
        remaining = deadline-time.monotonic()
        if blocked():raise ValueError('render_navigation_blocked')
        if remaining<=0:raise ValueError('render_deadline')
        return max(1, int(remaining*1000))
    await page.wait_for_load_state('domcontentloaded',timeout=budget())
    box=page.locator('.school-job-tab-left .input-search-filter input')
    if await box.count()!=1 or not await box.is_visible():raise ValueError('school_search_unavailable')
    async def snapshot():
        return await page.evaluate(r"""() => {
          const panel=document.querySelector('.school-job-tab-left');
          const links=Array.from(panel?.querySelectorAll('a[href]')||[])
            .filter(x=>x.getClientRects().length && /^\/jobs\/detail\/[0-9]+\/?$/.test(x.pathname))
            .map(x=>[x.href,x.innerText.trim().slice(0,500)]).slice(0,100);
          return {links,wall:!!document.querySelector('.captcha-container,.verify-wrap,.login-dialog'),
            failed:/服务异常|加载失败|网络异常/.test(panel?.innerText||'')};
        }""")
    before=await snapshot()
    if before['wall']:raise ValueError('manual_action_required')
    await box.fill(query,timeout=budget())
    await box.press('Enter',timeout=budget())
    until=min(deadline,time.monotonic()+5)
    while time.monotonic()<until:
        budget()
        row=await snapshot()
        if row['wall']:raise ValueError('manual_action_required')
        if row['failed']:raise ValueError('school_search_service_unavailable')
        if row['links'] and row['links']!=before['links'] and await box.input_value(timeout=budget())==query:
            return row['links']
        await asyncio.sleep(.2)
    raise ValueError('school_search_refresh_unconfirmed')


def _next_page(soup,url,template,page):
    # Do not follow a page marker belonging to a different feed, sort or query.
    current=urlsplit(url)
    expected=parse_qs(current.query,keep_blank_values=True)
    for field,values in list(expected.items()):
        if field=='start' and '{offset}' in template:expected[field]=[str(page*25)]
        elif field=='page' and '{page}' in template:expected[field]=[str(page+1)]
        else:continue
        for a in soup.select('a[href]'):
            link=urlsplit(urljoin(url,a['href']))
            if ((link.scheme,link.netloc,link.path)==(current.scheme,current.netloc,current.path)
                    and parse_qs(link.query,keep_blank_values=True)==expected):
                return page+1
    return None


def _podcast_page(soup,key,action,root):
    tag=soup.select_one('script#__NEXT_DATA__')
    if not tag:return None
    props=json.loads(tag.string)['props']['pageProps']
    if action=='author':
        podcast=props['podcast']
        if podcast['pid']!=key:raise ValueError('object_identity_mismatch')
        rows=[]
        for episode in podcast['episodes']:
            eid=require(episode['eid'],r'[a-f0-9]{24}')
            if episode.get('pid')!=key:raise ValueError('episode_parent_mismatch')
            rows.append(item(eid,episode['title'],root+'/episode/'+eid,parent=key,published=episode.get('pubDate')))
        return rows,None,'visible_episode_directory_not_transcript'
    episode=props['episode']
    if episode['eid']!=key:raise ValueError('object_identity_mismatch')
    parent=require(episode['pid'],r'[a-f0-9]{24}')
    notes=episode.get('shownotes')
    body=BeautifulSoup(notes,'lxml').get_text('\n',strip=True) if notes else episode.get('description')
    if not body or not body.strip():raise ValueError('visible_body_unavailable')
    return [item(key,episode['title'],root+'/episode/'+key,body,parent=parent,
                 published=episode.get('pubDate'))],None,'description_not_media'


_WALL=re.compile(r'验证码中间页|请完成验证|访问验证|安全验证|请先登录|登录后查看|Sign in to view|captcha|verify you are human',re.I)


def _checked_page(html):
    soup=BeautifulSoup(html,'lxml')
    text=soup.get_text(' ',strip=True)
    if '页面找不到了' in text[:100]:raise ValueError('platform_page_not_found')
    if _WALL.search(text[:800]):raise ValueError('manual_action_required')
    return soup


async def _visible_snapshot(page,deadline,blocked,target,pattern):
    # Return only visible matched elements, plus declarations needed to confirm identity.
    # Rebuild the elements with textContent; discard scripts, private attributes and forms.
    while time.monotonic()<deadline:
        if blocked():raise ValueError('render_navigation_blocked')
        snapshot=await page.evaluate("""([selector,pattern])=>{
          const title=document.title, prefix=(document.body?.innerText||'').slice(0,800);
          const parts=[], id=new RegExp('^'+pattern+'/?$');
          const detail=selector!=='a[href]';
          for(const el of document.querySelectorAll(selector)){
            if(!el.getClientRects().length || getComputedStyle(el).visibility!=='visible' ||
               el.closest('aside,nav,footer,.recommend,.recommend-jobs,.related,.recommend-list')) continue;
            if(!detail && !id.test(el.pathname)) continue;
            const text=el.innerText.trim();
            if(!text)continue;
            const out=document.createElement(detail?'div':'a');
            if(detail){out.className=el.className;if(el.dataset.e2e)out.dataset.e2e=el.dataset.e2e;}
            else out.href=el.href;
            out.textContent=detail?text:text.slice(0,500);
            parts.push(out.outerHTML);
            if(detail || parts.length>=200)break;
          }
          const meta=Array.from(document.querySelectorAll('link[rel=canonical][href],meta[property="og:url"][content]'),el=>el.outerHTML);
          const html=meta.join('')+parts.join('');
          return {title,prefix,ready:parts.length>0,html:html.length<=2000000?html:null};
        }""",[target,pattern])
        if _WALL.search(snapshot['title']+' '+snapshot['prefix']):raise ValueError('manual_action_required')
        if '页面找不到了' in snapshot['prefix'][:100]:raise ValueError('platform_page_not_found')
        if snapshot['html'] is None:raise ValueError('render_size_limit')
        if snapshot['ready']:return snapshot['html']
        await page.wait_for_timeout(250)
    raise ValueError('dynamic_content_unavailable')


def visible_page(req,page,get):
    site,action,key=req.platform,req.action,req.object_id
    if site not in PAGES:raise ValueError('action_not_supported')
    root,listing,search,detail,pattern,selector=PAGES[site]
    if action in ('detail','replies'):
        if site in ('douyin','douyin_note'):require(key,r'[0-9]+')
        else:require(key,r'[\w%-]+')
        template=detail
    elif action=='author' and site in ('douyin','xiaoyuzhou'):
        require(key,r'[\w-]+')
        template={'douyin':'/user/{id}','xiaoyuzhou':'/podcast/{id}'}[site]
    elif action=='topic' and site=='douyin':
        require(key);template='/hot/{id}'
    elif action=='search':
        if site in ('douyin','douyin_note') and req.query.strip() in ('.','..'):
            raise ValueError('invalid_search_path')
        template=search
    elif action=='browse' and listing:template=listing
    else:raise ValueError('action_not_supported')
    url=urljoin(root,template.format(q=quote(req.query,safe=''),region=quote(req.region,safe=''),page=page,zero=page-1,offset=(page-1)*25,id=key))
    if site=='nowcoder_jobs' and action in ('browse','search'):
        url=root+listing
    allowed_host=urlsplit(root).hostname
    def identify(href):
        try:parts=urlsplit(urljoin(url,href))
        except ValueError:return None
        if parts.scheme not in ('http','https') or parts.hostname!=allowed_host:return None
        match=re.fullmatch(pattern,parts.path.rstrip('/'))
        return match.group(1) if match else None
    html=get(url,html=True)
    soup=_checked_page(html)
    if site in ('douyin','douyin_note') and hasattr(get,'render'):
        target=selector if action=='detail' else 'a[href]'
        has_target=(soup.select_one(selector) is not None if action=='detail' else
                    any(identify(a['href']) for a in soup.select(target)))
        if not has_target and (soup.find('noscript') or soup.script):
            hosts={'www.douyin.com','lf-douyin-pc-web.douyinstatic.com','lf-cdn-tos.bytescm.com'}
            async def capture(browser_page,deadline,blocked):
                return await _visible_snapshot(browser_page,deadline,blocked,target,pattern)
            soup=_checked_page(get.render(url,html,allowed_hosts=hosts,capture=capture))
    if action in ('detail','replies') or (site=='xiaoyuzhou' and action=='author'):
        declarations=[x.get('href') or x.get('content') for x in soup.select('link[rel=canonical][href],meta[property="og:url"][content]')]
        if site=='xiaoyuzhou' and action=='author':
            if any(urlsplit(urljoin(root,v))[:3]!=urlsplit(url)[:3] for v in declarations):
                raise ValueError('object_identity_mismatch')
            result=_podcast_page(soup,key,action,root)
            if result is None:raise ValueError('episode_directory_unavailable')
            return result
        if identify(url)!=key or any(identify(v)!=key for v in declarations):
            raise ValueError('object_identity_mismatch')
        if not declarations:raise ValueError('object_identity_unconfirmed')
        if site=='xiaoyuzhou':
            result=_podcast_page(soup,key,action,root)
            if result is not None:return result
        for block in soup.select('aside,nav,footer,.recommend,.recommend-jobs,.related,.recommend-list'):
            block.decompose()
        if action=='replies':
            comments=[]
            for box in soup.select('.js-comment-container .comment-box'):
                link=box.select_one('a[href^="/discuss/comment/"]')
                content=box.select_one('.comment-content-box')
                if not link or not content:continue
                match=re.fullmatch(r'/discuss/comment/([0-9]+)',link['href'])
                if match:comments.append(item(match[1],url=root+link['href'],body=content.get_text('\n',strip=True),parent=key))
            if not comments:raise ValueError('no_confirmed_comment_window')
            return comments,None,'server_rendered_reply_window'
        node=soup.select_one(selector)
        if not node or not node.get_text(strip=True):raise ValueError('visible_body_unavailable')
        scope='description_not_media' if site in ('douyin','douyin_note','xiaoyuzhou') else 'visible_section_only'
        return [item(key,soup.title.get_text(strip=True) if soup.title else key,url,node.get_text('\n',strip=True))],None,scope
    if site=='nowcoder_jobs':
        query=req.query.strip() if action=='search' else ''
        cards=_school_cards(soup,root,query)
        if query and hasattr(get,'render') and soup.select_one('.school-job-tab-left .input-search-filter input'):
            async def capture_school(browser_page,deadline,blocked):
                return await _school_search(browser_page,deadline,blocked,query)
            try:
                links=get.render(url,html,allowed_hosts={'www.nowcoder.com','static.nowcoder.com'},capture=capture_school,timeout=26)
                matched=[item(ident,title,root+detail.format(id=ident)) for href,title in links
                         if (ident:=identify(href)) and query.casefold() in title.casefold()]
                if matched:return matched,None,'school_search_visible_matches'
                raise ValueError('school_search_refresh_unconfirmed')
            except ValueError as exc:
                # A retained recommendation is not a search result or a reason to repeat the request.
                if not cards or str(exc) not in ('school_search_service_unavailable','school_search_refresh_unconfirmed',
                                                 'school_search_unavailable','render_unavailable','render_deadline'):raise
                for card in cards:card['site_search_gap']=str(exc)
        if cards is None:raise ValueError('school_directory_unavailable')
        if query and not cards:raise ValueError('no_match_in_recommendation_window')
        if not cards:raise ValueError('no_verified_visible_cards')
        return cards,None,'local_filter_recommendations_only' if query else 'school_recommendations_only'
    rows=[]
    for a in soup.select('a[href]'):
        ident=identify(a['href'])
        if ident:rows.append(item(ident,a.get_text(' ',strip=True),urljoin(root,detail.format(id=ident))))
    if not rows:
        if site in ('douyin','douyin_note') and (soup.find('noscript') or (soup.script and not soup.get_text(strip=True))):
            raise ValueError('dynamic_content_unavailable')
        raise ValueError('no_verified_visible_cards')
    if site=='nowcoder_feed' and action=='search':
        return rows,_next_page(soup,url,template,page),'feed_links_in_general_search'
    if site in ('douyin','douyin_note') and action=='search':
        return rows,None,'search_page_links_unverified'
    return rows,_next_page(soup,url,template,page),'visible_cards_only'
