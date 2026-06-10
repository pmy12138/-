import argparse
import csv
import json
import math
import os
import re
import shutil
from copy import deepcopy
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = PROJECT_ROOT / "JSON"
CONFIG_ROOT = PROJECT_ROOT / "render_configs"
DATASET_ROOT = PROJECT_ROOT / "render_dataset"
ASSET_ROOT = CONFIG_ROOT / "_assets"

LR_RESOLUTION = [320, 180]
HR_RESOLUTION = [1280, 720]
LR_SPP = 8
GT_SPP = 1024
REF_SPP = 512
AUX_SPP = 64
TONEMAP = "filmic"
OVERWRITE_OUTPUT_FILES = True

DEFAULT_SCENES = [
    "bathroom2",
    "bedroom",
    "classroom",
    "dining_room",
    "kitchen",
    "livingroom",
    "living-room-2",
    "living-room-3",
    "staircase",
]

SCENE_RE = re.compile(r"scene_(\d+)")
RESOURCE_PATH_KEYS = {
    "file",
    "albedo",
    "bump",
    "normal",
    "roughness",
    "sigma_a",
    "emission",
}
TEXTURE_EXTENSIONS = [".png", ".jpg", ".jpeg", ".bmp", ".tga", ".hdr", ".exr", ".pfm"]
IMAGE_EXTENSIONS = set(TEXTURE_EXTENSIONS)


def load_json(path):
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)


def scene_index(path):
    match = SCENE_RE.search(path.stem)
    return int(match.group(1)) if match else None


def sample_name(scene, idx):
    return f"{scene}_scene_{idx:04d}"


def sample_split(idx, split_mode, scene=None, scene_test=None, scene_val=None):
    if split_mode == "scene":
        scene_test = set(scene_test or [])
        scene_val = set(scene_val or [])
        if scene in scene_test:
            return "test"
        if scene in scene_val:
            return "val"
        return "train"
    if idx % 10 == 0:
        return "val"
    if idx % 10 == 5:
        return "test"
    return "train"


def camera_position(data):
    return data["camera"]["transform"]["position"]


def distance(a, b):
    return math.sqrt(sum((float(x) - float(y)) ** 2 for x, y in zip(a, b)))


def looks_like_resource_path(value):
    if not isinstance(value, str) or Path(value).is_absolute():
        return False
    return "/" in value or "\\" in value or Path(value).suffix.lower() in {
        ".png",
        ".jpg",
        ".jpeg",
        ".bmp",
        ".tga",
        ".hdr",
        ".exr",
        ".pfm",
        ".wo3",
        ".obj",
    }


def fix_resource_path(path_value, source_dir, fixed_resources, missing_resources):
    path = Path(path_value)
    candidate = source_dir / path
    if candidate.exists():
        return path_value.replace("\\", "/")

    for ext in TEXTURE_EXTENSIONS:
        replacement = candidate.with_suffix(ext)
        if replacement.exists():
            fixed = str(path.with_suffix(ext)).replace("\\", "/")
            fixed_resources.add((str(source_dir), path_value, fixed))
            return fixed

    missing_resources.add((str(source_dir), path_value))
    return path_value.replace("\\", "/")


def detect_image_extension(path):
    with path.open("rb") as f:
        header = f.read(12)
    if header.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if header.startswith(b"BM"):
        return ".bmp"
    if header.startswith(b"#?RADIANCE"):
        return ".hdr"
    if header.startswith(b"v/1\x01"):
        return ".exr"
    return path.suffix.lower()


