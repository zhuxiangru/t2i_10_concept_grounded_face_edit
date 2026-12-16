import base64
import hashlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import requests
from PIL import Image

from src.llm_client import llm_client


def _noise_png(path, size):
    image = Image.frombytes("RGB", size, os.urandom(size[0] * size[1] * 3))
    image.save(path, format="PNG")


class RequestTooLargeResizeTest(unittest.TestCase):
    def test_patch_limit_detection_is_specific(self):
        message = "The image you provided requires 31974 patches after processing, exceeding the limit of 30000. Please resize the image and try again."
        self.assertTrue(llm_client._is_image_patch_limit_error(400, message))
        self.assertFalse(llm_client._is_image_patch_limit_error(400, "invalid model"))
        self.assertFalse(llm_client._is_image_patch_limit_error(400, "context token limit exceeded"))
        self.assertFalse(llm_client._is_image_patch_limit_error(403, message))

    def test_patch_resize_uses_pixels_not_encoded_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            big = Path(directory) / "big.png"
            small = Path(directory) / "small.png"
            Image.new("RGB", (1200, 1200)).save(big)
            _noise_png(small, (400, 400))
            original = big.read_bytes()
            resized = llm_client._shrink_largest_local_image(
                llm_client._local_image_payloads([small, big]), by_pixels=True)
            self.assertEqual(resized["path"], str(big))
            self.assertEqual(resized["new_size"], (600, 600))
            self.assertEqual(big.read_bytes(), original)

    def test_local_payloads_do_not_resize_before_request(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image_path = root / "large.png"
            _noise_png(image_path, (400, 300))
            original = image_path.read_bytes()

            payloads = llm_client._local_image_payloads([image_path])

            self.assertIsNone(payloads[0]["size"])
            self.assertEqual(payloads[0]["resize_count"], 0)
            self.assertEqual(payloads[0]["data"], original)
            self.assertEqual(image_path.read_bytes(), original)

    def test_local_payloads_resize_only_with_explicit_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            image_path = Path(directory) / "large.png"
            Image.new("RGB", (3760, 2208), color="red").save(image_path)
            original = image_path.read_bytes()

            payload = llm_client._local_image_payloads(
                [image_path], max_image_size=2048
            )[0]

            self.assertEqual(payload["size"], (2048, 1203))
            self.assertEqual(payload["mime_type"], "image/jpeg")
            self.assertEqual(payload["resize_count"], 1)
            self.assertEqual(payload["original_data"], original)
            self.assertEqual(image_path.read_bytes(), original)

    def test_local_payloads_accept_rectangular_size_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            image_path = Path(directory) / "large.png"
            Image.new("RGB", (3000, 2000), color="blue").save(image_path)
            payload = llm_client._local_image_payloads(
                [image_path], max_image_size=(1600, 1000)
            )[0]
            self.assertEqual(payload["size"], (1500, 1000))

    def test_local_payloads_reject_invalid_explicit_size_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            image_path = Path(directory) / "image.png"
            Image.new("RGB", (20, 20)).save(image_path)
            with self.assertRaisesRegex(ValueError, "max_image_size"):
                llm_client._local_image_payloads([image_path], max_image_size=0)

    def test_each_resize_reselects_current_largest_image(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = root / "first.png"
            second = root / "second.png"
            _noise_png(first, (1000, 800))
            _noise_png(second, (900, 700))
            original_hashes = {
                path: hashlib.sha256(path.read_bytes()).hexdigest()
                for path in (first, second)
            }
            payloads = llm_client._local_image_payloads([first, second])

            first_resize = llm_client._shrink_largest_local_image(payloads)
            second_resize = llm_client._shrink_largest_local_image(payloads)

            self.assertEqual(first_resize["path"], str(first))
            self.assertEqual(first_resize["new_size"], (500, 400))
            self.assertEqual(second_resize["path"], str(second))
            self.assertEqual(second_resize["new_size"], (450, 350))
            for path, digest in original_hashes.items():
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)

    def test_call_retries_repeated_413_and_reselects_largest_image(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = root / "first.png"
            second = root / "second.png"
            _noise_png(first, (1000, 800))
            _noise_png(second, (400, 300))
            requests_seen = []

            def response(status, body):
                result = requests.Response()
                result.status_code = status
                result._content = body
                result.url = "https://example.invalid/v1/chat/completions"
                result.request = requests.Request("POST", result.url).prepare()
                return result

            responses = [
                response(413, b"request entity too large"),
                response(413, b"request entity too large"),
                response(200, b'{"choices":[{"message":{"content":"{\\"ok\\":true}"}}]}'),
            ]

            def fake_post(*args, **kwargs):
                requests_seen.append(kwargs["json"])
                return responses.pop(0)

            with patch.object(llm_client, "_pick_endpoint",
                              return_value=("https://example.invalid/v1", "key")), \
                 patch.object(llm_client, "resolve_model_name", return_value="test"), \
                 patch.object(llm_client.requests, "post", side_effect=fake_post):
                result = llm_client.call_mllm_refine(
                    "inspect", [str(first), str(second)], engine="test", mode="local",
                    max_web_retries=1,
                )

            self.assertEqual(result, {"ok": True})
            self.assertEqual(len(requests_seen), 3)
            request_sizes = []
            for request in requests_seen:
                images = [part["image_url"]["url"]
                          for part in request["messages"][0]["content"]
                          if part["type"] == "image_url"]
                dimensions = []
                for data_url in images:
                    encoded = data_url.split(",", 1)[1]
                    with Image.open(io.BytesIO(base64.b64decode(encoded))) as image:
                        dimensions.append(image.size)
                request_sizes.append(dimensions)

            self.assertEqual(request_sizes[0], [(1000, 800), (400, 300)])
            self.assertEqual(request_sizes[1], [(500, 400), (400, 300)])
            self.assertEqual(request_sizes[2], [(500, 400), (200, 150)])

    def test_call_retries_patch_limit_400(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = root / "first.png"
            second = root / "second.png"
            _noise_png(first, (1000, 800))
            _noise_png(second, (400, 300))
            requests_seen = []

            def response(status, body):
                result = requests.Response()
                result.status_code = status
                result._content = body
                result.url = "https://example.invalid/v1/chat/completions"
                result.request = requests.Request("POST", result.url).prepare()
                return result

            responses = [
                response(400, b"image requires too many patches, exceeding the limit"),
                response(400, b"image requires too many patches, exceeding the limit"),
                response(200, b'{"choices":[{"message":{"content":"{\\"ok\\":true}"}}]}'),
            ]

            def fake_post(*args, **kwargs):
                requests_seen.append(kwargs["json"])
                return responses.pop(0)

            with patch.object(llm_client, "_pick_endpoint",
                              return_value=("https://example.invalid/v1", "key")), \
                 patch.object(llm_client, "resolve_model_name", return_value="test"), \
                 patch.object(llm_client.requests, "post", side_effect=fake_post):
                result = llm_client.call_mllm_refine(
                    "inspect", [str(first), str(second)], engine="test", mode="local",
                    max_web_retries=1,
                )

            self.assertEqual(result, {"ok": True})
            self.assertEqual(len(requests_seen), 3)
            request_sizes = []
            for request in requests_seen:
                images = [part["image_url"]["url"]
                          for part in request["messages"][0]["content"]
                          if part["type"] == "image_url"]
                dimensions = []
                for data_url in images:
                    encoded = data_url.split(",", 1)[1]
                    with Image.open(io.BytesIO(base64.b64decode(encoded))) as image:
                        dimensions.append(image.size)
                request_sizes.append(dimensions)

            self.assertEqual(request_sizes[0], [(1000, 800), (400, 300)])
            self.assertEqual(request_sizes[1], [(500, 400), (400, 300)])
            self.assertEqual(request_sizes[2], [(250, 200), (400, 300)])


if __name__ == "__main__":
    unittest.main()
