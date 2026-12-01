# -*- mode: python ; coding: utf-8 -*-

import os
import subprocess
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, copy_metadata

pyexiv2_datas, pyexiv2_binaries, pyexiv2_hiddenimports = collect_all("pyexiv2")
block_cipher = None

# These packages call importlib.metadata at import time, which fails in the
# frozen app ("No package metadata was found for ...") unless the dist-info is bundled.
METADATA_PACKAGES = [
    "imageio",
    "rembg",
    "pymatting",
    "onnxruntime",
    "numpy",
    "scikit-image",
    "pooch",
    "tqdm",
    "requests",
    "pillow",
    "opencv-python",
    "rawpy",
    "piexif",
    "cairosvg",
]


def collect_metadata(packages):
    datas = []
    for package in packages:
        try:
            datas += copy_metadata(package)
        except Exception:
            print(f"WARNING: no metadata found for {package}, skipping.")
    return datas


metadata_datas = collect_metadata(METADATA_PACKAGES)
build_info = Path("build/build-info.json")
if build_info.is_file():
    metadata_datas.append((str(build_info.resolve()), "."))

def get_homebrew_prefix():
    """Get the Homebrew prefix path (/usr/local or /opt/homebrew)."""
    try:
        prefix = subprocess.check_output(['brew', '--prefix'], text=True).strip()
        return prefix
    except (subprocess.CalledProcessError, FileNotFoundError):
        if os.path.exists('/opt/homebrew'):
            return '/opt/homebrew'
        return '/usr/local'

def get_homebrew_dependencies():
    """Bundle Homebrew libraries required by Cairo and the pyexiv2 wheel."""
    prefix = get_homebrew_prefix()
    required = (
        Path(prefix) / "opt" / "cairo" / "lib" / "libcairo.2.dylib",
        Path(prefix) / "opt" / "inih" / "lib" / "libINIReader.0.dylib",
        Path(prefix) / "opt" / "inih" / "lib" / "libinih.0.dylib",
        Path(prefix) / "opt" / "exiv2" / "lib" / "libexiv2.28.dylib",
    )
    for lib in required:
        if not lib.is_file():
            raise FileNotFoundError(f"Required macOS library missing: {lib}")

    # Keep the ABI filenames (not just the resolved versioned filenames) so
    # dynamic imports and @rpath references resolve inside the .app.
    libraries = {str(lib) for lib in required}
    processed = set()
    while libraries - processed:
        library = (libraries - processed).pop()
        output = subprocess.check_output(["otool", "-L", library], text=True)
        for line in output.splitlines()[1:]:
            dependency = line.strip().split(" ")[0]
            if dependency.startswith(prefix + "/"):
                if not Path(dependency).is_file():
                    raise FileNotFoundError(f"Missing dependency of {library}: {dependency}")
                libraries.add(dependency)
        processed.add(library)
    return [(library, ".") for library in sorted(libraries)]


homebrew_binaries = get_homebrew_dependencies()

a = Analysis(
    ["gui_app.py"],
    pathex=["./lib"],
    binaries=pyexiv2_binaries + homebrew_binaries,
    datas=[
        ("assets", "assets"),
        ("lib", "lib"),
    ]
    + pyexiv2_datas
    + metadata_datas,
    hiddenimports=[
        "cv2",
        "numpy",
        "imageio",
        "rawpy",
        "piexif",
        "cairosvg",
        "rembg",
        "onnxruntime",
    ]
    + pyexiv2_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=["hooks/macos_cairo.py"],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="eBL Photo Stitcher",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="eBL Photo Stitcher",
)

app = BUNDLE(
    coll,
    name="eBL Photo Stitcher.app",
    icon="eBL_Logo.icns",
    bundle_identifier="com.yourcompany.ebl-photo-stitcher",
    version="1.0.0",
    info_plist={
        "CFBundleName": "eBL Photo Stitcher",
        "CFBundleDisplayName": "eBL Photo Stitcher",
        "CFBundleIdentifier": "com.yourcompany.ebl-photo-stitcher",
        "CFBundleVersion": "1.0.0",
        "CFBundleShortVersionString": "1.0.0",
        "CFBundlePackageType": "APPL",
        "CFBundleSignature": "EBLS",
        "CFBundleExecutable": "eBL Photo Stitcher",
        "CFBundleIconFile": "eBL_Logo.icns",
        "LSMinimumSystemVersion": "15.0",
        "NSHighResolutionCapable": True,
        "NSRequiresAquaSystemAppearance": False,
        "LSApplicationCategoryType": "public.app-category.photography",
        "NSCameraUsageDescription": "This app needs camera access for photo processing.",
        "NSPhotoLibraryUsageDescription": "This app needs photo library access to process images.",
        "CFBundleDocumentTypes": [
            {
                "CFBundleTypeName": "Images",
                "CFBundleTypeRole": "Editor",
                "LSItemContentTypes": [
                    "public.image",
                    "public.jpeg",
                    "public.png",
                    "public.tiff",
                    "com.adobe.raw-image",
                ],
                "LSHandlerRank": "Alternate",
            }
        ],
    },
)


