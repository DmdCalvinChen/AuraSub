import pandas as pd
import os, sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import re
from rich.panel import Panel
from rich.console import Console
import autocorrect_py as autocorrect
from core.config_utils import load_key

console = Console()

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
    s = re.sub(r"[。]{2,}", "。", s)
    s = re.sub(r"[，、][。.]", "。", s)
    s = re.sub(r"[。.]+[，、]", "。", s)
    
    return s.strip()

CLEANED_CHUNKS_FILE = 'output/log/cleaned_chunks.xlsx'
TRANSLATION_RESULTS_FILE = 'output/log/translation_results.xlsx'

OUTPUT_DIR = 'output'
AUDIO_OUTPUT_DIR = 'output/audio'

SUBTITLE_OUTPUT_CONFIGS = [ 
    ('src.srt', ['Source']),
    ('trans.srt', ['Translation']),
    ('src_trans.srt', ['Source', 'Translation']),
    ('trans_src.srt', ['Translation', 'Source'])
]

AUDIO_SUBTITLE_OUTPUT_CONFIGS = [
    ('src_subs_for_audio.srt', ['Source']),
    ('trans_subs_for_audio.srt', ['Translation'])
]

def convert_to_srt_format(start_time, end_time):
    """Convert time (in seconds) to the format: hours:minutes:seconds,milliseconds"""
    def seconds_to_hmsm(seconds):
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        seconds = seconds % 60
        milliseconds = int(seconds * 1000) % 1000
        return f"{hours:02d}:{minutes:02d}:{int(seconds):02d},{milliseconds:03d}"

    start_srt = seconds_to_hmsm(start_time)
    end_srt = seconds_to_hmsm(end_time)
    return f"{start_srt} --> {end_srt}"

def remove_punctuation(text):
    text = re.sub(r'\s+', ' ', text)
    text = re.sub(r'[^\w\s]', '', text)
    return text.strip()

def show_difference(str1, str2):
    """Show the difference positions between two strings"""
    min_len = min(len(str1), len(str2))
    diff_positions = []
    
    for i in range(min_len):
        if str1[i] != str2[i]:
            diff_positions.append(i)
    
    if len(str1) != len(str2):
        diff_positions.extend(range(min_len, max(len(str1), len(str2))))
    
    print("Difference positions:")
    print(f"Expected sentence: {str1}")
    print(f"Actual match: {str2}")
    print("Position markers: " + "".join("^" if i in diff_positions else " " for i in range(max(len(str1), len(str2)))))
    print(f"Difference indices: {diff_positions}")

def get_sentence_timestamps(df_words, df_sentences):
    """
    Robust Two-pointer word-level matching instead of string substring matching.
    This guarantees that as long as the LLM kept the original word order,
    the timestamps will perfectly align without string sliding issues.
    """
    words_list = df_words['text'].apply(lambda x: remove_punctuation(str(x).strip('"').lower())).tolist()
    starts = df_words['start'].tolist()
    ends = df_words['end'].tolist()
    
    time_stamp_list = []
    global_word_idx = 0
    
    for idx, sentence in df_sentences['Source'].items():
        sent_words = [remove_punctuation(w.lower()) for w in sentence.split() if remove_punctuation(w.lower())]
        
        if not sent_words:
            # Fallback if sentence is entirely punctuation
            time_stamp_list.append((float(starts[global_word_idx]), float(ends[global_word_idx])))
            continue
            
        # The start time corresponds to the first matching word in the sentence
        # We search forward with a bounded lookahead to prevent runaway pointers if words were modified
        start_idx = global_word_idx
        for w in sent_words[:3]:  # Anchor using one of the first 3 words
            lookahead = 0
            found = False
            while global_word_idx + lookahead < len(words_list) and lookahead < 10:
                if words_list[global_word_idx + lookahead] == w:
                    start_idx = global_word_idx + lookahead
                    found = True
                    break
                lookahead += 1
            if found:
                break
                
        if not found:
            # If we couldn't anchor, just use the current global pointer
            start_idx = global_word_idx

        global_word_idx = start_idx

        # Advance for each word in the sentence using a bounded lookahead
        for w in sent_words:
            lookahead = 0
            found = False
            while global_word_idx + lookahead < len(words_list) and lookahead < 5:
                if words_list[global_word_idx + lookahead] == w:
                    found = True
                    break
                lookahead += 1
            
            if found:
                global_word_idx += lookahead + 1

        end_idx = min(max(global_word_idx - 1, start_idx), len(words_list) - 1)

        time_stamp_list.append((float(starts[start_idx]), float(ends[end_idx])))

    return time_stamp_list

