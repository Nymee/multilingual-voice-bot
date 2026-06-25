"""
Unit tests for the insurance voice bot.
Run: pytest tests/ -v

LLM calls are mocked — no API keys required.
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app.session import InsuranceSession, SessionManager
from app.bot import InsuranceBot
from app.llm import LLMService, TurnResponse, ExtractedData


# ---------------------------------------------------------------------------
# InsuranceSession
# ---------------------------------------------------------------------------

class TestInsuranceSession:
    def test_session_creation(self):
        s = InsuranceSession("CA123456")
        assert s.call_sid == "CA123456"
        assert s.current_state == "active"
        assert s.language == "en"
        assert s.transcript == []
        assert s.conversation_history == []

    def test_add_exchange(self):
        s = InsuranceSession("CA123456")
        s.add_exchange("user", "Hello", "en")
        s.add_exchange("bot", "Welcome!", "en")
        assert len(s.transcript) == 2
        assert s.transcript[0]["speaker"] == "user"
        assert s.transcript[1]["speaker"] == "bot"

    def test_switch_language(self):
        s = InsuranceSession("CA123456")
        s.switch_language("en", "hi")
        assert s.language == "hi"
        assert s.language_switches[0] == {"timestamp": s.language_switches[0]["timestamp"], "from": "en", "to": "hi"}

    def test_set_recommendation(self):
        s = InsuranceSession("CA123456")
        s.set_recommendation("Health Gold", 25000, 10_000_000, "Best coverage")
        assert s.recommendation["policy"] == "Health Gold"
        assert s.recommendation["premium"] == 25000

    def test_end_call(self):
        s = InsuranceSession("CA123456")
        s.end_call()
        assert s.end_time is not None

    def test_to_dict_includes_conversation_history(self):
        s = InsuranceSession("CA123456")
        s.conversation_history.append({"role": "assistant", "content": "Welcome!"})
        s.end_call()
        data = s.to_dict()
        assert data["call_sid"] == "CA123456"
        assert len(data["conversation_history"]) == 1


# ---------------------------------------------------------------------------
# SessionManager
# ---------------------------------------------------------------------------

class TestSessionManager:
    def test_create_and_get_session(self):
        mgr = SessionManager(sessions_dir="test_sessions")
        s = mgr.create_session("CA123456")
        assert mgr.get_session("CA123456") is s
        assert mgr.get_session("CA999999") is None

    def test_end_session_removes_from_store(self):
        mgr = SessionManager(sessions_dir="test_sessions")
        mgr.create_session("CA123456")
        mgr.end_session("CA123456")
        assert mgr.get_session("CA123456") is None

    def test_save_session_writes_json(self, tmp_path):
        mgr = SessionManager(sessions_dir=str(tmp_path))
        s = mgr.create_session("CA123456")
        s.add_exchange("user", "Hello", "en")
        mgr.save_session("CA123456")
        assert (tmp_path / "CA123456.json").exists()


# ---------------------------------------------------------------------------
# InsuranceBot — deterministic recommendation logic
# ---------------------------------------------------------------------------

@pytest.fixture
def bot():
    mgr = SessionManager()
    return InsuranceBot(mgr)


def _session_with_data(age, income_amount, has_condition):
    s = InsuranceSession("CA_TEST")
    s.collected_data["age"] = age
    s.collected_data["income_amount"] = income_amount
    s.collected_data["has_condition"] = has_condition
    s.collected_data["name"] = "Test User"
    return s


class TestRecommendation:
    def test_young_healthy_low_income_gets_basic(self, bot):
        s = _session_with_data(age=25, income_amount=200_000, has_condition=False)
        rec = bot._recommend(s)
        assert rec["policy"] == "Health Basic"
        assert rec["premium"] == 15_000
        assert rec["coverage"] == 5_000_000

    def test_mid_age_gets_standard(self, bot):
        s = _session_with_data(age=40, income_amount=200_000, has_condition=False)
        rec = bot._recommend(s)
        assert rec["policy"] == "Health Standard"

    def test_mid_income_gets_standard(self, bot):
        s = _session_with_data(age=25, income_amount=500_000, has_condition=False)
        rec = bot._recommend(s)
        assert rec["policy"] == "Health Standard"

    def test_senior_gets_gold(self, bot):
        s = _session_with_data(age=55, income_amount=200_000, has_condition=False)
        rec = bot._recommend(s)
        assert rec["policy"] == "Health Plus Gold"

    def test_pre_existing_condition_gets_gold(self, bot):
        s = _session_with_data(age=30, income_amount=200_000, has_condition=True)
        rec = bot._recommend(s)
        assert rec["policy"] == "Health Plus Gold"
        assert "pre-existing" in rec["reason"]

    def test_high_income_gets_gold(self, bot):
        s = _session_with_data(age=30, income_amount=1_500_000, has_condition=False)
        rec = bot._recommend(s)
        assert rec["policy"] == "Health Plus Gold"
        assert "income" in rec["reason"]

    def test_recommendation_persisted_on_session(self, bot):
        s = _session_with_data(age=40, income_amount=200_000, has_condition=False)
        bot._recommend(s)
        assert s.recommendation is not None
        assert s.recommendation["policy"] == "Health Standard"


# ---------------------------------------------------------------------------
# InsuranceBot — entity merging (_merge_extracted)
# ---------------------------------------------------------------------------

class TestMergeExtracted:
    def test_merges_all_fields(self, bot):
        s = InsuranceSession("CA_TEST")
        ext = ExtractedData(name="Priya", age=32, income_amount=400_000, has_condition=False)
        bot._merge_extracted(ext, s)
        assert s.collected_data["name"] == "Priya"
        assert s.collected_data["age"] == 32
        assert s.collected_data["income_amount"] == 400_000
        assert s.collected_data["has_condition"] is False

    def test_does_not_overwrite_existing(self, bot):
        s = InsuranceSession("CA_TEST")
        s.collected_data["name"] = "Existing"
        ext = ExtractedData(name="New Name")
        bot._merge_extracted(ext, s)
        assert s.collected_data["name"] == "Existing"

    def test_rejects_out_of_range_age(self, bot):
        s = InsuranceSession("CA_TEST")
        ext = ExtractedData(age=200)
        bot._merge_extracted(ext, s)
        assert s.collected_data["age"] is None

    def test_accepts_zero_income(self, bot):
        s = InsuranceSession("CA_TEST")
        ext = ExtractedData(income_amount=0)
        bot._merge_extracted(ext, s)
        assert s.collected_data["income_amount"] == 0


# ---------------------------------------------------------------------------
# InsuranceBot — ask_llm (LLM mocked)
# ---------------------------------------------------------------------------

def _make_turn(reply, name=None, age=None, income_amount=None, has_condition=None, ready=False):
    return TurnResponse(
        reply=reply,
        extracted=ExtractedData(
            name=name, age=age, income_amount=income_amount, has_condition=has_condition
        ),
        ready_to_recommend=ready,
    )


class TestAskLLM:
    @pytest.mark.asyncio
    async def test_normal_turn_returns_reply(self, bot):
        turn = _make_turn("What is your age?", name="Ravi")
        bot.llm.process_turn = AsyncMock(return_value=turn)

        s = bot.session_manager.create_session("CA_001")
        reply = await bot.ask_llm("I am Ravi", s)

        assert reply == "What is your age?"
        assert s.collected_data["name"] == "Ravi"
        assert {"role": "user", "content": "I am Ravi"} in s.conversation_history
        assert {"role": "assistant", "content": "What is your age?"} in s.conversation_history

    @pytest.mark.asyncio
    async def test_llm_failure_returns_fallback(self, bot):
        bot.llm.process_turn = AsyncMock(return_value=None)

        s = bot.session_manager.create_session("CA_002")
        reply = await bot.ask_llm("hello", s)

        assert "repeat" in reply.lower() or "catch" in reply.lower()

    @pytest.mark.asyncio
    async def test_ready_to_recommend_triggers_recommendation(self, bot):
        turn = _make_turn(
            reply="Let me find the best plan for you.",
            name="Ananya", age=45, income_amount=600_000, has_condition=True,
            ready=True,
        )
        bot.llm.process_turn = AsyncMock(return_value=turn)
        bot.llm.explain_recommendation = AsyncMock(
            return_value="Based on your profile, I recommend Health Plus Gold..."
        )

        s = bot.session_manager.create_session("CA_003")
        reply = await bot.ask_llm("yes I have diabetes", s)

        assert "Health Plus Gold" in reply
        assert s.current_state == "end"
        assert s.recommendation["policy"] == "Health Plus Gold"

    @pytest.mark.asyncio
    async def test_ready_flag_ignored_if_data_missing(self, bot):
        # LLM says ready but age was never extracted → should NOT recommend
        turn = _make_turn(
            reply="Let me find the best plan.",
            name="Sundar", age=None, income_amount=None, has_condition=None,
            ready=True,
        )
        bot.llm.process_turn = AsyncMock(return_value=turn)

        s = bot.session_manager.create_session("CA_004")
        reply = await bot.ask_llm("yes", s)

        assert s.current_state != "end"
        assert reply == "Let me find the best plan."

    @pytest.mark.asyncio
    async def test_end_state_returns_fallback_immediately(self, bot):
        s = bot.session_manager.create_session("CA_005")
        s.current_state = "end"
        bot.llm.process_turn = AsyncMock()  # should NOT be called

        reply = await bot.ask_llm("anything", s)

        bot.llm.process_turn.assert_not_called()
        assert reply  # some fallback text


# ---------------------------------------------------------------------------
# LLMService — system prompt contains language and collected data
# ---------------------------------------------------------------------------

class TestLLMServicePrompt:
    def test_prompt_contains_language_name(self):
        svc = LLMService(api_key="fake")
        prompt = svc._collection_prompt("hi", {})
        assert "Hindi" in prompt

    def test_prompt_shows_already_collected(self):
        svc = LLMService(api_key="fake")
        collected = {"name": "Meera", "age": 30, "income_amount": 500_000, "has_condition": False}
        prompt = svc._collection_prompt("ta", collected)
        assert "Meera" in prompt
        assert "30" in prompt
        assert "500,000" in prompt

    def test_prompt_switches_to_kannada(self):
        svc = LLMService(api_key="fake")
        prompt = svc._collection_prompt("kn", {})
        assert "Kannada" in prompt


if __name__ == "__main__":
    pytest.main(["-v", "--tb=short"])
