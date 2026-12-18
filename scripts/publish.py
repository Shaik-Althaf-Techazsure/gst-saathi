"""Stage and upload the release. Uploads are PRIVATE until `public` is run.

  .venv/bin/python -I scripts/publish.py stage ADAPTER_DIR [ORIGINAL_ADAPTER_DIR]
  .venv/bin/python -I scripts/publish.py hf          # model + dataset repos (private)
  .venv/bin/python -I scripts/publish.py kaggle      # model + dataset (private)
  .venv/bin/python -I scripts/publish.py space       # demo app as a Docker Space (private)
  .venv/bin/python -I scripts/publish.py public      # flip the HF repos to public
"""
import os
import shutil
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
REL = ROOT / "release"
CARDS = ROOT / "release_cards"
HF_USER, KG_USER = "TechAZsure", "techazsure"
MODEL_REPO, DATA_REPO = f"{HF_USER}/gst-saathi-qwen3.5-2b", f"{HF_USER}/gst-rates-india-2026"
KG_MODEL = f"{KG_USER}/gst-saathi/transformers/qwen3.5-2b-lora"
KG_DATA = f"{KG_USER}/gst-rates-india-2026"
SPACE_REPO = f"{HF_USER}/gst-saathi"
VERSION = os.getenv("RELEASE_VERSION", "v3")
TRAIN_FILE = os.getenv("TRAIN_FILE", "final_train_v2b.csv")
EVAL_TAGS = ["base_2b_8bit", "tuned_v2_8bit", "base_2b_rag_8bit", "tuned_v2_rag_8bit",
             "base_2b_bf16", "tuned_v1_bf16"]
cmd = sys.argv[1]

if cmd == "stage":
    adapter = Path(sys.argv[2])
    m, d = REL / "model", REL / "dataset"
    shutil.rmtree(REL, ignore_errors=True)
    m.mkdir(parents=True); d.mkdir(parents=True)
    for f in adapter.iterdir():
        if f.is_file() and not f.name.startswith(("optimizer", "scheduler", "rng_state", "training_args")):
            shutil.copy2(f, m / f.name)
    orig = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    if orig:  # adapter with the original multimodal key names, for Qwen3_5ForConditionalGeneration
        (m / "multimodal_keys").mkdir()
        for name in ("adapter_config.json", "adapter_model.safetensors"):
            shutil.copy2(orig / name, m / "multimodal_keys" / name)
    shutil.copy2(CARDS / "README.md", m / "README.md")
    if (ROOT / "docs/screenshots").exists():
        shutil.copytree(ROOT / "docs/screenshots", m / "screenshots")
    if (CARDS / "results.png").exists():
        shutil.copy2(CARDS / "results.png", m / "results.png")
    (m / "eval").mkdir()
    for tag in EVAL_TAGS:  # the configurations reported in the card, with every prediction
        for suffix in ("_summary.json", "_predictions.jsonl"):
            shutil.copy2(ROOT / "eval" / f"{tag}{suffix}", m / "eval" / f"{tag}{suffix}")
    if (ROOT / "eval/v3").exists():  # v3: 12-language benchmark, English, frontier baselines
        shutil.copytree(ROOT / "eval/v3", m / "eval/v3")
    vis = ROOT / "docs/visualize"
    if vis.exists() and any(vis.iterdir()):
        shutil.copytree(vis, m / "visualize")
    shutil.copy2(ROOT / "data/processed/rate_table.csv", d / "rate_table.csv")
    shutil.copy2(ROOT / f"data/processed/{TRAIN_FILE}", d / "train.csv")
    shutil.copy2(ROOT / "data/processed/test.csv", d / "test.csv")
    for f in ("test_messy.csv", "test_messy_native.csv"):
        if (ROOT / "data/processed" / f).exists():
            shutil.copy2(ROOT / "data/processed" / f, d / f)
    for f in ("bills", "bills_printed", "bills_dev"):  # the bill-check benchmark: photos + answer keys
        if (ROOT / "data" / f).exists():
            shutil.copytree(ROOT / "data" / f, d / f)
    if (ROOT / "data/processed/bill_item_names.csv").exists():
        shutil.copy2(ROOT / "data/processed/bill_item_names.csv", d / "bill_item_names.csv")
    for sfx in ("_dev", "_train"):
        if (ROOT / f"data/processed/bill_item_names{sfx}.csv").exists():
            shutil.copy2(ROOT / f"data/processed/bill_item_names{sfx}.csv", d / f"bill_item_names{sfx}.csv")
    if (ROOT / "eval/bills").exists():
        shutil.copytree(ROOT / "eval/bills", m / "eval/bills", ignore=shutil.ignore_patterns("v5_read", "*.partial.jsonl"))
    rel = os.getenv("REL", "v3")
    if (ROOT / f"data/processed/final_train_{rel}.csv").exists():
        import pandas as pd
        pd.read_csv(ROOT / f"data/processed/final_train_{rel}.csv").to_csv(d / f"train_{rel}.csv", index=False)
        for older in ("v3", "v5", "v6", "v7"):  # earlier releases' and tried runs' training sets stay in the dataset
            if rel != older and (ROOT / f"data/processed/final_train_{older}.csv").exists():
                pd.read_csv(ROOT / f"data/processed/final_train_{older}.csv").to_csv(d / f"train_{older}.csv", index=False)
        if rel == "v31":
            shutil.copy2(ROOT / "data/processed/answer_templates.json", d / "answer_templates.json")
        test = pd.read_csv(ROOT / "data/processed/test.csv")
        nat = pd.read_csv(ROOT / "data/adaption/test_native.csv")
        orig = nat[nat.target_language_code == "original"].set_index("translation_join_id").original_prompt
        nat = nat[nat.target_language_code != "original"].copy()
        nat["english_question"] = nat.translation_join_id.map(orig)
        nat = nat.merge(test[["prompt", "entry_id", "gst_rate", "hsn"]], left_on="english_question", right_on="prompt")
        nat.rename(columns={"original_prompt": "question", "original_completion": "answer", "target_language_code": "lang"})[
            ["question", "answer", "lang", "entry_id", "gst_rate", "hsn", "english_question"]].to_csv(
            d / "test_multilingual.csv", index=False)
    shutil.copy2(CARDS / "DATASET_README.md", d / "README.md")
    for p in (m, d):
        print(p, sorted(x.name for x in p.iterdir()))

