#!/usr/bin/env python3
"""
BodhiTree TestSeries — Multi-Provider Batch Explanation Generator v2 (Zero Dependencies)
Runs in Termux inside ~/warmock using FREE API keys from Groq, Cerebras, OpenRouter, or Gemini.

Recommended (fastest & no 503): Groq (free key at https://console.groq.com/keys)
  export GROQ_API_KEY="gsk_..."
  python3 fill_explanations.py --filter ssc_cgl_t1_2025
  python3 fill_explanations.py                          # All remaining papers (auto-resumes)

Also supports:
  export CEREBRAS_API_KEY="csk-..."     # https://cloud.cerebras.ai/
  export OPENROUTER_API_KEY="sk-or-..." # https://openrouter.ai/keys
  export GEMINI_API_KEY="AIza..."       # https://aistudio.google.com/apikey
"""

import argparse
import glob
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

PROVIDERS = {
    "groq": {
        "env": "GROQ_API_KEY",
        "type": "openai",
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "models": ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"],
        "default_batch": 15,
        "default_delay": 2.2,
    },
    "cerebras": {
        "env": "CEREBRAS_API_KEY",
        "type": "openai",
        "url": "https://api.cerebras.ai/v1/chat/completions",
        "models": ["llama-3.3-70b", "llama3.1-8b"],
        "default_batch": 15,
        "default_delay": 2.2,
    },
    "openrouter": {
        "env": "OPENROUTER_API_KEY",
        "type": "openai",
        "url": "https://openrouter.ai/api/v1/chat/completions",
        "models": [
            "meta-llama/llama-3.3-70b-instruct:free",
            "google/gemma-3-27b-it:free",
        ],
        "default_batch": 15,
        "default_delay": 3.5,
    },
    "gemini": {
        "env": "GEMINI_API_KEY",
        "type": "gemini",
        "models": ["gemini-3.8-flash-lite", "gemini-3.8-flash"],
        "default_batch": 20,
        "default_delay": 2.5,
    },
}

HTML_TAG_RE = re.compile(r"<[^>]+>")
IMG_TAG_RE = re.compile(r"\[\[IMG:[^\]]+\]\]")
PAPER_VIEW_RE = re.compile(r"^Question\s+\d+\s*\(Official Paper View\)\s*:?$", re.I)


def is_stub(exp: str) -> bool:
    s = (exp or "").strip()
    return (
        not s
        or s.startswith("Official SSC Answer Key:")
        or s.startswith("Official Answer Key:")
        or s.startswith("Correct Answer:")
        or len(s) < 20
    )


def strip_html(text: str) -> str:
    return re.sub(r"\s+", " ", HTML_TAG_RE.sub(" ", str(text or ""))).strip()


def is_pure_image_q(raw_q: str) -> bool:
    if "[[IMG:" not in (raw_q or ""):
        return False
    no_img = strip_html(IMG_TAG_RE.sub(" ", raw_q))
    return len(no_img) < 25 or bool(PAPER_VIEW_RE.match(no_img))


def paper_priority(path: str):
    name = os.path.basename(path)
    order = [
        "ssc_cgl_t1_2025",
        "ssc_cgl_t2_2025",
        "ssc_cgl_t1_2024",
        "ssc_cgl_t2_2024",
        "ssc_cgl_t1_2023",
        "ssc_cgl_t2_2023",
        "ssc_cgl_t1_2022",
        "ssc_cgl_t2_2022",
        "ssc_cgl_t1_2021",
        "ssc_chsl_t1_2021",
    ]
    for idx, pref in enumerate(order):
        if name.startswith(pref):
            return (idx, name)
    return (len(order), name)


def detect_provider(explicit: str):
    if explicit:
        p = explicit.lower()
        if p not in PROVIDERS:
            print(f"Unknown provider '{explicit}'. Choose from: {', '.join(PROVIDERS)}")
            sys.exit(1)
        key = os.environ.get(PROVIDERS[p]["env"], "").strip()
        if not key:
            key = input(f"Paste your {p.upper()} API key: ").strip()
        return p, key

    # Auto-detect from environment variables in priority order
    for p in ("groq", "cerebras", "openrouter", "gemini"):
        key = os.environ.get(PROVIDERS[p]["env"], "").strip()
        if key:
            return p, key

    # Ask interactively and auto-detect by key prefix
    print("No API key found in environment.")
    print("Tip: Free Groq key (fastest) -> https://console.groq.com/keys")
    key = input("Paste your Groq (gsk_...), Cerebras (csk-...), OpenRouter (sk-or-...), or Gemini (AIza...) key: ").strip()
    if not key:
        print("Error: No API key provided.")
        sys.exit(1)
    if key.startswith("gsk_"):
        return "groq", key
    if key.startswith("csk-"):
        return "cerebras", key
    if key.startswith("sk-or-"):
        return "openrouter", key
    return "gemini", key


