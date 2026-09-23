# Mechanical Space-to-Comma Replacement Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mechanically replace spaces in translated text with language-appropriate commas (Chinese `，`, Japanese `、`) while preserving alphanumeric word spacing (e.g. `iPhone 16`), and remove the legacy subtitle comma-stripping code in `step6_generate_final_timeline.py`.

**Architecture:** A deterministic string formatter `format_translation_text(text, target_lang)` handles CJK space-to-comma conversion, whitespace cleanup, and punctuation deduplication. It is plugged into the final translation consolidation step in `step4_2_translate_all.py` and the timeline/subtitle generator in `step6_generate_final_timeline.py`.

**Architecture Diagram:**

```mermaid
graph TD
    A[Translated Chunks] --> B[core/step4_2_translate_all.py]
    B --> C[format_translation_text]
    C --> D[translation_results.xlsx]
    D --> E[core/step6_generate_final_timeline.py]
    E --> F[clean_translation with format_translation_text]
    F --> G[align_timestamp: Commas Preserved in SRTs]
```

**Tech Stack:** Python 3.10+, Regular Expressions (`re`), Pandas, Unittest.

## Global Constraints
- **Zero LLM overhead**: Purely deterministic mechanical text transformation.
- **Language Delimiter Mapping**:
  - Chinese (`zh`, `简体中文`, `繁體中文`, `中文`, `zh-CN`, `zh-TW`): `，` (全角中文逗号)
  - Japanese (`ja`, `日本語`, `日语`, `Japanese`): `、` (读点)
  - Western/Space-delimited (`en`, `es`, `fr`, etc.): Keep natural spaces.
- **Internal English/Number Spacing**: Preserve spaces between alphanumeric tokens (`[A-Za-z0-9] [A-Za-z0-9]`).

---

### Task 1: Core Mechanical Formatter & Unit Tests (TDD)

**Files:**
- Create: `tests/test_translation_formatting.py`
- Modify: `core/step6_generate_final_timeline.py`

**Interfaces:**
- Produces: `format_translation_text(text: str, target_lang: str = None) -> str`

- [ ] **Step 1: Write the failing unit tests in `tests/test_translation_formatting.py`**

```python
import unittest
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.step6_generate_final_timeline import format_translation_text

class TestTranslationFormatting(unittest.TestCase):
    def test_chinese_space_replacement(self):
        self.assertEqual(
            format_translation_text("人工智能 正在 改变世界", target_lang="简体中文"),
            "人工智能，正在，改变世界"
        )
        self.assertEqual(
            format_translation_text("今天  天气 很好 ， 我们 去 公园 玩耍", target_lang="zh"),
            "今天，天气，很好，我们，去，公园，玩耍"
        )

    def test_japanese_space_replacement(self):
        self.assertEqual(
            format_translation_text("こんにちは 世界 ようこそ 日本 東京", target_lang="日本語"),
            "こんにちは、世界、ようこそ、日本、東京"
        )

    def test_mixed_english_numbers_preservation(self):
        self.assertEqual(
            format_translation_text("欢迎使用 iPhone 16 Pro 手机", target_lang="简体中文"),
            "欢迎使用 iPhone 16 Pro 手机"
        )
        self.assertEqual(
            format_translation_text("Coursera 和 热门 课程 例如 deeplearning.ai 平台", target_lang="zh"),
            "Coursera 和，热门，课程，例如 deeplearning.ai 平台"
        )

    def test_western_language_preservation(self):
        self.assertEqual(
            format_translation_text("Hello world this is a test", target_lang="en"),
            "Hello world this is a test"
        )

    def test_edge_cases(self):
        self.assertEqual(format_translation_text("", target_lang="zh"), "")
        self.assertEqual(format_translation_text(None, target_lang="zh"), None)
        self.assertEqual(format_translation_text("   ", target_lang="zh"), "")
        self.assertEqual(format_translation_text("测试，，重复标点。。", target_lang="zh"), "测试，重复标点。")

if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/Users/chen/miniforge3/envs/aurasub/bin/python -m unittest tests/test_translation_formatting.py`
Expected: FAIL with `ImportError: cannot import name 'format_translation_text'`

- [ ] **Step 3: Implement `format_translation_text` in `core/step6_generate_final_timeline.py`**

```python
def format_translation_text(text: str, target_lang: str = None) -> str:
    """
    Mechanically format translated text:
    - Replaces spaces with language-appropriate commas (Chinese '，', Japanese '、')
    - Preserves internal spaces for Latin/numeric words (e.g. 'iPhone 16')
    - Cleans duplicate or colliding punctuation marks
    """
    if not text or not isinstance(text, str):
        return text
        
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

- [ ] **Step 4: Run test to verify it passes**

Run: `/Users/chen/miniforge3/envs/aurasub/bin/python -m unittest tests/test_translation_formatting.py`
Expected: PASS (5/5 tests passed)

---

### Task 2: Integrate `format_translation_text` into `core/step4_2_translate_all.py`

**Files:**
- Modify: `core/step4_2_translate_all.py`

- [ ] **Step 1: Import and apply `format_translation_text` in `translate_all()`**

```python
from core.step6_generate_final_timeline import format_translation_text
```

When building `trans_text`:
```python
        formatted_lines = [format_translation_text(line) for line in best_match[0][2].split('\n')]
        trans_text.extend(formatted_lines)
```

- [ ] **Step 2: Verify `step4_2_translate_all.py` compiles without syntax or import errors**

Run: `/Users/chen/miniforge3/envs/aurasub/bin/python -c "import core.step4_2_translate_all; print('OK')"`
Expected: Output `OK`

---

### Task 3: Update `core/step6_generate_final_timeline.py` Subtitle Output

**Files:**
- Modify: `core/step6_generate_final_timeline.py`

- [ ] **Step 1: Update `clean_translation` and remove legacy `[，。]` substitution in `align_timestamp`**

In `clean_translation(x)`:
```python
def clean_translation(x):
    if pd.isna(x):
        return ''
    cleaned = str(x).strip('。').strip('，').strip('、')
    formatted = format_translation_text(cleaned)
    return autocorrect.format(formatted)
```

In `align_timestamp()`:
Remove:
```python
    # Polish subtitles: replace punctuation in Translation if for_display
    if for_display:
        df_trans_time['Translation'] = df_trans_time['Translation'].apply(lambda x: re.sub(r'[，。]', ' ', x).strip())
```

- [ ] **Step 2: Verify `align_timestamp` retains punctuation in output subtitle generation**

Run: `/Users/chen/miniforge3/envs/aurasub/bin/python -c "import core.step6_generate_final_timeline; print('OK')"`
Expected: Output `OK`

---

### Task 4: Complete Test Suite & Integration Verification

- [ ] **Step 1: Run all test suites across project**

Run: `/Users/chen/miniforge3/envs/aurasub/bin/python -m unittest discover -s tests -p "test_*.py"`
Expected: All tests pass with 0 failures.

- [ ] **Step 2: Commit changes**

Run: `git add tests/test_translation_formatting.py core/step6_generate_final_timeline.py core/step4_2_translate_all.py docs/superpowers/specs/2026-09-23-space-to-comma-design.md docs/superpowers/plans/2026-09-23-space-to-comma-plan.md`
`git commit -m "feat: mechanically replace spaces with language-appropriate commas in translated output"`