elif cmd == "hf":
    from huggingface_hub import HfApi
    api = HfApi(token=os.environ["HF_TOKEN"])
    api.create_repo(MODEL_REPO, private=True, exist_ok=True)
    if VERSION == "v3" and "v2" not in [b.name for b in api.list_repo_refs(MODEL_REPO).branches]:
        api.create_branch(MODEL_REPO, branch="v2")  # keep the v2 release reachable
    if VERSION == "v5" and "v3" not in [b.name for b in api.list_repo_refs(MODEL_REPO).branches]:
        api.create_branch(MODEL_REPO, branch="v3")  # keep the v3 release reachable
    if VERSION in ("v6", "v7") and "v5" not in [b.name for b in api.list_repo_refs(MODEL_REPO).branches]:
        api.create_branch(MODEL_REPO, branch="v5")  # keep the v5 release reachable
    api.upload_folder(repo_id=MODEL_REPO, folder_path=REL / "model", commit_message=f"GST Saathi {VERSION}",
                      delete_patterns=["eval/*", "eval/v3/*", "eval/bills/*"])
    api.create_repo(DATA_REPO, repo_type="dataset", private=True, exist_ok=True)
    api.upload_folder(repo_id=DATA_REPO, repo_type="dataset", folder_path=REL / "dataset",
                      commit_message="GST rates in force 17 Dec 2026 + training data")
    print("HF:", f"https://huggingface.co/{MODEL_REPO}", f"https://huggingface.co/datasets/{DATA_REPO}")

elif cmd == "kaggle":
    import kagglehub
    kagglehub.model_upload(KG_MODEL, str(REL / "model"), license_name="Apache 2.0",
                           version_notes=os.getenv("KG_NOTES") or
                           f"GST Saathi {VERSION}: Qwen3.5-2B LoRA adapted with Adaption; questions in 13 languages")
    kagglehub.dataset_upload(KG_DATA, str(REL / "dataset"),
                             version_notes=os.getenv("KG_DATA_NOTES") or
                             "GST rates in force 17 Dec 2026, 13-language benchmark, training data")
    print("Kaggle:", f"https://www.kaggle.com/models/{KG_USER}/gst-saathi", f"https://www.kaggle.com/datasets/{KG_DATA}")

elif cmd == "space":
    import tempfile
    from huggingface_hub import HfApi
    api = HfApi(token=os.environ["HF_TOKEN"])
    api.create_repo(SPACE_REPO, repo_type="space", space_sdk="docker", private=os.getenv("SPACE_PUBLIC") != "1",
                    exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        shutil.copytree(ROOT / "app", t / "app", ignore=shutil.ignore_patterns("__pycache__"))
        (t / "data/processed").mkdir(parents=True)
        shutil.copy2(ROOT / "data/processed/rate_table.csv", t / "data/processed/rate_table.csv")
        shutil.copy2(ROOT / "Dockerfile", t / "Dockerfile")
        shutil.copy2(ROOT / "space/README.md", t / "README.md")
        api.upload_folder(repo_id=SPACE_REPO, repo_type="space", folder_path=t, commit_message="GST Saathi app")
    print("Space (private):", f"https://huggingface.co/spaces/{SPACE_REPO}")

elif cmd == "static":  # results explorer as a free static Space (scripts/make_explorer.py builds its data)
    from huggingface_hub import HfApi
    api = HfApi(token=os.environ["HF_TOKEN"])
    api.create_repo(SPACE_REPO, repo_type="space", space_sdk="static", private=False, exist_ok=True)
    api.upload_folder(repo_id=SPACE_REPO, repo_type="space", folder_path=ROOT / "space_static",
                      commit_message="GST Saathi results explorer")
    print("Space:", f"https://huggingface.co/spaces/{SPACE_REPO}")

elif cmd == "public":
    from huggingface_hub import HfApi
    api = HfApi(token=os.environ["HF_TOKEN"])
    api.update_repo_settings(MODEL_REPO, private=False)
    api.update_repo_settings(DATA_REPO, repo_type="dataset", private=False)
    try:
        api.update_repo_settings(SPACE_REPO, repo_type="space", private=False)
    except Exception as e:
        print("space not made public:", e)
    print("HF repos are now public")
