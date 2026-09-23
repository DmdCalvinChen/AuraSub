# Design Specification: Mechanical Replacement of Spaces with Language-Specific Commas

- **Author**: Antigravity Assistant & Calvin Chen
- **Date**: 2026-09-23
- **Status**: Draft / Under Review
- **Scope**: Translation Output Processing (`core/step4_2_translate_all.py` & `core/step6_generate_final_timeline.py`)

---

## 1. Background & Problem Statement

In the translation workflow of AuraSub, LLM responses and intermediate tokenizations may produce translated text containing spaces between words or phrases (for example, segmented outputs like `人工智能 正在 改变世界` or `こんにちは 世界`).

For languages that do not use spaces as word delimiters (primarily Chinese and Japanese):
- Spaces should be converted to the natural punctuation of the target language (e.g., full-width comma `，` for Chinese, and reading mark `、` for Japanese) to provide natural, readable subtitles.
- Previously, [`core/step6_generate_final_timeline.py`](file:///Users/chen/code/AuraSub/core/step6_generate_final_timeline.py#L151) contained a legacy substitution `re.sub(r'[，。]', ' ', x)` that forcibly stripped punctuation marks into spaces for display subtitles.
- This operation must be **purely mechanical** (rule-based deterministic text transformation without introducing LLM calls or token overhead).

---

## 2. Requirements & Behavior Matrix

### 2.1 Language Delimiter Mapping

| Target Language (`target_language`) | Delimiter / Comma | Notes |
| :--- | :--- | :--- |
| **Chinese** (`zh`, `简体中文`, `繁體中文`, `中文`, `zh-CN`, `zh-TW`) | `，` (全角中文逗号) | Standard Chinese comma |
| **Japanese** (`ja`, `日本語`, `日语`, `Japanese`) | `、` (读点 / 顿号) | Standard Japanese reading mark |
| **Space-Delimited Languages** (`en`, `es`, `fr`, `de`, `ru`, etc.) | *Preserve spaces* | Spaces act as word boundaries in Latin/Cyrillic scripts |

### 2.2 Formatting Rules

1. **CJK Inter-word Space Replacement**:
   - Consecutive CJK characters separated by space(s) are joined with the target language comma.
   - Example: `人工智能 正在 改变世界` $\rightarrow$ `人工智能，正在，改变世界`
   - Example: `こんにちは 世界 ようこそ 日本` $\rightarrow$ `こんにちは、世界、ようこそ、日本`
2. **Preservation of English / Number Internal Spacing**:
   - Spaces between ASCII alphanumeric tokens within a CJK sentence are preserved.
   - Example: `使用 iPhone 16 Pro 手机` $\rightarrow$ `使用 iPhone 16 Pro 手机`
   - Example: `欢迎学习 Python 3.10 编程` $\rightarrow$ `欢迎学习 Python 3.10 编程`
3. **Punctuation Clean-up**:
   - Strip whitespace immediately preceding or following existing punctuation (` ， ` $\rightarrow$ `，`).
   - Deduplicate consecutive commas (`，，` $\rightarrow$ `，`, `、、` $\rightarrow$ `、`).
   - Clean comma-period collisions (`，。` $\rightarrow$ `。`, `。，` $\rightarrow$ `。`).
4. **SRT Subtitle Preservation**:
   - Remove the historical `re.sub(r'[，。]', ' ', x)` in `step6_generate_final_timeline.py` so that output subtitles (`trans.srt`, `trans_src.srt`, `src_trans.srt`) preserve the formatted commas.

---

## 3. Architecture & Implementation Design

### 3.1 Core Transformation Function: `format_translation_text`

We define a shared deterministic function:

```python
def format_translation_text(text: str, target_lang: str = None) -> str:
    """
    Mechanically format translated text:
    - Replaces spaces with language-appropriate commas (Chinese '，', Japanese '、')
    - Preserves internal spaces for Latin/numeric words (e.g. 'iPhone 16')
    - Cleans duplicate or colliding punctuation marks
    """
    if not text or not isinstance(text, str):
        return text if text is not None else ""
        
    if target_lang is None:
        try:
            target_lang = load_key("target_language") or "简体中文"
        except Exception:
            target_lang = "简体中文"
            
    lang_lower = str(target_lang).lower()
    if "zh" in lang_lower or "中" in lang_lower:
        comma = "，"
    elif "ja" in lang_lower or "日" in lang_lower:
        comma = "、"
    else:
        # For space-delimited languages, keep natural spaces
        return text.strip()

    s = text.strip()
    # 1. Normalize multiple spaces to single space
    s = re.sub(r"\s+", " ", s)
    
    # 2. Strip whitespace around existing punctuation marks
    s = re.sub(r"\s*([，。！？；：、,!?;:])\s*", r"\1", s)
    
    # 3. Replace space between CJK characters with target comma using lookahead
    cjk = r"[\u4e00-\u9fff\u3400-\u4dbf\u3040-\u309f\u30a0-\u30ff]"
    s = re.sub(f"({cjk}) (?={cjk})", f"\\1{comma}", s)
    
    # 4. Collapse consecutive duplicate commas and fix punctuation collisions
    s = re.sub(r"[，,]{2,}", "，", s)
    s = re.sub(r"[、]{2,}", "、", s)
    s = re.sub(r"[，、][。.]", "。", s)
    s = re.sub(r"[。.]+[，、]", "。", s)
    
    return s.strip()
```

### 3.2 Integration Points

```mermaid
flowchart TD
    A["LLM Translation Chunks"] --> B["step4_2_translate_all.py"]
    B --> C["format_translation_text(Translation)"]
    C --> D["output/log/translation_results.xlsx"]
    D --> E["step6_generate_final_timeline.py"]
    E --> F["clean_translation() with format_translation_text"]
    E --> G["Remove legacy [，。] -> ' ' replacement"]
    G --> H["Generated SRT Subtitles (trans.srt, etc.)"]
```

1. **[`core/step4_2_translate_all.py`](file:///Users/chen/code/AuraSub/core/step4_2_translate_all.py)**:
   - Apply `format_translation_text` to all translated lines in `trans_text` before timestamp alignment and writing to `TRANSLATION_RESULTS_FILE`.
2. **[`core/step6_generate_final_timeline.py`](file:///Users/chen/code/AuraSub/core/step6_generate_final_timeline.py)**:
   - Update `clean_translation` to invoke `format_translation_text`.
   - Remove line 151: `df_trans_time['Translation'] = df_trans_time['Translation'].apply(lambda x: re.sub(r'[，。]', ' ', x).strip())`.

---

## 4. Test & Verification Plan

1. **Unit Tests** in `tests/test_translation_formatting.py`:
   - Pure Chinese sentence with spaces: `"人工智能 正在 改变世界"` $\rightarrow$ `"人工智能，正在，改变世界"`
   - Pure Japanese sentence with spaces: `"こんにちは 世界 ようこそ 日本"` $\rightarrow$ `"こんにちは、世界、ようこそ、日本"`
   - Mixed Chinese and English words: `"欢迎使用 iPhone 16 Pro 手机"` $\rightarrow$ `"欢迎使用 iPhone 16 Pro 手机"`
   - Multiple spaces and existing punctuation: `"今天  天气 很好 ， 我们 去 公园"` $\rightarrow$ `"今天，天气，很好，我们，去，公园"`
   - Space-delimited language (e.g. English): `"Hello world this is a test"` $\rightarrow$ `"Hello world this is a test"`
2. **Pipeline Verification**:
   - Run full unit test suite via `python -m unittest discover -s tests`.
