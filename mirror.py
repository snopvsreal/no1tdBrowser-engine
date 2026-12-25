"""Tạo bản phát hành no1tdChromium: nhân ShardX mới nhất của ShardBrowser, NGUYÊN GỐC (app no1tdBrowser, dytool tải từ đây).

Điều khoản của ShardX cấm phát hành lại bản nhân đã sửa -> kho chỉ đăng file nguyên gốc (chỉ đặt lại tên file zip). Tên hiển thị
+ trang chủ do app ghi vào nhân sau khi cài, trên máy người dùng.

Chạy tự động bằng GitHub Actions (.github/workflows/mirror.yml, 6 giờ / lần). Cần Windows (sửa thông tin chrome.exe
bằng API của Windows). Chạy tay:
    python mirror.py                                     # tải, thử — KHÔNG đăng
    GH_TOKEN=... python mirror.py --publish --repo <chủ>/<kho>

1. Đọc runtime.json trên GitHub ProxyShard/ShardBrowser; tag no1tdchromium-<chromium_version>-b<engine_build> đã có -> thôi.
2. Tải file zip từ kho Cloudflare R2 của họ (đúng nơi SDK `shardx` tự tải), so etag với runtime.json.
3. Bản Windows: giải nén ra chỗ riêng, đổi tên thử (engine_brand.apply) rồi mở lên (check_engine) -> hỏng thì dừng: nhân mới
   làm app không đổi tên / không chạy được. Bản thử không đăng.
4. Đăng bản phát hành. Lỗi ở bất kỳ bước nào -> workflow lỗi (GitHub gửi email), KHÔNG đăng: dytool giữ nhân đang có.

runtime.json chép NGUYÊN (cùng phiên bản / etag) để SDK trên máy dytool coi nhân đã cài là mới nhất. Không chép Widevine
(của Google — SDK tự tải từ Google). Nhân mới đòi SDK shardx mới hơn bản dytool đang ghim (SDK_PIN) -> dừng: dytool phải
nâng SDK và thử lại trước.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from urllib.parse import quote

import httpx

import engine_brand

UPSTREAM_MANIFEST = "https://raw.githubusercontent.com/ProxyShard/ShardBrowser/main/runtime.json"
UPSTREAM_LICENSE = "https://raw.githubusercontent.com/ProxyShard/ShardBrowser/main/LICENSE"
PUB_BASE = "https://pub-e57a7c60f6934eb09a6600bf2fc59cdc.r2.dev"
WINDOWS = "ShardX-Windows.zip"
ARCHIVES = {                                   # tên ở nguồn -> tên trong bản phát hành (dytool/browsers.py: asset_name)
    WINDOWS: "no1tdChromium-Windows.zip",
    "ShardX-Mac-arm64.zip": "no1tdChromium-Mac-arm64.zip",
    "ShardX-Fingerprints.zip": "no1tdChromium-Fingerprints.zip",
}
TAG_PREFIX = "no1tdchromium-"       # app bản cũ chỉ tìm no1tdbrowser- -> không tải nhầm bản nguyên gốc

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def _num(v) -> tuple:
    return tuple(int(x) if x.isdigit() else 0 for x in str(v).split("."))


def download(url: str, dest: Path) -> str:
    """Tải về, trả etag. Etag không có '-' (tải 1 phần) = MD5 cả file -> so luôn."""
    md5 = hashlib.md5()
    with httpx.stream("GET", url, follow_redirects=True, timeout=httpx.Timeout(60, connect=15)) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length", 0))
        etag = r.headers.get("etag", "").strip('"')
        got = 0
        with dest.open("wb") as f:
            for chunk in r.iter_bytes(1 << 20):
                f.write(chunk)
                md5.update(chunk)
                got += len(chunk)
    if total and got != total:
        raise SystemExit(f"{dest.name}: tải thiếu ({got}/{total} byte)")
    if etag and "-" not in etag and md5.hexdigest() != etag:
        raise SystemExit(f"{dest.name}: MD5 không khớp etag của nguồn")
    return etag


def check_engine(tree: Path) -> None:
    """Bản Windows sau khi đổi tên: hết tên cũ ở chỗ nhìn thấy và chạy được. Không đạt -> dừng, không đăng."""
    paks = list((tree / "locales").glob("*.pak"))
    left = [p.name for p in paks if b"ShardX" in p.read_bytes()]
    if left or not paks:
        raise SystemExit(f"Chữ giao diện chưa đổi hết tên: {left[:5] or 'không thấy file locales/*.pak'}")
    dll = (tree / "chrome.dll").read_bytes()
    if engine_brand.home_page() not in dll or b"<title>ShardBrowser</title>" in dll:
        raise SystemExit("Không thay được trang chủ trong chrome.dll — nguồn đã đổi trang này, sửa engine_brand.py")
    home = engine_brand.HOME_URL if engine_brand.has_new_address(dll) else "chrome://shardx/"
    if home != engine_brand.HOME_URL:             # vẫn đăng: thiếu bản vá trình duyệt tệ hơn địa chỉ chưa đẹp
        print(f"::warning::Trang chủ còn ở {home} — nhân mới đổi mã, cần sửa engine_brand.address_edits")
    del dll
    info = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         f"$v=(Get-Item -LiteralPath '{tree / 'chrome.exe'}').VersionInfo; $v.FileDescription+'|'+$v.ProductName"],
        capture_output=True, text=True, check=True).stdout.strip()
    if info != f"{engine_brand.NAME}|{engine_brand.NAME}":
        raise SystemExit(f"chrome.exe chưa đổi tên: {info}")
    run_engine(tree, home)


def run_engine(tree: Path, home: str) -> None:
    """Mở nhân ẩn, mở trang chủ + chạy 1 trang có JavaScript qua cổng điều khiển (CDP) — đúng cách dytool dùng. Không dùng --dump-dom:
    nhân ShardX treo với tham số đó, kể cả bản gốc."""
    with tempfile.TemporaryDirectory(prefix="no1td-profile-", ignore_cleanup_errors=True) as prof:
        p = subprocess.Popen([str(tree / "chrome.exe"), "--headless=new", "--disable-gpu", "--no-first-run",
                              f"--user-data-dir={prof}", "--remote-debugging-port=0", home],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            marker, titles, stop = Path(prof) / "DevToolsActivePort", [], time.monotonic() + 90
            want = {"js-42", "Trang chủ"}
            url = quote("data:text/html,<script>document.title='js-'+(6*7)</script>", safe="")
            opened = False
            while time.monotonic() < stop and not want <= set(titles):
                time.sleep(0.5)
                try:
                    base = f"http://127.0.0.1:{int(marker.read_text('utf-8').splitlines()[0])}/json"
                    if not opened:
                        httpx.put(f"{base}/new?{url}", timeout=10, trust_env=False).raise_for_status()
                        opened = True
                    titles = [x.get("title") for x in httpx.get(f"{base}/list", timeout=10, trust_env=False).json()]
                except (OSError, ValueError, IndexError, httpx.HTTPError):
                    continue
            if not want <= set(titles):
                raise SystemExit(f"Nhân sau khi đổi tên không mở được trang chủ / trang thử (mã {p.poll()}, trang: {titles})")
        finally:
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
            p.wait(30)


def try_brand(src: Path, work: Path) -> None:
    """Đổi tên thử trên 1 bản giải nén rồi mở lên, đúng việc app làm trên máy người dùng. Bản thử bỏ đi, không đăng."""
    out = work / "win"
    with zipfile.ZipFile(src) as z:
        z.extractall(out)
    tree = out / "ShardX-Windows"                 # SDK tìm nhân theo tên thư mục này
    if not engine_brand.apply(tree):
        raise SystemExit("Không đổi được tên nhân (chạy trên Windows? zip có ShardX-Windows/chrome.exe?)")
    check_engine(tree)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--publish", action="store_true", help="tạo bản phát hành (cần gh + GH_TOKEN)")
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    ap.add_argument("--out", help="thư mục để file (mặc định: thư mục tạm)")
    args = ap.parse_args()
    if args.publish and not args.repo:
        raise SystemExit("Thiếu --repo <chủ>/<kho>")

    manifest = httpx.get(UPSTREAM_MANIFEST, follow_redirects=True, timeout=30).raise_for_status().json()
    ver, build = manifest["chromium_version"], manifest.get("engine_build") or 0
    tag = f"{TAG_PREFIX}{ver}-b{build}"
    print(f"Nhân mới nhất của ShardBrowser: {ver} (build {build}) -> tag {tag}", flush=True)
    if args.publish:
        have = subprocess.run(["gh", "release", "view", tag, "--repo", args.repo], capture_output=True)
        if have.returncode == 0:
            print("Đã có bản này — không cần làm gì")
            return
    pin = os.environ.get("SDK_PIN", "")
    need = manifest.get("min_sdk_version")
    if pin and need and _num(need) > _num(pin):
        raise SystemExit(f"Nhân {ver} cần SDK shardx >= {need}, dytool đang ghim {pin}: nâng shardx trong dytool "
                         "(pyproject.toml, thử lại browsers._use_mirror), sửa SDK_PIN trong workflow rồi chạy lại.")

    work = Path(tempfile.mkdtemp(prefix="no1tdchromium-"))
    out = Path(args.out) if args.out else work / "out"
    out.mkdir(parents=True, exist_ok=True)
    files = []
    for key, name in ARCHIVES.items():
        src = work / key
        etag = download(f"{PUB_BASE}/{key}", src)
        want = (manifest.get("archives") or {}).get(key)
        if want and etag and etag != want:
            raise SystemExit(f"{key}: etag nguồn {etag} khác runtime.json ({want}) — họ đang đổi file, lần sau thử lại")
        with zipfile.ZipFile(src) as z:
            bad = z.testzip()
            if bad:
                raise SystemExit(f"{key}: file hỏng bên trong zip ({bad})")
        dest = out / name
        if key == WINDOWS:
            try_brand(src, work)
        shutil_move(src, dest)
        files.append(dest)
        print(f"   OK {name}  {dest.stat().st_size / 1e6:.1f} MB", flush=True)

    (out / "runtime.json").write_text(json.dumps(manifest, indent=2), "utf-8")
    (out / "LICENSE-ShardBrowser.txt").write_text(
        httpx.get(UPSTREAM_LICENSE, follow_redirects=True, timeout=30).raise_for_status().text, "utf-8")
    files += [out / "runtime.json", out / "LICENSE-ShardBrowser.txt"]
    if not args.publish:
        print(f"Đã làm đủ vào {out} — chưa đăng (thêm --publish)")
        return
    notes = (f"Nhân Chromium **no1tdChromium** {ver} (build {build}) cho no1tdBrowser và dytool.\n\n"
             "- Đây là nhân ShardX **nguyên gốc** của [ShardBrowser](https://github.com/ProxyShard/ShardBrowser), không sửa byte "
             "nào, chỉ đặt lại tên file zip. App ghi tên hiển thị sau khi cài, trên máy người dùng.\n"
             "- Nhân ShardX là phần mềm đóng của ProxyShard, dùng theo [điều khoản của họ]"
             "(https://github.com/ProxyShard/ShardBrowser#licensing). LICENSE-ShardBrowser.txt (MIT) chỉ áp dụng cho launcher + SDK.\n"
             "- Không phải sản phẩm chính thức của ProxyShard.\n"
             "- Không kèm Widevine CDM (của Google) — SDK shardx tự tải từ Google.\n"
             "- App kiểm tra SHA256 của từng file trước khi dùng.")
    subprocess.run(["gh", "release", "create", tag, *map(str, files), "--repo", args.repo,
                    "--title", f"no1tdChromium {ver} b{build}", "--notes", notes], check=True)
    print(f"Đã đăng {tag}")


def shutil_move(src: Path, dest: Path) -> None:
    """Chuyển file (thư mục tạm và thư mục đích có thể khác ổ)."""
    import shutil
    dest.unlink(missing_ok=True)
    shutil.move(str(src), str(dest))


if __name__ == "__main__":
    main()
