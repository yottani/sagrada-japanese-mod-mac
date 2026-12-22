#!/usr/bin/env python3
"""Sagrada (macOS Steam) 日本語化パッチインストーラー / アンインストーラー"""

import argparse
import glob
import os
import shutil
import stat
import subprocess
import sys
import urllib.request

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_GAME_DIR = os.path.expanduser(
    "~/Library/Application Support/Steam/steamapps/common/Sagrada/Sagrada.app/Contents/Resources/Data"
)
CACHE_LOC_DIR = os.path.expanduser(
    "~/Library/Caches/com.direwolfdigital.sagrada/localization"
)
FONT_URL = "https://github.com/notofonts/noto-cjk/raw/main/Sans/OTF/Japanese/NotoSansCJKjp-Regular.otf"
TMP_FONT_NAMES = {
    "ArchitectsDaughter-Regular SDF",
    "Alegreya-Regular SDF",
    "Alegreya-Regular_ThickStroke",
}
BUNDLES = [
    "StreamingAssets/aa/StandaloneOSX/defaultlocalgroup_assets_all_d34d9ca1bbb89b86ef7aba377ef614ca.bundle",
    "StreamingAssets/aa/StandaloneOSX/prompt_direbytes_assets_all_975ce06b912356394dbc3291ada1486f.bundle",
]


def ensure_venv_and_reexec():
    """UnityPy が無い場合、ローカル .venv を作成して再実行する。"""
    try:
        import UnityPy  # noqa: F401
        return
    except ImportError:
        pass

    venv_dir = os.path.join(SCRIPT_DIR, ".venv")
    venv_py = os.path.join(venv_dir, "bin", "python3")
    if not os.path.exists(venv_py):
        print("Creating Python virtual environment...")
        subprocess.check_call([sys.executable, "-m", "venv", venv_dir])
        subprocess.check_call([venv_py, "-m", "pip", "install", "--quiet", "UnityPy"])

    os.execv(venv_py, [venv_py] + sys.argv)


def download_font(font_path):
    if os.path.exists(font_path):
        return
    os.makedirs(os.path.dirname(font_path), exist_ok=True)
    print("Downloading NotoSansCJKjp-Regular.otf...")
    urllib.request.urlretrieve(FONT_URL, font_path)


def backup_file(src, dst):
    if not os.path.exists(dst):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        print(f"Backed up: {os.path.basename(src)}")


