"""Visible public pages only. No guessing results inside client applications."""
from urllib.parse import quote, urljoin, urlsplit
import re
from bs4 import BeautifulSoup
from .public_catalog import require, item

# Site-owned routes: directory, search, canonical detail, object ID, content container.
PAGES = {
    'nowcoder': ('https://www.nowcoder.com','/?type=recommend&page={page}','/search/all?query={q}&type=all&page={page}',
        '/discuss/{id}',r'/discuss/(\d+)','.post-content-box .nc-slate-editor-content,article,.post-topic-des,.post-content,.question-content'),
    'nowcoder_feed': ('https://www.nowcoder.com','/?type=recommend&page={page}','/search/feed?query={q}&type=feed&page={page}',
        '/feed/main/detail/{id}',r'/feed/main/detail/([a-z0-9]+)','.feed-content-text,article,.feed-content,.post-content'),
    'nowcoder_jobs': ('https://www.nowcoder.com','/jobs/school/jobs','/jobs/school/jobs?query={q}&page={page}',
        '/jobs/detail/{id}',r'/jobs/detail/(\d+)','.job-detail,.job-description'),
    '51job': ('https://we.51job.com','/pc/search','/pc/search?keyword={q}&pageNum={page}',
        'https://jobs.51job.com/{id}.html',r'/([a-z0-9-]+/\d+)\.html','.job_msg,.job-description'),
    'linkedin': ('https://www.linkedin.com','/jobs/','/jobs/search/?keywords={q}&location={region}&start={offset}',
        '/jobs/view/{id}',r'/jobs/view/(?:[\w%-]+-)?(\d+)','.show-more-less-html__markup,.description__text'),
    'linkedin_posts': ('https://www.linkedin.com','','/search/results/content/?keywords={q}',
        '/posts/{id}',r'/posts/([\w%-]+)','.attributed-text-segment-list__content,.main-feed-activity-card__commentary'),
    'douyin': ('https://www.douyin.com','/','/search/{q}', '/video/{id}',r'/video/(\d+)','h1,.video-info-detail'),
    'douyin_note': ('https://www.douyin.com','/','/search/{q}', '/note/{id}',r'/note/(\d+)','h1,.note-detail'),
    'xiaoyuzhou': ('https://www.xiaoyuzhoufm.com','/','/search/{q}', '/episode/{id}',r'/episode/([a-f0-9]{24})','article,.show-notes,.episode-description'),
}


def visible_page(req,page,get):
    site,action,key=req.platform,req.action,req.object_id
    if site not in PAGES:raise ValueError('action_not_supported')
    root,listing,search,detail,pattern,selector=PAGES[site]
    if action in ('detail','replies'):
        require(key,r'[\w%-]+(?:/\d+)?')
        template=detail
    elif action=='author' and site in ('douyin','xiaoyuzhou'):
        require(key,r'[\w-]+')
        template={'douyin':'/user/{id}','xiaoyuzhou':'/podcast/{id}'}[site]
    elif action=='topic' and site=='douyin':
        require(key);template='/hot/{id}'
    elif action=='search':template=search
    elif action=='browse' and listing:template=listing
    else:raise ValueError('action_not_supported')
    url=urljoin(root,template.format(q=quote(req.query,safe=''),region=quote(req.region,safe=''),page=page,zero=page-1,offset=(page-1)*25,id=key))
    soup=BeautifulSoup(get(url,html=True),'lxml')
    text=soup.get_text(' ',strip=True)
    if '页面找不到了' in text[:100]:raise ValueError('platform_page_not_found')
    if re.search(r'请完成验证|访问验证|安全验证|请先登录|Sign in to view|captcha|verify you are human',text[:800],re.I):
        raise ValueError('manual_action_required')
    def identify(url):
        parts=urlsplit(urljoin(root,url));allowed={urlsplit(root).hostname}
        if site=='51job':allowed.add('jobs.51job.com')
        if parts.hostname not in allowed:return None
        match=re.fullmatch(pattern,parts.path.rstrip('/'))
        return match.group(1) if match else None
    if action in ('detail','replies'):
        canonical=soup.select_one('link[rel=canonical][href]')
        if identify(url)!=key or (canonical and identify(canonical['href'])!=key):raise ValueError('object_identity_mismatch')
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
    rows=[]
    for a in soup.select('a[href]'):
        ident=identify(a['href'])
        if ident:rows.append(item(ident,a.get_text(' ',strip=True),urljoin(root,detail.format(id=ident))))
    if not rows:raise ValueError('no_verified_visible_cards')
    next_page=soup.select_one('a[rel=next][href],a.next[href]')
    if site in ('nowcoder','nowcoder_feed') and action=='browse':
        from urllib.parse import parse_qs
        for a in soup.select('a[href]'):
            link=urlsplit(urljoin(root,a['href']))
            params=parse_qs(link.query)
            if (link.hostname=='www.nowcoder.com' and link.path in ('','/') and params.get('type')==['recommend']
                    and params.get('page')==[str(page+1)]):
                return rows,page+1,'visible_cards_only'
    return rows,page+1 if next_page and '{' in template and any(x in template for x in ('{page}','{zero}','{offset}')) else None,'visible_cards_only'