def extract_json_object(text: str) -> dict:
    if not text: raise ValueError("Empty content")
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, flags=re.S)
        if m:
            return json.loads(m.group(0))
        raise


def call_openai_compat(provider: str, api_key: str, prompt: str, model_idx: int = 0) -> dict:
    cfg = PROVIDERS[provider]
    model = cfg["models"][model_idx]
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
        "User-Agent": "BodhiTree-TestSeries/2.0",
    }
    if provider == "openrouter":
        headers["HTTP-Referer"] = "https://bodhitree.vercel.app/"
        headers["X-Title"] = "BodhiTree TestSeries"

    payload = {
        "model": model,
        "temperature": 0.2,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are an expert SSC exam tutor. Always reply with a valid JSON object "
                    "mapping each question ID string to its concise plain-text SSC explanation."
                ),
            },
            {"role": "user", "content": prompt},
        ],
    }
    if provider == "groq": payload["max_completion_tokens"] = 4096
    if provider == "groq" and "gpt-oss" in model: payload["reasoning_effort"] = "low"
    if provider in ("groq", "cerebras"):
        payload["response_format"] = {"type": "json_object"}

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(cfg["url"], data=data, headers=headers, method="POST")

    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            text = body["choices"][0]["message"]["content"]
            return extract_json_object(text)
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", errors="replace")[:350]
            except Exception:
                pass
            if e.code in (400, 404) and model_idx + 1 < len(cfg["models"]):
                print(f"    [{provider}] Switching model {model} -> {cfg['models'][model_idx+1]}...", flush=True)
                return call_openai_compat(provider, api_key, prompt, model_idx + 1)
            if e.code == 429:
                low = err_body.lower()
                if "tokens per day" in low or "requests per day" in low or "daily" in low:
                    if model_idx + 1 < len(cfg["models"]):
                        print(f"    [{provider}] Daily limit on {model}, switching to {cfg['models'][model_idx+1]}...", flush=True)
                        return call_openai_compat(provider, api_key, prompt, model_idx + 1)
                    raise RuntimeError("DAILY_QUOTA_REACHED")
                wait = 12 * (attempt + 1)
                print(f"    [HTTP 429] Rate limit, waiting {wait}s...", flush=True)
                time.sleep(wait)
                continue
            if e.code in (500, 502, 503, 504):
                wait = 10 * (attempt + 1)
                print(f"    [HTTP {e.code}] Server busy, retrying in {wait}s...", flush=True)
                time.sleep(wait)
                continue
            raise RuntimeError(f"HTTP {e.code}: {err_body}")
        except (urllib.error.URLError, OSError, TimeoutError, json.JSONDecodeError, KeyError, ValueError) as e:
            wait = 5 * (attempt + 1)
            print(f"    [Retry {attempt+1}/4] {type(e).__name__}: {e} (waiting {wait}s)", flush=True)
            time.sleep(wait)

    raise RuntimeError("Failed after 4 retries")


