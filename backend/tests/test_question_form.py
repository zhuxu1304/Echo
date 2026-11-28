import pytest

from app.engine.question_form import is_leading, is_open_question, question_form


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


@pytest.mark.parametrize(
    "utterance, form",
    [
        ("How long has this been going on?", "focused"),
        ("How many cigarettes a day?", "focused"),
        ("What is the name of your tablet?", "focused"),
        ("When did it start?", "focused"),
        ("What's been going on?", "open"),
        ("How would you describe it?", "open"),
        ("How are you feeling?", "open"),
        ("Do you smoke?", "closed"),
        ("Thanks for coming in.", "none"),
        ("When did it start? Tell me about it.", "open"),
    ],
)
def test_question_form(utterance, form):
    assert question_form(utterance) == form


@pytest.mark.parametrize(
    "utterance, leading",
    [
        ("You don't smoke, do you?", True),
        ("It's worse at night, isn't it?", True),
        ("I assume you take your tablets every day.", True),
        ("Have you had any thrush?", False),
        ("I know this can feel awkward. Do you drink alcohol?", False),
    ],
)
def test_leading(utterance, leading):
    assert is_leading(utterance) is leading
