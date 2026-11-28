"""Offline regression checks for prompt conflicts and generation provenance."""

import copy
import importlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from src.generation_prompts import (
    build_generation_prompt, read_generation_metadata, select_prompt_profile,
)


class PromptScopeTests(unittest.TestCase):
    def test_simple_bilingual_edits_get_relevant_constraints(self):
        examples = {
            "将人物头发修改为粉色。": "hair_color",
            "Dye the woman's hair pink.": "hair_color",
            "把她的衬衫改为蓝色": "clothing_color",
            "Change his shirt color to blue.": "clothing_color",
            "让人物微笑": "smile",
            "Make her smile.": "smile",
            "摘掉人物的眼镜": "remove_eyewear",
            "Remove his glasses.": "remove_eyewear",
        }
        for instruction, expected in examples.items():
            with self.subTest(instruction=instruction):
                self.assertEqual(select_prompt_profile(instruction), expected)
                self.assertIn("TASK-SPECIFIC REQUIREMENTS:", build_generation_prompt(instruction))

    def test_composite_negative_and_unknown_edits_do_not_lock_target_attributes(self):
        examples = [
            "将头发改为粉色，并剪短至耳朵上方。",
            "Dye her hair pink and make it short.",
            "Change her hair color to pink, and warm the scene lighting.",
            "Do not dye her hair pink.",
            "Keep her pink hair and make her smile.",
            "Change the baby's age and gender to a young adult woman.",
            "让人物显得苍老一些，增加皮肤皱纹。",
            "把整个画面调整为暖色调。",
            "改成这样。",
        ]
        for instruction in examples:
            with self.subTest(instruction=instruction):
                prompt = build_generation_prompt(instruction)
                self.assertEqual(select_prompt_profile(instruction), "generic")
                self.assertNotIn("TASK-SPECIFIC REQUIREMENTS:", prompt)
                self.assertIn(instruction, prompt)
                self.assertIn("do not use them to prevent or weaken any explicitly requested change", prompt)
                for aspect in ("color temperature", "skin texture", "shadows", "geometry"):
                    self.assertIn(aspect, prompt)

    def test_original_text_is_not_rewritten(self):
        instruction = "  请让人物微笑。\n保留黑白影调。  "
        self.assertIn("REQUESTED EDIT:\n" + instruction + "\n\n", build_generation_prompt(instruction))

    def test_empty_instruction_cannot_generate_preservation_only_image(self):
        for instruction in (None, "", " \n"):
            with self.subTest(instruction=instruction):
                with self.assertRaises(ValueError):
                    build_generation_prompt(instruction)


class GenerationIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.collect = importlib.import_module("src.candidate_generator")
        cls.loop = importlib.import_module("src.candidate_pipeline")
        buf = io.BytesIO()
        Image.new("RGB", (32, 32), "gray").save(buf, format="PNG")
        cls.image_bytes = buf.getvalue()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source.png"
        self.source.write_bytes(self.image_bytes)
        self.instruction = "将人物头发修改为粉色。"


    def test_collect_preserves_new_prompt_provenance_across_restart_and_leaves_old_images_unlabelled(self):
        pool = self.root / "collect"
        old_image = pool / "uid" / "gen1.png"
        old_image.parent.mkdir(parents=True)
        old_image.write_bytes(self.image_bytes)
        generator = self.collect.EditTargetImageGenerator(pool, 2, "offline-test", 2)
        with patch.object(self.collect, "call_image_edit_refine", return_value=self.image_bytes) as api:
            result = generator.process_one_record("uid", str(self.source), self.instruction, {})
        api.assert_called_once()
        self.assertEqual(api.call_args.kwargs["instruction"], build_generation_prompt(self.instruction))
        self.assertEqual(api.call_args.kwargs["src_image_path"], str(self.source))
        old, new = result["candidates"]
        self.assertNotIn("generation_prompt_version", old)
        self.assertEqual(new["generation_prompt_profile"], "hair_color")
        self.assertEqual(new["generation_prompt"], api.call_args.kwargs["instruction"])
        self.assertTrue(Path(new["image_path"]).with_suffix(".prompt.json").is_file())

        # Even after the template changes, a cached image keeps its actual prompt.
        resumed = self.collect.EditTargetImageGenerator(pool, 2, "offline-test", 1)
        with patch.object(self.collect, "call_image_edit_refine") as api, patch(
            "src.generation_prompts.PROMPT_VERSION", "future_version"
        ):
            again = resumed.process_one_record("uid", str(self.source), self.instruction, {})
        api.assert_not_called()
        self.assertEqual(result, again)

    def test_loop_generates_with_wrapped_prompt_but_judges_with_original_instruction(self):
        def evaluate(sample, auxiliary_root, **kwargs):
            directory = auxiliary_root / sample['uid']
            directory.mkdir(parents=True)
            (directory / 'interactions.json').write_text('[]')
            winner = len(sample['tgt_paths']) - 1 if len(sample['tgt_paths']) > 1 else None
            result = {**sample, **{k: v for k, v in kwargs.items() if not k.startswith('existing_')},
                      'question_infos': [{'question_index': 1}], 'results': [{'score': {'Q': True, 'C': True, 'E': .8, 'P': .9},
                                 'image_paths': {'target': path}} for path in sample['tgt_paths']],
                    'best_tgt_index': winner,
                    'best_tgt_path': sample['tgt_paths'][winner] if winner is not None else None,
                    'interactions_path': str(directory / 'interactions.json')}
            (directory / 'result.json').write_text(json.dumps(result))
            return result
        judge = Mock(side_effect=evaluate)
        args = self.loop.build_parser('loop').parse_args([
            '--input_file', str(self.root / 'input.jsonl'), '--output_file', str(self.root / 'output.jsonl'),
            '--input_image_dir', str(self.root), '--gen_pool_dir', str(self.root / 'loop'),
            '--min_short_side', '0', '--min_aesthetic_clip', '0', '--min_aesthetic_portrait', '0',
            '--max_rounds', '1', '--num_gen_per_round', '1'])
        generator = self.loop.CandidatePipeline(args, judge)
        rec = {
            "uid": "uid", "real_image_ref": self.source.name,
            "forward_info": {"summary": {"instruction": self.instruction}},
            "generation_prompt": "upstream dataset prompt",
            "select_edited_image_info": {"status": "exhausted"},
            "target_image_info": {"candidates": [{"image_id": "gen1", "image_path": str(self.source)}]},
        }
        original_forward = copy.deepcopy(rec["forward_info"])
        with patch.object(self.collect, "call_image_edit_refine", return_value=self.image_bytes) as api:
            rec = generator.run_one(rec, "loop")
            result = rec["loop_edited_image_info"]
        self.assertEqual(result["final_status"], "accepted")
        self.assertEqual(api.call_args.kwargs["instruction"], build_generation_prompt(self.instruction))
        self.assertEqual(judge.call_args.kwargs["sample"]["instruction"], self.instruction)
        self.assertEqual(rec["forward_info"], original_forward)
        self.assertEqual(rec["generation_prompt"], "upstream dataset prompt")
        old, new = rec["target_image_info"]["candidates"]
        self.assertNotIn("generation_prompt_version", old)
        self.assertEqual(new["image_id"], "gen2")
        self.assertEqual(new["generation_prompt"], api.call_args.kwargs["instruction"])
        self.assertEqual(result["rounds"][0]["new_candidates"][0], new)

    def test_both_generators_reuse_cached_png_without_fabricating_metadata(self):
        for module, generator in (
            (self.collect, self.collect.EditTargetImageGenerator(self.root / "collect", 1, "offline-test", 1)),
            (self.collect, self.collect.EditTargetImageGenerator(self.root / "loop", 1, "offline-test", 1)),
        ):
            with self.subTest(module=module.__name__):
                with patch.object(module, "call_image_edit_refine", return_value=self.image_bytes):
                    path, err = generator.edit_one_image("uid", str(self.source), self.instruction, "gen1")
                self.assertIsNone(err)
                Path(path).with_suffix(".prompt.json").unlink()
                with patch.object(module, "call_image_edit_refine") as api:
                    cached, err = generator.edit_one_image("uid", str(self.source), self.instruction, "gen1")
                api.assert_not_called()
                self.assertEqual(path, cached)
                self.assertEqual(read_generation_metadata(cached), {})

    def test_api_failure_creates_no_image_or_provenance(self):
        for module, generator in (
            (self.collect, self.collect.EditTargetImageGenerator(self.root / "collect", 1, "offline-test", 1)),
            (self.collect, self.collect.EditTargetImageGenerator(self.root / "loop", 1, "offline-test", 1)),
        ):
            with self.subTest(module=module.__name__):
                with patch.object(module, "call_image_edit_refine", side_effect=RuntimeError("offline failure")):
                    path, err = generator.edit_one_image("uid", str(self.source), self.instruction, "gen1")
                self.assertIsNone(path)
                self.assertIn("offline failure", err)
        self.assertEqual(list(self.root.rglob("*.prompt.json")), [])
        self.assertEqual(list(self.root.rglob("gen*.png")), [])

    def test_bad_metadata_does_not_break_legacy_candidate_reuse(self):
        path = self.root / "gen1.png"
        path.write_bytes(self.image_bytes)
        for content in ("not json", json.dumps({"generation_prompt_version": "preserve_v1"})):
            path.with_suffix(".prompt.json").write_text(content, encoding="utf-8")
            with self.assertLogs("src.generation_prompts", level="WARNING"):
                self.assertEqual(read_generation_metadata(path), {})


if __name__ == "__main__":
    unittest.main()
