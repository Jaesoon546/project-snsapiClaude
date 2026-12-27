"""python -m unittest discover tests 로 실행 (API 호출 없음)."""

import json
import tempfile
import unittest
from pathlib import Path

from sns_generator.generator import MockWriter, build_prompt
from sns_generator.pipeline import load_rules, run
from sns_generator.reviewer import apply_replacements, check_post, status_of
from sns_generator.scraper import scrape

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = str(ROOT / "samples" / "product_sample.html")


class ScraperTest(unittest.TestCase):
    def test_parse_sample(self):
        p = scrape(SAMPLE)
        self.assertEqual(p.name, "스테인리스 모듈 선반 3단")
        self.assertEqual(p.brand, "모듈랩")
        self.assertIn("129000", p.price)
        self.assertEqual(len(p.features), 5)
        self.assertNotIn("고객센터", p.page_text)  # nav 제거 확인


class ReviewerTest(unittest.TestCase):
    def setUp(self):
        self.rules = load_rules()

    def test_banned_word_is_error(self):
        post = {"channel": "threads", "title": "", "body": "모듈랩 선반은 최고예요. 어디에 둘까요?",
                "hashtags": []}
        issues = check_post(post, self.rules)
        self.assertEqual(status_of(issues), "게시 불가")

    def test_replacement_fixes_error(self):
        post = {"channel": "threads", "title": "", "body": "모듈랩 선반은 업계 최고 수준의 마감이에요. 어디에 둘까요?",
                "hashtags": []}
        fixed = apply_replacements(post, self.rules)
        self.assertNotIn("최고", fixed["body"])
        self.assertIn("꼼꼼한 마감", fixed["body"])

    def test_length_limit(self):
        post = {"channel": "threads", "title": "", "body": "모듈랩 " + "가" * 600, "hashtags": []}
        rules = [i["rule"] for i in check_post(post, self.rules)]
        self.assertIn("길이", rules)


class PipelineTest(unittest.TestCase):
    def test_mock_run_end_to_end(self):
        rules = load_rules()
        with tempfile.TemporaryDirectory() as tmp:
            result, folder = run(SAMPLE, MockWriter(), rules, ["instagram", "blog", "threads"],
                                 tone_review=True, out_dir=tmp, mode="mock", log=lambda *_: None)
            self.assertTrue((folder / "result.json").exists())
            self.assertTrue((folder / "review_sheet.md").exists())
            saved = json.loads((folder / "result.json").read_text(encoding="utf-8"))
            self.assertEqual(len(saved["posts"]), 3)
            insta = saved["posts"][0]
            self.assertTrue(insta["revised"])            # 금지어가 있어 자동 수정됨
            self.assertNotEqual(insta["status"], "게시 불가")
            for item in saved["posts"]:
                self.assertNotIn("최고", item["post"]["body"])

    def test_prompt_contains_rules(self):
        rules = load_rules()
        prompt = build_prompt(scrape(SAMPLE), rules, ["instagram"])
        self.assertIn("금지어", prompt)
        self.assertIn("인스타그램", prompt)


class FakeClaudeTest(unittest.TestCase):
    """실제 API 대신 가짜 응답으로 ClaudeWriter의 요청·파싱 흐름을 확인한다."""

    def test_claude_writer_with_fake_client(self):
        from types import SimpleNamespace

        from sns_generator.generator import ClaudeWriter

        calls = []
        posts = {"posts": [{"channel": "threads", "title": "", "hashtags": ["모듈랩"],
                            "body": "모듈랩 선반, 단을 더하고 빼며 쓸 수 있어요. 어디에 두고 싶으세요?"}]}

        def fake_create(**kwargs):
            calls.append(kwargs)
            text = SimpleNamespace(type="text", text=json.dumps(posts, ensure_ascii=False))
            return SimpleNamespace(stop_reason="end_turn", content=[text])

        writer = ClaudeWriter.__new__(ClaudeWriter)
        writer.model = "claude-opus-5-6"
        writer.client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=fake_create)))

        result = writer.write_posts(scrape(SAMPLE), load_rules(), ["threads"])
        self.assertEqual(result[0]["channel"], "threads")
        self.assertEqual(calls[0]["output_config"]["format"]["type"], "json_schema")
        self.assertEqual(calls[0]["fallbacks"], "default")

    def test_refusal_is_not_used(self):
        from types import SimpleNamespace

        from sns_generator.generator import ClaudeWriter

        writer = ClaudeWriter.__new__(ClaudeWriter)
        writer.model = "claude-opus-5-6"
        writer.client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(
            create=lambda **_: SimpleNamespace(stop_reason="refusal", content=[]))))
        with self.assertRaises(RuntimeError):
            writer.write_posts(scrape(SAMPLE), load_rules(), ["threads"])


if __name__ == "__main__":
    unittest.main()
