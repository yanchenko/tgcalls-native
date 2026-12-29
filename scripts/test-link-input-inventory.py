import importlib.util
import pathlib
import unittest

spec = importlib.util.spec_from_file_location("inventory", pathlib.Path(__file__).with_name("link-input-inventory.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class LinkInventoryFixture(unittest.TestCase):
    def test_transitive_input_and_no_environment(self):
        graph = {
            "pathFragments": [{"id": 1, "label": "external"}, {"id": 2, "label": "lib.a", "parentId": 1}],
            "artifacts": [{"id": 10, "pathFragmentId": 2}],
            "depSetOfFiles": [{"id": 1, "directArtifactIds": [10]}, {"id": 2, "transitiveDepSetIds": [1]}],
            "actions": [{"mnemonic": "CppLink", "inputDepSetIds": [2], "environmentVariables": [{"key": "PRIVATE", "value": "never print"}]}],
        }
        self.assertEqual(m.inventory(graph), ["external/lib.a"])
        graph["actions"] = []
        with self.assertRaises(ValueError):
            m.inventory(graph)


if __name__ == "__main__":
    unittest.main()
