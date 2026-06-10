import argparse
import csv
import os
import shutil
from pathlib import Path


MODALITY_COLUMNS = {
    "input": "noisy_lr",
    "gt": "gt_hr",
    "ref": "ref_hr",
    "albedo": "albedo",
    "depth": "depth",
    "normal": "normal",
}


def link_or_copy(src, dst, mode):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        return "exists"
    if mode == "copy":
        shutil.copy2(src, dst)
        return "copied"
    try:
        os.link(src, dst)
        return "linked"
    except OSError:
        shutil.copy2(src, dst)
        return "copied"


def read_rows(csv_path):
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def split_rows(rows, test_scenes):
    test_scenes = set(test_scenes)
    train, test = [], []
    for row in rows:
        if row["scene"] in test_scenes:
            test.append(row)
        else:
            train.append(row)
    return train, test


def write_manifest(rows, output_path):
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "split",
                "scene",
                "target_idx",
                "ref_idx",
                "name",
                "input",
                "gt",
                "ref",
                "albedo",
                "depth",
                "normal",
                "source_noisy_lr",
                "source_gt_hr",
                "source_ref_hr",
                "source_ref_default",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)


def build_split(source_root, output_root, test_scenes, mode):
    source_root = source_root.resolve()
    output_root = output_root.resolve()
    rows = read_rows(source_root / "ref_pairs_next_view.csv")
    train_rows, test_rows = split_rows(rows, test_scenes)

    manifest = []
    stats = {"exists": 0, "linked": 0, "copied": 0}

    for split_name, split_rows_ in [("train", train_rows), ("test", test_rows)]:
        for row in split_rows_:
            name = f"{row['scene']}_scene_{int(row['target_idx']):04d}.png"
            manifest_row = {
                "split": split_name,
                "scene": row["scene"],
                "target_idx": row["target_idx"],
                "ref_idx": row["ref_idx"],
                "name": name,
                "source_noisy_lr": row["noisy_lr"],
                "source_gt_hr": row["gt_hr"],
                "source_ref_hr": row["ref_hr"],
                "source_ref_default": row["ref_source_default"],
            }

            for folder, column in MODALITY_COLUMNS.items():
                src = Path(row[column])
                dst = output_root / split_name / folder / name
                result = link_or_copy(src, dst, mode)
                stats[result] += 1
                manifest_row[folder] = str(dst)

            manifest.append(manifest_row)

    write_manifest(manifest, output_root / "manifest.csv")

    print(f"Source: {source_root}")
    print(f"Output: {output_root}")
    print(f"Train samples: {len(train_rows)}")
    print(f"Test samples: {len(test_rows)}")
    print(f"Test scenes: {', '.join(test_scenes)}")
    print(f"Files linked: {stats['linked']}")
    print(f"Files copied: {stats['copied']}")
    print(f"Files already existed: {stats['exists']}")
    print(f"Manifest: {output_root / 'manifest.csv'}")


def parse_args():
    parser = argparse.ArgumentParser(description="Split the existing MC rendering dataset by scene.")
    parser.add_argument(
        "--source-root",
        type=Path,
        default=Path(r"D:\1研究生工作内容\组内数据集_有噪声"),
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path(r"D:\1研究生工作内容\组内数据集_有噪声_split_staircase_test"),
    )
    parser.add_argument("--test-scenes", nargs="+", default=["staircase"])
    parser.add_argument("--mode", choices=["hardlink", "copy"], default="hardlink")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    build_split(args.source_root, args.output_root, args.test_scenes, args.mode)
