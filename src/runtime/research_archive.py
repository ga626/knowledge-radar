"""显式任务归属、增量全文归档与可恢复双端报告交付。无研究模型。"""
from __future__ import annotations
from contextlib import ExitStack, closing, contextmanager
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import sqlite3
import tempfile
import time
from datetime import datetime, timezone
from urllib.parse import quote, urlsplit, urljoin
from typing import Literal
from pydantic import Field, model_validator
from runtime.execution_context import check_execution
from runtime.file_write_lock import file_write_lock, read_observed
from runtime.knowledge import Contract, encoded, guarded_path
from runtime.project_identity import canonical_project_id
from runtime.research_storage import admit_bytes, reserve_bytes


class BindContext(Contract):
    action: Literal['bind_context']
    task_id: str = Field(min_length=1, max_length=96)
    project_id: str = Field(min_length=1, max_length=200)
    project_name: str = Field(min_length=1, max_length=80)
    task_title: str = Field(min_length=1, max_length=80)
    local_grant_id: str
    local_report_path: str
    vault_grant_id: str = ''
    vault_required: bool | None = Field(default=None, description='省略时沿用本项目已有的Vault交付要求；true必须有Vault授权，false仅对新任务显式选择仅本地保存。')
    vault_project_dir: str = Field(default='', description='Codex选择的Vault项目目录；同一项目跨任务复用。初次绑定遇已有目录时必须明确提供，不自动加序号新建项目。')
    adopt_legacy_scopes: bool = False
    allow_shared_local_root: bool = Field(default=False,description='仅当不同真实项目明确共用已授权本地根时设置；调研主题/新对话不能据此新建项目。')


class SubmitReport(Contract):
    action: Literal['submit_report']
    task_id: str = Field(min_length=1, max_length=96)
    project_id: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(default='', max_length=2*1024*1024)
    input_path: str = Field(default='', description='已授权本地根内的UTF-8报告文件；按精确字节读取，不重排换行。')
    input_sha256: str = Field(default='', pattern=r'^(?:[a-f0-9]{64})?$')
    source_version_id: str = Field(default='', pattern=r'^(?:[a-f0-9]{64})?$', description='同项目同任务的已固定报告版本；不重新序列化。')
    replace_pending_report_version: str = Field(default='', pattern=r'^(?:[a-f0-9]{64})?$', description='显式替换未交付当前稿时，必须匹配当前固定版本；原稿及失败状态留历史，不覆盖文件。')
    report_id: str = Field(default='final',min_length=1,max_length=200)
    report_role: Literal['final','stage'] = 'final'
    local_report_path: str = ''
    # 固定归档轮次可作为大批引用的句柄，不要求AI传巨型版本数组。
    source_round: str = ''
    include_review: bool = False

    @model_validator(mode='after')
    def report_input(self):
        if sum(bool(x) for x in (self.content,self.input_path,self.source_version_id)) != 1:
            raise ValueError('exactly_one_report_input_required')
        if bool(self.input_path) != bool(self.input_sha256):
            raise ValueError('file_report_sha256_required')
        return self


class ArchiveTask(Contract):
    action: Literal['archive_task']
    task_id: str = Field(min_length=1, max_length=96)


class ArchiveStatus(Contract):
    action: Literal['archive_status']
    task_id: str = Field(min_length=1, max_length=96)


class RetryArchive(Contract):
    action: Literal['retry_archive']
    task_id: str = Field(min_length=1, max_length=96)


class RebindReportOutput(Contract):
    action: Literal['rebind_report_output']
    task_id: str = Field(min_length=1,max_length=96)
    project_id: str = Field(min_length=1,max_length=200)
    local_report_path: str = ''
    vault_report_path: str = ''


class PlanArchiveLayout(Contract):
    target_layout: Literal['project-calendar-task-v3','project-year-task-v2'] = 'project-calendar-task-v3'
    action: Literal['plan_archive_layout']
    task_id: str = Field(min_length=1, max_length=96)
    project_id: str = Field(min_length=1, max_length=200)


class ApplyArchiveLayout(Contract):
    target_layout: Literal['project-calendar-task-v3','project-year-task-v2'] = 'project-calendar-task-v3'
    action: Literal['apply_archive_layout']
    task_id: str = Field(min_length=1, max_length=96)
    project_id: str = Field(min_length=1, max_length=200)
    plan_id: str = Field(min_length=64, max_length=64)


class OrphanReportScan(Contract):
    action: Literal['scan_orphan_reports']
    limit: int = Field(default=100, ge=1, le=500)
    cursor: str = Field(default='', max_length=12, pattern=r'^\d*$')


class ArchiveAudit(Contract):
    action: Literal['archive_audit']
    limit: int = Field(default=50, ge=1, le=100)
    cursor: str = Field(default='', max_length=110, pattern=r'^[A-Za-z0-9_.-]*$')


def _vault_required(context: dict) -> bool:
    """Legacy contexts infer requirement from an existing Vault grant."""
    return bool(context.get('vault_required', bool(context.get('vault_grant_id'))))


def _terminal_summary(context: dict) -> str:
    if context.get('report_draft'):
        return 'registered'
    if not context.get('report'):
        return 'summary_pending'
    if context.get('report', {}).get('role', 'final') != 'final':
        return 'summary_pending'
    if context.get('local', {}).get('status') != 'local_committed':
        return 'registered'
    vault_status = context.get('vault', {}).get('status')
    if vault_status == 'local_committed':
        return 'delivered'
    if vault_status == 'not_configured' and not _vault_required(context):
        return 'local_only'
    return 'registered'


def report_source(project,task,report_id):
    return 'kr-report:'+sha(encoded([project,task,report_id]).encode())


def report_metadata(project,task,report_id,parents,source_round,review_snapshot):
    return dict(project_id=project, task_id=task, report_id=report_id, derived_from=parents,
                source_round=source_round, review_snapshot=review_snapshot, coverage='agent_summary',
                extractor='research-summary/v2:'+sha(encoded(parents).encode()))


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def stable_target(root, project):
    from runtime.knowledge_delivery import identity
    return sha(encoded([str(Path(root).resolve()).casefold(), identity(root), project]).encode())


def _save_file(path, raw):
    with reserve_bytes(Path(path).parent,len(raw)),Path(path).open('xb') as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())


def _stage_file(path, raw):
    """中断后的同一暂存计划可复用，内容变化仍拒绝覆盖。"""
    if Path(path).is_symlink() or (hasattr(Path(path),'is_junction') and Path(path).is_junction()):
        raise ValueError('staging_modified_preserved')
    if Path(path).exists():
        if Path(path).read_bytes()!=raw:raise ValueError('staging_modified_preserved')
    else:
        _save_file(path,raw)


