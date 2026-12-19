"""Model loading, generation and verification of answers against the rate table.

Environment:
  MODEL_ID    base model (HF id or local dir). Unset = table-only mode.
  ADAPTER_ID  LoRA adapter (HF id or local dir), optional.
  LOAD_4BIT   "1" to load in 4-bit (small GPUs).
  DEVICE      "cpu" to force CPU. On CPU the model runs in float32 (DTYPE=bfloat16 to override).
  MERGE_LORA  "1" to merge the adapter into the weights after loading (faster on CPU).
  TORCH_THREADS  CPU threads for torch.
  ANSWER_MODE "short": stop generating after the HSN line. The rate and HSN, the parts that are checked, come
              out exactly as in a full answer (greedy decoding); the source line is added from the official entry.
  VISION      "1": load the multimodal class (Qwen3_5ForConditionalGeneration, vision tower kept in bf16) so the same
              model also reads bill photos (app/billcheck.py). Text answers use the same adapter weights (the
              two loads are compared in eval/README.md). Needs the adapter with multimodal keys:
              the release's multimodal_keys/ folder is used when present, or set VISION_ADAPTER_ID.
  VISION_MAX_PIXELS  largest photo size fed to the vision tower (default 1048576, about 1,000 image tokens).
  VISION_LORA "1": read photos with the adapter on. By default photos are read with the adapter switched off: it was
              trained on text only, and with it on the model stops following the reading format (3 test bills: 1 of
              17 lines read right with it, 17 of 17 without). The GST answers for the lines use the adapter as usual.
  PIPELINE    "v3" (default): questions in Indian scripts are first rewritten by the model into an English
              search query, then answered from the entries that query finds (the v3 adapter is trained for
              this). "v2": search on the question as typed, system + user prompt (the v2 adapter's format).
"""
from __future__ import annotations

import contextlib
import os
import re
import threading
import time

from .rates import RateTable, fmt_rate

SYSTEM = ("You answer questions about the GST rate currently in force on goods in India. "
          "Start your answer with one line in the form 'GST: <rate>%' (or 'GST: Nil (exempt)'), "
          "then give the HSN code and a short explanation.")


