import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agentascompiler.candidate import CandidateError, parse_candidate
from agentascompiler.model import Model
from agentascompiler.spec import BuildError, SpecError, load_spec


ROOT = Path(__file__).resolve().parents[1]


class SpecTests(unittest.TestCase):
    def write_spec(self, text):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "spec.json"
            path.write_text(text, encoding="utf-8")
            return load_spec(path)

    def test_both_examples_validate(self):
        for kind, name in (("cli", "temperature-cli"), ("http", "text-http")):
            with self.subTest(kind=kind):
                spec = load_spec(ROOT / "examples" / (name + ".json"))
                self.assertEqual(spec["target"]["kind"], kind)

    def test_ambiguous_json_is_rejected(self):
        with self.assertRaisesRegex(SpecError, "duplicate JSON key"):
            self.write_spec('{"version": 1, "version": 2}')

    def test_http_acceptance_stays_on_loopback(self):
        spec = load_spec(ROOT / "examples" / "text-http.json")
        spec["acceptance"][0]["path"] = "//external.example/health"
        with self.assertRaisesRegex(SpecError, "origin-relative"):
            self.write_spec(json.dumps(spec))


class CandidateTests(unittest.TestCase):
    def test_candidate_cannot_select_a_filename(self):
        data = {"plan": ["step"], "source": "class Solution {}", "path": "../outside"}
        with self.assertRaises(CandidateError):
            parse_candidate(json.dumps(data))

    def test_accepts_json_fence(self):
        answer = '```json\n{"source":"class Solution {}", "plan":["step"]}\n```'
        self.assertEqual(parse_candidate(answer)["source"], "class Solution {}")


class ModelTests(unittest.TestCase):
    def test_remote_cleartext_is_rejected(self):
        with self.assertRaisesRegex(BuildError, "must use HTTPS"):
            Model("http://provider.example/v1", "test", "AAC_TEST_KEY", 2)

    def test_local_endpoint_keeps_api_prefix(self):
        model = Model("http://127.0.0.1:11434/v1/", "test", "AAC_TEST_KEY", 2)
        self.assertEqual(model.endpoint, "http://127.0.0.1:11434/v1/chat/completions")


    def test_chat_contract_omits_acceptance_and_includes_repair_feedback(self):
        spec = load_spec(ROOT / "examples" / "text-http.json")
        model = Model("http://127.0.0.1:11434/v1", "test", "AAC_TEST_KEY", 2)
        response = {"choices": [{"message": {"content": "candidate"}}]}
        with patch.object(model.opener, "open", return_value=io.BytesIO(json.dumps(response).encode())) as opened:
            self.assertEqual(model.generate("system prompt", spec, feedback="invalid JSON"), "candidate")
        request = opened.call_args[0][0]
        payload = json.loads(request.data)
        self.assertEqual(payload["model"], "test")
        self.assertFalse(payload["stream"])
        details = json.loads(payload["messages"][1]["content"])
        self.assertNotIn("acceptance", details["specification"])
        self.assertEqual(details["build_feedback"], "invalid JSON")


if __name__ == "__main__":
    unittest.main()
