import os
import sys
from typing import Tuple


def remove_trailing_commas(json_text: str) -> Tuple[str, int]:
    """
    Remove trailing commas that appear immediately before a closing '}' or ']'.
    This is done with a simple state machine to avoid touching content inside strings.

    Returns a tuple of (fixed_text, num_removed_commas).
    """
    out_chars = []
    in_string = False
    escape = False
    removed = 0

    for ch in json_text:
        if in_string:
            out_chars.append(ch)
            if escape:
                escape = False
            elif ch == '\\':
                escape = True
            elif ch == '"':
                in_string = False
            continue

        # not in string
        if ch == '"':
            in_string = True
            out_chars.append(ch)
            continue

        if ch in (']', '}'):
            # Walk back to remove a comma directly before this closing token
            j = len(out_chars) - 1
            # skip whitespace
            while j >= 0 and out_chars[j] in (' ', '\t', '\r', '\n'):
                j -= 1
            if j >= 0 and out_chars[j] == ',':
                # remove the comma and any trailing whitespace after it that we skipped
                # First, remove whitespace after comma (which are currently at the end)
                k = len(out_chars) - 1
                while k > j:
                    out_chars.pop()
                    k -= 1
                # remove comma
                out_chars.pop()
                removed += 1
            out_chars.append(ch)
            continue

        out_chars.append(ch)

    return ''.join(out_chars), removed


def process_file(path: str) -> Tuple[bool, int]:
    with open(path, 'r', encoding='utf-8') as f:
        text = f.read()
    fixed, removed = remove_trailing_commas(text)
    if removed > 0:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(fixed)
        return True, removed
    return False, 0


def main():
    if len(sys.argv) < 2:
        print('Usage: python fix_trailing_commas.py <directory>')
        sys.exit(1)
    root = sys.argv[1]
    if not os.path.isdir(root):
        print(f'Not a directory: {root}')
        sys.exit(1)

    total_files = 0
    total_fixed = 0
    total_commas = 0

    for dirpath, dirnames, filenames in os.walk(root):
        for name in filenames:
            if not name.lower().endswith('.json'):
                continue
            total_files += 1
            path = os.path.join(dirpath, name)
            try:
                changed, removed = process_file(path)
                if changed:
                    total_fixed += 1
                    total_commas += removed
                    print(f'Fixed: {path} (removed {removed} comma(s))')
            except Exception as e:
                print(f'Error processing {path}: {e}')

    print(f'Processed {total_files} JSON files; fixed {total_fixed} files; removed {total_commas} trailing comma(s).')


if __name__ == '__main__':
    main()




