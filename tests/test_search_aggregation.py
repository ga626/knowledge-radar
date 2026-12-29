from search_providers.aggregation import aggregate_results, canonical_url, coverage_decision
from search_providers.models import SearchProviderResult, WebSearchRequest


def test_canonical_url_strips_tracking_query():
    assert canonical_url("HTTPS://Example.COM/a/?utm_source=x&b=1#frag") == "https://example.com/a/?b=1"


def test_aggregate_results_deduplicates_with_provenance():
    item_a = SearchProviderResult(title="A", url="https://example.com/a?utm_source=x", source_provider="searxng")
    item_b = SearchProviderResult(title="A copy", url="https://example.com/a", source_provider="anysearch")

    rows = aggregate_results({"searxng": [item_a], "anysearch": [item_b]}, limit=10)

    assert len(rows) == 1
    assert rows[0].raw["provider_provenance"] == ["anysearch", "searxng"]


def test_coverage_decision_triggers_when_unique_results_are_low():
    decision = coverage_decision(
        WebSearchRequest(query="ai", limit=5, options={"min_results": 3}),
        [SearchProviderResult(title="A", url="https://example.com/a")],
        ["searxng"],
    )

    assert decision.sufficient is False
    assert "unique_results_below_threshold" in decision.triggers


def test_complementary_and_conflicting_publication_dates():
    def item(date,kind='published'):
        return SearchProviderResult('title','https://example.org/',published_at=date,raw={'date_type':kind})
    for first,second in [('', '2025'),('2025','')]:
        assert aggregate_results({'a':[item(first)],'b':[item(second)],'c':[item('2026','updated')]},1)[0].published_at=='2025'
    conflict=aggregate_results({'a':[item('2024')],'b':[item('2025')]},1)[0]
    assert not conflict.published_at and conflict.raw['publication_conflict'] and len(conflict.raw['field_observations'])==2


def test_freshness_counts_eligible_publications_only():
    from datetime import datetime, timezone, timedelta
    now = datetime.now(timezone.utc)
    def result(day, url, kind='published'):
        return SearchProviderResult('headline', 'https://example.org/'+url, published_at=day, raw={'date_type':kind})
    recent = result((now-timedelta(days=1)).isoformat(), 'recent')
    request = WebSearchRequest('q', freshness='week', limit=2)
    for expired in [result('2020-01-02','old'), result('n/a','bad'), result('2099-01-02','future'),
                    result(now.isoformat(),'updated','updated'), result(now.isoformat(),'unknown','other')]:
        assert not coverage_decision(request, aggregate_results({'a':[recent, expired]}, 2), ['a']).sufficient
    second = result((now-timedelta(days=2)).isoformat(), 'other')
    assert coverage_decision(request, [recent,second], ['a']).sufficient


def test_window_retains_stale_tail_and_flags_possible_reprints():
    from datetime import datetime,timezone
    from search_providers.aggregation import ranked_window
    snippet='same announcement '*10
    rows={'a':[SearchProviderResult('a','https://example.org/a',snippet,published_at='2020-01-02'),
               SearchProviderResult('b','https://example.net/b',snippet,published_at=datetime.now(timezone.utc).date().isoformat())]}
    req=WebSearchRequest('q',limit=1,freshness='week')
    tail=ranked_window(rows,req,retain_all=True)
    assert [r.raw['publication_window'] for r in tail]==['eligible','expired']
    assert ranked_window(rows,req)==tail[:1]
    assert tail[0].raw['suspected_reprint_group']==tail[1].raw['suspected_reprint_group']!=''
    assert all(row.raw['source_independence']=='not_verified' for row in tail)