class Model:
    def __init__(self):
        self.model = self.tok = None
        self.error: str | None = None
        self.loading = False
        self.lock = threading.Lock()
        self.model_id = os.getenv("MODEL_ID") or None
        self.adapter_id = os.getenv("ADAPTER_ID") or None
        self.grounded = os.getenv("GROUNDED", "1") != "0"
        self.pipeline = os.getenv("PIPELINE", "v3")
        self.vision = os.getenv("VISION") == "1"
        self.img_proc = None

    @property
    def ready(self) -> bool:
        return self.model is not None

    @property
    def can_read(self) -> bool:
        return self.model is not None and self.img_proc is not None

    def _adapter_source(self) -> tuple[str, str | None]:
        """(adapter path or HF id, subfolder). With VISION=1 the adapter with multimodal keys."""
        if not self.vision:
            return self.adapter_id, None
        if os.getenv("VISION_ADAPTER_ID"):
            return os.getenv("VISION_ADAPTER_ID"), None
        if os.path.isdir(self.adapter_id):
            sub = os.path.join(self.adapter_id, "multimodal_keys")
            return (self.adapter_id, "multimodal_keys") if os.path.isdir(sub) else (self.adapter_id, None)
        try:
            from huggingface_hub import file_exists
            if file_exists(self.adapter_id, "multimodal_keys/adapter_config.json"):
                return self.adapter_id, "multimodal_keys"
        except Exception:
            pass
        return self.adapter_id, None

    def read_image(self, image, prompt: str, max_new_tokens: int = 900) -> tuple[str, float]:
        """The model's reply to a photo (a PIL image) and a prompt. Returns (text, seconds)."""

        import torch
        t0 = time.time()
        im = self.img_proc(images=[image.convert("RGB")], return_tensors="pt")
        n = int(im["image_grid_thw"][0].prod()) // self.img_proc.merge_size ** 2
        msgs = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": prompt}]}]
        text = self.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)
        text = text.replace("<|image_pad|>", "<|image_pad|>" * n, 1)
        off = os.getenv("VISION_LORA", "0") != "1" and hasattr(self.model, "disable_adapter")
        with self.lock, torch.no_grad(), (self.model.disable_adapter() if off else contextlib.nullcontext()):
            enc = self.tok(text, return_tensors="pt").to(self.model.device)
            out = self.model.generate(**enc, pixel_values=im["pixel_values"].to(self.model.device),
                                      image_grid_thw=im["image_grid_thw"].to(self.model.device),
                                      max_new_tokens=max_new_tokens, do_sample=False,
                                      pad_token_id=self.tok.pad_token_id or self.tok.eos_token_id)
        reply = self.tok.decode(out[0][enc.input_ids.shape[1]:], skip_special_tokens=True)
        return re.sub(r"<think>.*?</think>", "", reply, flags=re.S).strip(), time.time() - t0

    def load(self) -> None:
        if not self.model_id or self.model is not None:
            return
        self.loading = True
        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
            cpu = os.getenv("DEVICE") == "cpu" or not torch.cuda.is_available()
            if os.getenv("TORCH_THREADS"):
                torch.set_num_threads(int(os.getenv("TORCH_THREADS")))
            dtype = getattr(torch, os.getenv("DTYPE", "float32" if cpu else "bfloat16"))
            kw = dict(dtype=dtype, device_map="cpu" if cpu else {"": 0})
            if os.getenv("LOAD_4BIT") == "1" and not cpu:
                kw["quantization_config"] = BitsAndBytesConfig(
                    load_in_4bit=True, bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_quant_type="nf4")
            elif os.getenv("LOAD_8BIT") == "1" and not cpu:
                kw["quantization_config"] = BitsAndBytesConfig(load_in_8bit=True)
            self.tok = AutoTokenizer.from_pretrained(self.model_id)
            if self.vision:
                from transformers import AutoModelForImageTextToText
                from transformers.models.qwen2_vl.image_processing_pil_qwen2_vl import Qwen2VLImageProcessorPil
                q = kw.get("quantization_config")
                if q is not None:  # quantize the language model only: the vision tower stays bf16
                    q.llm_int8_skip_modules = ["visual", "lm_head"]
                m = AutoModelForImageTextToText.from_pretrained(self.model_id, **kw)
                self.img_proc = Qwen2VLImageProcessorPil.from_pretrained(self.model_id)
                self.img_proc.size = {"longest_edge": int(os.getenv("VISION_MAX_PIXELS", "1048576")),
                                      "shortest_edge": 65536}
            else:
                m = AutoModelForCausalLM.from_pretrained(self.model_id, **kw)
            if self.adapter_id:
                from peft import PeftModel
                path, sub = self._adapter_source()
                m = PeftModel.from_pretrained(m, path, **({"subfolder": sub} if sub else {}))
                if not any(bool(p.detach().abs().sum() > 0) for n, p in m.named_parameters() if "lora_B" in n):
                    raise RuntimeError("the adapter's weights did not load: its keys do not fit this model class "
                                       "(VISION=1 needs the multimodal_keys adapter)")
                if os.getenv("MERGE_LORA") == "1":
                    m = m.merge_and_unload()
            self.model = m.eval()
        except Exception as e:  # keep serving in table-only mode
            self.error = f"{type(e).__name__}: {e}"[:300]
        finally:
            self.loading = False

    def _chat(self, msgs: list[dict], max_new_tokens: int, stop_after_hsn: bool = False, n_best: int = 0,
              adapter: bool = True):
        """Greedy answer (str), or with n_best > 1 the n best beams (list[str]). adapter=False: the base model."""
        import torch
        try:
            text = self.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True,
                                                enable_thinking=False)
        except TypeError:
            text = self.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        off = not adapter and hasattr(self.model, "disable_adapter")
        with self.lock, torch.no_grad(), (self.model.disable_adapter() if off else contextlib.nullcontext()):
            enc = self.tok(text, return_tensors="pt").to(self.model.device)
            extra = {}
            if stop_after_hsn:
                from transformers import StoppingCriteria, StoppingCriteriaList
                tok, start = self.tok, enc.input_ids.shape[1]

                class AfterHsn(StoppingCriteria):
                    def __call__(self, input_ids, scores, **kw):
                        done = bool(re.search(r"^\s*HSN[^\n]*\d[^\n]*\n",
                                              tok.decode(input_ids[0][start:], skip_special_tokens=True), re.M))
                        return torch.full((input_ids.shape[0],), done, dtype=torch.bool, device=input_ids.device)
                extra["stopping_criteria"] = StoppingCriteriaList([AfterHsn()])
            if n_best > 1:
                extra.update(num_beams=n_best, num_return_sequences=n_best)
            out = self.model.generate(**enc, max_new_tokens=max_new_tokens, do_sample=False,
                                      pad_token_id=self.tok.pad_token_id or self.tok.eos_token_id, **extra)
        outs = [re.sub(r"<think>.*?</think>", "", self.tok.decode(o[enc.input_ids.shape[1]:], skip_special_tokens=True),
                       flags=re.S).strip() for o in out]
        return outs if n_best > 1 else outs[0]

    def rewrite(self, question: str) -> list[str]:
        """English search queries for a question written in an Indian script (v3), best first; [] otherwise.
        REWRITE_BEAMS=N > 1 writes N queries by beam search and searches them together (rag.search_multi). Default 1:
        on the 300 Indian-script test questions 3 queries found the right entry slightly more often (86.7% vs 86.0%)
        but gave fewer right rates (90.0% vs 90.7%, eval/v3_v5b3.log) and are slower."""
        from .rag import REWRITE_V3, non_latin
        if self.pipeline != "v3" or not non_latin(question):
            return []
        n = max(1, int(os.getenv("REWRITE_BEAMS", "1")))
        outs = self._chat([{"role": "user", "content": REWRITE_V3.format(q=question)}], 24, n_best=n)
        if isinstance(outs, str):  # one beam: _chat returns the text itself, not a list (iterating it gave letters)
            outs = [outs]
        return [q for q in dict.fromkeys(o.split("\n")[0].strip() for o in outs) if q]

    def generate(self, question: str, max_new_tokens: int = int(os.getenv("MAX_NEW_TOKENS", "200")),
                 short: bool | None = None) -> tuple[str, float, str | None]:
        """Answer a question. Returns (answer, seconds, the English search query when one was written).
        short=True stops after the HSN line (ANSWER_MODE=short sets the default): same rate and HSN, fewer tokens."""
        t0 = time.time()
        query = None
        if self.grounded and self.pipeline == "v3":
            from .rag import prompt_v3, search_multi
            queries = self.rewrite(question)
            query = queries[0] if queries else None
            msgs = [{"role": "user", "content": prompt_v3(question, search_multi(question, queries, 5))}]
        elif self.grounded:  # give the model the closest official entries (see app/rag.py)
            from .rag import SYSTEM_RAG, user_message
            msgs = [{"role": "system", "content": SYSTEM_RAG}, {"role": "user", "content": user_message(question)}]
        else:
            msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
        short = os.getenv("ANSWER_MODE") == "short" if short is None else short
        return self._chat(msgs, max_new_tokens, stop_after_hsn=short).strip(), time.time() - t0, query


