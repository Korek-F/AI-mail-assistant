from agent_project.knowledge.evidence import (
    EvidenceVerdict,
    apply_evidence_rules,
    check_reply,
    parse_verdict,
)


def test_parse_verdict_reads_json_inside_text() -> None:
    text = '```json\n{"verdict": "retry", "better_query": "exchanges"}\n```'
    assert parse_verdict(text=text) == EvidenceVerdict(
        verdict="retry", better_query="exchanges"
    )


def test_invalid_verdict_becomes_missing() -> None:
    assert parse_verdict(text="I think it is fine").verdict == "missing"
    assert parse_verdict(text='{"verdict": "maybe"}').verdict == "missing"


def test_first_retry_with_new_query_is_kept() -> None:
    retry = EvidenceVerdict(verdict="retry", better_query="exchange policy")
    assert apply_evidence_rules(verdict=retry, previous_queries=["swap mug"]) == (
        retry,
        None,
    )


def test_second_retry_becomes_missing() -> None:
    retry = EvidenceVerdict(verdict="retry", better_query="third try")
    verdict, reason = apply_evidence_rules(
        verdict=retry, previous_queries=["first", "second"]
    )
    assert verdict.verdict == "missing"
    assert reason == "search limit reached"


def test_retry_with_same_query_becomes_missing() -> None:
    retry = EvidenceVerdict(verdict="retry", better_query="Swap Mug")
    verdict, reason = apply_evidence_rules(verdict=retry, previous_queries=["swap mug"])
    assert verdict.verdict == "missing"
    assert reason == "no new query"


def test_missing_before_the_search_limit_searches_again() -> None:
    missing = EvidenceVerdict(
        verdict="missing",
        missing_info="failed delivery",
        better_query="failed delivery",
    )
    verdict, reason = apply_evidence_rules(
        verdict=missing, previous_queries=["returned to sender"]
    )
    assert verdict.verdict == "retry"
    assert verdict.better_query == "failed delivery"
    assert reason == "search again first"


def test_reply_may_cite_only_retrieved_sources() -> None:
    reply = '{"outcome": "reply", "text": "Hi", "citations": ["made.md#up"]}'
    problem = check_reply(arguments=reply, retrieved_sources=["returns.md#refunds"])
    assert problem["code"] == "invalid_citation"

    reply = '{"outcome": "reply", "text": "Hi", "citations": ["returns.md#refunds"]}'
    assert (
        check_reply(
            arguments=reply,
            retrieved_sources=["returns.md#refunds"],
        )
        is None
    )
