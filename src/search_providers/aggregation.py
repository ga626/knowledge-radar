"""Result aggregation for generic web search."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import re
import hashlib
from typing import Dict, Iterable, List
from urllib.parse import urlsplit

from .models import SearchProviderResult, WebSearchRequest


def canonical_url(url: str) -> str:
    from generic_web.url_policy import discovery_url as canonical
    return canonical(url)


def aggregate_results(provider_items: Dict[str, List[SearchProviderResult]], limit: int | None) -> List[SearchProviderResult]:
    """RRF仅融合排名；稳定tie-break不依赖网络完成顺序，保留全部来源。"""
    from dataclasses import replace
    seen, votes, provenance, observed = {}, {}, {}, {}
    for provider in sorted(provider_items):
        provider_seen = set()
        for rank, item in enumerate(provider_items[provider], 1):
            key = canonical_url(item.url) or f"{item.title.casefold()}::{provider}"
            raw = item.raw or {}
            label = str(raw.get('date_type') or raw.get('date_kind') or 'published').lower()
            observed.setdefault(key, []).append({
                'provider':provider, 'title':item.title, 'snippet':item.snippet,
                'published_at':item.published_at if label in ('published','publication','published_at') else '',
                'reported_date':item.published_at, 'date_type':label,
                'updated_at':raw.get('updated_at',''), 'retrieved_at':item.retrieved_at})
            if key in provider_seen:
                continue
            provider_seen.add(key)
            seen.setdefault(key, item)
            upstream = raw.get('upstream_engine')
            engines = raw.get('engines') or ([raw['engine']] if raw.get('engine') else [])
            family = provider.split(':')[0]
            # Multiple instances do not create independent ranking votes. Known
            # Repeated upstream engines collapse; provenance is retained.
            groups = ['engine:'+str(upstream).lower()] if upstream else (
                ['engine:'+str(e).lower() for e in engines] if engines else [family])
            bucket = votes.setdefault(key, {})
            for group in groups:
                bucket[group] = max(bucket.get(group, 0), 1.0 / (60 + rank))
            provenance.setdefault(key, []).append(provider)
    ranks = {key: sum(value.values()) for key,value in votes.items()}
    ordered = sorted(seen, key=lambda key: (-ranks[key], key))
    if limit is not None:
        ordered = ordered[:max(1, int(limit))]
    # Exact syndicated snippets are a reason for review, never proof of common authorship.
    fingerprints = {}
    for key in ordered:
        sample = ' '.join((seen[key].snippet or '').casefold().split())
        if len(sample) >= 100:
            fingerprints.setdefault(hashlib.sha256(sample.encode()).hexdigest(), []).append(key)
    suspected = {key: group for group, keys in fingerprints.items() if len(keys)>1 for key in keys}
    merged = []
    for key in ordered:
        rows = observed[key]
        dates = {row['published_at'] for row in rows if row['published_at']}
        item = seen[key]
        merged.append(replace(item,
            title=item.title or next((r['title'] for r in rows if r['title']), ''),
            snippet=item.snippet or next((r['snippet'] for r in rows if r['snippet']), ''),
            published_at=next(iter(dates)) if len(dates)==1 else '',
            raw={**(item.raw or {}), 'field_observations':rows, 'publication_conflict':len(dates)>1,
                 'provider_provenance':provenance[key], 'ranking':'rrf_v1',
                 'rank_score':ranks[key], 'ranking_support':sorted(votes[key]),
                 'suspected_reprint_group':suspected.get(key, ''), 'source_independence':'not_verified', 'score_is_truth_confidence':False}))
    return merged


def publication_status(item, freshness, now):
    raw = item.raw or {}
    if raw.get('publication_conflict'):
        return 'conflict'
    if not item.published_at:
        return 'missing'
    kind = raw.get('date_type') or raw.get('date_kind') or 'published'
    if not raw.get('field_observations') and str(kind).lower() not in ('published','publication','published_at'):
        return 'unverified'
    value = str(item.published_at).strip()
    days = {'day':1,'week':7,'month':30,'year':365}.get(freshness)
    if not days:
        return 'unverified'
    try:
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):
            # Date-only metadata has calendar-day precision. Never invent a time of day.
            age = (now.date() - datetime.fromisoformat(value).date()).days
            return 'future' if age < 0 else 'expired' if age >= days else 'eligible'
        stamp = datetime.fromisoformat(value)
        if stamp.utcoffset() is None:
            return 'unverified'
        age = now - stamp
        return 'future' if age < timedelta() else 'expired' if age > timedelta(days=days) else 'eligible'
    except (ValueError, OverflowError):
        return 'unverified'


def ranked_window(provider_items, request, *, retain_all=False):
    rows = aggregate_results(provider_items, None)
    if request.freshness:
        from dataclasses import replace
        now = datetime.now(timezone.utc)
        rows = [replace(row, raw={**(row.raw or {}), 'publication_window':publication_status(row,request.freshness,now)}) for row in rows]
        rows.sort(key=lambda row:row.raw['publication_window']!='eligible')
    return rows[:max(1,request.limit)] if request.limit is not None and not retain_all else rows


@dataclass(frozen=True)
class CoverageDecision:
    sufficient: bool
    triggers: List[str]

    def to_dict(self) -> Dict[str, object]:
        return {"sufficient": self.sufficient, "triggers": list(self.triggers)}


def coverage_decision(request: WebSearchRequest, items: Iterable[SearchProviderResult], successful_providers: List[str]) -> CoverageDecision:
    rows = list(items)
    triggers: List[str] = []
    min_results = int((request.options or {}).get("min_results") or min(max(1, request.limit), 5))
    if len(rows) < min_results:
        triggers.append("unique_results_below_threshold")
    if not successful_providers:
        triggers.append("no_successful_free_or_quality_provider")
    if request.freshness:
        now = datetime.now(timezone.utc)
        statuses = [publication_status(row, request.freshness, now) for row in rows]
        if statuses.count('eligible') < min_results:
            triggers.extend('freshness_required_'+reason for reason in sorted(set(statuses or ['missing'])-{'eligible'}))
        rows = [row for row, state in zip(rows, statuses) if state == 'eligible']
    domains = {urlsplit(item.url).netloc.lower() for item in rows if item.url}
    if request.options.get('require_diverse_sources') and min_results > 1 and len(rows) >= min_results and len(domains) <= 1:
        triggers.append("domain_diversity_low")
    return CoverageDecision(sufficient=not triggers, triggers=triggers)
