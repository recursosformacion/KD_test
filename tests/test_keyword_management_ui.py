# -*- coding: utf-8 -*-
import unittest

from resources.lib.keyword_management_ui import manage_keyword_sets


class FakeRepository:
    def __init__(self, sets):
        self.sets = sets
        self.enabled_calls = []
        self.add_calls = []
        self.deleted = []

    def list_keyword_sets(self):
        return self.sets

    def save_keyword_set(self, name, keywords, enabled=True):
        self.sets.append({
            "name": name, "keywords": list(keywords),
            "enabled": enabled, "is_builtin": False,
        })
        return self.sets[-1]

    def set_keyword_set_enabled(self, name, enabled):
        self.enabled_calls.append((name, enabled))

    def add_words_to_keyword_set(self, name, words):
        self.add_calls.append((name, words))

    def delete_keyword_set(self, name):
        self.deleted.append(name)


class FakeDialog:
    def __init__(self, selects=(), multiselect=None, inputs=(), yesno=True):
        self.selects = iter(selects)
        self.multiselect_result = multiselect
        self.inputs = iter(inputs)
        self.yesno_result = yesno
        self.calls = []

    def select(self, heading, options):
        self.calls.append(("select", heading, options))
        return next(self.selects)

    def multiselect(self, heading, options, preselect=None):
        self.calls.append(("multiselect", heading, options, preselect))
        return self.multiselect_result

    def input(self, heading, input_type=None):
        self.calls.append(("input", heading))
        return next(self.inputs)

    def ok(self, heading, message):
        self.calls.append(("ok", heading, message))

    def yesno(self, heading, message):
        self.calls.append(("yesno", heading, message))
        return self.yesno_result


class KeywordManagementUiTests(unittest.TestCase):
    def setUp(self):
        self.messages = []
        self.logs = []

    def notify(self, message, level="info"):
        self.messages.append((message, level))

    def log(self, message):
        self.logs.append(message)

    def test_enable_selection_updates_only_changed_sets(self):
        sets = [
            {"name": "Base", "keywords": ["uno"], "enabled": True, "is_builtin": True},
            {"name": "Extra", "keywords": ["dos"], "enabled": False, "is_builtin": False},
        ]
        repo = FakeRepository(sets)
        dialog = FakeDialog(selects=[0], multiselect=[1])
        manage_keyword_sets(repo, dialog, self.notify, self.log)
        self.assertEqual(repo.enabled_calls, [("Base", False), ("Extra", True)])
        self.assertEqual(self.messages[0][0], "1 conjunto(s) activos guardados.")

    def test_multiselect_cancel_does_not_change_sets(self):
        repo = FakeRepository([{"name": "Base", "keywords": [], "enabled": True, "is_builtin": True}])
        manage_keyword_sets(repo, FakeDialog(selects=[0], multiselect=None), self.notify, self.log)
        self.assertEqual(repo.enabled_calls, [])

    def test_create_custom_set_delegates_to_creation_flow(self):
        repo = FakeRepository([])
        dialog = FakeDialog(selects=[1], inputs=["Deportes", "fútbol", "liga", ""])
        manage_keyword_sets(repo, dialog, self.notify, self.log, input_type="alpha")
        self.assertTrue(any("guardado" in message for message, _ in self.messages))

    def test_view_builtin_keywords(self):
        repo = FakeRepository([{
            "name": "Base", "keywords": ["uno", "dos"], "enabled": True, "is_builtin": True,
        }])
        dialog = FakeDialog(selects=[2, 0, 0])
        manage_keyword_sets(repo, dialog, self.notify, self.log)
        self.assertTrue(any(call[0] == "ok" and "uno\ndos" == call[2] for call in dialog.calls))

    def test_add_words_to_existing_set(self):
        repo = FakeRepository([{
            "name": "Base", "keywords": ["uno"], "enabled": True, "is_builtin": True,
        }])
        dialog = FakeDialog(selects=[2, 0, 1], inputs=["dos", ""])
        manage_keyword_sets(repo, dialog, self.notify, self.log)
        self.assertEqual(repo.add_calls, [("Base", ["dos"])])
        self.assertTrue(any("actualizado" in message for message, _ in self.messages))

    def test_builtin_set_does_not_offer_delete(self):
        repo = FakeRepository([{
            "name": "Base", "keywords": ["uno"], "enabled": True, "is_builtin": True,
        }])
        dialog = FakeDialog(selects=[2, 0, 2])
        manage_keyword_sets(repo, dialog, self.notify, self.log)
        sub_options = dialog.calls[2][2]
        self.assertEqual(len(sub_options), 2)
        self.assertEqual(repo.deleted, [])

    def test_custom_set_can_be_deleted_after_confirmation(self):
        repo = FakeRepository([{
            "name": "Personal", "keywords": ["uno"], "enabled": True, "is_builtin": False,
        }])
        dialog = FakeDialog(selects=[2, 0, 2], yesno=True)
        manage_keyword_sets(repo, dialog, self.notify, self.log)
        self.assertEqual(repo.deleted, ["Personal"])

    def test_repository_error_is_logged_and_reported(self):
        class BrokenRepository(FakeRepository):
            def list_keyword_sets(self):
                raise RuntimeError("db offline")

        manage_keyword_sets(BrokenRepository([]), FakeDialog(), self.notify, self.log)
        self.assertTrue(any("db offline" in item for item in self.logs))
        self.assertEqual(self.messages[0][1], "error")


if __name__ == "__main__":
    unittest.main()