def mirrored_texture_path(scene_relative, source_dir, fixed_resources):
    source_path = source_dir / scene_relative
    if source_path.suffix.lower() not in IMAGE_EXTENSIONS:
        return source_path

    detected_ext = detect_image_extension(source_path)
    asset_relative = Path(source_dir.name) / scene_relative
    if detected_ext != source_path.suffix.lower():
        fixed_relative = str(Path(scene_relative).with_suffix(detected_ext)).replace("\\", "/")
        fixed_resources.add((str(source_dir), scene_relative, fixed_relative))
        asset_relative = Path(source_dir.name) / Path(scene_relative).with_suffix(detected_ext)

    asset_path = ASSET_ROOT / asset_relative
    asset_path.parent.mkdir(parents=True, exist_ok=True)
    if not asset_path.exists() or asset_path.stat().st_size != source_path.stat().st_size:
        shutil.copy2(source_path, asset_path)
    return asset_path


def config_relative_resource_path(path_value, source_dir, config_dir, fixed_resources, missing_resources):
    scene_relative = fix_resource_path(path_value, source_dir, fixed_resources, missing_resources)
    resource_path = source_dir / scene_relative
    if resource_path.exists():
        if resource_path.suffix.lower() in IMAGE_EXTENSIONS:
            resource_path = mirrored_texture_path(scene_relative, source_dir, fixed_resources)
        return str(Path(os.path.relpath(resource_path, config_dir))).replace("\\", "/")
    return scene_relative


def normalize_resource_paths(value, source_dir, config_dir, fixed_resources, missing_resources, parent_key=None):
    if isinstance(value, dict):
        return {
            key: normalize_resource_paths(child, source_dir, config_dir, fixed_resources, missing_resources, key)
            for key, child in value.items()
        }
    if isinstance(value, list):
        return [
            normalize_resource_paths(child, source_dir, config_dir, fixed_resources, missing_resources, parent_key)
            for child in value
        ]
    if parent_key in RESOURCE_PATH_KEYS and looks_like_resource_path(value):
        return config_relative_resource_path(value, source_dir, config_dir, fixed_resources, missing_resources)
    return value


def rel_output_path(config_dir, split, folder, basename, suffix=".png"):
    output_path = DATASET_ROOT / split / folder / f"{basename}{suffix}"
    return str(Path(os.path.relpath(output_path, config_dir))).replace("\\", "/")


def abs_output_path(split, folder, basename, suffix=".png"):
    return str(DATASET_ROOT / split / folder / f"{basename}{suffix}")


def clean_renderer(data, resolution, spp):
    data["camera"]["resolution"] = resolution
    data["camera"]["tonemap"] = TONEMAP
    renderer = data["renderer"]
    renderer["spp"] = spp
    renderer["overwrite_output_files"] = OVERWRITE_OUTPUT_FILES
    renderer["enable_resume_render"] = False
    renderer["adaptive_sampling"] = spp > LR_SPP
    renderer.pop("resume_render_file", None)
    return data


def make_lr_config(data, scene, idx, split, config_dir):
    data = clean_renderer(data, LR_RESOLUTION, LR_SPP)
    basename = sample_name(scene, idx)
    data["renderer"]["output_file"] = rel_output_path(config_dir, split, "LR", basename)
    data["renderer"].pop("hdr_output_file", None)
    data["renderer"]["output_buffers"] = []
    return data


def make_gt_config(data, scene, idx, split, config_dir):
    data = clean_renderer(data, HR_RESOLUTION, GT_SPP)
    basename = sample_name(scene, idx)
    data["renderer"]["output_file"] = rel_output_path(config_dir, split, "GT", basename)
    data["renderer"]["hdr_output_file"] = rel_output_path(config_dir, split, "GT", basename, ".pfm")
    data["renderer"]["output_buffers"] = []
    return data


def make_aux_config(data, scene, idx, split, config_dir):
    data = clean_renderer(data, HR_RESOLUTION, AUX_SPP)
    basename = sample_name(scene, idx)
    data["renderer"]["output_file"] = rel_output_path(config_dir, split, "_AuxColor", basename)
    data["renderer"]["hdr_output_file"] = rel_output_path(config_dir, split, "_AuxColor", basename, ".pfm")
    data["renderer"]["output_buffers"] = [
        {
            "type": "albedo",
            "ldr_output_file": rel_output_path(config_dir, split, "Albedo", basename),
            "hdr_output_file": rel_output_path(config_dir, split, "Albedo", basename, ".pfm"),
        },
        {
            "type": "depth",
            "ldr_output_file": rel_output_path(config_dir, split, "Depth", basename),
            "hdr_output_file": rel_output_path(config_dir, split, "Depth", basename, ".pfm"),
        },
        {
            "type": "normal",
            "ldr_output_file": rel_output_path(config_dir, split, "Normal", basename),
            "hdr_output_file": rel_output_path(config_dir, split, "Normal", basename, ".pfm"),
        },
    ]
    return data


