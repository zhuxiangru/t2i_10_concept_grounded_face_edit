"""Offline checks for image request routing."""

import base64
import importlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
client = importlib.import_module("src.llm_client.image_model_client")


class ImageModelEndpointTest(unittest.TestCase):
    def test_tiantoken_gemini_registered_routes(self):
        for alias, model in (
            ("nano-banana-pro-tiantoken", "gemini-3-pro-image"),
            ("nano-banana-pro-tiantoken-c", "gemini-3-pro-image-preview"),
        ):
            with self.subTest(alias=alias):
                base_url, _ = client.resolve_endpoint(alias)
                endpoint = client.MODEL_REGISTRY[alias]["endpoint"]
                self.assertEqual(
                    base_url.rstrip("/") + "/" + endpoint.strip("/"),
                    f"https://api.tiantoken.com/v1beta/models/{model}:generateContent",
                )

    def test_registry_endpoint_and_default(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "source.jpg"
            source.write_bytes(b"source image")
            response = Mock()
            response.json.return_value = {
                "data": [{"b64_json": base64.b64encode(b"generated image").decode("ascii")}]
            }
            entries = {
                "custom": {
                    "base_url": "https://example.test/api/",
                    "api_key": "test-key",
                    "endpoint": "/v3/images/generations/",
                },
                "default": {
                    "base_url": "https://example.test/v1",
                    "api_key": "test-key",
                },
                "empty-model": {
                    "base_url": "https://example.test/v1",
                    "api_key": "test-key",
                    "model": "   ",
                },
            }
            with patch.dict(client.MODEL_REGISTRY, entries), patch.object(
                client.requests, "post", return_value=response
            ) as post:
                for model, url in (
                    ("custom", "https://example.test/api/v3/images/generations"),
                    ("default", "https://example.test/v1/images/edits"),
                    ("empty-model", "https://example.test/v1/images/edits"),
                ):
                    with self.subTest(model=model):
                        result = client.call_image_edit_refine(
                            str(source), "edit prompt", engine=model, size="1024x1024"
                        )
                        self.assertEqual(result, b"generated image")
                        self.assertEqual(post.call_args.args[0], url)
                        request = post.call_args.kwargs
                        body = request.get("json", request.get("data"))
                        self.assertEqual(body["prompt"], "edit prompt")
                        self.assertEqual(body["model"], model)

    def test_chat_image_and_verification_retry(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "source.jpg"
            source.write_bytes(b"source image")
            encoded = base64.b64encode(b"generated image").decode("ascii")
            response = Mock()
            response.json.return_value = {
                "choices": [{"message": {"content": f"Edited image:\n![image](data:image/jpeg;base64,{encoded})"}}]
            }
            entry = {
                "base_url": "https://example.test/v1/",
                "api_key": "test-key",
                "model": "gemini-nano-banana-2.1",
                "endpoint": "/chat/completions/",
            }
            verify = Mock(side_effect=[
                (False, None, "aspect ratio mismatch"),
                (True, b"verified image", None),
            ])
            with patch.dict(client.MODEL_REGISTRY, {"chat-image": entry}), patch.object(
                client.requests, "post", return_value=response
            ) as post:
                result = client.call_image_edit_refine(
                    str(source), "edit prompt", engine="chat-image",
                    post_verification_func=verify, kwargs={"expected_size": "1024x1024"},
                )
            self.assertEqual(result, b"verified image")
            self.assertEqual(post.call_count, 2)
            first, second = post.call_args_list
            self.assertEqual(first.args[0], "https://example.test/v1/chat/completions")
            self.assertNotIn("files", first.kwargs)
            self.assertNotIn("data", first.kwargs)
            payload = first.kwargs["json"]
            self.assertEqual(payload["model"], "gemini-nano-banana-2.1")
            content = payload["messages"][0]["content"]
            self.assertEqual(content[0]["text"], "edit prompt")
            self.assertEqual(
                content[1]["image_url"]["url"],
                "data:image/jpeg;base64," + base64.b64encode(b"source image").decode("ascii"),
            )
            self.assertIn("aspect ratio mismatch", second.kwargs["json"]["messages"][0]["content"][0]["text"])
            verify.assert_called_with(b"generated image", expected_size="1024x1024")

    def test_chat_without_image_reports_error(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "source.jpg"
            source.write_bytes(b"source image")
            response = Mock()
            response.json.return_value = {"choices": [{"message": {"content": "No image generated"}}]}
            entry = {
                "base_url": "https://example.test/v1",
                "api_key": "test-key",
                "endpoint": "chat/completions",
            }
            with patch.dict(client.MODEL_REGISTRY, {"chat-image": entry}), patch.object(
                client.requests, "post", return_value=response
            ), patch.object(client.time, "sleep"):
                with self.assertRaisesRegex(RuntimeError, "No base64 image in chat response content"):
                    client.call_image_edit_refine(
                        str(source), "edit prompt", engine="chat-image", max_retries=1,
                    )

    def test_gemini_generate_content_native_protocol(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "source.jpg"
            source.write_bytes(b"source image")
            encoded = base64.b64encode(b"generated image").decode("ascii")
            response = Mock()
            response.json.return_value = {
                "candidates": [{"content": {"parts": [
                    {"text": "done"},
                    {"inlineData": {"mimeType": "image/png", "data": encoded}},
                ]}}]
            }
            entry = {
                "base_url": "https://example.test/v1beta",
                "api_key": "test-key",
                "model": "gemini-3-pro-image-preview",
                "endpoint": "models/gemini-3-pro-image-preview:generateContent",
            }
            with patch.dict(client.MODEL_REGISTRY, {"gemini-image": entry}), patch.object(
                client.requests, "post", return_value=response
            ) as post:
                result = client.call_image_edit_refine(
                    str(source), "edit prompt", engine="gemini-image", size="1024x1024"
                )
            self.assertEqual(result, b"generated image")
            self.assertEqual(post.call_args.args[0], "https://example.test/v1beta/models/gemini-3-pro-image-preview:generateContent")
            payload = post.call_args.kwargs["json"]
            self.assertEqual(payload["contents"][0]["parts"][0]["text"], "edit prompt")
            self.assertEqual(payload["generationConfig"]["responseModalities"], ["TEXT", "IMAGE"])


if __name__ == "__main__":
    unittest.main()
