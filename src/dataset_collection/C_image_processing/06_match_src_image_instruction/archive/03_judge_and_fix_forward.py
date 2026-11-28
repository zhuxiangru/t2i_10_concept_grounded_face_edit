"""Compatibility alias. Run stage 03_classify_image_in_taxonomy before stage 04."""
import importlib
_module = importlib.import_module(".04_judge_and_fix_forward", __package__)
globals().update({k: v for k, v in vars(_module).items() if not k.startswith("__")})
if __name__ == "__main__":
    _module.main()
