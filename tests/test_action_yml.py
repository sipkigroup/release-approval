"""Lint of action.yml (needs PyYAML): the rules this action keeps, checked on every change.

- action.yml at the root, composite, every `run` step has a shell (required for composite steps);
- no `${{ }}` inside a `run` script: inputs reach the scripts only through env (no injection through an input);
- every input used by a step exists, every input is used, outputs point at a step id that exists;
- every `uses:` is pinned by a full 40-hex commit SHA (a tag can be moved);
- the script the action runs is next to action.yml ($GITHUB_ACTION_PATH is the repository root).
Run: python -m unittest discover -s tests -v
"""
import os
import re
import unittest

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPR = re.compile(r"\$\{\{\s*(.*?)\s*\}\}")


def load():
    with open(os.path.join(ROOT, "action.yml"), encoding="utf-8") as f:
        return yaml.safe_load(f)


class ActionYml(unittest.TestCase):
    def setUp(self):
        self.a = load()
        self.steps = self.a["runs"]["steps"]

    def test_one_metadata_file_at_the_root(self):
        self.assertFalse(os.path.exists(os.path.join(ROOT, "action.yaml")), "one metadata file: action.yml")
        for k in ("name", "description", "inputs", "outputs", "runs", "branding"):
            self.assertIn(k, self.a)
        self.assertLess(len(self.a["description"]), 125, "Marketplace refuses to publish: Description must be less than 125 characters")

    def test_composite_and_shell_on_every_run_step(self):
        self.assertEqual(self.a["runs"]["using"], "composite")
        for st in self.steps:
            self.assertTrue(("run" in st) ^ ("uses" in st), st.get("name"))
            if "run" in st:
                self.assertEqual(st.get("shell"), "bash", st.get("name"))

    def test_no_expression_inside_a_script(self):
        for st in self.steps:
            if "run" in st:
                self.assertIsNone(EXPR.search(st["run"]), "inputs go through env, not into the script: %s" % st.get("name"))

    def test_inputs_used_and_existing(self):
        declared = set(self.a["inputs"])
        used = set()
        for m in EXPR.finditer(yaml.safe_dump(self.steps)):
            e = m.group(1)
            if e.startswith("inputs."):
                used.add(e[len("inputs."):])
        self.assertEqual(used - declared, set(), "used but not declared")
        self.assertEqual(declared - used, set(), "declared but never used")
        for name in ("files", "destination", "agent"):
            self.assertTrue(self.a["inputs"][name].get("required"), name)

    def test_outputs_point_at_existing_steps(self):
        ids = {st.get("id") for st in self.steps}
        for name, o in self.a["outputs"].items():
            m = re.fullmatch(r"\$\{\{ steps\.([a-z_-]+)\.outputs\.([a-z_-]+) \}\}", o["value"])
            self.assertIsNotNone(m, name)
            self.assertIn(m.group(1), ids, name)

    def test_uses_pinned_by_full_commit_sha(self):
        for st in self.steps:
            if "uses" in st:
                self.assertRegex(st["uses"], r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$", st.get("name"))

    def test_the_script_is_next_to_action_yml(self):
        runs = [st["run"] for st in self.steps if "run" in st]
        # the interpreter is the one the action prepared ("$DW_PYTHON"), so only the path of the script is looked for
        self.assertTrue(any('"$GITHUB_ACTION_PATH/release_approval.py"' in r for r in runs))
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "release_approval.py")))


class Workflows(unittest.TestCase):
    def test_this_repositorys_workflows_pin_by_sha_and_read_only(self):
        d = os.path.join(ROOT, ".github", "workflows")
        names = sorted(n for n in os.listdir(d) if n.endswith((".yml", ".yaml")))
        self.assertTrue(names)
        for n in names:
            with open(os.path.join(d, n), encoding="utf-8") as f:
                w = yaml.safe_load(f)
            self.assertEqual(w.get("permissions"), {"contents": "read"}, n)
            for job in w["jobs"].values():
                for st in job.get("steps", []):
                    if "uses" in st and not st["uses"].startswith("./"):     # ./ is this action itself
                        self.assertRegex(st["uses"], r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$", n)


if __name__ == "__main__":
    unittest.main()
