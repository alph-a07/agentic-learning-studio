import importlib.util
import json
import os
import tempfile
import unittest


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAUNCHER_PATH = os.path.join(REPO_ROOT, "scripts", "launch-test-dashboard.py")
SPEC = importlib.util.spec_from_file_location("launch_test_dashboard", LAUNCHER_PATH)
LAUNCHER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(LAUNCHER)


class TestDashboardFixtureTests(unittest.TestCase):
    def test_sandbox_requires_every_project_with_multiple_topics(self):
        with tempfile.TemporaryDirectory(prefix="als-dashboard-fixtures-") as root:
            for project_id, _, _ in LAUNCHER.QA_PROJECTS:
                manifest_path = os.path.join(root, project_id, ".learning-studio", "manifest.json")
                os.makedirs(os.path.dirname(manifest_path), exist_ok=True)
                with open(manifest_path, "w", encoding="utf-8") as manifest:
                    json.dump({
                        "tiers": [{
                            "clusters": [{
                                "topics": [{"topicId": "topic-a"}, {"topicId": "topic-b"}]
                            }]
                        }]
                    }, manifest)

            self.assertTrue(LAUNCHER._qa_projects_ready(root))

            missing_project = os.path.join(root, LAUNCHER.QA_PROJECTS[-1][0], ".learning-studio", "manifest.json")
            os.remove(missing_project)
            self.assertFalse(LAUNCHER._qa_projects_ready(root))

            one_topic_manifest = os.path.join(root, LAUNCHER.QA_PROJECTS[0][0], ".learning-studio", "manifest.json")
            with open(one_topic_manifest, "w", encoding="utf-8") as manifest:
                json.dump({"curriculum": {"clusters": [{"topics": [{"id": "topic-a"}]}]}}, manifest)
            self.assertFalse(LAUNCHER._qa_projects_ready(root))


if __name__ == "__main__":
    unittest.main()
