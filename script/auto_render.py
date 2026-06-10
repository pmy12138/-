import argparse
import json
import subprocess
import time
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_ROOT = PROJECT_ROOT / "render_configs"
SOURCE_ROOT = PROJECT_ROOT / "JSON"
DEFAULT_TUNGSTEN = PROJECT_ROOT / "tungsten-0.2.2-official" / "tungsten.exe"


def load_json(path):
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def scene_from_config(config_path):
    marker = "_scene_"
    stem = config_path.stem
    if marker not in stem:
        return None
    return stem.split(marker, 1)[0]


def scene_workdir(config_path):
    return config_path.parent


def ensure_output_dirs(config_path):
    data = load_json(config_path)
    renderer = data.get("renderer", {})
    workdir = scene_workdir(config_path)

    def resolve_output(path_text):
        path = Path(path_text)
        if path.is_absolute():
            return path
        return (workdir / path).resolve()

    for key in ("output_file", "hdr_output_file"):
        output = renderer.get(key)
        if output:
            resolve_output(output).parent.mkdir(parents=True, exist_ok=True)

    for buffer_config in renderer.get("output_buffers", []):
        for key in ("ldr_output_file", "hdr_output_file"):
            output = buffer_config.get(key)
            if output:
                resolve_output(output).parent.mkdir(parents=True, exist_ok=True)


def collect_configs(render_set, split=None, scene=None, lr_spp=None, gt_spp=None, ref_spp=None, aux_spp=None):
    roots = []
    if render_set in ("lr", "all"):
        pattern = f"lr_noisy_spp{lr_spp}" if lr_spp else "lr_noisy_spp*"
        roots.extend(sorted(CONFIG_ROOT.glob(pattern)))
    if render_set in ("gt", "hr", "all"):
        pattern = f"hr_gt_spp{gt_spp}" if gt_spp else "hr_gt_spp*"
        roots.extend(sorted(CONFIG_ROOT.glob(pattern)))
    if render_set in ("ref", "hr", "all"):
        pattern = f"hr_ref_spp{ref_spp}" if ref_spp else "hr_ref_spp*"
        roots.extend(sorted(CONFIG_ROOT.glob(pattern)))
    if render_set in ("aux", "all"):
        pattern = f"hr_aux_spp{aux_spp}" if aux_spp else "hr_aux_spp*"
        roots.extend(sorted(CONFIG_ROOT.glob(pattern)))

    configs = []
    for root in roots:
        search_root = root / split if split else root
        if not search_root.exists():
            continue
        found = sorted(search_root.rglob("*.json"))
        if scene:
            found = [path for path in found if path.stem.startswith(f"{scene}_scene_")]
        configs.extend(found)
    return configs


def render_configs(configs, tungsten, limit=None, dry_run=False):
    if not tungsten.exists():
        raise FileNotFoundError(f"Tungsten executable was not found: {tungsten}")
    if not configs:
        raise FileNotFoundError(f"No configs found under {CONFIG_ROOT}. Run script/editjson.py first.")

    selected = configs[:limit] if limit is not None else configs

    if dry_run:
        print(f"Dry run: {len(selected)} configs would be rendered.")
        for config_path in selected[:20]:
            print(config_path)
        if len(selected) > 20:
            print(f"... {len(selected) - 20} more")
        return

    start_all = time.time()
    for index, config_path in enumerate(selected, start=1):
        config_path = config_path.resolve()
        ensure_output_dirs(config_path)
        workdir = scene_workdir(config_path)
        print(f"[{index}/{len(selected)}] Render {config_path}")
        start = time.time()
        scene_arg = config_path.name if config_path.parent == workdir else str(config_path)
        result = subprocess.run([str(tungsten), scene_arg], cwd=str(workdir))
        elapsed = time.time() - start
        if result.returncode != 0:
            raise RuntimeError(f"Tungsten failed for {config_path} with code {result.returncode}")
        print(f"Done in {elapsed:.2f}s")
    print(f"Rendered {len(selected)} configs in {(time.time() - start_all):.2f}s")


def parse_args():
    parser = argparse.ArgumentParser(description="Render generated Tungsten dataset configs.")
    parser.add_argument("--set", choices=["lr", "gt", "ref", "aux", "hr", "all"], default="all")
    parser.add_argument("--split", choices=["train", "val", "test"], default=None)
    parser.add_argument("--scene", default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--tungsten", type=Path, default=DEFAULT_TUNGSTEN)
    parser.add_argument("--lr-spp", type=int, default=None)
    parser.add_argument("--gt-spp", type=int, default=None)
    parser.add_argument("--ref-spp", type=int, default=None)
    parser.add_argument("--aux-spp", type=int, default=None)
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    configs = collect_configs(
        args.set,
        args.split,
        args.scene,
        lr_spp=args.lr_spp,
        gt_spp=args.gt_spp,
        ref_spp=args.ref_spp,
        aux_spp=args.aux_spp,
    )
    render_configs(configs, args.tungsten, args.limit, args.dry_run)
