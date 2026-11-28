import pytest

from app.engine.question_form import is_open_question


@pytest.mark.parametrize(
    "utterance",
    [
        "How would you describe the pain?",
        "What brings you in today?",
        "Tell me more about the headaches.",
        "Can you tell me what happened?",
        "So, why do you think that is?",
        "Okay. Describe a typical day for me.",
        "That sounds hard. What worries you most?",
    ],
)
def test_open(utterance):
    assert is_open_question(utterance)


@pytest.mark.parametrize(
    "utterance",
    [
        "Do you smoke?",
        "Are you taking any medication?",
        "Have you ever had a stroke?",
        "Any allergies?",
        "Is it worse at night?",
        "Hello, I'm Dr Lee, one of the GPs here.",
        "When did it start?",
        "",
    ],
)
def test_closed_or_not_a_question(utterance):
    assert not is_open_question(utterance)
