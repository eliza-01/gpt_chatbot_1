from app.profile.analyzer import RuleBasedAnalyzer


def test_rule_based_thanks_and_short_request() -> None:
    result = RuleBasedAnalyzer().analyze("спасибо, коротко объясни")
    assert result.counter_increments["thanks_count"] == 1
    assert result.preference_updates["prefers_short_answers"] is True
    assert result.trait_observations["politeness"] > 0
    assert any(event.event_type == "gratitude" for event in result.events)
    assert any(event.event_type == "requests_brief_answer" for event in result.events)


def test_rule_based_rude_reply_updates_conflict() -> None:
    result = RuleBasedAnalyzer().analyze("да ты вообще ничего не понимаешь, идиот", reply_to_user_id=2)
    assert result.counter_increments["insult_count"] == 1
    assert result.counter_increments["conflict_count"] == 1
    assert result.trait_observations["politeness"] < 0
    assert result.conflict_score >= 0.65
    assert result.relation_updates[0]["target_user_id"] == 2


def test_rule_based_apology_deescalates() -> None:
    result = RuleBasedAnalyzer().analyze("ладно, сорри, я резко сказал")
    assert result.counter_increments["apology_count"] == 1
    assert result.trait_observations["conflict_tendency"] < 0
    assert any(event.event_type == "deescalates_conflict" for event in result.events)
