"""Make an AutoScientist Qwen3.5 adapter load on the text-only model.

AutoScientist trains Qwen3.5 as Qwen3_5ForConditionalGeneration, so LoRA keys look like
`base_model.model.model.language_model.layers...`. AutoModelForCausalLM loads Qwen3_5ForCausalLM, whose
modules are `model.layers...`; with the original keys PEFT silently loads 0 LoRA weights.

  .venv/bin/python -I scripts/remap_adapter.py SRC_ADAPTER_DIR DST_ADAPTER_DIR [BASE_MODEL_ID]
"""
import json
import shutil
import sys
from pathlib import Path

from safetensors.torch import load_file, save_file

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
base = sys.argv[3] if len(sys.argv) > 3 else "Qwen/Qwen3.5-2B"
shutil.rmtree(dst, ignore_errors=True)
shutil.copytree(src, dst)
sd = load_file(src / "adapter_model.safetensors")
new = {k.replace("base_model.model.model.language_model.", "base_model.model.model."): v for k, v in sd.items()}
assert len(new) == len(sd)
save_file(new, dst / "adapter_model.safetensors", metadata={"format": "pt"})
cfg = json.loads((dst / "adapter_config.json").read_text())
cfg["base_model_name_or_path"] = base
(dst / "adapter_config.json").write_text(json.dumps(cfg, indent=2))
changed = sum(a != b for a, b in zip(sorted(sd), sorted(new)))
print(f"remapped {changed}/{len(sd)} tensor names -> {dst}")
