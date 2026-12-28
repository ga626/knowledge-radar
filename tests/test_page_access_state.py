from runtime.page_access_state import adapt_xhs_page_state, classify_page_access_state


def test_soft_security_marker_with_results_is_ok_warning() -> None:
    result = classify_page_access_state(
        platform="liepin",
        operation="search",
        blocked_marker=True,
        result_item_count=1,
        card_count=8,
    )

    assert result["status"] == "ok"
    assert result["platform_state"] == "soft_security_prompt_with_results"
    assert result["warning_type"] == "soft_security_prompt_with_results"
    assert result["manual_action_required"] is False
    assert result["page_state"]["result_readability"] == "readable"


def test_security_marker_without_readability_requires_interaction() -> None:
    result = classify_page_access_state(
        platform="boss",
        operation="search",
        blocked_marker=True,
        result_item_count=0,
        card_count=0,
    )

    assert result["status"] == "needs_interaction"
    assert result["failure_type"] == "platform_verification_required"
    assert result["platform_state"] == "hard_security_block"
    assert result["manual_action_required"] is True
    assert result["manual_confidence"] == "confirmed"


def test_weak_security_marker_without_readability_is_ambiguous_not_manual() -> None:
    result = classify_page_access_state(
        platform="liepin",
        operation="search",
        blocked_marker=True,
        result_item_count=0,
        card_count=0,
        security_evidence_strength="weak",
    )

    assert result["status"] == "ambiguous"
    assert result["failure_type"] == "ambiguous_page_state"
    assert result["platform_state"] == "suspected_manual_gate_not_confirmed"
    assert result["manual_action_required"] is False
    assert result["manual_confidence"] == "suspected"


def test_strong_security_evidence_without_readability_requires_interaction() -> None:
    result = classify_page_access_state(
        platform="liepin",
        operation="search",
        blocked_marker=True,
        security_evidence_strength="strong",
        captcha_element_count=1,
    )

    assert result["status"] == "needs_interaction"
    assert result["failure_type"] == "platform_verification_required"
    assert result["manual_action_required"] is True
    assert result["manual_confidence"] == "confirmed"


def test_login_marker_without_readability_requires_interaction() -> None:
    result = classify_page_access_state(
        platform="maimai",
        operation="search",
        login_marker=True,
    )

    assert result["status"] == "needs_interaction"
    assert result["failure_type"] == "login_required"
    assert result["platform_state"] == "login_required"
    assert result["manual_action_required"] is True


def test_weak_login_marker_without_readability_is_ambiguous_not_manual() -> None:
    result = classify_page_access_state(
        platform="liepin",
        operation="search",
        login_marker=True,
        login_evidence_strength="weak",
    )

    assert result["status"] == "ambiguous"
    assert result["failure_type"] == "ambiguous_page_state"
    assert result["suspected_manual_kind"] == "login"
    assert result["manual_action_required"] is False


def test_rate_limit_is_retry_later_not_manual_login() -> None:
    result = classify_page_access_state(
        platform="zhilian",
        operation="search",
        rate_limit_marker=True,
    )

    assert result["status"] == "retry_later"
    assert result["failure_type"] == "rate_limited"
    assert result["manual_action_required"] is False
    assert result["safe_to_retry"] is True


def test_detail_content_readability_beats_corner_login_prompt() -> None:
    result = classify_page_access_state(
        platform="boss",
        operation="detail",
        login_marker=True,
        content_chars=500,
        content_readable=True,
    )

    assert result["status"] == "ok"
    assert result["platform_state"] == "soft_login_prompt_with_results"
    assert result["manual_action_required"] is False


def test_empty_detail_stays_non_manual() -> None:
    result = classify_page_access_state(platform="liepin", operation="detail")

    assert result["status"] == "empty"
    assert result["failure_type"] == "empty_detail"
    assert result["manual_action_required"] is False


def test_structured_recruitment_search_without_readability_is_tool_failure() -> None:
    result = classify_page_access_state(
        platform="boss",
        operation="search",
        result_item_count=0,
        card_count=0,
        link_count=0,
        structured_list_expected=True,
        query_reflected=True,
    )

    assert result["status"] == "failed"
    assert result["failure_type"] == "tool_failure_needs_repair"
    assert result["platform_state"] == "search_route_unreadable"
    assert result["manual_action_required"] is False