def align_timestamp(df_text, df_translate, subtitle_output_configs: list, output_dir: str, for_display: bool = True):
    """Align timestamps and add a new timestamp column to df_translate"""
    df_trans_time = df_translate.copy()

    # Assign an ID to each word in df_text['text'] and create a new DataFrame
    words = df_text['text'].str.split(expand=True).stack().reset_index(level=1, drop=True).reset_index()
    words.columns = ['id', 'word']
    words['id'] = words['id'].astype(int)

    # Process timestamps ⏰
    time_stamp_list = get_sentence_timestamps(df_text, df_translate)
    df_trans_time['timestamp'] = time_stamp_list
    df_trans_time['duration'] = df_trans_time['timestamp'].apply(lambda x: x[1] - x[0])

    # Remove gaps 🕳️
    for i in range(len(df_trans_time)-1):
        delta_time = df_trans_time.loc[i+1, 'timestamp'][0] - df_trans_time.loc[i, 'timestamp'][1]
        if 0 < delta_time < 1:
            df_trans_time.at[i, 'timestamp'] = (df_trans_time.loc[i, 'timestamp'][0], df_trans_time.loc[i+1, 'timestamp'][0])

    # Convert start and end timestamps to SRT format
    df_trans_time['timestamp'] = df_trans_time['timestamp'].apply(lambda x: convert_to_srt_format(x[0], x[1]))

    # Output subtitles 📜
    def generate_subtitle_string(df, columns):
        return ''.join([f"{i+1}\n{row['timestamp']}\n{row[columns[0]].strip()}\n{row[columns[1]].strip() if len(columns) > 1 else ''}\n\n" for i, row in df.iterrows()]).strip()

    if output_dir:
        os.makedirs(output_dir, exist_ok=True)
        for filename, columns in subtitle_output_configs:
            subtitle_str = generate_subtitle_string(df_trans_time, columns)
            with open(os.path.join(output_dir, filename), 'w', encoding='utf-8') as f:
                f.write(subtitle_str)
    
    return df_trans_time

# ✨ Beautify the translation
def clean_translation(x):
    if pd.isna(x):
        return ''
    cleaned = str(x).strip('。').strip('，').strip('、')
    formatted = format_translation_text(cleaned)
    return autocorrect.format(formatted)

def align_timestamp_main():
    df_text = pd.read_excel(CLEANED_CHUNKS_FILE)
    df_text['text'] = df_text['text'].str.strip('"').str.strip()
    df_translate = pd.read_excel(TRANSLATION_RESULTS_FILE)
    df_translate['Translation'] = df_translate['Translation'].apply(clean_translation)
    
    align_timestamp(df_text, df_translate, SUBTITLE_OUTPUT_CONFIGS, OUTPUT_DIR)
    console.print(Panel("[bold green]🎉📝 Subtitles generation completed! Please check in the `output` folder 👀[/bold green]"))

    # for audio
    # Using the exact same perfect chunked file for audio dubbing since we do zero-loss processing now
    align_timestamp(df_text, df_translate, AUDIO_SUBTITLE_OUTPUT_CONFIGS, AUDIO_OUTPUT_DIR)
    console.print(Panel("[bold green]🎉📝 Audio subtitles generation completed! Please check in the `output/audio` folder 👀[/bold green]"))
    

if __name__ == '__main__':
    align_timestamp_main()