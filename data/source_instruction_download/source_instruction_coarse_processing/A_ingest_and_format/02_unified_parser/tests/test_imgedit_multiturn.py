"""ImgEdit multi-turn uses Pico's sequence builder without dropping context."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.parsers.imgedit_parser import ImgEditParser
from src.parsers.pico_parser import PicoMultiTurnParser
from src import schema


def raw_sequence(kind="content_understanding", context=False):
    steps = [
        {"prompt": "make the person smile", "input_images": ["pool/id/origin_0.png"], "output_images": ["pool/id/result_0.png"]},
        {"prompt": "make their hair shorter", "input_images": ["pool/id/origin_1.png"], "output_images": ["pool/id/result_1.png"]},
    ]
    if context:
        steps.insert(0, {"prompt": "Keep all subsequent edits realistic", "input_images": [], "output_images": []})
    return {"_parquet_file": kind + "_part2.parquet", "data": steps}


class TestImgEditMultiTurn(unittest.TestCase):
    def test_same_sequence_fields_as_pico(self):
        raw = raw_sequence()
        image = ImgEditParser().parse(raw)[0]
        pico = PicoMultiTurnParser(options={"emit": "sequence"}).parse({
            "metadata_edit_turn_prompts": [s["prompt"] for s in raw["data"]],
            "files": [{"id": "original_input_image", "url": "pool/id/origin_0.png"},
                      {"id": "edit_turn1", "url": "pool/id/result_0.png"},
                      {"id": "edit_turn2", "url": "pool/id/result_1.png"}],
        }, index=0)[0]
        for key in ("relation", "instructions", "src_image_ref", "tgt_image_ref",
                    "intermediate_images", "final_image_ref", "turn_index", "parent_sequence_uid"):
            self.assertEqual(image[key], pico[key], key)
        self.assertEqual(schema.validate_record(image), [])

    def test_context_only_first_turn_keeps_alignment(self):
        raw = raw_sequence("content_memory", context=True)
        records = ImgEditParser().parse(raw)
        self.assertEqual(len(records), 1)
        r = records[0]
        self.assertEqual(r["instructions"], [s["prompt"] for s in raw["data"]])
        self.assertEqual(r["src_image_ref"], "pool/id/origin_0.png")
        self.assertEqual(r["intermediate_images"], [None, "pool/id/result_0.png", "pool/id/result_1.png"])
        self.assertEqual(r["final_image_ref"], "pool/id/result_1.png")
        self.assertEqual(r["source_info"]["raw"]["data"], raw["data"])
        self.assertEqual(schema.validate_record(r), [])

    def test_version_backtracking_preserves_instruction_order(self):
        raw = raw_sequence("version_backtracking")
        raw["data"].append({"prompt":"undo the previous edit and return to round 1", "input_images":["pool/id/origin_2.png"], "output_images":["pool/id/result_2.png"]})
        r = ImgEditParser().parse(raw)[0]
        self.assertEqual(r["instructions"], [s["prompt"] for s in raw["data"]])
        self.assertEqual(r["final_image_ref"], "pool/id/result_2.png")
        self.assertEqual(r["source_subset"], "imgedit/version_backtracking")

    def test_duplicate_sources_get_distinct_versions(self):
        parser = ImgEditParser()
        raw = raw_sequence()
        first = parser.parse(raw)[0]
        raw["data"][1]["prompt"] = "make their hair longer"
        second = parser.parse(raw)[0]
        self.assertNotEqual(first["uid"], second["uid"])
        self.assertTrue(first["uid"].endswith("_v0"))
        self.assertTrue(second["uid"].endswith("_v1"))

    def test_singleturn_and_reference_behavior_unchanged(self):
        raw={"_parquet_file":"add_part0.parquet", "prompt":"add glasses to the person", "input_images":["pool/id/original.png"], "output_images":["pool/id/result.png"]}
        r=ImgEditParser().parse(raw)[0]
        self.assertEqual(r["uid"],"img_add_pool_id_original_v0")
        self.assertEqual(r["relation"],"single")
        self.assertEqual(r["instructions"],[raw["prompt"]])
        self.assertEqual(r["tgt_image_ref"],["pool/id/result.png"])
        for category in ["reference_extract","reference_replace"]:
            raw["_parquet_file"]=category+"_part1.parquet"
            self.assertEqual(ImgEditParser().parse(raw),[])

    def test_missing_prompt_does_not_silently_drop_a_turn(self):
        raw=raw_sequence()
        raw["data"][1]["prompt"]=" "
        with self.assertRaises(ValueError): ImgEditParser().parse(raw)

    def test_explicit_emit_both_uses_existing_pico_expansion(self):
        records=ImgEditParser(options={"emit":"both"}).parse(raw_sequence())
        self.assertEqual(len(records),3)
        self.assertIsNone(records[0]["turn_index"])
        self.assertEqual(records[2]["previous_turns"],records[0]["instructions"][:1])
        for r in records: self.assertEqual(schema.validate_record(r),[])


if __name__ == "__main__": unittest.main()