def test_structured_recruitment_search_with_empty_marker_can_be_true_empty() -> None:
    result = classify_page_access_state(
        platform="boss",
        operation="search",
        result_item_count=0,
        card_count=0,
        structured_list_expected=True,
        empty_marker=True,
    )

    assert result["status"] == "empty"
    assert result["failure_type"] == "empty_results"
    assert result["manual_action_required"] is False


def test_xhs_adapter_preserves_manual_semantics() -> None:
    result = adapt_xhs_page_state(
        {
            "schema": "xhs-page-state/v1",
            "platform_state": "platform_verification_required",
            "failure_subtype": "captcha_element_detected",
            "manual_action_required": True,
            "safe_to_retry": False,
            "safe_to_switch_account": True,
        }
    )

    assert result["status"] == "needs_interaction"
    assert result["failure_type"] == "platform_verification_required"
    assert result["platform_state"] == "platform_verification_required"
    assert result["page_state"]["source_platform_state"] == "platform_verification_required"


def test_xhs_adapter_maps_http_429_to_retry_later_when_non_manual() -> None:
    result = adapt_xhs_page_state(
        {
            "schema": "xhs-page-state/v1",
            "platform_state": "platform_verification_required",
            "failure_subtype": "http_429",
            "manual_action_required": False,
            "safe_to_retry": True,
        }
    )

    assert result["status"] == "retry_later"
    assert result["failure_type"] == "rate_limited"
    assert result["platform_state"] == "rate_limited"


def test_explicit_response_failures_do_not_become_zero_matches_or_login():
    for status, failure in ((202,'upstream_pending'), (403,'access_forbidden'), (404,'not_found'),
                            (429,'rate_limited'), (500,'upstream_error'), (503,'upstream_error')):
        result = classify_page_access_state(platform='fixture', operation='search', http_status=status,
            empty_marker=True, parse_failed=True)
        assert result['failure_type'] == failure and not result['manual_action_required']
    blocked = classify_page_access_state(platform='fixture', operation='search', http_status=403,
        captcha_element_count=1)
    assert blocked['failure_type']=='platform_verification_required' and blocked['manual_action_required']
    cards = classify_page_access_state(platform='liepin',operation='search',structured_list_expected=True,
        result_item_count=0,card_count=2,link_count=6)
    assert cards['failure_type']=='tool_failure_needs_repair'


def test_explicit_failures_take_priority_over_incidental_words():
    from kr_core.collection import normalize_search_error
    for kind,message,expected in [
        ('transport_error','TLS certificate verification failed','transport_error'),
        ('access_forbidden','HTTP 403','access_forbidden'),
        ('provider_error','failed to generate report','provider_error'),
        ('browser_channel_not_connected','Chrome not connected','browser_channel_not_connected'),
        ('','HTTP 429: login limit','rate_limited'),
        ('','HTTP 403','access_forbidden'),
        ('','certificate verify failed','transport_error'),
        ('','HTTP 503: empty response','upstream_error'),
    ]:
        err=normalize_search_error('fixture',{'type':kind,'message':message,'retryable':False})
        assert err['type']==expected and not err.get('manual_action_required') and not err['retryable']
        assert not {'login_required','anti_bot_verification','empty_results'}.intersection(err['failure_tags'])
    err=normalize_search_error('fixture',{'status_code':429,'message':'登录接口未返回结果'})
    assert err['type']=='rate_limited' and not err.get('login_required')


def test_error_pages_with_navigation_or_long_body_are_not_results():
    for status, expected in [(202, 'upstream_pending'), (401, 'login_required'), (403, 'access_forbidden'),
                             (404, 'not_found'), (429, 'rate_limited'), (503, 'upstream_error')]:
        for signals in [dict(operation='detail', content_chars=320), dict(operation='search', link_count=2)]:
            result = classify_page_access_state(platform='fixture', http_status=status, **signals)
            assert result['failure_type'] == expected
            assert result['page_state']['result_readability'] == 'not_readable'


def test_specific_http_evidence_wins_over_generic_failure_labels():
    from kr_core.collection import normalize_search_error
    for code, expected in [(403, 'access_forbidden'), (407, 'proxy_authentication_required'),
                           (451, 'legal_restriction'), (503, 'upstream_error')]:
        for payload in [{'type':'request_failed', 'message':f'HTTP {code}: empty response'},
                        {'type':'http_error', 'http_status':code, 'message':'登录接口未返回结果'}]:
            err = normalize_search_error('fixture', payload)
            assert err['type'] == expected and not err.get('login_required')