def create_dmg():
    """Create a DMG file from the app bundle."""
    app_name = "eBL Photo Stitcher"
    app_bundle = f"dist/{app_name}.app"
    dmg_name = f"dist/{app_name}-Installer.dmg"
    temp_dmg = f"dist/{app_name}-temp.dmg"
    volume_name = f"{app_name} Installer"

    if os.path.exists(dmg_name):
        os.remove(dmg_name)
    if os.path.exists(temp_dmg):
        os.remove(temp_dmg)

    try:
        result = subprocess.run(
            ["du", "-sm", app_bundle], capture_output=True, text=True, check=True
        )
        app_size = int(result.stdout.split()[0])
        dmg_size = max(app_size + 50, 200)
        print(f"Creating DMG with size: {dmg_size}MB")

        subprocess.run(
            [
                "hdiutil",
                "create",
                "-size",
                f"{dmg_size}m",
                "-fs",
                "HFS+",
                "-volname",
                volume_name,
                temp_dmg,
            ],
            check=True,
        )

        result = subprocess.run(
            ["hdiutil", "attach", temp_dmg, "-readwrite", "-noverify"],
            capture_output=True,
            text=True,
            check=True,
        )

        mount_point = None
        for line in result.stdout.split("\n"):
            if "/Volumes/" in line:
                mount_point = line.split("\t")[-1].strip()
                break

        if not mount_point:
            raise Exception("Could not find mount point")

        print(f"Mounted DMG at: {mount_point}")

        subprocess.run(["cp", "-R", app_bundle, mount_point], check=True)

        subprocess.run(
            ["ln", "-s", "/Applications", f"{mount_point}/Applications"], check=True
        )

        bg_folder = f"{mount_point}/.background"
        os.makedirs(bg_folder, exist_ok=True)

        applescript = f"""
        tell application "Finder"
            tell disk "{volume_name}"
                open
                set current view of container window to icon view
                set toolbar visible of container window to false
                set statusbar visible of container window to false
                set the bounds of container window to {{100, 100, 600, 400}}
                set viewOptions to the icon view options of container window
                set arrangement of viewOptions to not arranged
                set icon size of viewOptions to 128
                set position of item "{app_name}.app" of container window to {{150, 200}}
                set position of item "Applications" of container window to {{350, 200}}
                close
                open
                update without registering applications
                delay 2
            end tell
        end tell
        """

        subprocess.run(["osascript", "-e", applescript], check=True)

        subprocess.run(["hdiutil", "detach", mount_point], check=True)

        subprocess.run(
            [
                "hdiutil",
                "convert",
                temp_dmg,
                "-format",
                "UDZO",
                "-imagekey",
                "zlib-level=9",
                "-o",
                dmg_name,
            ],
            check=True,
        )

        os.remove(temp_dmg)

        print(f"DMG created successfully: {dmg_name}")

    except subprocess.CalledProcessError as e:
        print(f"Error creating DMG: {e}")
        raise
    except Exception as e:
        print(f"Unexpected error: {e}")
        raise


def create_pkg():
    """Create a PKG installer as an alternative to DMG."""
    app_name = "eBL Photo Stitcher"
    app_bundle = f"dist/{app_name}.app"
    pkg_name = f"dist/{app_name}-Installer.pkg"

    try:
        if os.path.exists(pkg_name):
            os.remove(pkg_name)

        subprocess.run(
            [
                "pkgbuild",
                "--root",
                "dist",
                "--identifier",
                "com.yourcompany.ebl-photo-stitcher",
                "--version",
                "1.0.0",
                "--install-location",
                "/Applications",
                pkg_name,
            ],
            check=True,
        )

        print(f"PKG created successfully: {pkg_name}")

    except subprocess.CalledProcessError as e:
        print(f"Error creating PKG: {e}")
        raise


if __name__ == "__main__" and os.environ.get("EBL_SKIP_MACOS_INSTALLER") != "1":
    import sys

    if sys.platform != "darwin":
        print("Warning: This spec file is designed for macOS")
        sys.exit(1)

    try:
        create_dmg()
    except Exception as e:
        print(f"DMG creation failed: {e}")
        print("Attempting to create PKG instead...")
        try:
            create_pkg()
        except Exception as pkg_e:
            print(f"PKG creation also failed: {pkg_e}")
            print("App bundle created successfully, but installer creation failed.")
            print(
                f"You can manually distribute the app bundle: dist/eBL Photo Stitcher.app"
            )