def _safe_name(value, fallback='未命名资料'):
    import re
    import unicodedata
    value=unicodedata.normalize('NFC',str(value))
    value=re.sub(r'(?i)[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|[0-9a-f]{10,}|\d{10,}', '', value)
    value = re.sub(r'[<>:"/\\|?*#\[\]^\x00-\x1f]', ' ', value)
    value=re.sub(r'\s+',' ',value).strip(' ._-')[:48].rstrip(' .')
    if re.fullmatch(r'(?i)(?:index|final[-_]report|round[-_]?\d*|texts?[-_]?\d*|manifest|sources)(?:\.md)?',value):value=''
    # 来源标题也可能带脚本式标签；不能借标题把机器词重新带进展示路径。
    for pattern,label in ((r'(?i)\bfinal[-_]report\b','总报告'),(r'(?i)\bround[-_]\d*','资料'),(r'(?i)(?<=调研 )index(?= 汇总)','目录')):
        value=re.sub(pattern,label,value)
    if not value or value.upper().split('.')[0] in {'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))}:
        value = fallback
    return value.strip(' ._-') or fallback


DISPLAY_LAYOUT = 'source-flat-v2'
SOURCE_LABELS = {
    'wechat':'微信', 'weixin':'微信', '微信公众号':'微信', '微信':'微信',
    'github':'GitHub', 'github_gh':'GitHub', 'github_rest':'GitHub',
    'web':'网页', 'generic_web':'网页', 'bilibili':'B站', 'b站':'B站',
    'xhs':'小红书', 'xiaohongshu':'小红书', 'youtube':'YouTube',
    'boss':'BOSS直聘', 'zhipin':'BOSS直聘', 'liepin':'猎聘', 'maimai':'脉脉',
    'v2ex':'V2EX', 'zhihu':'知乎', 'weibo':'微博', 'douyin':'抖音',
    'academic':'学术', 'openalex':'学术', 'crossref':'学术', 'arxiv':'学术',
    'europepmc':'学术', 'pubmed':'学术', 'pubscholar':'学术',
    'semantic_scholar':'学术', 'semanticscholar':'学术', 'unpaywall':'学术',
    'twitter':'推特', 'x':'推特', '推特':'推特',
    '小红书':'小红书', 'boss直聘':'BOSS直聘', '猎聘':'猎聘', '脉脉':'脉脉',
    '知乎':'知乎', '微博':'微博', '抖音':'抖音', '网页':'网页', '学术':'学术',
}
SOURCE_HOSTS = {
    'mp.weixin.qq.com':'微信', 'weixin.sogou.com':'微信',
    'github.com':'GitHub', 'raw.githubusercontent.com':'GitHub',
    'bilibili.com':'B站', 'b23.tv':'B站', 'xiaohongshu.com':'小红书', 'xhslink.com':'小红书',
    'youtube.com':'YouTube', 'youtu.be':'YouTube', 'zhipin.com':'BOSS直聘',
    'liepin.com':'猎聘', 'maimai.cn':'脉脉', 'v2ex.com':'V2EX', 'zhihu.com':'知乎',
    'weibo.com':'微博', 'douyin.com':'抖音', 'arxiv.org':'学术', 'pubmed.ncbi.nlm.nih.gov':'学术',
    'europepmc.org':'学术', 'pubscholar.cn':'学术', 'doi.org':'学术',
    'twitter.com':'推特', 'x.com':'推特',
}


def source_label(row):
    """来源平台优先于抓取器：同一B站资料不因走不同工具而改分类。"""
    meta = json.loads(row.get('metadata') or '{}')
    presentation = meta.get('source_presentation') or {}
    if urlsplit(row['source_url']).hostname == 'local-evidence.invalid':
        return '本地资料'
    # 新平台由适配器提供一次展示合同；网页/学术不会按工具、站点裂变。
    if presentation.get('group') in {'web','academic'}:
        return {'web':'网页','academic':'学术'}[presentation['group']]
    if presentation.get('group') == 'platform' and presentation.get('label'):
        return _safe_name(str(presentation['label']), '其他平台')[:24]
    if row['kind'].startswith('academic') or row['kind']=='document_text':
        return '学术'
    provenance = meta.get('provenance') or {}
    if str(provenance.get('provider_id') or '').lower() in SOURCE_LABELS and SOURCE_LABELS[str(provenance['provider_id']).lower()]=='学术':
        return '学术'
    host = (urlsplit(row['source_url']).hostname or '').lower()
    for domain, label in SOURCE_HOSTS.items():
        if host == domain or host.endswith('.'+domain):
            return label
    for value in (meta.get('source_platform'), meta.get('platform'), provenance.get('provider_id')):
        if str(value or '').lower() in SOURCE_LABELS:
            return SOURCE_LABELS[str(value).lower()]
    if row['kind'].startswith('academic') or row['kind']=='document_text':
        return '学术'
    return '网页' if host else '本地资料'


def display_subject(row):
    """只复用元数据和原题，不翻译、不调用模型、不从正文猜主题。"""
    meta = json.loads(row.get('metadata') or '{}')
    title = next((str(meta[key]) for key in ('display_title_zh','title_zh','display_title')
                  if isinstance(meta.get(key),str) and meta[key].strip()), row['title'])
    host = (urlsplit(row['source_url']).hostname or '').lower()
    github = (meta.get('provenance') or {}).get('github') or {}
    if github.get('repository'):
        subject = str(github['repository'])
        kind = github.get('object_kind') or github.get('kind') or github.get('object_type') or ''
        path = str(github.get('path') or '')
        label = {'readme':'说明','repository':'说明','overview':'仓库概览','tree':'目录','file':'文件','issue':'议题','pull_request':'拉取请求','pull':'拉取请求'}.get(kind,'资料')
        suffix = path or ('#'+str(github['number']) if github.get('number') else '')
        return _safe_name(subject+' '+label+(' '+suffix if suffix else ''))
    presentation = meta.get('source_presentation') or {}
    sites = ['Obsidian Help','Developer Documentation','哔哩哔哩_bilibili','哔哩哔哩','小红书','YouTube','BOSS直聘','猎聘','脉脉',
             meta.get('site_name'), presentation.get('site'), source_label(row)]
    if host.endswith('.readthedocs.io'):sites.append(host.split('.')[0])
    if host=='docs.python.org':sites.append('Python')
    # 仅剥离已知站点尾缀，不把文章副标题当网站名删除。
    for site in filter(None, sites):
        title = re.sub(r'\s+(?:[-|–—]+)\s*'+re.escape(str(site))+r'(?:\s+\d+(?:\.\d+){1,3})?(?:\s*(?:documentation|docs|文档))?\s*$', '', title, flags=re.I)
    # 文档题名常用“模块 --- 中文主题”；模块及完整原题仍在证据元数据中。
    title = re.sub(r'^[A-Za-z_][\w.]{0,63}\s+---\s+(?=[\u3400-\u9fff])', '', title)
    title = re.sub(r'\s+[-–—|]+\s+', '：', title)
    return _safe_name(title, (urlsplit(row['source_url']).hostname or '未命名资料'))


def task_display_title(metadata, title):
    """首次创建日固定；重复交付不使用当前日期重命名。"""
    created = metadata.get('created_at')
    try:
        date = datetime.fromisoformat(str(created).replace('Z','+00:00')).astimezone().date().isoformat()
    except (ValueError, TypeError):
        date = datetime.now().astimezone().date().isoformat()
    clean = _safe_name(title,'未命名调研')
    return clean if clean.startswith(date+' ') else date+' '+clean


def calendar_layout(metadata, title):
    """首次创建时固定本地日历；日期在父级，时间用 Windows 安全全角冒号。"""
    try:
        original = metadata.get('original_calendar_at')
        created = datetime.fromisoformat(str(original or metadata.get('created_at')).replace('Z', '+00:00'))
        if original:
            if created.utcoffset() is None:
                raise ValueError('archive_original_time_zone_required')
        else:
            created = created.astimezone()
    except (ValueError,TypeError):
        raise ValueError('archive_original_creation_time_required') from None
    return {'directory_layout':'project-calendar-task-v3', 'directory_year':f'{created.year}年',
        'directory_month':f'{created:%m}月','directory_day':f'{created:%m}月{created:%d}日',
        'calendar_date':created.date().isoformat(),'calendar_offset':created.strftime('%z'),
        'directory_title':f'{created:%H}：{created:%M} '+_safe_name(title,'未命名调研')}


def calendar_parents(context):
    """目录层和所有权共用一个定义，已绑定旧布局不隐式迁移。"""
    layout=context.get('directory_layout')
    if layout not in {'project-year-task-v1','project-year-task-v2','project-calendar-task-v3'}:
        return []
    result=[('year',context['directory_year'])]
    if layout=='project-calendar-task-v3':
        result += [('month',context['directory_month']),('day',context['directory_day'])]
    return result


def _readable_structure(kind, text, meta):
    locations = meta.get('locators') or []
    try:
        json.loads(text)
        blocks=[text]
    except ValueError:
        blocks = [text[item['start']:item['end']] for item in locations] if locations else [text]
    entries = []
    for block in blocks:
        try:
            value = json.loads(block)
        except (ValueError, TypeError):
            raise ValueError('structured_evidence_not_renderable') from None
        entries.extend(value if isinstance(value,list) else [value])
    output=[]
    for i, entry in enumerate(entries,1):
        if not isinstance(entry,dict):
            raise ValueError('structured_evidence_not_renderable')
        if kind=='comments':
            body=next((str(entry[k]) for k in ('content','text','body','message','value') if entry.get(k)), '')
            if not body:raise ValueError('comment_body_missing')
            author=entry.get('author') or entry.get('user') or entry.get('user_name') or '匿名'
            if isinstance(author,dict):author=author.get('name') or author.get('nickname') or '匿名'
            output.append(f'### 评论 {i} · {_safe_name(author,"匿名")}\n')
            # 评论原生身份和回复关系只在正文出现，不进入文件名。
            for key,label in (('comment_id','评论编号'),('id','原始编号'),('parent_comment_id','回复对象'),('parent_id','回复对象'),('created_at','原始时间')):
                if entry.get(key) is not None:output.append(f'{label}：{entry[key]}  ')
            output.extend(['',body,''])
        else:
            rows=entry.get('rows') or entry.get('data') or entry.get('cells')
            columns=entry.get('columns') or entry.get('headers')
            if isinstance(rows,list) and rows:
                if isinstance(rows[0],dict):
                    columns=columns or list(dict.fromkeys(k for row in rows for k in row))
                    rows=[[row.get(k,'') for k in columns] for row in rows]
                if not all(isinstance(row,list) for row in rows):raise ValueError('table_shape_not_renderable')
                width=max(map(len,rows));columns=columns or [f'列 {n+1}' for n in range(width)]
                width=max(width,len(columns));grid=[columns]+rows
                lines=['| '+' | '.join(str(x).replace('|',r'\|').replace('\n','<br>') for x in row+['']*(width-len(row)))+' |' for row in grid]
                lines.insert(1,'| '+' | '.join(['---']*width)+' |');output.extend(lines+[''])
            elif any(isinstance(entry.get(k),str) for k in ('markdown','text','content','value')):
                output.extend([next(entry[k] for k in ('markdown','text','content','value') if isinstance(entry.get(k),str)),''])
            else:
                # 不丢失未知表格字段，降级为可读字段表；机器原件仍保留。
                output.extend([f'### 表格 {i}',*['- '+str(k)+'：'+str(v) for k,v in entry.items()],''])
    return '\n'.join(output).strip()


def _source_markdown_links(text, source_url):
    """只修人读派生件的链接基址，原始版本和代码示例保持原样。"""
    if urlsplit(source_url).scheme not in {'https','http'}:
        return text
    def absolute(target):
        try:return target if urlsplit(target).scheme else urljoin(source_url,target)
        except ValueError:return target
    pattern=re.compile(r'(\[[^\]\n]*\]\()(<[^>\n]+>|[^\s)]+)([^\n)]*\))')
    lines=[];fence=''
    for line in text.splitlines(keepends=True):
        marker=re.match(r'^\s*(`{3,}|~{3,})',line)
        if marker:
            if not fence:fence=marker[1]
            elif marker[1][0]==fence[0] and len(marker[1])>=len(fence):fence=''
            lines.append(line);continue
        if fence:
            lines.append(line);continue
        def rewrite(match):
            target=match[2]
            resolved='<'+absolute(target[1:-1])+'>' if target.startswith('<') else absolute(target)
            return match[1]+resolved+match[3]
        # 保护代码内容但保留其所在链接的语法；按代码段直接切断整行
        # 会漏掉 [代码格式文件名](相对路径) 这种常见 README 链接。
        prefix='\x00kr-inline-'
        while prefix in line:prefix+='-'
        codes={}
        def protect(match):
            token=prefix+str(len(codes))+'\x00'
            codes[token]=match[0]
            return token
        protected=re.sub(r'`+[^`\n]*`+',protect,line)
        protected=pattern.sub(rewrite,protected)
        protected=re.sub(r'^(\s*\[[^\]\n]+\]:\s*)(<[^>\n]+>|\S+)',
            lambda m:m[1]+('<'+absolute(m[2][1:-1])+'>' if m[2].startswith('<') else absolute(m[2])),protected)
        for token,code in codes.items():protected=protected.replace(token,code)
        lines.append(protected)
    return ''.join(lines)


def readable_asset(assets, row):
    """人读派生件保留父版本；机器资产从展示排除，不能改扩展名冒充正文。"""
    kind=row['kind'];meta=json.loads(row['metadata']);text=assets._verified_text(row)
    from kr_core.evidence_coverage import body_observation, DIAGNOSTIC_ASSET_KINDS
    observation = body_observation({'title':row['title'], 'content':text, 'metadata':meta})
    if observation['missing_reason']:
        return None, '诊断页面（非正文）：' + observation['missing_reason']
    if kind in {'transcript_map','images','media_manifest'}:
        return None, '仅供机器定位或媒体引用'
    if kind in DIAGNOSTIC_ASSET_KINDS:
        return None, '已保存的机器诊断回执（非正文，不生成重复资料）'
    if kind in {'academic_card','answer_directory'}:
        return None, '候选或目录（非正文，保留固定版本）：' + kind
    if kind not in {'content','host_snapshot','video_description','transcript','ocr_text','pdf_text','document_text','academic_fulltext','readable_text','comments','tables','report'}:
        return None, '正文转换失败：未知资料类型，需显式提供正文转换：' + kind
    rendered=text
    if kind in {'comments','tables'}:
        rendered=_readable_structure(kind,text,meta)
    elif meta.get('content_format')=='html' or re.match(r'\s*(?:<!doctype\s+html|<html\b)',text,re.I):
        from generic_web.collector import _collect_from_html, GenericWebError
        from generic_web.models import GenericWebRequest
        try:
            rendered=_collect_from_html(GenericWebRequest(url=row['source_url']),html=text,final_url=row['source_url'],status_code=200,content_type='text/html',collector='archive_html').content
        except GenericWebError as exc:
            raise ValueError('html_body_unavailable') from exc
    github=(meta.get('provenance') or {}).get('github') or {}
    if kind!='report' and (meta.get('content_format')=='markdown' or github.get('object_kind')=='readme' or rendered!=text):
        rendered=_source_markdown_links(rendered,row['source_url'])
    from kr_core.source_urls import public_document_text
    projected=public_document_text(rendered)
    projection_transforms=['protected_source_urls_redacted'] if projected!=rendered else []
    rendered=projected
    if rendered==text:return row, ''
    derived=assets.put(row['source_url'],rendered,kind='readable_text',title=row['title'],metadata={
        **{k:v for k,v in meta.items() if k!='locators'},'parent_version_id':row['version_id'],
        'original_kind':kind,'original_captured_at':meta.get('original_captured_at') or meta.get('read_at') or row['captured_at'],
        'source_extractor':meta.get('source_extractor') or meta.get('extractor',''),
        'projection_transforms':projection_transforms,'extractor':'readable-archive/v4-public-projection','derived_from':[row['version_id']]})
    with assets.connection() as c:
        return dict(c.execute('SELECT * FROM assets WHERE version_id=?',(derived['version_id'],)).fetchone()), ''


def _presentation_kind(row, meta):
    if meta.get('extractor') == 'research-intake/v1:excerpt':
        return 'excerpt'
    kind=meta.get('original_kind') or row['kind']
    return meta.get('source_role') if kind=='content' and meta.get('source_role') in {'transcript','ocr_text','abstract','index','description'} else kind


def processing_description(row, meta):
    kind=_presentation_kind(row, meta)
    if kind=='host_snapshot':return '宿主实际可见文字快照（声明来源，非KR原生采集或全文保证）'
    if kind == 'video_description':
        return '视频平台简介（元数据层）'
    if kind in {'description','abstract','index'}:
        return {'description':'简介提取（非正文）','abstract':'摘要提取（非全文）','index':'目录提取（非正文）'}[kind]
    method=meta.get('processing_method')
    if method:return str(method).replace('\n',' ')[:160]
    if kind=='transcript':
        source=str(meta.get('transcript_source') or meta.get('source_kind') or meta.get('extractor') or '')
        if source == 'browser_link_youtube_dom':
            return '日常 Chrome 页面文字记录（完整性未核实）'
        if source in {'bilibili_subtitle','youtube_transcript_api','youtube_transcript_api_fallback','youtube_captions'}:
            return '读取平台字幕（'+source+'）'
        if any(word in source.lower() for word in ('asr','sherpa','whisper','qwen3')):
            return '音频语音转写（'+source+'）'
        return '字幕或语音转写（具体方式未记录）'
    extractor=str(meta.get('source_extractor') or meta.get('extractor') or '')
    if kind=='ocr_text':return '画面文字识别（'+extractor+'）' if extractor else '画面文字识别（引擎未记录）'
    if kind in {'pdf_text','document_text','academic_fulltext'}:return '文档正文抽取'+('（'+extractor+'）' if extractor else '')
    return '正文抽取'+('（'+extractor+'）' if extractor else '（工具未记录）')


def asset_header(row, *, include_title=False):
    meta=json.loads(row['metadata'])
    original=meta.get('original_captured_at') or meta.get('fetched_at') or meta.get('read_at')
    if isinstance(original,(int,float)):
        original=datetime.fromtimestamp(original,timezone.utc).isoformat()
    kind=_presentation_kind(row,meta)
    labels={'excerpt':'摘录（非全文）','host_snapshot':'宿主可见文字','content':'正文','video_description':'视频简介','description':'简介','abstract':'摘要','index':'目录','transcript':'转写或字幕','ocr_text':'识图文字','comments':'评论','tables':'表格','pdf_text':'文档正文','document_text':'文档正文','academic_fulltext':'论文正文','readable_text':'整理正文'}
    coverage={'host_visible_excerpt':'宿主可见摘录（非全文）','host_visible_page_text':'宿主可见页面文字（不保证全文）','complete':'完整','partial':'部分','unknown':'未核验','complete_selectable_text':'完整可选文字'}
    observed_coverage=meta.get('coverage')
    if isinstance(observed_coverage,dict):
        # 评论等公共合同提供结构化覆盖，不能把dict当作映射键。
        coverage_label='；'.join(str(key)+'：'+str(value) for key,value in observed_coverage.items()) or '未核验'
    else:
        coverage_label=coverage.get(str(observed_coverage),'未核验')
    site=(meta.get('source_presentation') or {}).get('site') or meta.get('site_name') or urlsplit(row['source_url']).hostname or '本地资料'
    clean=lambda value: str(value).replace('\n',' ').replace('\r',' ')
    title=f'## {display_subject(row)}\n\n' if include_title else ''
    provenance=meta.get('provenance') or {}
    attribution='；'.join(label+'：'+clean(provenance[key]) for key,label in
        (('publisher','发布者'),('author','署名'),('published_at','原文时间')) if provenance.get(key))
    context = []
    academic = provenance.get('academic')
    if isinstance(academic,dict):
        provenance = {**academic,**provenance}
    if meta.get('source_platform') == 'academic' or kind == 'academic_fulltext' or provenance.get('doi') or academic:
        context.extend(label+'：'+clean(provenance[key])[:160] for key,label in
                       (('doi','DOI'),('year','年份'),('version','版本'),('location_provider','全文来源'))
                       if provenance.get(key) and provenance[key] != 'unknown')
    if kind == 'transcript':
        if meta.get('transcript_source'):
            context.append('字幕或转写来源：'+clean(meta['transcript_source'])[:100])
        if meta.get('part_count'):
            context.append('分P数：'+clean(meta['part_count']))
        if meta.get('segment_count'):
            context.append('分段数：'+clean(meta['segment_count']))
    if kind == 'comments':
        scope = provenance.get('comments_metadata') or {}
        context.append('评论范围：'+('已读完请求窗口' if scope.get('request_window_complete') is True else '部分或未核实'))
        context.append('不代表全站意见')
    salary = provenance.get('salary_observation') or {}
    salary_source = {'primary_jsonld':'岗位结构化原文','page_dom':'原页可读文字','rendered_region_ocr':'同页薪资区域 OCR'}.get(salary.get('source'))
    return (title+'> [!info] 资料摘要\n'
            f'> 来源网站：{clean(site)} · [原文](<{row["source_url"].replace(">","%3E").replace(chr(10),"")}>)\n'
            + ('> '+'；'.join(context)+'\n' if context else '')
            + (f'> {attribution}\n' if attribution else '')
            + (f'> 薪资：{clean(salary["text"])}（{salary_source}）\n' if salary_source and salary.get('text') else '') +
            f'> 处理方式：{clean(processing_description(row,meta))}\n'
            f'> 资料内容：{labels.get(kind,kind)}；语言：{clean(meta.get("language") or "未标注，保持原文")}；完整性：{clean(coverage_label)}\n'
            f'> 采集时间：{clean(original or "未记录")}\n\n---\n\n')


class ResearchArchive:
    def __init__(self, store):
        self.store = store
        self.assets = store.assets
        self.root = store.root

    def _connection(self):
        return self.store.connection()

    @contextmanager
    def _assets_connection(self):
        with self.assets.connection() as conn:
            conn.create_function('kr_project_id', 1, canonical_project_id, deterministic=True)
            yield conn

    def _ensure(self):
        with self._connection() as c:
            c.executescript('''
            CREATE TABLE IF NOT EXISTS research_context(task_id TEXT PRIMARY KEY,payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS archive_report_drafts(task_id TEXT PRIMARY KEY,payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS archive_rounds(id TEXT PRIMARY KEY,task_id TEXT NOT NULL,watermark INTEGER NOT NULL,payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS archive_members(round_id TEXT NOT NULL,ordinal INTEGER NOT NULL,version_id TEXT NOT NULL,PRIMARY KEY(round_id,ordinal));
            CREATE TABLE IF NOT EXISTS archive_parts(round_id TEXT NOT NULL,ordinal INTEGER NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(round_id,ordinal));
            CREATE TABLE IF NOT EXISTS archive_display_names(owner TEXT PRIMARY KEY,parent TEXT NOT NULL,name_key TEXT NOT NULL,payload TEXT NOT NULL,UNIQUE(parent,name_key));
            CREATE INDEX IF NOT EXISTS archive_parts_version ON archive_parts(json_extract(payload,'$.version_id'));
            ''')

    def _owner_key(self, root, owner):
        with self._connection() as conn:
            return self._owner_key_in(conn, root, owner)

    @staticmethod
    def _owner_key_in(conn, root, owner):
        from runtime.knowledge_delivery import identity
        root = Path(root)
        fingerprint, canonical = identity(root), str(root).casefold()
        if conn.execute("SELECT 1 FROM sqlite_master WHERE name='archive_root_aliases'").fetchone():
            row = conn.execute('SELECT identity,canonical_path,canonical_identity FROM archive_root_aliases WHERE root=?', (str(root),)).fetchone()
            if row:
                if json.loads(row[0]) != fingerprint:
                    raise ValueError('destination_identity_changed')
                canonical, fingerprint = row[1].casefold(), json.loads(row[2])
        return sha(encoded([fingerprint, canonical, owner]).encode())

    def local_root_conflict(self, root, project):
        """A revoked grant still identifies the local folder used by an older task."""
        from runtime.knowledge_delivery import identity
        with closing(sqlite3.connect(self.store.db.resolve().as_uri()+'?mode=ro', uri=True)) as conn:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='research_context'").fetchone():
                return False
            rows = conn.execute("""SELECT DISTINCT g.root, g.identity, g.project, json_extract(c.payload,'$.project_id')
                FROM research_context c JOIN grants g ON g.id=json_extract(c.payload,'$.local_grant_id')""")
            for prior, pinned, owner, recorded in rows:
                other = canonical_project_id(recorded or '')
                if other and other != project and other == canonical_project_id(owner) and Path(prior) == root:
                    if encoded(identity(root)) == pinned:
                        return True
        return False

    def check_project_folder(self, root, leaf, project):
        """Check an explicit target without creating directories, scanning the vault or claiming a name."""
        from runtime.knowledge_delivery import identity
        if _safe_name(leaf) != leaf:
            raise ValueError('vault_project_dir_requires_human_readable_names')
        target = guarded_path(root, root / leaf)
        if target.exists() and not target.is_dir():
            raise ValueError('vault_project_directory_occupied')
        with closing(sqlite3.connect(self.store.db.resolve().as_uri()+'?mode=ro', uri=True)) as conn:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='archive_display_names'").fetchone():
                return
            keys = self._scope_owner_keys(conn, root, ['project', project])
            claimed = conn.execute('SELECT owner FROM archive_display_names WHERE parent=? AND name_key=?',
                                   (str(root).casefold(), leaf.casefold())).fetchone()
            if claimed and claimed[0] not in keys:
                raise ValueError('archive_project_directory_already_bound')
            record = self._scope_record(conn, keys)[1]
            if record:
                bound = json.loads(record[0])
                path = guarded_path(root, Path(bound['path']))
                if target not in (path, Path(bound.get('binding_path') or path)):
                    raise ValueError('archive_project_target_changed')
                if not path.is_dir() or (bound.get('identity') and identity(path) != bound['identity']):
                    raise ValueError('destination_identity_changed')

    def _scope_owner_keys(self, conn, root, logical_owner):
        keys = [self._owner_key_in(conn, root, logical_owner)]
        if logical_owner[0] in {'project', 'year', 'month', 'day'}:
            aliases = conn.execute("SELECT DISTINCT coalesce(json_extract(payload,'$.project_id'),'') FROM research_context")
            keys.extend(self._owner_key_in(conn, root, [logical_owner[0], alias, *logical_owner[2:]])
                        for (alias,) in aliases if alias != logical_owner[1]
                        and canonical_project_id(alias) == canonical_project_id(logical_owner[1]))
        return keys

    @staticmethod
    def _scope_record(conn, keys):
        matches = [(key, found) for key in keys
                   for found in conn.execute('SELECT payload FROM archive_display_names WHERE owner=?', (key,))]
        if len(matches) > 1 and len({str(Path(json.loads(row[0])['path'])).casefold() for _, row in matches}) > 1:
            raise ValueError('archive_project_alias_conflict_requires_explicit_resolution')
        return matches[0] if matches else (keys[0], None)

    def _display_path(self, root, parent, owner, title, *, directory=False, suffix='', explicit_directory=None):
        """自然名称只负责展示；持久占位和文件身份在KR内，重试不重新起名。"""
        from runtime.knowledge_delivery import identity
        self._ensure();root=Path(root);parent=Path(parent)
        guarded_path(root,parent/'__kr_display_scope__');parent=parent.resolve()
        project=owner[0]=='project'
        logical_owner=owner
        explicit=guarded_path(root,explicit_directory) if explicit_directory is not None else None
        with file_write_lock(self.root/'archive-display-names'):
            with self._connection() as c:
                owner, row = self._scope_record(c, self._scope_owner_keys(c, root, logical_owner))
            if row:
                record=json.loads(row[0]);path=Path(record['path'])
                if directory:
                    old_path=path
                    if project:record.setdefault('binding_path',str(path))
                    path=self._find_committed(root,record)
                    if explicit is not None and explicit not in {old_path,path,Path(record.get('binding_path') or old_path)}:raise ValueError('archive_project_target_changed')
                    updated=encoded(record)
                    if updated!=row[0]:
                        with self._connection() as c:
                            c.execute('UPDATE archive_display_names SET payload=? WHERE owner=?',(updated,owner))
                return guarded_path(root,path)
            if explicit is not None:
                # 目录归属由调用方明确给出；只绑定目录，不改已有文件。
                with _parents(root,explicit):pass
                if not explicit.is_dir():raise ValueError('archive_project_requires_directory')
                record={'path':str(explicit),'identity':identity(explicit)}
                with self._connection() as c:
                    # 同一状态内不同稳定项目不能悄悄认领同一路径。
                    if c.execute('SELECT 1 FROM archive_display_names WHERE parent=? AND name_key=?',(str(explicit.parent).casefold(),explicit.name.casefold())).fetchone():
                        raise ValueError('archive_project_directory_already_bound')
                    c.execute('INSERT INTO archive_display_names VALUES(?,?,?,?)',(owner,str(explicit.parent).casefold(),explicit.name.casefold(),encoded(record)))
                return explicit
            name=_safe_name(title,'未命名调研' if directory else '未命名资料')
            if suffix and name.casefold().endswith(suffix.casefold()):name=name[:-len(suffix)] or '资料'
            available=230-len(str(parent))-len(suffix)-12
            if available<8:raise ValueError('display_path_too_long_choose_shorter_destination')
            name=name[:min(48,available)].rstrip(' .')
            for number in range(1,10001):
                candidate=name+(f'（{number}）' if number>1 else '')+suffix
                path=parent/candidate;key=candidate.casefold()
                with self._connection() as c:
                    used=c.execute('SELECT 1 FROM archive_display_names WHERE parent=? AND name_key=?',(str(parent).casefold(),key)).fetchone()
                if path.exists() or used:
                    if project:raise ValueError('project_directory_exists_bind_context_with_vault_project_dir')
                    continue
                record={'path':str(path)}
                if directory:
                    with _parents(root,parent):
                        try:path.mkdir()
                        except FileExistsError:continue
                        record['identity']=identity(path)
                with self._connection() as c:
                    c.execute('INSERT INTO archive_display_names VALUES(?,?,?,?)',(owner,str(parent).casefold(),key,encoded(record)))
                return path
        raise ValueError('display_name_collision_limit_choose_clearer_title')

    def _task_directory(self, context):
        root=self._grant(context['vault_grant_id'],context['project_id'])
        if context.get('display_layout') not in {'human-v1',DISPLAY_LAYOUT}:return root/context['vault_relative']
        project=context.get('vault_project_dir','')
        parent=self._display_path(root,root,['project',context['project_id']],context['project_name'],directory=True,
            explicit_directory=root/project if project else None)
        for level,name in calendar_parents(context):
            owner=[level,context['project_id'],context['directory_year']]
            if level in {'month','day'}:owner.append(context['directory_month'])
            if level=='day':owner.append(name)
            parent=self._display_path(root,parent,owner,name,directory=True)
        title=context.get('directory_title') or context['task_title']
        path=self._display_path(root,parent,['task',context['project_id'],context['task_id']],title,directory=True)
        context['vault_relative']=str(path.relative_to(root))
        return path

    def _context(self, task):
        # 查询只读，不建库、不修复、不排队。
        if not self.store.db.is_file():
            return None
        with closing(sqlite3.connect(self.store.db.resolve().as_uri()+'?mode=ro', uri=True)) as c:
            if not c.execute("SELECT 1 FROM sqlite_master WHERE name='research_context'").fetchone():
                return None
            row = c.execute('SELECT payload FROM research_context WHERE task_id=?', (task,)).fetchone()
        return json.loads(row[0]) if row else None

    def _save(self, context, *, draft=None, clear_draft=False):
        with self._connection() as c:
            if draft is not None:
                c.execute('INSERT INTO archive_report_drafts VALUES(?,?)', (context['task_id'], encoded(draft)))
            if clear_draft:
                c.execute('DELETE FROM archive_report_drafts WHERE task_id=?', (context['task_id'],))
            c.execute('INSERT INTO research_context VALUES(?,?) ON CONFLICT(task_id) DO UPDATE SET payload=excluded.payload', (context['task_id'], encoded(context)))

    def _grant(self, grant_id, project):
        from types import SimpleNamespace
        return self.store._grant(SimpleNamespace(grant_id=grant_id, project_id=project))

    def _project_vault_required(self, project):
        if not self.store.db.is_file() or not self._has_contexts():
            return False
        with closing(sqlite3.connect(self.store.db.resolve().as_uri()+'?mode=ro', uri=True)) as conn:
            return any(canonical_project_id(value.get('project_id', '')) == canonical_project_id(project)
                       and _vault_required(value)
                       for (raw,) in conn.execute('SELECT payload FROM research_context')
                       for value in [json.loads(raw)])

    def bind(self, request):
        self._ensure()
        with file_write_lock(self.root/('archive-'+sha(request.task_id.encode()))):
            task_record = self._ledger(request.task_id)
            local_only = bool(task_record.get('archive_local_only'))
            if local_only and (request.vault_grant_id or request.vault_required or request.vault_project_dir):
                raise ValueError('research_task_local_only')
            local = self._grant(request.local_grant_id, request.project_id)
            target = guarded_path(local, request.local_report_path)
            # Compare existing explicit bindings, never infer project identity
            # from KR's process cwd, installation path, or a research title.
            conflicts = self.local_root_conflict(local, request.project_id)
            if conflicts and not request.allow_shared_local_root:
                raise ValueError('local_root_project_identity_conflict')
            if target.suffix.lower() != '.md':
                raise ValueError('local_report_must_be_markdown')
            vault = self._grant(request.vault_grant_id, request.project_id) if request.vault_grant_id else None
            old = self._context(request.task_id)
            required = bool(vault or request.vault_required is True or
                            (old and _vault_required(old)) or
                            (not local_only and request.vault_required is None and self._project_vault_required(request.project_id)))
            if required and not vault:
                raise ValueError('vault_grant_required')
            if request.vault_project_dir:
                if not vault:
                    raise ValueError('vault_grant_required')
                guarded_path(vault, vault/request.vault_project_dir)
            context = request.model_dump(exclude={'action', 'adopt_legacy_scopes'})
            context.update(local_report_path=str(target), context_revision=1, summary='summary_pending', research='open', report=None,
                local={'status':'pending'}, vault={'status':'pending' if vault else 'not_configured'}, last_watermark=0,
                observed_revision=0, retry_at=0, attempts=0, error_code='', remote_synced='not_applicable',display_layout=DISPLAY_LAYOUT,
                vault_required=required,
                directory_title=task_display_title(task_record,request.task_title))
            context['project_identity']={'source':'explicit_shared_local_root' if conflicts else 'explicit_project_binding',
                'host_verified':False,'project_id':request.project_id,'local_root':str(local)}
            if not old:context.update(calendar_layout(task_record,request.task_title))
            context['vault_relative']=str(Path(request.vault_project_dir or _safe_name(request.project_name,'未命名项目'))/_safe_name(request.task_title,'未命名调研'))
            if old:
                if canonical_project_id(old.get('project_id', '')) != request.project_id:
                    raise ValueError('research_project_mismatch_use_new_task')
                prior_project=Path(old['vault_relative']).parent
                for _ in calendar_parents(old):prior_project=prior_project.parent
                if request.vault_project_dir and str(Path(request.vault_project_dir)) not in {
                    str(prior_project), str(Path(old.get('vault_project_dir') or prior_project))}:
                    raise ValueError('archive_target_changed')
                context['vault_relative']=old['vault_relative']
                for field in ('local_report_path','vault_relative'):
                    if old[field] != context[field]:
                        raise ValueError('archive_context_immutable_use_explicit_relocation')
                # 再授权只更新授权句柄；输出身份和目录不随随机grant变化。
                for field in ('local_grant_id','vault_grant_id'):
                    if old.get(field):
                        prior_root = self._grant_root_even_revoked(old[field], request.project_id)
                        next_root = self._grant(context[field], request.project_id)
                        if stable_target(prior_root,request.project_id) != stable_target(next_root,request.project_id):
                            raise ValueError('archive_target_changed')
                if vault and not old.get('vault_grant_id'):
                    old['vault'] = {'status': 'pending'}
                if old.get('error_code') == 'destination_not_authorized':
                    # Both current grants and original target identities were checked above.
                    old.update(error_code='', failure_kind='', attempts=0, retry_at=0)
                old.update(project_name=request.project_name, task_title=request.task_title,
                    local_grant_id=request.local_grant_id, vault_grant_id=request.vault_grant_id,
                    vault_project_dir=request.vault_project_dir or old.get('vault_project_dir',''),
                    vault_required=bool(required or _vault_required(old)),
                    context_revision=old['context_revision']+1)
                old['summary'] = _terminal_summary(old)
                context = old
            self._bind_ledger(request,validate_only=True)
            if not old and vault:
                if request.vault_project_dir and any(_safe_name(part)!=part for part in Path(request.vault_project_dir).parts):
                    raise ValueError('vault_project_dir_requires_human_readable_names')
                self._task_directory(context)
            with self._assets_connection() as c:
                all_scope_projects=[row[0] for row in c.execute('SELECT DISTINCT project_id FROM asset_scopes WHERE task_id=?',(request.task_id,)).fetchall()]
                foreign=[(project,) for project in all_scope_projects if canonical_project_id(project) != request.project_id]
                if foreign:
                    names={row[0] for row in foreign}
                    if not request.adopt_legacy_scopes or not {canonical_project_id(name) for name in names} <= {'',request.project_id,canonical_project_id(request.project_name)}:
                        raise ValueError('legacy_scope_requires_explicit_adoption')
                # 同一稳定身份的大小写旧scope随显式bind统一；不重算旧目录owner。
                scope_project = context['project_id']
                if foreign or any(project != scope_project for project in all_scope_projects):
                    c.execute('INSERT OR IGNORE INTO asset_scopes SELECT version_id,?,task_id FROM asset_scopes WHERE task_id=?',(scope_project,request.task_id))
                    c.execute('DELETE FROM asset_scopes WHERE task_id=? AND project_id!=?',(request.task_id,scope_project))
            self._bind_ledger(request)
            context.pop('restored_requires_reauthorization',None)
            self._save(context)
        self._wake()
        return self.status(request.task_id)

    def _grant_root_even_revoked(self, grant, project):
        with self._connection() as c:
            row = c.execute('SELECT root,identity,project FROM grants WHERE id=?',(grant,)).fetchone()
        from runtime.knowledge_delivery import identity
        if not row or canonical_project_id(row[2])!=canonical_project_id(project) or encoded(identity(row[0]))!=row[1]:
            raise ValueError('destination_identity_changed')
        return Path(row[0])

    def _bind_ledger(self, request, *, validate_only=False):
        from runtime import research_ledger as ledger
        with ledger._ledger_guard(request.task_id):
            item = ledger._read(request.task_id)
            if not item or item.get('research_task_id')!=request.task_id:
                raise ValueError('research_task_required')
            if item.get('project_id') and canonical_project_id(item['project_id'])!=request.project_id:
                raise ValueError('research_project_mismatch_use_new_task')
            # 没有ID的历史任务只能显式接纳，不从名字猜测。
            if not item.get('project_id') and (item.get('project_name') or '') and not request.adopt_legacy_scopes:
                raise ValueError('legacy_project_requires_explicit_adoption')
            if validate_only:return
            item.update(project_id=request.project_id,project_name=request.project_name,report_obligation='required')
            ledger._write(item)

    def _report_path_gap(self, context):
        """Check only pinned report endpoints; relocation and repair require an explicit operation."""
        from types import SimpleNamespace
        from runtime.knowledge_delivery import identity
        for side in ('local', 'vault'):
            record = context.get(side) or {}
            if record.get('status') != 'local_committed':
                continue
            grant = SimpleNamespace(grant_id=context.get(side + '_grant_id'), project_id=context['project_id'])
            try:
                root = self.store._grant(grant, read_only=True)
                path = guarded_path(root, Path(record.get('path') or ''))
                if not path.is_file():
                    return side + '_destination_missing'
                if record.get('identity') and identity(path) != record['identity']:
                    return side + '_destination_replaced'
            except (OSError, ValueError, sqlite3.Error):
                return side + '_destination_unverified'
        return ''

    def status(self, task):
        context=self._context(task)
        if context is None:
            return {'status':'context_pending','task_id':task,'missing_fields':['project_id','local_grant_id','local_report_path'],
                'summary':'summary_pending','completion':'incomplete','delivery_gap':'archive_context_missing',
                'next_action':'bind_context_with_Codex_selected_project_and_targets'}
        # A read must not perpetuate a legacy false-success flag, nor mutate the
        # saved report/targets. Endpoint observations are the completion facts.
        if 'vault_required' not in context:
            context['vault_required']=_vault_required(context) or self._project_vault_required(context['project_id'])
        context['summary'] = _terminal_summary(context)
        gap = ('vault_grant_required' if _vault_required(context) and not context.get('vault_grant_id') else '')
        if gap:
            context['summary'] = 'registered' if context.get('report') else 'summary_pending'
        rounds=[]
        with closing(sqlite3.connect(self.store.db.resolve().as_uri()+'?mode=ro',uri=True)) as c:
            pending=c.execute("SELECT COUNT(*) FROM archive_rounds WHERE task_id=? AND COALESCE(json_extract(payload,'$.role'),'archive')!='selection' AND (json_extract(payload,'$.status')!='local_committed' OR (? AND json_extract(payload,'$.target')='kr_evidence_store'))",(task,bool(context.get('vault_grant_id')))).fetchone()[0]
            conversion_gaps=sum(number for (raw,) in c.execute('SELECT payload FROM archive_rounds WHERE task_id=?',(task,)) for reason,number in json.loads(raw).get('skipped_assets',{}).items() if reason.startswith('正文转换失败'))
            for row in c.execute("SELECT id,payload FROM archive_rounds WHERE task_id=? AND COALESCE(json_extract(payload,'$.role'),'archive')!='selection' ORDER BY watermark DESC LIMIT 10",(task,)):
                item=json.loads(row[1]);rounds.append({'round_id':row[0],**{key:item.get(key) for key in ('status','count','path','watermark','navigation','skipped_assets','skipped_asset_samples')}})
        pending+=int(self._content_watermark(context)>context['last_watermark'])
        complete=context.get('summary') in {'delivered','local_only'} and not pending and not conversion_gaps and not gap and not context.get('error_code')
        endpoint_gap = self._report_path_gap(context) if context['summary'] in ('delivered', 'local_only') else ''
        if endpoint_gap:
            gap = endpoint_gap
            context['summary'] = 'registered'
            complete = False
        fixed_review=(context.get('report') or {}).get('review_snapshot')
        current_review=None
        review_stale=False
        if fixed_review and (context.get('report') or {}).get('include_review',fixed_review.get('full_text_review')!='not_requested'):
            from runtime.research_index import ResearchIndex
            from runtime.research_reviews import state
            index=ResearchIndex()
            with index.connection() as conn:
                snap=state(index,conn,task,self.assets)
            reviewed=any(r['_kind']=='report_review' and r['report_sha256']==fixed_review['body_sha256']
                and r['baseline']==snap['baseline'] for r in snap['records'])
            current_review={'baseline':snap['baseline'],'full_text_review':'recorded' if reviewed else 'unreviewed_or_stale'}
            review_stale=any(current_review[k]!=fixed_review.get(k) for k in current_review)
        elif fixed_review:
            current_review={'full_text_review':'not_requested'}
        return {key:context.get(key) for key in ('task_id','project_id','project_name','project_identity','context_revision','summary','research','local','vault','vault_required','report','error_code','failure_kind','retry_at','remote_synced')} | {'status':'tracked','rounds':rounds,'report_count':len(context.get('report_history',[]))+(1 if context.get('report') else 0),
            'completion':'complete' if complete else 'incomplete',
            'delivery_gap':gap,'delivery_receipt':{
                'project_id':canonical_project_id(context['project_id']), 'task_id':task,
                'local':{'grant_id':context['local_grant_id'], 'path':(context.get('report') or {}).get('local_report_path') or context['local_report_path'], **context['local']},
                'vault':{'grant_id':context.get('vault_grant_id',''), 'relative_path':context.get('vault_relative','') if context.get('vault_grant_id') else '', **context['vault']},
                'summary':context['summary'],'vault_required':_vault_required(context)},
            'review_projection_stale':review_stale,'current_review':current_review,
            'source_delivery':{'status':'pending' if pending else 'incomplete' if conversion_gaps else 'vault_committed' if context.get('vault_grant_id') else 'retained_in_kr','pending_rounds':pending,'conversion_gaps':conversion_gaps},
            'retryable':bool(context.get('error_code') and context.get('failure_kind')=='retryable'),
            'next_action':('inspect_original_report_destination_without_recreation' if endpoint_gap else 'bind_context_with_explicit_vault_grant' if gap else 'resolve_lock_or_space_then_retry_archive_same_fixed_version' if context.get('failure_kind')=='retryable' else 'preserve_user_files_inspect_conflict_then_explicitly_rebind_report_output' if context.get('error_code') else 'submit_new_report_id_and_explicit_local_path_for_updated_review' if review_stale else 'submit_report' if context['summary']=='summary_pending' else 'read_fixed_report_or_continue_research'),
            'new_evidence_after_report':bool(context.get('report') and self._content_watermark(context)>context['report'].get('source_watermark',0)),'read_only':True}

    def _wake(self):
        # 使用已存在的内核维护线程；测试或独立库调用不隐式启动运行环境。
        from runtime.task_service import _MAINTENANCE, _MAINTENANCE_LOCK
        with _MAINTENANCE_LOCK:
            for state in _MAINTENANCE.values():
                state['keep_alive'] = True

    def register_and_attach(self, request):
        from runtime.knowledge import prepare_registered_report
        task = request.task_id
        inputs = request.model_dump(exclude={'action', 'defer_delivery'})
        with file_write_lock(self.root/('archive-'+sha(task.encode()))):
            context = self._context(task)
            if not context or canonical_project_id(context['project_id']) != request.project_id:
                raise ValueError('research_project_mismatch_use_new_task')
            self._ensure()
            self._materialize_report_draft(context)
            draft = prepare_registered_report(assets=self.assets, **inputs)
            fixed = context.get('report')
            if fixed:
                # Content, report ID and provenance are all part of the fixed identity.
                if fixed['report_id'] != request.report_id or fixed['sha256'] != request.input_sha256:
                    raise ValueError('report_id_already_fixed_use_new_report_id_and_explicit_path')
                with self._assets_connection() as c:
                    row = dict(c.execute('SELECT * FROM assets WHERE version_id=?', (fixed['version_id'],)).fetchone())
                    self.assets.assert_available(c, row)
                    self.assets._verified_text(row)
                    if json.loads(row['metadata']).get('extractor') != draft['metadata']['extractor']:
                        raise ValueError('report_id_already_fixed_use_new_report_id_and_explicit_path')
                    ref = self.assets._ref(row)
            else:
                draft['report'] = {'report_id': request.report_id, 'sha256': request.input_sha256,
                                   'source_watermark': self._content_watermark(context)}
                draft['reference_versions'] = draft['metadata']['derived_from']
                context.update(report_draft=True, summary='registered', retry_at=0, error_code='', failure_kind='')
                self._save(context, draft=draft)
                ref = self._materialize_report_draft(context)
        self._wake()
        return {'status':'registered', 'asset':ref, 'input_sha256':request.input_sha256,
                'evidence_assets':[ref], 'archive':self.run(task)}

    def rebind_report_output(self, request):
        """只有显式新目标才补交；撤销/删除或人工修改从不触发自动另存。"""
        with file_write_lock(self.root/('archive-'+sha(request.task_id.encode()))):
            context=self._context(request.task_id)
            if not context or canonical_project_id(context['project_id'])!=request.project_id:raise ValueError('research_project_mismatch_use_new_task')
            if not context.get('report'):raise ValueError('fixed_report_required')
            if not request.local_report_path and not request.vault_report_path:raise ValueError('explicit_new_report_path_required')
            previous={key:context[key].copy() for key in ('local','vault')}
            targets=[]
            for kind,path,grant in [('local',request.local_report_path,context['local_grant_id']),('vault',request.vault_report_path,context['vault_grant_id'])]:
                if not path:continue
                root=self._grant(grant,request.project_id);target=guarded_path(root,path)
                if target.exists() or target.suffix.lower()!='.md':raise ValueError('new_markdown_destination_required')
                targets.append((kind,target))
            for kind,target in targets:
                context[kind]={'status':'pending'}
                context['report'][kind+'_report_path']=str(target)
            context.setdefault('previous_report_targets',[]).append(previous)
            context.update(error_code='',retry_at=0,summary='registered',context_revision=context['context_revision']+1)
            self._save(context)
        return self.run(request.task_id,retry=True)

    def _materialize_report_draft(self, context):
        # Store the projected body and delivery intent together before touching
        # the separate evidence database. Both evidence writes are idempotent.
        if not context.get('report_draft'):
            return
        with self._connection() as conn:
            row = conn.execute('SELECT payload FROM archive_report_drafts WHERE task_id=?',
                               (context['task_id'],)).fetchone()
        if not row:
            raise ValueError('report_draft_missing')
        draft = json.loads(row[0])
        report = draft['report']
        project, task = context['project_id'], context['task_id']
        ref = self.assets.put(report_source(project,task,report['report_id']), draft['content'], kind='report',
                              title=draft['title'], metadata=draft['metadata'])
        versions = [ref['version_id'], *draft.get('reference_versions', [])]
        self.assets.reference_many(versions, task, project_id=project, task_id=task)
        promoted = dict(context, report=dict(report, version_id=ref['version_id']), summary='registered')
        promoted.pop('report_draft')
        self._save(promoted, clear_draft=True)
        context.clear()
        context.update(promoted)
        return ref

    def _vault_report_path(self, context, root):
        report = context['report']
        if report.get('vault_report_path'):
            return Path(report['vault_report_path'])
        folder = self._task_directory(context)
        if 'vault_name' not in report:
            owner = ['report', context['project_id'], context['task_id'], report['report_id']]
            title = report.get('vault_title', '总报告')
            report['vault_name'] = self._display_path(root, folder, owner, title, suffix='.md').name
            self._save(context)
        return folder / report['vault_name']

    def submit(self, request):
        with file_write_lock(self.root/('archive-'+sha(request.task_id.encode()))):
            context=self._context(request.task_id)
            if not context:
                raise ValueError('bind_archive_context_first')
            if canonical_project_id(context['project_id'])!=request.project_id:
                raise ValueError('research_project_mismatch_use_new_task')
            self._materialize_report_draft(context)
            body=request.content
            if request.input_path:
                path=guarded_path(self._grant(context['local_grant_id'],request.project_id),request.input_path,require_file=True)
                if path.suffix.lower()!='.md':raise ValueError('local_report_must_be_markdown')
                with path.open('rb') as handle:original=handle.read(8*1024*1024+1)
                if len(original)>8*1024*1024:raise ValueError('report_too_large')
                if sha(original)!=request.input_sha256:raise ValueError('input_changed')
                body=original.decode('utf-8')
            elif request.source_version_id:
                with self._assets_connection() as c:
                    row=c.execute('SELECT a.* FROM assets a JOIN asset_scopes s USING(version_id) WHERE a.version_id=? AND a.kind=? AND s.task_id=? AND kr_project_id(s.project_id)=kr_project_id(?)',
                        (request.source_version_id,'report',request.task_id,request.project_id)).fetchone()
                    if not row:raise ValueError('report_version_outside_task')
                    body=self.assets._verified_text(dict(row))
            if not body:raise ValueError('report_content_required')
            input_sha=sha(body.encode('utf-8'))
            replacing=bool(request.replace_pending_report_version)
            if replacing and (not context.get('report') or context['report']['version_id']!=request.replace_pending_report_version):
                raise ValueError('pending_report_version_changed')
            if replacing and context.get('summary') in {'delivered','local_only'}:
                raise ValueError('delivered_report_requires_new_explicit_path')
            if context.get('report') and context['report']['report_id']==request.report_id:
                if 'include_review' in context['report'] and context['report']['include_review']!=request.include_review:
                    raise ValueError('report_projection_request_changed_use_new_report_id')
                if context['report'].get('body_sha256',context['report']['sha256'])!=input_sha:
                    raise ValueError('report_id_already_fixed_use_new_report_id_and_explicit_path')
                return self.status(request.task_id)
            from runtime.research_reviews import report_appendix
            from runtime.research_index import ResearchIndex
            content,review_snapshot=report_appendix(ResearchIndex(),request.task_id,body,self.assets,
                requested=request.include_review)
            raw=content.encode('utf-8')
            if len(raw)>8*1024*1024:
                raise ValueError('report_too_large')
            parents=[]
            if request.source_round:
                with self._connection() as c:
                    round_row=c.execute('SELECT task_id FROM archive_rounds WHERE id=?',(request.source_round,)).fetchone()
                    if not round_row or round_row[0]!=request.task_id:
                        raise ValueError('source_round_outside_task')
                    # 句柄在服务端展开，不进入工具响应上下文。
                    parents=[r[0] for r in c.execute('SELECT version_id FROM archive_members WHERE round_id=? ORDER BY ordinal',(request.source_round,))]
            if context.get('report') and context['report']['report_id']==request.report_id:
                if context['report']['sha256']!=sha(raw):
                    raise ValueError('report_id_already_fixed_use_new_report_id_and_explicit_path')
                return self.status(request.task_id)
            history=context.get('report_history',[])
            if any(x['report']['report_id']==request.report_id for x in history):
                raise ValueError('report_id_already_fixed_use_new_report_id_and_explicit_path')
            local_path=request.local_report_path or (context['local_report_path'] if not context.get('report') or replacing else '')
            if not local_path:raise ValueError('new_report_requires_explicit_local_path')
            # The exact bound output has already been validated. Revalidate
            # every target when writing, and validate a new target at intake.
            if local_path != context['local_report_path']:
                guarded_path(self._grant(context['local_grant_id'],request.project_id),local_path)
            if Path(local_path).suffix.lower()!='.md':raise ValueError('local_report_must_be_markdown')
            if context.get('report'):
                if not replacing and (context['local']['status']!='local_committed' or context['vault']['status'] not in {'local_committed','not_configured'}):
                    raise ValueError('previous_report_delivery_pending_retry_first')
                history.append({key:context.get(key) for key in ('report','local','vault','error_code','failure_kind')})
                context['report_history']=history
                context.update(local={'status':'pending'},vault={'status':'pending' if context['vault_grant_id'] else 'not_configured'})
            report = {'report_id': request.report_id, 'role': request.report_role,
                      'sha256': sha(raw), 'body_sha256': input_sha, 'review_snapshot': review_snapshot,
                      'include_review': request.include_review, 'local_report_path': local_path,
                      'source_watermark': self._round_get(request.source_round)['watermark'] if request.source_round else self._content_watermark(context),
                      'vault_title': '总报告' if request.report_role == 'final' else '阶段报告 - ' + _safe_name(request.title, '调研小结')}
            metadata = report_metadata(request.project_id, request.task_id, request.report_id, parents,
                                       request.source_round, review_snapshot)
            draft = {'content': content, 'title': request.title, 'report': report, 'metadata': metadata}
            context.update(report=None, report_draft=True, summary='registered', error_code='', failure_kind='', retry_at=0)
            self._ensure()
            self._save(context, draft=draft)
        self._wake()
        return self.run(request.task_id)

    def _round_plan(self, context):
        # 只把成员ID流入计划表；不把所有正文装进内存。
        with self._connection() as out:
            pending=out.execute("SELECT id FROM archive_rounds WHERE task_id=? AND (json_extract(payload,'$.status')!='local_committed' OR (? AND json_extract(payload,'$.target')='kr_evidence_store')) AND COALESCE(json_extract(payload,'$.role'),'archive')!='selection' ORDER BY watermark,rowid LIMIT 1",(context['task_id'],bool(context.get('vault_grant_id')))).fetchone()
            if pending:
                return pending[0]
        with self._assets_connection() as c:
            watermark=c.execute('SELECT COALESCE(MAX(s.rowid),0) FROM asset_scopes s JOIN assets a USING(version_id) WHERE s.task_id=? AND kr_project_id(s.project_id)=kr_project_id(?) AND a.kind!=?',(context['task_id'],context['project_id'],'report')).fetchone()[0]
            if watermark<=context['last_watermark']:
                return ''
            key=sha(encoded([context['task_id'],context['project_id'],context['last_watermark'],watermark]).encode())
            with self._connection() as out:
                count=0
                for row in c.execute('SELECT DISTINCT s.version_id FROM asset_scopes s JOIN assets a USING(version_id) WHERE s.task_id=? AND kr_project_id(s.project_id)=kr_project_id(?) AND s.rowid>? AND s.rowid<=? AND a.kind!=? ORDER BY s.rowid',
                    (context['task_id'],context['project_id'],context['last_watermark'],watermark,'report')):
                    out.execute('INSERT OR IGNORE INTO archive_members VALUES(?,?,?)',(key,count,row[0]));count+=1
                out.execute('INSERT OR IGNORE INTO archive_rounds VALUES(?,?,?,?)',(key,context['task_id'],watermark,encoded({'status':'planned','count':count,'watermark':watermark})))
        return key

    def _member_batches(self, key):
        cursor=0
        while True:
            with self._connection() as c:
                rows=c.execute('SELECT ordinal,version_id FROM archive_members WHERE round_id=? AND ordinal>=? ORDER BY ordinal LIMIT 64',(key,cursor)).fetchall()
            if not rows:
                return
            cursor=rows[-1][0]+1
            yield [version for _,version in rows]

    def _members(self, key):
        for versions in self._member_batches(key):
            yield from versions

    def _flat_sources(self, key):
        # Release the evidence connection before transformation or delivery I/O.
        for versions in self._member_batches(key):
            rows=[]
            with self._assets_connection() as c:
                for version in versions:
                    check_execution()
                    row=c.execute('SELECT * FROM assets WHERE version_id=?',(version,)).fetchone()
                    if row is None:raise ValueError('archive_source_missing')
                    row=dict(row);self.assets.assert_available(c,row)
                    rows.append((version,row))
            yield from rows

    def _verify_staged_sources(self, key):
        # Fresh reads after staging: neither the body nor its provenance may be stale.
        for versions in self._member_batches(key):
            with self._assets_connection() as c:
                for version in versions:
                    check_execution()
                    row=c.execute('SELECT a.* FROM assets a JOIN sources s USING(source_id) WHERE version_id=? AND s.withdrawn=0',(version,)).fetchone()
                    if row is None:raise ValueError('version_not_found_or_withdrawn')
                    row=dict(row)
                    self.assets._verified_text(row)
                    self.assets.assert_available(c,row)

    def _round_get(self, key):
        with self._connection() as c:
            return json.loads(c.execute('SELECT payload FROM archive_rounds WHERE id=?',(key,)).fetchone()[0])

    def _round_save(self, key, payload):
        with self._connection() as c:
            c.execute('UPDATE archive_rounds SET payload=? WHERE id=?',(encoded(payload),key))

    def _build_volumes(self, staging, key, context):
        """每次最多一个原文(32MiB)和一个2MiB卷；索引与范围映射逐行写。"""
        hashes={};volume=0;body=bytearray();parts=0;written=0
        pending=[];ordinal=0
        with self._connection() as c:c.execute('DELETE FROM archive_parts WHERE round_id=?',(key,))
        def save_parts():
            if not pending:return
            with self._connection() as c:
                c.executemany('INSERT INTO archive_parts VALUES(?,?,?)',pending)
            pending.clear()
        def volume_name(number):return f'资料汇编（{number}）.md'
        def flush():
            nonlocal body,volume,parts
            if not body:return
            volume+=1;name=volume_name(volume);raw=bytes(body)
            admit_bytes(staging,len(raw));_save_file(staging/name,raw);hashes[name]=sha(raw);body=bytearray();parts=0
        for version in self._members(key):
            check_execution()
            with self._assets_connection() as c:
                row=c.execute('SELECT * FROM assets WHERE version_id=?',(version,)).fetchone()
                if not row:raise ValueError('archive_source_missing')
                row=dict(row);self.assets.assert_available(c,row)
                raw=self.assets._verified_text(row).encode('utf-8')
            start=0
            while start<len(raw):
                if parts>=100 or len(body)>=2*1024*1024-2048:flush()
                captured=datetime.fromtimestamp(row['captured_at'],timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
                header=('\n\n### '+_safe_name(row['title'],'未命名资料')+('（续）' if start else '')+'\n\n'+
                    '来源：<'+row['source_url'].replace('>','%3E').replace('\n','')+'>  \n采集时间：'+captured+'\n\n').encode()
                capacity=max(4,2*1024*1024-len(body)-len(header)-2)
                end=min(len(raw),start+capacity)
                while end<len(raw) and raw[end]&0xC0==0x80:end-=1
                body.extend(header);offset=len(body);body.extend(raw[start:end]);body.extend(b'\n\n')
                item={'version_id':version,'source_id':row['source_id'],'source_url':row['source_url'],'captured_at':row['captured_at'],'raw_sha256':row['raw_sha256'],
                    'raw_bytes':len(raw),'raw_start':start,'raw_end':end,'file':volume_name(volume+1),'export_start':offset,'export_end':offset+end-start,'part_sha256':sha(raw[start:end])}
                pending.append((key,ordinal,encoded(item)));ordinal+=1
                if len(pending)>=64:save_parts()
                parts+=1;written+=end-start;start=end
        flush();save_parts()
        _save_file(staging/'资料目录.md',('# 调研资料\n\n项目：'+context['project_name']+'\n\n任务：'+context['task_title']+'\n\n'+
            '\n'.join(f'- [资料汇编（{i}）]({quote(volume_name(i))})' for i in range(1,volume+1))+
            '\n\n每篇资料保留来源和采集时间。原文校验与精确定位由 KR 保存。\n').encode())
        hashes['资料目录.md']=_hash_file(staging/'资料目录.md')
        return hashes

    def _publish_round(self, key, context):
        record=self._round_get(key)
        if not context['vault_grant_id']:
            # KR原文库本身可完整检索；无Vault无需生成重复全文副本。
            record.update(status='local_committed',target='kr_evidence_store',path=str(self.assets.root))
            self._round_save(key,record)
            return record
        if record.get('target')=='kr_evidence_store':
            # 本地保留和Vault发布是不同目标。复用原成员/版本/水位，不能重采集。
            record={name:value for name,value in record.items() if name not in {'target','path','status'}}
            record['status']='planned'
            self._round_save(key,record)
        if context.get('display_layout')==DISPLAY_LAYOUT:
            return self._publish_flat(key,context)
        root=self._grant(context['vault_grant_id'],context['project_id'])
        if record.get('identity'):
            target=self._find_committed(root,record)
            _verify_files(target,record['file_hashes'],root)
            return record
        target=Path(record['path']) if record.get('path') else self._display_path(root,self._task_directory(context),['round',key],
            '资料' if not context['last_watermark'] else '补充资料')
        from runtime.knowledge_delivery import pin_directory,publish_directory,identity
        with _parents(root,target.parent),pin_directory(root):
            stage=Path(tempfile.mkdtemp(prefix='.kr-archive-',dir=target.parent))
            try:
                hashes=self._build_volumes(stage,key,context)
                # 在可见提交前保存确定性期望，进程退出后可对账而无需重新采集。
                record.update(status='publishing',path=str(target),file_hashes=hashes)
                self._round_save(key,record)
                self._grant(context['vault_grant_id'],context['project_id'])
                for version in self._members(key):self.assets.fetch(version,max_chars=1)
                check_execution()
                if not target.exists():
                    try:publish_directory(stage,target)
                    except FileExistsError:pass
                _verify_files(target,hashes,root)
                record.update(status='local_committed',identity=identity(target),verified_at=time.time())
                self._round_save(key,record)
                return record
            finally:
                if stage.exists():shutil.rmtree(stage)

    def _verify_flat(self, root, record):
        """已发布文件逐个记身份；用户改名/删除不被当成需要重新生成。"""
        from runtime.knowledge_delivery import identity
        folder=self._find_committed(root,record)
        for name,item in record.get('file_records',{}).items():
            if name==record.get('navigation') and record.get('navigation_text'):
                # 当前导航是有日志的派生投影；历史正文和导航快照保持固定。
                with self._connection() as c:
                    newest=c.execute("SELECT payload FROM archive_rounds WHERE task_id=? AND json_extract(payload,'$.navigation')=? AND json_extract(payload,'$.navigation_text') IS NOT NULL AND json_extract(payload,'$.status') IN ('publishing','local_committed') ORDER BY rowid DESC LIMIT 1",(record['task_id'],name)).fetchone() if record.get('task_id') else None
                latest=json.loads(newest[0]) if newest else record
                latest_item=latest.get('file_records',{}).get(name)
                if not latest_item and latest.get('navigation_update'):
                    journal=latest['navigation_update']
                    actual=guarded_path(root,journal['path'],require_file=True)
                    observed=sha(_read_safe(root,actual))
                    if observed==latest['file_hashes'][name]:continue
                if latest_item:
                    actual=self._find_committed(root,latest_item)
                    if sha(_read_safe(root,actual))!=latest['file_hashes'][name]:raise ValueError('destination_modified_preserved')
                    continue
            candidate=folder/name
            if candidate.exists() and identity(candidate)==item.get('identity'):
                item['path']=str(candidate)
            actual=self._find_committed(root,item)
            if sha(_read_safe(root,actual))!=record['file_hashes'][name]:
                raise ValueError('destination_modified_preserved')
        # 若进程在“已提交”落盘后、finally前退出，也要回收原暂存目录。
        stage=Path(record['staging_path']) if record.get('staging_path') else None
        if stage is not None and stage.exists():
            if stage.parent.resolve() not in {self.root.resolve(),folder.parent.resolve()} or not stage.name.startswith('.kr-archive-') or stage.is_symlink() or (hasattr(stage,'is_junction') and stage.is_junction()):
                raise ValueError('staging_identity_changed')
            for item in stage.iterdir():
                if item.is_symlink() or not item.is_file() or item.name not in record['file_hashes'] or _hash_file(item)!=record['file_hashes'][item.name]:
                    raise ValueError('staging_modified_preserved')
            shutil.rmtree(stage)
        return folder

    def _existing_parts(self, context, version, exclude_key):
        with self._connection() as c:
            rows=c.execute("SELECT p.payload,r.payload FROM archive_parts p JOIN archive_rounds r ON r.id=p.round_id WHERE r.task_id=? AND p.round_id!=? AND json_extract(p.payload,'$.version_id')=? AND json_extract(r.payload,'$.status')='local_committed' AND json_extract(r.payload,'$.display_layout')=? ORDER BY r.rowid,p.ordinal",
                (context['task_id'],exclude_key,version,DISPLAY_LAYOUT)).fetchall()
        if not rows:return []
        result=[];seen=set();folder=self._task_directory(context)
        for part,record in rows:
            part=json.loads(part);record=json.loads(record)
            if record.get('path')!=str(folder):continue
            if part['raw_start'] in seen:continue
            file=record['file_records'][part['file']]
            root=self._grant(context['vault_grant_id'],context['project_id'])
            actual=self._find_committed(root,file)
            if sha(_read_safe(root,actual))!=record['file_hashes'][part['file']]:raise ValueError('destination_modified_preserved')
            part['file']=os.path.relpath(actual,folder);seen.add(part['raw_start']);result.append(part)
        return result

    def _build_flat(self, staging, key, context):
        """小任务每篇一文件；大任务按来源分卷，最多2MiB/100篇。"""
        root=self._grant(context['vault_grant_id'],context['project_id']);folder=self._task_directory(context)
        hashes={};ordinal=0;skipped={};skipped_samples=[];buffer=bytearray();buffer_name='';buffer_label='';parts=0;volume=0
        plan=self._round_get(key)
        annotate_roles=plan.get('map_roles',not plan.get('file_hashes'))
        pending=[];count=plan['count'];batch=count>100
        with self._connection() as c:
            c.execute('DELETE FROM archive_parts WHERE round_id=?',(key,))
            # run() holds the task write lock throughout this round.
            prior=c.execute("SELECT 1 FROM archive_rounds WHERE task_id=? AND id!=? AND json_extract(payload,'$.status')='local_committed' AND json_extract(payload,'$.display_layout')=? LIMIT 1",
                (context['task_id'],key,DISPLAY_LAYOUT)).fetchone()
        def save_parts():
            if pending:
                with self._connection() as c:c.executemany('INSERT INTO archive_parts VALUES(?,?,?)',pending)
                pending.clear()
        def flush():
            nonlocal buffer,buffer_name,parts
            if not buffer:return
            _stage_file(staging/buffer_name,bytes(buffer));hashes[buffer_name]=sha(bytes(buffer));buffer=bytearray();buffer_name='';parts=0
        for version,row in self._flat_sources(key):
            check_execution()
            # Only publish a bounded public role. Never copy arbitrary provider
            # metadata into the vault, or change the bytes of an in-flight plan.
            role={}
            if annotate_roles:
                meta=json.loads(row['metadata'])
                kind=row['kind']
                coverage=meta.get('coverage')
                role['kind']=kind if kind in ('report','content','description','excerpt','transcript','comments','abstract','document_text','pdf_text','ocr_text') else 'other'
                role['coverage']=coverage if coverage in ('complete','partial','excerpt','description_not_media','visible_section_only','site_page','discussion_not_external_article','package_readme','filing_html','document_text') else 'unknown'
                role['derived']=bool(kind=='report' or meta.get('derived_from') or meta.get('parent_version_id'))
            reused=self._existing_parts(context,version,key) if prior else []
            if not reused and row['kind']=='report' and (context.get('report') or {}).get('version_id')==version and context.get('vault',{}).get('status')=='local_committed':
                original_report=context['vault'].copy();actual=self._find_committed(root,original_report)
                raw=self.assets._verified_text(row).encode('utf-8')
                if sha(_read_safe(root,actual))!=sha(raw):raise ValueError('destination_modified_preserved')
                reused=[{'version_id':version,'text_version_id':version,'source_id':row['source_id'],'source_url':row['source_url'],
                    'captured_at':row['captured_at'],'raw_sha256':sha(raw),'original_sha256':sha(raw),'raw_bytes':len(raw),'raw_start':0,'raw_end':len(raw),
                    'file':os.path.relpath(actual,folder),'export_start':0,'export_end':len(raw),'part_sha256':sha(raw),'source_label':'报告','title':row['title']}]
            if reused:
                for item in reused:
                    item.update(role)
                    name=item['file'];hashes[name]=sha(_read_safe(root,folder/name))
                    pending.append((key,ordinal,encoded(item)));ordinal+=1
                    if len(pending)>=64:save_parts()
                continue
            try:readable,reason=readable_asset(self.assets,row)
            except ValueError as exc:
                readable=None;reason='正文转换失败：'+str(exc)
            if readable is None:
                skipped[reason]=skipped.get(reason,0)+1
                if len(skipped_samples)<20 and reason.startswith('正文转换失败'):
                    skipped_samples.append({'kind':row['kind'],'version_id':version,'reason':reason})
                continue
            raw=self.assets._verified_text(readable).encode('utf-8');start=0;part_number=0;label=source_label(readable)
            while start<len(raw):
                if not batch or (buffer and (buffer_label!=label or parts>=100 or len(buffer)>=2*1024*1024-4096)):flush()
                if not buffer_name:
                    volume+=1
                    subject=display_subject(readable)
                    presentation=_presentation_kind(readable,json.loads(readable['metadata']))
                    type_label={'excerpt':'摘录','transcript':'转写','comments':'评论','description':'简介','video_description':'视频简介','index':'目录','abstract':'摘要','content':'正文','document_text':'文档正文','pdf_text':'PDF正文','academic_fulltext':'论文正文','readable_text':'整理正文','ocr_text':'画面文字','tables':'表格'}.get(presentation,'资料')
                    detailed=len(row['title'])>48 or presentation not in {'content','report'}
                    name_subject=(type_label+' '+subject[:22]+' · '+version[:6]) if detailed else subject
                    title=(label+' - 资料汇编') if batch else ('总报告' if row['kind']=='report' else label+' - '+name_subject)
                    owner=['source-volume',key,label,volume] if batch else ['source-text',context['project_id'],context['task_id'],version,part_number]
                    buffer_name=self._display_path(root,folder,owner,title,suffix='.md').name;buffer_label=label
                header=b'' if row['kind']=='report' else asset_header(readable,include_title=batch).encode('utf-8')
                if len(header)>16000:raise ValueError('evidence_header_too_large')
                capacity=2*1024*1024-len(buffer)-len(header)-2
                end=min(len(raw),start+capacity)
                while end<len(raw) and raw[end]&0xC0==0x80:end-=1
                buffer.extend(header);offset=len(buffer);buffer.extend(raw[start:end]);buffer.extend(b'\n\n')
                if row['kind']=='report':
                    # 已固定的综合报告与本地项目报告必须逐字节一致。
                    del buffer[-2:]
                item={'version_id':version,'text_version_id':readable['version_id'],'source_id':row['source_id'],'source_url':row['source_url'],
                    'captured_at':row['captured_at'],'raw_sha256':sha(raw),'original_sha256':row['raw_sha256'],'raw_bytes':len(raw),
                    'raw_start':start,'raw_end':end,'file':buffer_name,'export_start':offset,'export_end':offset+end-start,
                    'part_sha256':sha(raw[start:end]),'source_label':label,'title':display_subject(readable),**role}
                pending.append((key,ordinal,encoded(item)));ordinal+=1
                if len(pending)>=64:save_parts()
                parts+=1;start=end;part_number+=1
                if not batch or start<len(raw):flush()
        flush();save_parts()
        record=self._round_get(key);record['skipped_assets']=skipped;record['skipped_asset_samples']=skipped_samples;self._round_save(key,record)
        # 选取只生成链接清单，正文与全量归档共用同一份。
        nav_title='选取资料' if record.get('role')=='selection' else '资料导航'
        nav=self._display_path(root,folder,['selection-navigation',key] if record.get('role')=='selection' else ['current-navigation',context['project_id'],context['task_id']],nav_title,suffix='.md').name
        entries={}
        from datetime import datetime as utc_datetime, timezone as utc_zone
        source_map={}
        selected=set(self._members(key)) if record.get('role')=='selection' else None
        with self._connection() as c:
            for raw_part,raw_record,part_round in c.execute("SELECT p.payload,r.payload,p.round_id FROM archive_parts p JOIN archive_rounds r ON r.id=p.round_id WHERE r.task_id=? AND (p.round_id=? OR json_extract(r.payload,'$.status')='local_committed') ORDER BY r.rowid,p.ordinal",(context['task_id'],key)):
                part=json.loads(raw_part)
                if selected is not None and part['version_id'] not in selected:continue
                prior=json.loads(raw_record)
                if part_round!=key and (prior.get('display_layout')!=DISPLAY_LAYOUT or prior.get('path')!=str(folder)):continue
                if prior.get('file_records',{}).get(part['file']):
                    part['file']=os.path.relpath(prior['file_records'][part['file']]['path'],folder)
                entries.setdefault(part['file'],part)
                # One volume can hold many independent sources, or only part of one.
                # Never export private archive paths, metadata or cross-directory links.
                fields=('source_id','version_id','text_version_id','file','export_start','export_end',
                        'raw_start','raw_end','part_sha256','captured_at')
                name=part['file']
                if (all(k in part for k in fields) and name.endswith('.md') and
                        not any(c in name for c in '/\\:\r\n') and Path(name).name==name):
                    mapping={k:part[k] for k in fields}
                    if annotate_roles:
                        mapping.update({k:part[k] for k in ('kind','coverage','derived') if k in part})
                    mapping['captured_at']=utc_datetime.fromtimestamp(part['captured_at'],utc_zone.utc).isoformat()
                    source_map[(name,part['export_start'],part['version_id'])]=mapping
        lines=[f'# {nav_title}', '', '项目：'+context['project_name'], '任务：'+context['task_title'], '',
            '以下为来源全文或可读转译，综合判断请看总报告。未被报告引用的资料同样保留。', '']
        for name,part in sorted(entries.items(),key=lambda item:(item[1].get('source_label',''),item[0])):
            lines.append(f'- [{name.removesuffix(".md")}]({quote(name)})')
        if skipped:
            lines.extend(['','未进入人读正文的资产（原件仍在 KR）：']+[f'- {reason}：{number} 项' for reason,number in skipped.items()])
        # Old in-flight plans are immutable; preserve their exact navigation bytes.
        if source_map and (not record.get('file_hashes') or '```kr-source-map-v1' in record.get('navigation_text','')):
            lines.extend(['','```kr-source-map-v1'])
            lines.extend(json.dumps(source_map[k],ensure_ascii=True,separators=(',',':')) for k in sorted(source_map))
            lines.append('```')
        navigation_text='\n'.join(lines)+'\n'
        _stage_file(staging/nav,navigation_text.encode());hashes[nav]=_hash_file(staging/nav)
        record.update(navigation_text=navigation_text,task_id=context['task_id'],map_roles=annotate_roles);self._round_save(key,record)
        return hashes,nav

    def _publish_flat(self, key, context):
        from runtime.knowledge_delivery import identity
        root=self._grant(context['vault_grant_id'],context['project_id']);record=self._round_get(key)
        if record.get('status')=='local_committed':
            self._verify_flat(root,record);self._round_save(key,record);return record
        target=self._task_directory(context)
        # 同卷临时区只存于KR私密数据；若不同卷，隐藏暂存与任务同级，始终回收。
        stage_root=self.root if identity(self.root)[0]==identity(root)[0] else target.parent
        with _parents(root,target):
            stage=Path(record['staging_path']) if record.get('staging_path') else None
            if stage is not None and (stage.parent.resolve()!=stage_root.resolve() or not stage.name.startswith('.kr-archive-') or stage.is_symlink() or (hasattr(stage,'is_junction') and stage.is_junction())):
                raise ValueError('staging_identity_changed')
            if stage is None or not stage.exists():stage=Path(tempfile.mkdtemp(prefix='.kr-archive-',dir=stage_root))
            record['staging_path']=str(stage);self._round_save(key,record)
            preserve=False
            try:
                hashes,nav=self._build_flat(stage,key,context)
                if any(not p.is_file() or p.name not in hashes for p in stage.iterdir()):raise ValueError('staging_modified_preserved')
                record=self._round_get(key)
                if record.get('file_hashes') and record['file_hashes']!=hashes:raise ValueError('archive_fixed_plan_changed')
                record.update(status='publishing',path=str(target),identity=identity(target),file_hashes=hashes,display_layout=DISPLAY_LAYOUT,navigation=nav)
                self._round_save(key,record)
                self._verify_staged_sources(key)
                for name,digest in hashes.items():
                    check_execution();self._grant(context['vault_grant_id'],context['project_id'])
                    item=record.setdefault('file_records',{}).get(name)
                    if name==nav and not item:
                        with self._connection() as c:
                            previous=c.execute("SELECT payload FROM archive_rounds WHERE task_id=? AND id!=? AND json_extract(payload,'$.navigation')=? AND json_extract(payload,'$.status')='local_committed' ORDER BY rowid DESC LIMIT 1",(context['task_id'],key,nav)).fetchone()
                        previous=json.loads(previous[0]) if previous else None
                        journal=record.get('navigation_update')
                        if previous or journal:
                            if journal is None:
                                prior=previous['file_records'][nav];actual=self._find_committed(root,prior)
                                journal={'path':str(actual),'identity':identity(actual),'old_sha256':previous['file_hashes'][nav]}
                                record['navigation_update']=journal;self._round_save(key,record)
                            actual=guarded_path(root,journal['path'],require_file=True)
                            observed=sha(_read_safe(root,actual))
                            if observed!=digest:
                                if observed!=journal['old_sha256'] or identity(actual)!=journal['identity']:raise ValueError('destination_modified_preserved')
                                os.replace(stage/name,actual)
                            record['file_records'][name]={'path':str(actual),'identity':identity(actual)}
                            self._round_save(key,record)
                            continue
                    if item:
                        actual=self._find_committed(root,item)
                    else:
                        actual=guarded_path(root,target/name)
                        if not actual.exists():
                            if not (stage/name).is_file():raise ValueError('archive_reused_file_missing')
                            try:os.link(stage/name,actual)
                            except FileExistsError:pass
                    if sha(_read_safe(root,actual))!=digest:raise ValueError('destination_modified_preserved')
                    record['file_records'][name]={'path':str(actual),'identity':identity(actual)}
                    # 断电后已发布件缺失也不会被重建；每个文件有独立回执。
                    self._round_save(key,record)
                record.update(status='local_committed',verified_at=time.time());self._round_save(key,record)
                return record
            except ValueError as exc:
                preserve=str(exc)=='staging_modified_preserved'
                raise
            finally:
                if not preserve and stage.exists():shutil.rmtree(stage)

    def _find_committed(self, root, record):
        from runtime.knowledge_delivery import identity
        path=Path(record['path']);expected=record.get('identity')
        if path.exists():
            guarded_path(root,path)
            if expected and identity(path)!=expected:raise ValueError('destination_replaced_preserved')
            return path
        # 只检查已授权KR子树；不遍历私人Vault，也不按标题猜测。
        matches=[];count=0
        for base,dirs,files in os.walk(root,followlinks=False):
            dirs[:]=[d for d in dirs if not (Path(base)/d).is_symlink() and not (hasattr(Path(base)/d,'is_junction') and (Path(base)/d).is_junction())]
            for name in dirs+files:
                count+=1
                if count>20000:raise ValueError('relocation_scan_limit_inspect_destination')
                item=Path(base)/name
                if item.is_symlink() or (hasattr(item,'is_junction') and item.is_junction()):continue
                if expected and identity(item)==expected:matches.append(item)
        if len(matches)!=1:
            raise ValueError('destination_missing_preserved_no_recreation')
        record['path']=str(matches[0]);record['relocated']=True
        return matches[0]

    def _report_endpoint(self, context, key, root, path, raw):
        from runtime.knowledge_delivery import identity,pin_directory
        record=context[key]
        if record.get('identity'):
            actual=self._find_committed(root,record)
            if sha(_read_safe(root,actual))!=sha(raw):raise ValueError('destination_modified_preserved')
            record.update(path=str(actual),status='local_committed')
            self._save(context)
            return
        guarded_path(root,path)
        with _parents(root,path.parent),pin_directory(root):
            admit_bytes(path.parent,len(raw))
            record.update(status='publishing',path=str(path),sha256=sha(raw))
            self._save(context)
            if not path.exists():
                temporary=Path(tempfile.mktemp(prefix='.kr-report-',dir=path.parent))
                try:
                    _save_file(temporary,raw)
                    check_execution()
                    # 同卷hardlink是create-only原子文件发布；不覆盖竞争写入。
                    try:os.link(temporary,path)
                    except FileExistsError:pass
                finally:temporary.unlink(missing_ok=True)
            if sha(_read_safe(root,path))!=sha(raw):raise ValueError('destination_modified_preserved')
            record.update(status='local_committed',identity=identity(path),verified_at=time.time())
            self._save(context)

    def run(self, task, *, retry=False):
        self._ensure()
        with file_write_lock(self.root/('archive-'+sha(task.encode()))):
            context=self._context(task)
            if not context:return self.status(task)
            with self._connection() as c:
                if c.execute("SELECT 1 FROM sqlite_master WHERE name='archive_layout_transactions'").fetchone():
                    moving=c.execute("SELECT 1 FROM archive_layout_transactions WHERE task_id=? AND json_extract(payload,'$.status')!='committed' LIMIT 1",(task,)).fetchone()
                    if moving:return self.status(task) | {'error_code':'archive_migration_pending_resume_same_plan'}
            if context.get('restored_requires_reauthorization'):
                return self.status(task) | {'next_action':'bind_context_to_explicitly_reauthorize_restored_targets'}
            if not retry and context.get('retry_at',0)>time.time():return self.status(task)
            try:
                context['error_code']=''
                self._materialize_report_draft(context)
                if context.get('report'):
                    with self._assets_connection() as c:
                        row=c.execute('SELECT * FROM assets WHERE version_id=?',(context['report']['version_id'],)).fetchone()
                        if row is None:
                            raise ValueError('fixed_report_version_missing')
                        self.assets.assert_available(c, row)
                        raw=self.assets._verified_text(dict(row)).encode('utf-8')
                    local_root=self._grant(context['local_grant_id'],context['project_id'])
                    local_path=Path(context['report'].get('local_report_path') or context['local_report_path'])
                    self._report_endpoint(context,'local',local_root,local_path,raw)
                # 对已交付轮次做身份检查，移动/删除不能导致原位置被重建。
                with self._connection() as c:
                    done=[(r[0],json.loads(r[1])) for r in c.execute('SELECT id,payload FROM archive_rounds WHERE task_id=? AND json_extract(payload,\'$.status\')=?',(task,'local_committed'))]
                if context.get('vault_grant_id'):
                    root=self._grant(context['vault_grant_id'],context['project_id'])
                    for key,record in done:
                        if record.get('identity'):
                            if record.get('display_layout')==DISPLAY_LAYOUT:
                                self._verify_flat(root,record)
                            else:
                                actual=self._find_committed(root,record);_verify_files(actual,record['file_hashes'],root)
                            self._round_save(key,record)
                key=self._round_plan(context)
                if key:
                    record=self._publish_round(key,context)
                    context['last_watermark']=max(context['last_watermark'],record['watermark'])
                ledger=self._ledger(task)
                context['research']='stopped' if ledger and ledger.get('status')!='open' else 'open'
                if context.get('report'):
                    if context['vault_grant_id']:
                        vault=self._grant(context['vault_grant_id'],context['project_id'])
                        self._report_endpoint(context, 'vault', vault, self._vault_report_path(context, vault), raw)
                    context['summary']=_terminal_summary(context)
                with self._assets_connection() as c:
                    rev=c.execute('SELECT revision FROM archive_dirty WHERE task_id=?',(task,)).fetchone()
                    context['observed_revision']=rev[0] if rev else 0
                context.update(retry_at=0,attempts=0,failure_kind='')
            except (OSError,ValueError,TimeoutError) as exc:
                from runtime.execution_context import ExecutionStopped
                if isinstance(exc,ExecutionStopped):raise
                context['attempts']+=1
                context.update(error_code=str(exc) if isinstance(exc,ValueError) else ('storage_space_insufficient' if getattr(exc,'errno',0)==28 else type(exc).__name__),
                    retry_at=time.time()+min(3600,2**min(context['attempts'],10)),failure_kind='retryable' if isinstance(exc,(OSError,TimeoutError)) else 'conflict')
            self._save(context)
        return self.status(task)

    def maintain(self, *, limit=2):
        if not self.store.db.is_file():return 0
        if not self._has_contexts():return 0
        with self._connection() as c:
            # 行游标持久轮转，持续等待总结的旧任务不会饿死后续任务。
            c.execute('CREATE TABLE IF NOT EXISTS archive_maintenance(key TEXT PRIMARY KEY,value INTEGER)')
            cursor=(c.execute("SELECT value FROM archive_maintenance WHERE key='cursor'").fetchone() or [0])[0]
            rows=c.execute('SELECT rowid,task_id FROM research_context WHERE rowid>? ORDER BY rowid LIMIT ?',(cursor,limit)).fetchall()
            if not rows:rows=c.execute('SELECT rowid,task_id FROM research_context ORDER BY rowid LIMIT ?',(limit,)).fetchall()
            c.execute("INSERT INTO archive_maintenance VALUES('cursor',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(rows[-1][0] if rows else 0,))
        for _,task in rows:
            context=self._context(task)
            if context.get('restored_requires_reauthorization'):continue
            # Older releases classified an absent authorized root as a
            # permanent conflict. Recheck the original grant and its identity.
            if (context.get('failure_kind') == 'conflict' and context.get('error_code')
                    and context['error_code'] != 'existing_absolute_authorized_root_required'):
                continue
            with self._assets_connection() as c:
                mark=c.execute('SELECT COALESCE(MAX(s.rowid),0) FROM asset_scopes s JOIN assets a USING(version_id) WHERE s.task_id=? AND kr_project_id(s.project_id)=kr_project_id(?) AND a.kind!=?',(task,context['project_id'],'report')).fetchone()[0]
            ledger=self._ledger(task)
            research='stopped' if ledger and ledger.get('status')!='open' else 'open'
            pending_report = context.get('report_draft') or (context.get('report') and (
                context['local']['status'] != 'local_committed' or
                (context.get('vault_grant_id') and context['vault']['status'] != 'local_committed')))
            with self._connection() as c:
                pending_round=c.execute("SELECT 1 FROM archive_rounds WHERE task_id=? AND COALESCE(json_extract(payload,'$.role'),'archive')!='selection' AND (json_extract(payload,'$.status')!='local_committed' OR (? AND json_extract(payload,'$.target')='kr_evidence_store')) LIMIT 1",(task,bool(context.get('vault_grant_id')))).fetchone()
            if mark>context['last_watermark'] or pending_round or pending_report or research!=context.get('research') or context.get('error_code'):
                self.run(task)
        return len(rows)

    def _content_watermark(self,context):
        from kr_core.evidence_assets import EvidenceAssets
        with EvidenceAssets(self.assets.root,read_only=True).connection() as c:
            c.create_function('kr_project_id', 1, canonical_project_id, deterministic=True)
            return c.execute('SELECT COALESCE(MAX(s.rowid),0) FROM asset_scopes s JOIN assets a USING(version_id) WHERE s.task_id=? AND kr_project_id(s.project_id)=kr_project_id(?) AND a.kind!=?',
                (context['task_id'],context['project_id'],'report')).fetchone()[0]

    def _ledger(self,task):
        if not task or Path(task).name!=task or '/' in task or chr(92) in task:raise ValueError('invalid_research_task_id')
        path=self.root.parent/'research_tasks'/(task+'.json')
        if not path.is_file():return {}
        return json.loads(read_observed(path).decode('utf-8'))

    def _has_contexts(self):
        with closing(sqlite3.connect(self.store.db.resolve().as_uri()+'?mode=ro',uri=True)) as c:
            return bool(c.execute("SELECT 1 FROM sqlite_master WHERE name='research_context'").fetchone())

    def orphan_report_candidates(self, *, limit: int = 100, details=False, cursor=''):
        """Find report-shaped files under authorized roots without rebinding them.

        This is deliberately read-only: a filename cannot prove task identity, so
        every result remains an explicit user/Codex rebind candidate.
        """
        if limit < 1:
            return {'candidates':[], 'inspected':0, 'scope':'authorized_report_inboxes', 'truncated':False, 'read_only':True} if details else []
        if not self.store.db.is_file():
            return {'candidates':[], 'inspected':0, 'scope':'authorized_report_inboxes', 'truncated':False, 'read_only':True} if details else []
        known, directories, vault_ids = set(), {}, set()
        with closing(sqlite3.connect(self.store.db.resolve().as_uri()+'?mode=ro', uri=True)) as c:
            if c.execute("SELECT 1 FROM sqlite_master WHERE name='research_context'").fetchone():
                for (raw,) in c.execute('SELECT payload FROM research_context'):
                    payload = json.loads(raw)
                    vault_ids.add(payload.get('vault_grant_id', ''))
                    # Previous fixed report versions are valid outputs too.
                    for output in [payload, *payload.get('report_history', [])]:
                        report = output.get('report') or {}
                        for value in (output.get('local_report_path'), report.get('local_report_path'),
                                      (output.get('local') or {}).get('path')):
                            if value:
                                known.add(str(Path(value).resolve()).casefold())
                                directories[Path(value).parent] = payload['project_id']
            grants = c.execute('SELECT id,root,project FROM grants WHERE active=1').fetchall()
        # Never recurse an authorized project/Vault tree. Only immediate report
        # inboxes and already-bound report directories are discovery scopes.
        for grant, raw_root, project in grants:
            if grant not in vault_ids:
                for relative in ('reports', 'docs/reference'):
                    directories.setdefault(Path(raw_root)/relative, project)
        candidates, seen = [], set()
        inspected, position, offset = 0, 0, int(cursor or '0')
        def result(truncated):
            return {'candidates':candidates, 'inspected':inspected, 'scope':'authorized_report_inboxes',
                    'truncated':truncated,'next_cursor':str(position) if truncated else '',
                    'inventory_consistency':'live; concurrent_changes_require_a_new_scan','read_only':True} if details else candidates
        for directory, project in sorted(directories.items(),key=lambda pair:str(pair[0]).casefold()):
            matching = [(grant, Path(root)) for grant, root, pid in grants
                        if canonical_project_id(pid) == canonical_project_id(project)
                        and directory.is_relative_to(Path(root))]
            if not matching or not directory.is_dir():
                continue
            grant, root = max(matching, key=lambda item:len(item[1].parts))
            from runtime.knowledge_delivery import identity
            with closing(sqlite3.connect(self.store.db.resolve().as_uri()+'?mode=ro',uri=True)) as c:
                row=c.execute('SELECT identity,active FROM grants WHERE id=?',(grant,)).fetchone()
            if not row or not row[1] or row[0]!=encoded(identity(root)):
                raise ValueError('destination_identity_changed')
            guarded_path(root, directory/'__kr_scan_probe__')
            for path in sorted(directory.iterdir(),key=lambda value:str(value).casefold()):
                if position < offset:
                    position+=1
                    continue
                if inspected >= 500:return result(True)
                position+=1
                inspected += 1
                if path.suffix.casefold() != '.md' or not path.is_file():
                    continue
                guarded_path(root, path, require_file=True)
                key = str(path.resolve()).casefold()
                if key in known or key in seen:
                    continue
                seen.add(key)
                candidates.append({'path':str(path.resolve()), 'project_id':canonical_project_id(project),
                    'status':'awaiting_explicit_rebind', 'task_identity':'unconfirmed',
                    'reason':'local_report_without_research_context', 'read_only':True})
                if len(candidates) >= limit:
                    return result(True)
        return result(False)

    def audit(self, *, limit=50, cursor=''):
        """Read current archive gaps from task and delivery truth, never repair."""
        directory = self.root.parent/'research_tasks'
        tasks, errors = [], []
        paths = sorted((p for p in directory.glob('*.json') if p.name > cursor), key=lambda p:p.name) if directory.is_dir() else []
        # Bounded inventory; caller sees explicitly that the first page is not
        # an assurance over all history. No full-text/Vault scan is performed.
        for path in paths[:limit]:
            try:
                payload = json.loads(read_observed(path).decode('utf-8'))
                task = str(payload.get('research_task_id') or path.stem)
                status = self.status(task)
                tasks.append({'task_id':task, 'project_id':canonical_project_id(payload.get('project_id','')),
                    'title':payload.get('display_title') or payload.get('objective',''),
                    'recorded_local_report_path':(payload.get('closeout') or {}).get('report_path',''),
                    **{key:status.get(key) for key in ('summary','completion','delivery_gap','error_code','delivery_receipt','next_action')}})
            except (OSError, ValueError, sqlite3.Error) as exc:
                errors.append({'task_id':path.stem,'error_type':type(exc).__name__})
        pending = [row for row in tasks if row['completion'] != 'complete']
        return {'status':'degraded' if errors else 'pending' if pending else 'ok',
                'tasks':tasks, 'pending_count':len(pending), 'errors':errors,
                'scope':'bounded_task_inventory', 'limit':limit, 'read_only':True,
                'truncated':len(paths)>limit, 'next_cursor':paths[limit-1].name if len(paths)>limit else '',
                'inventory_consistency':'live; concurrent_new_tasks_require_a_new_scan'}


def _hash_file(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def _read_safe(root,path):
    from runtime.knowledge_delivery import read_observed
    return read_observed(guarded_path(root,path,require_file=True))


def _verify_files(target,hashes,root):
    for name,expected in hashes.items():
        check_execution()
        path=guarded_path(root,Path(target)/name,require_file=True)
        if _hash_file(path)!=expected:raise ValueError('destination_modified_preserved')


class _parents:
    """从授权根逐层建立并pin目录；不跟随替换后的junction。"""
    def __init__(self,root,target):self.root=Path(root);self.target=Path(target);self.stack=ExitStack()
    def __enter__(self):
        from runtime.knowledge_delivery import pin_directory
        try:
            self.stack.enter_context(pin_directory(self.root))
            parent=self.root
            for part in self.target.relative_to(self.root).parts:
                parent=parent/part;guarded_path(self.root,parent);parent.mkdir(exist_ok=True)
                self.stack.enter_context(pin_directory(parent));guarded_path(self.root,parent)
            return self
        except BaseException:
            self.stack.close();raise
    def __exit__(self,*args):return self.stack.__exit__(*args)