def parse_rate(text: str) -> float | None:
    head = text.strip().split("\n")[0] if text.strip() else ""
    zone = head if "GST" in head.upper() else text[:200]
    if re.search(r"\bnil\b|exempt", zone, re.I):
        return 0.0
    m = re.search(r"(\d+(?:\.\d+)?)\s*%", zone)
    return float(m.group(1)) if m else None


def parse_hsn(text: str) -> str | None:
    m = re.search(r"HSN[^0-9\n]{0,15}(\d{4}(?:\s?\d{2}){0,2})", text, re.I)
    return re.sub(r"\s", "", m.group(1)) if m else None


def ground_answer(answer: str | None, entry: dict | None) -> str | None:
    """State the source from the official entry: the model sometimes cites the wrong notification."""
    if not answer or not entry:
        return answer
    src = (f"Source: {entry['schedule_label']}, S. No. {entry['sno']}, Notification No. {entry['source']}, "
           f"in force from {entry['effective_label']}.")
    lines = [src if ln.strip().lower().startswith("source:") else ln for ln in answer.splitlines()]
    if not any(ln.startswith("Source:") for ln in lines):
        lines.insert(min(3, len(lines)), src)
    return "\n".join(lines)


def verify(rates: RateTable, question: str, answer: str | None, query: str | None = None) -> dict:
    """Check a model answer against the official table.

    verified: the stated rate matches the table entry for the stated HSN, or the best text match.
    mismatch: the table has a confident match with a different rate (show the table's rate).
    unverified: no confident table match to compare with.
    """
    matches = rates.search(f"{query} {question}" if query else question, k=5)
    rate = parse_rate(answer) if answer else None
    hsn = parse_hsn(answer) if answer else None
    hsn_hits = rates.by_hsn(hsn) if hsn else []
    best = matches[0] if matches else None
    confident = best is not None and best["score"] >= 4 and (
        len(matches) == 1 or best["score"] >= 1.15 * matches[1]["score"] or best["gst_rate"] == matches[1]["gst_rate"])

    result = {"model_rate": rate, "model_rate_label": fmt_rate(rate) if rate is not None else None,
              "model_hsn": hsn, "matches": matches[:3], "verified_entry": None, "suggested_entry": None}
    if answer is None:
        result["status"] = "table_only"
        result["suggested_entry"] = best
        return result
    if rate is None:
        result.update(status="unverified", suggested_entry=best)
        return result
    # 1) A confident match on the product name decides: several entries can share one HSN
    #    code at different rates (e.g. 4012: retreaded tractor tyres 5%, other retreaded tyres 18%).
    if confident:
        if best["gst_rate"] == rate:
            result.update(status="verified", verified_entry=best)
        else:
            result.update(status="mismatch", suggested_entry=best)
        return result
    # 2) Otherwise trust the stated HSN only if every entry under it has the same rate.
    hit_rates = {e["gst_rate"] for e in hsn_hits}
    if hit_rates == {rate}:
        result.update(status="verified", verified_entry=hsn_hits[0])
    elif best is not None and best["gst_rate"] == rate and best["score"] >= 2 and (
            not hsn_hits or any(e["entry_id"] == best["entry_id"] for e in hsn_hits)):
        result.update(status="verified", verified_entry=best)
    else:
        # 3) The model answers from the entries the search found: if exactly one of them has the stated rate under
        #    the stated HSN, that is the entry it used (e.g. 3104 fertilisers 5% next to 3104 "not to be used as
        #    fertilisers" 18%). On the 511 benchmark answers this confirms 26 more, 23 of them right.
        ids = {e["entry_id"] for e in hsn_hits}
        same = [e for e in matches if e["entry_id"] in ids and e["gst_rate"] == rate]
        if len(same) == 1:
            result.update(status="verified", verified_entry=same[0])
        else:
            result.update(status="unverified", suggested_entry=best)
    return result