def call_gemini(api_key: str, prompt: str, model_idx: int = 0) -> dict:
    models = PROVIDERS["gemini"]["models"]
    model = models[model_idx]
    if False:
        url = (
            f"https://aiplatform.googleapis.com/v1/publishers/google/models/"
            f"{model}:generateContent?key={urllib.parse.quote(api_key)}"
        )
    else:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent?key={urllib.parse.quote(api_key)}"
        )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "thinkingConfig": {"thinkingBudget": 0},
            "responseMimeType": "application/json",
        },
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "User-Agent": "BodhiTree-TestSeries/2.0"},
        method="POST",
    )

    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            text = body["candidates"][0]["content"]["parts"][0]["text"]
            return extract_json_object(text)
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", errors="replace")[:350]
            except Exception:
                pass
            if e.code == 404 and model_idx + 1 < len(models):
                return call_gemini(api_key, prompt, model_idx + 1)
            if e.code in (429, 500, 503):
                if "RESOURCE_EXHAUSTED" in err_body and "day" in err_body.lower():
                    raise RuntimeError("DAILY_QUOTA_REACHED")
                wait = 15 * (attempt + 1)
                print(f"    [HTTP {e.code}] Busy/rate-limited, retrying in {wait}s...", flush=True)
                time.sleep(wait)
                continue
            raise RuntimeError(f"HTTP {e.code}: {err_body}")
        except (urllib.error.URLError, OSError, TimeoutError, json.JSONDecodeError, KeyError, ValueError) as e:
            wait = 5 * (attempt + 1)
            print(f"    [Retry {attempt+1}/4] {type(e).__name__}: {e} (waiting {wait}s)", flush=True)
            time.sleep(wait)

    raise RuntimeError("Failed after 4 retries")


def call_llm(provider: str, api_key: str, prompt: str) -> dict:
    if PROVIDERS[provider]["type"] == "gemini":
        return call_gemini(api_key, prompt)
    return call_openai_compat(provider, api_key, prompt)


def build_prompt(batch_items):
    lines = [
        "Write a clear, concise, exact SSC-exam explanation for each MCQ below.",
        "Rules:",
        "1. Return ONLY a JSON object mapping each string ID (e.g. \"0\", \"1\") to its explanation string.",
        "2. Do NOT repeat 'The correct answer is option X' — start directly with the concise step-by-step logic, grammar rule, formula, or key GK fact (2-4 crisp sentences max).",
        "3. Use clean plain text (standard symbols +, -, ×, ÷, =, ², ³, √). Never use LaTeX backslashes.",
        "4. Always verify your reasoning matches the given official correct option.",
        "",
        "Questions:",
    ]
    for item in batch_items:
        opts_str = " | ".join(f"({i+1}) {o}" for i, o in enumerate(item["opts"]))
        lines.append(
            f'ID="{item["id"]}" | Section={item["sec"]} | Q: {item["q"]} | '
            f'Options: {opts_str} | Correct: Option {item["ans"]+1} ({item["correct_opt"]})'
        )
    return "\n".join(lines)


def bump_sw_cache(sw_path: str = "testseries/sw.js"):
    if not os.path.exists(sw_path):
        return None
    with open(sw_path, "r", encoding="utf-8") as f:
        s = f.read()
    m1 = re.search(r"testseries-offline-v(\d+)", s)
    m2 = re.search(r"testseries-papers-v(\d+)", s)
    if not (m1 and m2):
        return None
    v1 = int(m1.group(1)) + 1
    v2 = int(m2.group(1)) + 1
    s_new = re.sub(r"testseries-offline-v\d+", f"testseries-offline-v{v1}", s)
    s_new = re.sub(r"testseries-papers-v\d+", f"testseries-papers-v{v2}", s_new)
    with open(sw_path, "w", encoding="utf-8") as f:
        f.write(s_new)
    return (v1, v2)