def make_ref_config(data, scene, target_idx, split, config_dir):
    data = clean_renderer(data, HR_RESOLUTION, REF_SPP)
    basename = sample_name(scene, target_idx)
    data["renderer"]["output_file"] = rel_output_path(config_dir, split, "Ref", basename)
    data["renderer"]["hdr_output_file"] = rel_output_path(config_dir, split, "Ref", basename, ".pfm")
    data["renderer"]["output_buffers"] = []
    return data


def collect_scene_jsons(scene_dir):
    items = {}
    for path in sorted(scene_dir.glob("spp_4096_scene_*.json")):
        idx = scene_index(path)
        if idx is None:
            continue
        data = load_json(path)
        items[idx] = {
            "path": path,
            "data": data,
            "camera_position": camera_position(data),
        }
    return items


def select_reference(items, target_idx):
    target = items[target_idx]
    candidates = []
    for idx, item in items.items():
        if idx == target_idx:
            continue
        candidates.append((distance(target["camera_position"], item["camera_position"]), idx))
    candidates.sort()
    return candidates[0]


def write_csv(path, rows, fieldnames):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def generate_configs(args):
    if args.clean and CONFIG_ROOT.exists():
        for pattern in [
            f"lr_noisy_spp{LR_SPP}",
            f"hr_gt_spp{GT_SPP}",
            f"hr_ref_spp{REF_SPP}",
            f"hr_aux_spp{AUX_SPP}",
        ]:
            target = CONFIG_ROOT / pattern
            if target.exists():
                shutil.rmtree(target)

    scenes = args.scenes
    if args.all_scenes:
        scenes = [path.name for path in SOURCE_ROOT.iterdir() if path.is_dir()]

    fixed_resources = set()
    missing_resources = set()
    manifest_rows = []
    total = 0

    for scene in scenes:
        scene_dir = SOURCE_ROOT / scene
        if not scene_dir.exists():
            print(f"Skip missing scene: {scene}")
            continue

        items = collect_scene_jsons(scene_dir)
        if not items:
            print(f"Skip scene without spp_4096_scene_*.json: {scene}")
            continue

        for idx in sorted(items):
            split = sample_split(
                idx,
                args.split_mode,
                scene=scene,
                scene_test=args.scene_test,
                scene_val=args.scene_val,
            )
            ref_dist, ref_idx = select_reference(items, idx)
            basename = sample_name(scene, idx)

            lr_config_path = CONFIG_ROOT / "lr_noisy_spp8" / split / f"{basename}.json"
            gt_config_path = CONFIG_ROOT / f"hr_gt_spp{GT_SPP}" / split / f"{basename}.json"
            ref_config_path = CONFIG_ROOT / f"hr_ref_spp{REF_SPP}" / split / f"{basename}.json"
            aux_config_path = CONFIG_ROOT / f"hr_aux_spp{AUX_SPP}" / split / f"{basename}.json"

            lr_data = normalize_resource_paths(
                deepcopy(items[idx]["data"]),
                scene_dir,
                lr_config_path.parent,
                fixed_resources,
                missing_resources,
            )
            gt_data = normalize_resource_paths(
                deepcopy(items[idx]["data"]),
                scene_dir,
                gt_config_path.parent,
                fixed_resources,
                missing_resources,
            )
            ref_data = normalize_resource_paths(
                deepcopy(items[ref_idx]["data"]),
                scene_dir,
                ref_config_path.parent,
                fixed_resources,
                missing_resources,
            )
            aux_data = normalize_resource_paths(
                deepcopy(items[idx]["data"]),
                scene_dir,
                aux_config_path.parent,
                fixed_resources,
                missing_resources,
            )

            lr_config = make_lr_config(lr_data, scene, idx, split, lr_config_path.parent)
            gt_config = make_gt_config(gt_data, scene, idx, split, gt_config_path.parent)
            ref_config = make_ref_config(ref_data, scene, idx, split, ref_config_path.parent)
            aux_config = make_aux_config(aux_data, scene, idx, split, aux_config_path.parent)

            write_json(lr_config_path, lr_config)
            write_json(gt_config_path, gt_config)
            write_json(ref_config_path, ref_config)
            write_json(aux_config_path, aux_config)

            manifest_rows.append(
                {
                    "split": split,
                    "scene": scene,
                    "target_idx": idx,
                    "ref_idx": ref_idx,
                    "camera_distance": f"{ref_dist:.6f}",
                    "name": basename,
                    "lr_config": str(lr_config_path),
                    "gt_config": str(gt_config_path),
                    "ref_config": str(ref_config_path),
                    "aux_config": str(aux_config_path),
                    "lr": abs_output_path(split, "LR", basename),
                    "gt": abs_output_path(split, "GT", basename),
                    "ref": abs_output_path(split, "Ref", basename),
                    "albedo": abs_output_path(split, "Albedo", basename),
                    "depth": abs_output_path(split, "Depth", basename),
                    "normal": abs_output_path(split, "Normal", basename),
                    "source_json": str(items[idx]["path"]),
                    "ref_source_json": str(items[ref_idx]["path"]),
                }
            )
            total += 1

    if not manifest_rows:
        raise RuntimeError("No render configs were generated.")

    write_csv(CONFIG_ROOT / "manifest.csv", manifest_rows, list(manifest_rows[0].keys()))

    with (CONFIG_ROOT / "fixed_resources.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["source_dir", "original", "fixed"])
        writer.writerows(sorted(fixed_resources))

    with (CONFIG_ROOT / "missing_resources.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["source_dir", "missing"])
        writer.writerows(sorted(missing_resources))

    print(f"Generated {total} LR configs, {total} GT configs, {total} Ref configs, and {total} Aux configs.")
    print(f"Dataset root: {DATASET_ROOT}")
    print(f"Manifest: {CONFIG_ROOT / 'manifest.csv'}")
    print(f"Missing resource count: {len(missing_resources)}")


def parse_args():
    parser = argparse.ArgumentParser(description="Generate dataset render configs.")
    parser.add_argument("--scenes", nargs="*", default=DEFAULT_SCENES)
    parser.add_argument("--all-scenes", action="store_true")
    parser.add_argument("--clean", action="store_true")
    parser.add_argument("--lr-spp", type=int, default=LR_SPP)
    parser.add_argument("--gt-spp", type=int, default=GT_SPP)
    parser.add_argument("--ref-spp", type=int, default=REF_SPP)
    parser.add_argument("--aux-spp", type=int, default=AUX_SPP)
    parser.add_argument(
        "--dataset-root",
        type=Path,
        default=None,
        help="Output dataset folder. Defaults to render_dataset.",
    )
    parser.add_argument(
        "--split-mode",
        choices=["view", "scene"],
        default="view",
        help="view: idx%10 split; scene: hold out named scenes.",
    )
    parser.add_argument("--scene-test", nargs="*", default=["staircase"])
    parser.add_argument("--scene-val", nargs="*", default=["bathroom2"])
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    LR_SPP = args.lr_spp
    GT_SPP = args.gt_spp
    REF_SPP = args.ref_spp
    AUX_SPP = args.aux_spp
    if args.dataset_root is not None:
        DATASET_ROOT = args.dataset_root if args.dataset_root.is_absolute() else PROJECT_ROOT / args.dataset_root
    generate_configs(args)