def install(data_dir, cache_loc_dir):
    import UnityPy
    from UnityPy.files.SerializedFile import FileIdentifier

    backup_dir = os.path.join(SCRIPT_DIR, "backup")
    build_dir = os.path.join(SCRIPT_DIR, "build")
    os.makedirs(build_dir, exist_ok=True)

    loc_txt_src = os.path.join(SCRIPT_DIR, "translated", "en_US.txt")
    font_path = os.path.join(SCRIPT_DIR, "fonts", "NotoSansCJKjp-Regular.otf")
    download_font(font_path)

    # 1. Localization
    orig_loc_txt = os.path.join(data_dir, "StreamingAssets/Localization/en_US.txt")
    orig_loc_bundle = os.path.join(data_dir, "StreamingAssets/Localization/osx/localization")
    backup_file(orig_loc_txt, os.path.join(backup_dir, "en_US.txt"))
    backup_file(orig_loc_bundle, os.path.join(backup_dir, "localization"))

    with open(loc_txt_src, "rb") as f:
        jp_text = f.read().decode("utf-8")

    env = UnityPy.load(orig_loc_bundle)
    for obj in env.objects:
        if obj.type.name == "TextAsset":
            d = obj.read()
            if d.m_Name == "en_US":
                d.m_Script = jp_text
                d.save()

    out_loc_bundle = os.path.join(build_dir, "localization")
    with open(out_loc_bundle, "wb") as f:
        f.write(env.file.save(packer="lz4"))

    shutil.copy2(loc_txt_src, orig_loc_txt)
    shutil.copy2(out_loc_bundle, orig_loc_bundle)

    # 2. Font in resources.assets
    orig_res = os.path.join(data_dir, "resources.assets")
    backup_file(orig_res, os.path.join(backup_dir, "resources.assets"))
    with open(font_path, "rb") as f:
        font_bytes = f.read()

    res_env = UnityPy.load(orig_res)
    font_path_id = None
    for obj in res_env.objects:
        if obj.type.name == "Font":
            d = obj.read()
            if d.m_Name == "LiberationSans":
                d.m_FontData = font_bytes
                d.m_FontNames = ["Noto Sans CJK JP", "Hiragino Sans", "Liberation Sans"]
                d.save()
                font_path_id = obj.path_id

    if font_path_id is None:
        raise RuntimeError("LiberationSans not found in resources.assets")

    out_res = os.path.join(build_dir, "resources.assets")
    with open(out_res, "wb") as f:
        f.write(res_env.file.save())
    shutil.copy2(out_res, orig_res)

    # 3. TMP_FontAsset in Addressables bundles
    for rel_bundle in BUNDLES:
        orig_b = os.path.join(data_dir, rel_bundle)
        b_name = os.path.basename(rel_bundle)
        backup_file(orig_b, os.path.join(backup_dir, b_name))

        b_env = UnityPy.load(orig_b)
        for sf in b_env.file.files.values():
            if not hasattr(sf, "externals"):
                continue
            ext_paths = [e.path for e in sf.externals]
            if "resources.assets" in ext_paths:
                file_id = ext_paths.index("resources.assets") + 1
            else:
                fi = FileIdentifier.__new__(FileIdentifier)
                fi.temp_empty = ""
                fi.guid = b"\x00" * 16
                fi.type = 0
                fi.path = "resources.assets"
                sf.externals.append(fi)
                file_id = len(sf.externals)

            for obj in sf.objects.values():
                if obj.type.name == "MonoBehaviour":
                    try:
                        d = obj.read()
                        if getattr(d, "m_Name", "") in TMP_FONT_NAMES:
                            d.m_AtlasPopulationMode = 1
                            d.m_SourceFontFile.m_FileID = file_id
                            d.m_SourceFontFile.m_PathID = font_path_id
                            d.save()
                    except Exception:
                        pass

        out_b = os.path.join(build_dir, b_name)
        with open(out_b, "wb") as f:
            f.write(b_env.file.save(packer="lz4"))
        shutil.copy2(out_b, orig_b)

    # 4. Patch and lock cache
    cache_files = glob.glob(os.path.join(cache_loc_dir, "*", "__data")) if cache_loc_dir else []
    if not cache_files:
        print("Warning: Localization cache not found. Launch the game once, quit, and re-run install.")
    for cf in cache_files:
        os.chmod(cf, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
        shutil.copy2(out_loc_bundle, cf)
        os.chmod(cf, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
        print(f"Patched and locked cache: {cf}")

    print("Sagrada Japanese Mod installed successfully!")


def uninstall(data_dir, cache_loc_dir):
    backup_dir = os.path.join(SCRIPT_DIR, "backup")
    targets = [
        ("en_US.txt", os.path.join(data_dir, "StreamingAssets/Localization/en_US.txt")),
        ("localization", os.path.join(data_dir, "StreamingAssets/Localization/osx/localization")),
        ("resources.assets", os.path.join(data_dir, "resources.assets")),
    ]
    for rel_bundle in BUNDLES:
        targets.append((os.path.basename(rel_bundle), os.path.join(data_dir, rel_bundle)))

    for b_name, dst in targets:
        src = os.path.join(backup_dir, b_name)
        if os.path.exists(src):
            shutil.copy2(src, dst)
            print(f"Restored: {b_name}")

    if cache_loc_dir:
        for cf in glob.glob(os.path.join(cache_loc_dir, "*", "__data")):
            os.chmod(cf, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
            shutil.rmtree(os.path.dirname(cf), ignore_errors=True)
            print(f"Removed cache: {os.path.dirname(cf)}")

    print("Sagrada Japanese Mod uninstalled.")


def main():
    parser = argparse.ArgumentParser(description="Sagrada Japanese Mod Patcher")
    parser.add_argument("action", choices=["install", "uninstall"])
    parser.add_argument("--data-dir", default=DEFAULT_GAME_DIR, help="Path to Sagrada.app/Contents/Resources/Data")
    parser.add_argument("--cache-dir", default=CACHE_LOC_DIR, help="Path to Sagrada localization cache directory")
    args = parser.parse_args()

    if not os.path.isdir(args.data_dir):
        print(f"Error: Game Data directory not found: {args.data_dir}", file=sys.stderr)
        sys.exit(1)

    if args.action == "install":
        ensure_venv_and_reexec()
        install(args.data_dir, args.cache_dir)
    else:
        uninstall(args.data_dir, args.cache_dir)


if __name__ == "__main__":
    main()