def process_paper(path: str, provider: str, api_key: str, batch_size: int, delay: float) -> int:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    qs = data.get("questions", []) if isinstance(data, dict) else data
    pending = []
    for idx, q in enumerate(qs):
        key = "exp" if "exp" in q else "explanation"
        if not is_stub(q.get(key, "")):
            continue
        opts = q.get("opts") or q.get("options") or []
        ans = q.get("ans")
        if not isinstance(ans, int) or ans < 0 or ans >= len(opts):
            continue
        raw_q = q.get("q") or q.get("question") or ""
        if is_pure_image_q(raw_q):
            continue
        q_clean = strip_html(IMG_TAG_RE.sub(" ", raw_q))
        if len(q_clean) < 8:
            continue
        # Cap OCR-bloated text so a single question doesn't overflow batch tokens
        if len(q_clean) > 1500:
            q_clean = q_clean[:1500] + "..."
        corr_opt = strip_html(opts[ans])
        if len(corr_opt) > 100:
            corr_opt = f"Option {chr(65 + ans)}"
        pending.append({
            "idx": idx,
            "id": str(idx),
            "key": key,
            "sec": q.get("sec") or q.get("section") or "General",
            "q": q_clean,
            "opts": [strip_html(o)[:140] for o in opts],
            "ans": ans,
            "correct_opt": corr_opt,
        })

    if not pending:
        return 0

    name = os.path.basename(path)
    total_batches = (len(pending) + batch_size - 1) // batch_size
    filled = 0
    for b_idx, start in enumerate(range(0, len(pending), batch_size), 1):
        chunk = pending[start : start + batch_size]
        prompt = build_prompt(chunk)
        result = call_llm(provider, api_key, prompt)
        if not isinstance(result, dict):
            continue
        batch_added = 0
        for item in chunk:
            raw_exp = result.get(item["id"]) or result.get(int(item["id"]))
            if not isinstance(raw_exp, str):
                continue
            body = re.sub(r"\s+", " ", raw_exp).strip()
            body = re.sub(
                r"^The correct answer is\s+\*\*option\s+\d+\*\*[^.\n]*\.\s*",
                "",
                body,
                flags=re.I,
            ).strip()
            if len(body) < 20:
                continue
            q = qs[item["idx"]]
            q[item["key"]] = (
                f"The correct answer is **option {item['ans'] + 1}** "
                f"i.e. **{item['correct_opt']}**.\n{body}"
            )
            filled += 1
            batch_added += 1

        # Atomic save after every batch so Ctrl+C never loses progress
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as wf:
            json.dump(data, wf, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, path)
        print(f"    {name} [batch {b_idx}/{total_batches}]: +{batch_added} saved", flush=True)
        time.sleep(delay)

    return filled


def main():
    parser = argparse.ArgumentParser(description="Batch-fill TestSeries explanations (Groq / Cerebras / OpenRouter / Gemini)")
    parser.add_argument("--model", default="")
    parser.add_argument("--provider", default="", help="Provider: groq, cerebras, openrouter, gemini (auto-detected if omitted)")
    parser.add_argument("--dir", default="testseries/data/papers", help="Papers folder (default: testseries/data/papers)")
    parser.add_argument("--filter", default="", help="Only process papers matching substring (e.g. ssc_cgl_t1_2025)")
    parser.add_argument("--batch", type=int, default=0, help="Questions per API call (default: provider optimal)")
    parser.add_argument("--delay", type=float, default=-1.0, help="Seconds between API calls (default: provider optimal)")
    args = parser.parse_args()

    provider, api_key = detect_provider(args.provider)
    cfg = PROVIDERS[provider]
    if args.model: cfg["models"] = [args.model]
    batch_size = args.batch if args.batch > 0 else cfg["default_batch"]
    delay = args.delay if args.delay >= 0 else cfg["default_delay"]

    papers = sorted(glob.glob(os.path.join(args.dir, "*.json")), key=paper_priority)
    if args.filter:
        papers = [p for p in papers if args.filter.lower() in os.path.basename(p).lower()]
    if not papers:
        print(f"No papers found in {args.dir} matching '{args.filter}'. Make sure you run inside ~/warmock.")
        sys.exit(1)

    print(f"Provider: {provider.upper()} ({cfg['models'][0]}) | {len(papers)} papers | batch={batch_size} | delay={delay}s")
    total_filled = 0
    for i, path in enumerate(papers, 1):
        name = os.path.basename(path)
        try:
            n = process_paper(path, provider, api_key, batch_size, delay)
            total_filled += n
            if n > 0:
                print(f"[{i:3d}/{len(papers)}] {name}: +{n} total (session: +{total_filled})", flush=True)
        except RuntimeError as e:
            if "DAILY_QUOTA_REACHED" in str(e):
                print(f"\nDaily free quota reached after +{total_filled} explanations. Progress is saved—re-run tomorrow or switch provider to continue!")
                break
            print(f"[{i:3d}/{len(papers)}] {name}: ERROR ({e}) — continuing...", flush=True)
        except KeyboardInterrupt:
            print(f"\nPaused cleanly after +{total_filled} explanations. Re-run the same command anytime to resume!")
            break

    print(f"\nDone! Session added +{total_filled} explanations.")
    if total_filled > 0:
        bumped = bump_sw_cache("testseries/sw.js")
        if bumped:
            print(f"Auto-bumped testseries/sw.js -> testseries-offline-v{bumped[0]} / testseries-papers-v{bumped[1]}")
        print("Push to Vercel:")
        print('  git add testseries/data/papers testseries/sw.js && git commit -m "Fill TestSeries explanations" && git push')


if __name__ == "__main__":
    main()
