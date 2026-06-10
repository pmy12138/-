
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DATA_ROOT = (SCRIPT_DIR / "../渲染器" / "JSON").resolve()


def rename_jpg_to_png(scene_dir: Path) -> int:
    textures_dir = scene_dir / "textures"
    if not textures_dir.is_dir():
        return 0

    jpg_files = sorted(textures_dir.glob("*.jpg")) + sorted(textures_dir.glob("*.JPG"))
    renamed = 0

    for jpg_path in jpg_files:
        png_path = jpg_path.with_suffix(".png")
        if png_path.exists():
            print(f"  SKIP (已存在): {png_path.name}")
            continue

        jpg_path.rename(png_path)
        print(f"  OK: {jpg_path.name} -> {png_path.name}")
        renamed += 1

    return renamed


def main():
    if not DATA_ROOT.exists():
        print(f"Error: DATA_ROOT not found: {DATA_ROOT}")
        raise SystemExit(1)

    total = 0
    for scene_dir in sorted(p for p in DATA_ROOT.iterdir() if p.is_dir()):
        count = rename_jpg_to_png(scene_dir)
        if count > 0:
            print(f"[{scene_dir.name}] renamed {count} file(s)")
            total += count

    print(f"\nDone. Total renamed: {total}")


if __name__ == "__main__":
    main()