# -*- coding: utf-8 -*-
import unittest

from resources.lib.keyword_set_ui import create_custom_keyword_set


class FakeRepository:
    def __init__(self, result=None, error=None):
        self.result = result or {"name": "Deportes", "keywords": ["fútbol", "liga"]}
        self.error = error
        self.calls = []

    def save_keyword_set(self, name, words, enabled=True):
        self.calls.append((name, words, enabled))
        if self.error:
            raise self.error
        return self.result


class KeywordSetUiTests(unittest.TestCase):
    def test_creates_set_from_entered_words(self):
        repo = FakeRepository()
        answers = iter([" Deportes ", " fútbol ", " liga ", ""])
        prompts = []
        messages = []

        result = create_custom_keyword_set(
            repo,
            lambda question: (prompts.append(question), next(answers))[1],
            lambda message, level="info": messages.append((message, level)),
        )

        self.assertEqual(repo.calls, [("Deportes", ["fútbol", "liga"], True)])
        self.assertEqual(result["name"], "Deportes")
        self.assertIn("Palabra clave #2", prompts[2])
        self.assertEqual(messages[0][1], "info")

    def test_blank_name_cancels(self):
        repo = FakeRepository()
        messages = []
        result = create_custom_keyword_set(
            repo, lambda _: "   ",
            lambda message, level="info": messages.append((message, level)),
        )
        self.assertIsNone(result)
        self.assertEqual(repo.calls, [])
        self.assertEqual(messages, [])

    def test_empty_word_list_does_not_save(self):
        repo = FakeRepository()
        messages = []
        answers = iter(["Noticias", ""])
        result = create_custom_keyword_set(
            repo, lambda _: next(answers),
            lambda message, level="info": messages.append((message, level)),
        )
        self.assertIsNone(result)
        self.assertEqual(repo.calls, [])
        self.assertEqual(messages[0][1], "warning")

    def test_repository_error_is_reported(self):
        repo = FakeRepository(error=RuntimeError("database unavailable"))
        answers = iter(["Noticias", "fútbol", ""])
        messages = []
        result = create_custom_keyword_set(
            repo, lambda _: next(answers),
            lambda message, level="info": messages.append((message, level)),
        )
        self.assertIsNone(result)
        self.assertEqual(messages[0][1], "error")
        self.assertIn("database unavailable", messages[0][0])


if __name__ == "__main__":
    unittest.main()
