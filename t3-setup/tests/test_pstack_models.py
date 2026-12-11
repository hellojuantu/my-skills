import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/pstack_models.py"
BUILDER = {"providerInstanceId": "code", "model": "builder"}
REVIEWER = {"providerInstanceId": "second", "model": "reviewer"}


class PstackModelsTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.t3 = self.root / "t3"
        self.profile = self.t3 / "pstack-models.json"
        self.catalog = {
            "features": {"appOwnedSubagents": True},
            "inheritedProviderInstanceId": "code",
            "providers": [
                {"providerInstanceId": "code", "canRunChildTask": True, "canRunCrossProviderChildTask": True,
                 "models": [{"id": "builder", "options": [
                     {"id": "reasoningEffort", "values": ["low", "medium", "high", "xhigh", "max"]},
                     {"id": "fastMode", "values": [True, False]},
                 ]}]},
                {"providerInstanceId": "second", "canRunChildTask": True, "canRunCrossProviderChildTask": True,
                 "models": [{"id": "reviewer", "options": [
                     {"id": "thought_level", "values": ["low", "medium", "high"]},
                 ]}]},
            ],
        }

    def write_json(self, name, data):
        path = self.root / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return str(path)

    def run_cli(self, *argv, cwd=None):
        return subprocess.run([sys.executable, str(SCRIPT), "--t3-home", str(self.t3), *argv],
                              cwd=cwd or self.root, capture_output=True, text=True, timeout=10)

    def read_result(self, result):
        self.assertEqual(0, result.returncode, result.stderr)
        return json.loads(result.stdout)

    def make_profile(self, roles, budget="medium"):
        return {"version": 1, "budget": budget, "roles": roles}

    def proposal(self, action, profile, *extra):
        return self.run_cli(action, "--catalog", self.write_json("catalog.json", self.catalog),
                            "--profile", self.write_json("draft.json", profile), *extra)

    def save(self, roles, budget="medium"):
        preview = self.read_result(self.proposal("preview", self.make_profile(roles, budget)))
        return self.read_result(self.proposal("save", preview, "--confirmed"))

    def resolve(self, role, *extra, cwd=None):
        return self.run_cli("resolve", role, "--catalog", self.write_json("catalog.json", self.catalog),
                            *extra, cwd=cwd)

    def test_confirmed_profile_survives_a_change_of_project(self):
        draft = self.make_profile({"feature, refactoring": BUILDER, "swarm workers": "inherit-parent"})
        preview = self.read_result(self.proposal("preview", draft))
        self.assertFalse(self.profile.exists())
        self.assertEqual("high", preview["roles"]["feature, refactoring"]["options"]["reasoningEffort"])
        self.assertNotEqual(0, self.proposal("save", preview).returncode)
        self.assertFalse(self.profile.exists())
        self.assertEqual(preview, self.read_result(self.proposal("save", preview, "--confirmed")))
        project = self.root / "another project"
        project.mkdir()
        self.assertEqual(preview, self.read_result(self.run_cli("show", cwd=project)))
        resolved = self.read_result(self.resolve("feature, refactoring", cwd=project))
        self.assertEqual({"source": "profile", "targets": [preview["roles"]["feature, refactoring"]],
                          "unavailable": [], "lookup": []}, resolved)
        self.assertEqual([None], self.read_result(self.resolve("swarm workers", cwd=project))["targets"])
        self.assertEqual(0o600, self.profile.stat().st_mode & 0o777)

    def test_preview_matches_catalog_effort_names_and_preserves_explicit_options(self):
        draft = self.make_profile({
            "perf-issue": {**BUILDER, "options": {"fastMode": False}},
            "arena runners": [BUILDER, REVIEWER],
            "judgment and prose": {**REVIEWER, "options": {"thought_level": "high"}},
        }, budget="small")
        roles = self.read_result(self.proposal("preview", draft))["roles"]
        self.assertEqual({"fastMode": False, "reasoningEffort": "medium"}, roles["perf-issue"]["options"])
        self.assertEqual([{"reasoningEffort": "low"}, {"thought_level": "low"}],
                         [target["options"] for target in roles["arena runners"]])
        self.assertEqual({"thought_level": "high"}, roles["judgment and prose"]["options"])

    def test_catalog_that_cannot_match_budget_needs_another_choice(self):
        self.catalog["providers"][0]["models"][0]["options"][0]["values"] = ["xhigh", "max"]
        result = self.proposal("preview", self.make_profile({"swarm workers": BUILDER}, budget="small"))
        self.assertNotEqual(0, result.returncode)
        self.assertIn("at or below low", result.stderr)

    def test_invalid_confirmed_update_keeps_the_existing_profile(self):
        original = self.save({"hillclimb": BUILDER})
        contents = self.profile.read_bytes()
        invalid = {**original, "roles": {**original["roles"],
                                        "hillclimb": {**BUILDER, "options": {"fastMode": "true"}}}}
        result = self.proposal("save", invalid, "--confirmed")
        self.assertNotEqual(0, result.returncode)
        self.assertIn("unsupported option", result.stderr)
        self.assertEqual(contents, self.profile.read_bytes())

    def test_saving_a_partial_table_cannot_drop_an_existing_choice(self):
        saved = self.save({"bug-fix": BUILDER})
        draft = self.make_profile({"perf-issue": REVIEWER})
        rejected = self.proposal("save", draft, "--confirmed")
        self.assertNotEqual(0, rejected.returncode)
        self.assertIn("Missing roles", rejected.stderr)
        self.assertEqual(saved, self.read_result(self.run_cli("show")))
        preview = self.read_result(self.proposal("preview", draft))
        self.assertEqual(saved["roles"]["bug-fix"], preview["roles"]["bug-fix"])
        self.assertEqual("reviewer", preview["roles"]["perf-issue"]["model"])
        self.assertEqual(preview, self.read_result(self.proposal("save", preview, "--confirmed")))

    def test_supported_effort_above_pstack_ceiling_is_rejected_for_saved_roles(self):
        original = self.save({"hillclimb": BUILDER})
        self.catalog["providers"][0]["models"][0]["options"][0]["values"].append("ultra")
        self.catalog["providers"][1]["models"][0]["options"].append(
            {"id": "effort", "values": ["high", "xhigh", "ultrathink"]}
        )
        targets = (
            {**BUILDER, "options": {"reasoningEffort": "max"}},
            {**BUILDER, "options": {"reasoningEffort": "ultra"}},
            {**REVIEWER, "options": {"effort": "ultrathink"}},
        )
        for target in targets:
            draft = {**original, "roles": {**original["roles"], "hillclimb": target}}
            for action, args in (("preview", []), ("save", ["--confirmed"])):
                with self.subTest(action=action, target=target):
                    result = self.proposal(action, draft, *args)
                    self.assertNotEqual(0, result.returncode)
                    self.assertIn("capped at xhigh", result.stderr)
            override = self.write_json("one-off.json", target)
            resolved = self.read_result(self.resolve("hillclimb", "--override", override))
            self.assertEqual([target], resolved["targets"])
        self.assertEqual(original, self.read_result(self.run_cli("show")))

    def test_pstack_budget_for_gemini_neon_panel_seats(self):
        model = {"id": "gemini-4-neon", "options": [
            {"id": "thought_level", "values": ["low", "medium", "high", "xhigh"]},
        ]}
        self.catalog["providers"][1]["models"].append(model)
        seat = {**REVIEWER, "model": model["id"]}
        roles = {"arena runners": [seat], "arena cross-judge pool": [seat],
                 "interrogate reviewers": [seat]}
        for budget, expected in (("large", "xhigh"), ("medium", "high"), ("small", "medium")):
            draft = self.read_result(self.proposal("preview", self.make_profile(roles, budget)))
            for role in roles:
                self.assertEqual(expected, draft["roles"][role][0]["options"]["thought_level"])

    def test_short_catalog_requests_lookup_for_a_saved_model(self):
        saved = self.save({"bug-fix": REVIEWER})
        provider = self.catalog["providers"][1]
        models = provider["models"]
        provider.update(models=[], omittedModels=1)
        resolved = self.read_result(self.resolve("bug-fix"))
        self.assertEqual([REVIEWER], resolved["lookup"])
        self.assertEqual([], resolved["unavailable"])
        incomplete = self.proposal("preview", saved)
        self.assertNotEqual(0, incomplete.returncode)
        self.assertIn("Search for reviewer", incomplete.stderr)
        provider["models"] = models
        resolved = self.read_result(self.resolve("bug-fix"))
        self.assertEqual([saved["roles"]["bug-fix"]], resolved["targets"])
        self.assertEqual([], resolved["lookup"])

    def test_current_capabilities_filter_saved_targets_and_keep_panel_order(self):
        approved = self.save({"interrogate reviewers": [REVIEWER, "auto", BUILDER]})
        chosen_review, _, chosen_builder = approved["roles"]["interrogate reviewers"]
        self.catalog["providers"][1]["canRunCrossProviderChildTask"] = False
        result = self.read_result(self.resolve("interrogate reviewers"))
        self.assertEqual([None, chosen_builder], result["targets"])
        self.assertIn("second/reviewer", result["unavailable"][0])
        self.assertEqual(approved, self.read_result(self.run_cli("show")))
        self.catalog["inheritedProviderInstanceId"] = "second"
        result = self.read_result(self.resolve("interrogate reviewers"))
        self.assertEqual([chosen_review, None, chosen_builder], result["targets"])
        self.assertEqual([], result["unavailable"])

    def test_explicit_override_precedes_saved_or_corrupt_defaults(self):
        self.save({"bug-fix": BUILDER})
        self.profile.write_text("corrupt", encoding="utf-8")
        override = self.write_json("explicit.json", REVIEWER)
        result = self.read_result(self.resolve("bug-fix", "--override", override))
        self.assertEqual({"source": "explicit", "targets": [REVIEWER], "unavailable": [], "lookup": []}, result)
        self.catalog["providers"][1]["canRunChildTask"] = False
        result = self.resolve("bug-fix", "--override", override)
        self.assertNotEqual(0, result.returncode)
        self.assertIn("second/reviewer cannot run", result.stderr)

    def test_unconfigured_roles_follow_runtime_and_disabled_delegation_is_reported(self):
        self.assertEqual({"source": "default", "targets": [None], "unavailable": [], "lookup": []},
                         self.read_result(self.resolve("swarm workers")))
        self.assertEqual({"source": "default", "targets": [], "unavailable": [], "lookup": []},
                         self.read_result(self.resolve("arena runners")))
        self.catalog["features"]["appOwnedSubagents"] = False
        result = self.read_result(self.resolve("swarm workers"))
        self.assertEqual([], result["targets"])
        self.assertIn("cannot be used for inheritance", result["unavailable"][0])
        self.assertFalse(self.profile.exists())


if __name__ == "__main__":
    unittest.main()
