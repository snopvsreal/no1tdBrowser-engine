"""Tạo bản phát hành nhân no1tdFox từ bản Camoucat (Firefox) mới nhất: tải về, đổi tên, chạy thử, đăng.

Chạy tự động bằng .github/workflows/fox.yml. Cần Windows (sửa thông tin file .exe bằng API của Windows). 3 bước rời nhau
để tiến trình trình duyệt lúc chạy thử không thấy khoá đăng bài:
    python fox.py check   --work W --repo <chủ>/<kho>    # bản mới nhất là bản nào, đã đăng chưa -> W/release.json
    python fox.py build   --work W                       # tải, đổi tên, chạy thử -> W/out (KHÔNG đăng)
    python fox.py publish --work W --repo <chủ>/<kho>    # đăng, bỏ bớt bản no1tdFox cũ (giữ KEEP bản)

Camoucat: github.com/daijro/camoucat, MPL-2.0 — được sửa, đổi tên, phát hành lại, miễn là công khai phần đã sửa: toàn bộ
cách sửa nằm trong file này, mã nguồn gốc ghi trong NOTICE-no1tdFox.txt của từng bản.

Chỉ đổi TÊN HIỂN THỊ:
- browser/omni.ja: file thương hiệu của mọi ngôn ngữ (brand.ftl / brand.properties / brand.dtd). Bản tiếng Anh ghi
  "Camoucat", các tiếng khác còn ghi "Firefox" -> đều thành no1tdFox.
- camoucat.exe: FileDescription, ProductName… (thanh tác vụ, Task Manager).
Cố ý GIỮ: tên file camoucat.exe (driver Python + app tìm theo tên này), application.ini, xul.dll và mã bên trong (có chỗ so
đúng chữ "Camoucat" để điều khiển được). User-Agent vẫn là Firefox như bản gốc.
Mọi file khác chép nguyên phần đã nén, không nén lại (2,5 GB, phần lớn là phông chữ).
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib
from pathlib import Path

import httpx

import engine_brand

UPSTREAM = "daijro/camoucat"
OLD, NAME = "Camoucat", "no1tdFox"
TAG_PREFIX = "no1tdfox-"
ASSET = re.compile(r"camoucat-.+-win\.x86_64\.zip")
OUT_NAME = "no1tdFox-Windows-x86_64.zip"
NOTICE = "NOTICE-no1tdFox.txt"
EXE, OMNI = "camoucat.exe", "browser/omni.ja"
KEEP = 3                          # app đọc 30 bản phát hành mới nhất của kho: để nhiều bản Fox là đẩy mất nhân Chromium
MAX_ASSET = 2 * 1024 ** 3 - 1     # GitHub: mỗi file < 2 GiB

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


# ---------- zip: thay vài file, phần còn lại chép nguyên ----------
CENTRAL, LOCAL, END = struct.Struct("<IHHHHHHIIIHHHHHII"), struct.Struct("<IHHHHHIIIHH"), struct.Struct("<IHHHHIIH")


class RawZip:
    """Đọc mục lục zip thường lẫn omni.ja của Mozilla (mục lục ở đầu file, thư viện zipfile không đọc được)."""

    def __init__(self, path: Path):
        self.f = path.open("rb")
        size = self.f.seek(0, 2)
        self.f.seek(max(0, size - 65557))
        tail = self.f.read()
        at = tail.rfind(b"PK\5\6")
        if at < 0:
            raise ValueError(f"{path.name}: không phải file zip")
        self.end = size - len(tail) + at
        n, cd_size, self.cd_at = END.unpack_from(tail, at)[4:7]
        if 0xFFFF in (n,) or 0xFFFFFFFF in (cd_size, self.cd_at):
            raise ValueError(f"{path.name}: zip64, chưa hỗ trợ")
        self.f.seek(self.cd_at)
        cd, p, self.items = self.f.read(cd_size), 0, []
        for _ in range(n):
            h = list(CENTRAL.unpack_from(cd, p))
            if h[0] != 0x02014B50:
                raise ValueError(f"{path.name}: mục lục zip hỏng")
            stop = p + CENTRAL.size + h[10] + h[11] + h[12]
            name = cd[p + CENTRAL.size:p + CENTRAL.size + h[10]]
            self.items.append({"h": h, "name": name.decode("utf-8"), "rest": cd[p + CENTRAL.size:stop]})
            p = stop
        self.by_name = {i["name"]: i for i in self.items}
        if len(self.by_name) != n:
            raise ValueError(f"{path.name}: có 2 file trùng tên")
        self.front = self.cd_at == 4                # kiểu Mozilla: [cỡ phần nạp trước][mục lục][file…]
        self.f.seek(0)
        self.preload = struct.unpack("<I", self.f.read(4))[0] if self.front else 0
        # hết phần dữ liệu của mỗi file = chỗ bắt đầu của file kế
        order = sorted(self.items, key=lambda i: i["h"][16])
        last = self.end if self.front else self.cd_at
        for a, b in zip(order, order[1:] + [None]):
            a["stop"] = b["h"][16] if b else last
        self.order = order

    def read(self, name: str) -> bytes:
        h = self.by_name[name]["h"]
        self.f.seek(h[16])
        loc = LOCAL.unpack(self.f.read(LOCAL.size))
        self.f.seek(loc[9] + loc[10], 1)
        data = self.f.read(h[8])
        if h[4] == 8:
            data = zlib.decompress(data, -15)
        elif h[4]:
            raise ValueError(f"{name}: kiểu nén lạ ({h[4]})")
        if zlib.crc32(data) != h[7]:
            raise ValueError(f"{name}: sai CRC")
        return data

    def rewrite(self, dest: Path, changes: dict[str, bytes], add: dict[str, bytes] | None = None) -> None:
        """Ghi file mới: thay nội dung `changes`, thêm `add`, còn lại chép nguyên từng byte, giữ thứ tự."""
        missing = changes.keys() - self.by_name.keys()
        if missing:
            raise ValueError(f"không có trong zip: {sorted(missing)[:5]}")
        new = {i["name"]: list(i["h"]) for i in self.items}
        with dest.open("wb") as out:
            if self.front:                          # chừa chỗ: mục lục không đổi cỡ (tên file giữ nguyên)
                if add:
                    raise ValueError("omni.ja: không thêm file")
                cd_size = sum(CENTRAL.size + len(i["rest"]) for i in self.items)
                out.write(b"\0" * (4 + cd_size + END.size))
            preload = 0
            for i in self.order:
                h, at = new[i["name"]], out.tell()
                self.f.seek(i["h"][16])
                if i["name"] in changes:
                    loc = list(LOCAL.unpack(self.f.read(LOCAL.size)))
                    names = self.f.read(loc[9] + loc[10])
                    data = changes[i["name"]]
                    body = data
                    if h[4] == 8:
                        c = zlib.compressobj(9, zlib.DEFLATED, -15)
                        body = c.compress(data) + c.flush()
                    h[3] &= ~8                      # cỡ + CRC ghi thẳng ở đầu, không ghi thêm sau dữ liệu
                    h[7:10] = zlib.crc32(data), len(body), len(data)
                    loc[2], loc[6:9] = h[3], h[7:10]
                    out.write(LOCAL.pack(*loc) + names + body)
                else:
                    left = i["stop"] - i["h"][16]
                    while left:
                        chunk = self.f.read(min(left, 1 << 22))
                        if not chunk:
                            raise ValueError("file nguồn bị cụt")
                        out.write(chunk)
                        left -= len(chunk)
                h[16] = at
                if i["stop"] <= self.preload:
                    preload = out.tell()
            extra = []
            for name, data in (add or {}).items():
                raw, at = name.encode(), out.tell()
                c = zlib.compressobj(9, zlib.DEFLATED, -15)
                body = c.compress(data) + c.flush()
                info = (0x800, 8, 0, 0x21, zlib.crc32(data), len(body), len(data), len(raw))
                out.write(LOCAL.pack(0x04034B50, 20, *info, 0) + raw + body)
                extra.append(CENTRAL.pack(0x02014B50, 20, 20, *info, 0, 0, 0, 0, 0, at) + raw)
            cd = b"".join([CENTRAL.pack(*new[i["name"]]) + i["rest"] for i in self.items] + extra)
            n = len(self.items) + len(extra)
            end_at = out.tell()
            end = END.pack(0x06054B50, 0, 0, n, n, len(cd), 4 if self.front else end_at, 0)
            if end_at + len(cd) > 0xFFFFFFFF or n > 0xFFFE:
                raise ValueError("zip mới quá lớn")
            if self.front:
                out.write(end)
                out.seek(0)
                out.write(struct.pack("<I", preload) + cd + end)
            else:
                out.write(cd + end)

    def close(self) -> None:
        self.f.close()


# ---------- đổi tên ----------
BRAND_FILE = re.compile(r"(?:localization/[^/]+/branding/brand\.ftl|chrome/[^/]+/locale/branding/brand\.(?:properties|dtd))")


def rename_brand(name: str, text: str) -> str:
    if name.endswith(".ftl"):       # vài tiếng chia tên theo cách (nhiều dòng) -> viết lại, giữ đủ các mục
        terms = re.findall(r"^(-[\w-]+)\s*=", text, re.M)
        return "".join(f"{t} = {NAME}\n" for t in terms) + ('trademarkInfo = { " " }\n' if "trademarkInfo" in text else "")
    if name.endswith(".properties"):
        text = re.sub(r"(?m)^(brand\w*Name|vendorShortName)\s*=.*$", rf"\g<1>={NAME}", text)
        return re.sub(r"(?m)^(syncBrandShortName)\s*=.*$", rf"\g<1>={NAME} Sync", text)
    return re.sub(r'(<!ENTITY\s+(?:brand\w*Name|vendorShortName)\s+)"[^"]*"', rf'\g<1>"{NAME}"', text)


def brand_omni(src: Path, dest: Path) -> int:
    z = RawZip(src)
    try:
        if not z.front:
            raise SystemExit("omni.ja đổi kiểu đóng gói — xem lại RawZip trước khi đăng")
        changes = {}
        for i in z.items:
            if BRAND_FILE.fullmatch(i["name"]):
                old = z.read(i["name"]).decode("utf-8")
                changes[i["name"]] = rename_brand(i["name"], old).encode()
        need = {"localization/en-US/branding/brand.ftl", "chrome/en-US/locale/branding/brand.properties"}
        if not need <= changes.keys():
            raise SystemExit("Không thấy file tên trình duyệt trong omni.ja — bản mới đổi cấu trúc, sửa BRAND_FILE")
        z.rewrite(dest, changes)
    finally:
        z.close()
    z = RawZip(dest)
    try:
        for name in changes:
            text = z.read(name).decode("utf-8")
            if NAME not in text or re.search(r"Camou(?:cat|fox)|Firefox", text):
                raise SystemExit(f"Chưa đổi hết tên trong {name}")
    finally:
        z.close()
    return len(changes)


def exe_info(path: Path) -> str:
    env = {**os.environ, "FOX_EXE": str(path)}
    return subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "$v=(Get-Item -LiteralPath $env:FOX_EXE).VersionInfo; $v.FileDescription+'|'+$v.ProductName"],
        capture_output=True, text=True, check=True, env=env).stdout.strip()


def brand_exe(path: Path) -> None:
    engine_brand.OLD, engine_brand.NAME = OLD, NAME     # dùng lại phần sửa thông tin .exe của nhân Chromium
    engine_brand._rename_exe(path)
    if exe_info(path) != f"{NAME}|{NAME}":
        raise SystemExit(f"{EXE} chưa đổi tên: {exe_info(path)}")


def brand_zip(src: Path, dest: Path, notice: str, work: Path) -> None:
    z = RawZip(src)
    try:
        if not {EXE, OMNI, "application.ini", "properties.json"} <= z.by_name.keys():
            raise SystemExit("File zip của Camoucat đổi cấu trúc — xem lại fox.py")
        exe, omni, omni2 = work / EXE, work / "omni.ja", work / "omni-new.ja"
        exe.write_bytes(z.read(EXE))
        brand_exe(exe)
        omni.write_bytes(z.read(OMNI))
        print(f"   đổi tên trong {brand_omni(omni, omni2)} file thương hiệu + {EXE}", flush=True)
        z.rewrite(dest, {EXE: exe.read_bytes(), OMNI: omni2.read_bytes()}, {NOTICE: notice.encode()})
        # chỉ 2 file được khác bản gốc
        n = RawZip(dest)
        try:
            crc = {k: v["h"][7] for k, v in z.by_name.items()}
            now = {k: v["h"][7] for k, v in n.by_name.items()}
        finally:
            n.close()
        diff = {k for k in crc.keys() | now.keys() if crc.get(k) != now.get(k)}
        if diff != {EXE, OMNI, NOTICE}:
            raise SystemExit(f"Bản mới khác bản gốc ở chỗ không định sửa: {sorted(diff)[:8]}")
    finally:
        z.close()


# ---------- chạy thử ----------
def window_titles() -> list[str]:
    """Tiêu đề mọi cửa sổ kiểu Firefox đang hiện."""
    import ctypes
    from ctypes import wintypes as w
    u, out = ctypes.WinDLL("user32"), []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def each(h, _):
        cls, text = ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(300)
        u.GetClassNameW(h, cls, 64)
        if cls.value == "MozillaWindowClass" and u.IsWindowVisible(h):
            u.GetWindowTextW(h, text, 300)
            out.append(text.value)
        return True
    u.EnumWindows(each, 0)
    return out


def try_run(tree: Path) -> None:
    """Mở bằng driver camoucat, đúng cách app dùng: chạy JavaScript, mở tab thứ 2, tiêu đề cửa sổ mang tên mới, còn trang web
    không thấy tên mới (User-Agent vẫn là Firefox). Phải mở cửa sổ thật vài giây: chạy ẩn thì không có tiêu đề để xem."""
    from camoucat.fingerprints import generate_fingerprint
    from camoucat.sync_api import Camoucat
    # Đưa sẵn dấu vân tay như app: để driver tự chọn thì nó đòi mẫu vừa màn hình máy (máy GitHub 1024×768: không có mẫu nào).
    # canvas_noise: không dò card đồ hoạ trước khi mở (chỉ chờ 30 s, máy bận là quá giờ).
    with tempfile.TemporaryDirectory(prefix="no1tdfox-", ignore_cleanup_errors=True) as prof:
        with Camoucat(persistent_context=True, user_data_dir=prof, headless=False, telemetry=False,
                      executable_path=str(tree / EXE), i_know_what_im_doing=True, canvas_noise=True,
                      fingerprint=generate_fingerprint(os="windows")) as ctx:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            mark = f"thu-{os.getpid()}-"
            page.goto(f"data:text/html,<script>document.title='{mark}'+(6*7)</script>", timeout=60000)
            ua = page.evaluate("navigator.userAgent")
            if page.title() != f"{mark}42" or "Firefox/" not in ua or re.search("no1td|camou", ua, re.I):
                raise SystemExit(f"Trang thử không đúng: {page.title()!r}, {ua}")
            title = ""
            for _ in range(40):
                title = next((t for t in window_titles() if mark in t), "")
                if NAME in title:
                    break
                page.wait_for_timeout(250)
            if NAME not in title or OLD in title:
                raise SystemExit(f"Tiêu đề cửa sổ chưa có tên mới: {title!r}")
            two = ctx.new_page()
            two.goto("data:text/html,<p id=a>2</p>", timeout=60000)
            if two.inner_text("#a") != "2":
                raise SystemExit("Tab thứ 2 không chạy")
    print(f"   chạy thử được: cửa sổ {title!r}, {ua}", flush=True)


# ---------- 3 bước ----------
def gh(*args: str) -> str:
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True, encoding="utf-8").stdout


def check(work: Path, repo: str) -> None:
    head = {"Accept": "application/vnd.github+json"}
    if os.environ.get("GH_TOKEN"):
        head["Authorization"] = f"Bearer {os.environ['GH_TOKEN']}"
    r = httpx.get(f"https://api.github.com/repos/{UPSTREAM}/releases?per_page=20", headers=head, timeout=30, follow_redirects=True)
    # Camoucat đánh dấu mọi bản là "thử nghiệm" -> lấy bản mới nhất có file Windows, kể cả prerelease
    found = [(rel, a) for rel in r.raise_for_status().json() if not rel["draft"]
             for a in rel["assets"] if ASSET.fullmatch(a["name"])]
    if not found:
        raise SystemExit("Không thấy bản Camoucat nào cho Windows x86_64 — họ đổi tên file?")
    rel, a = max(found, key=lambda x: x[0]["published_at"])
    if not str(a.get("digest") or "").startswith("sha256:"):
        raise SystemExit(f"{a['name']}: GitHub không công bố SHA256")
    tag = TAG_PREFIX + rel["tag_name"].removeprefix("v")
    if not re.fullmatch(r"[\w.-]+", tag):
        raise SystemExit(f"Tên bản lạ: {tag}")
    have = False
    if repo:
        r = httpx.get(f"https://api.github.com/repos/{repo}/releases/tags/{tag}", headers=head, timeout=30, follow_redirects=True)
        if r.status_code not in (200, 404):
            r.raise_for_status()
        have = r.status_code == 200
    print(f"Camoucat mới nhất: {rel['tag_name']} -> {tag}" + (" (đã đăng, không cần làm gì)" if have else ""))
    (work / "release.json").write_text(json.dumps({
        "tag": tag, "upstream_tag": rel["tag_name"], "url": a["browser_download_url"], "size": a["size"],
        "sha256": a["digest"].removeprefix("sha256:")}, indent=2), "utf-8")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"new={'false' if have else 'true'}\ntag={tag}\n")


def build(work: Path) -> None:
    rel = json.loads((work / "release.json").read_text("utf-8"))
    src, out = work / "camoucat.zip", work / "out"
    out.mkdir(exist_ok=True)
    if not src.exists() or src.stat().st_size != rel["size"]:
        with httpx.stream("GET", rel["url"], follow_redirects=True, timeout=httpx.Timeout(60, connect=15)) as r:
            r.raise_for_status()
            with src.open("wb") as f:
                for chunk in r.iter_bytes(1 << 20):
                    f.write(chunk)
    with src.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != rel["sha256"]:
            raise SystemExit("File tải về không khớp SHA256 của GitHub")
    print(f"   tải xong {src.stat().st_size / 1e6:.0f} MB, khớp SHA256", flush=True)
    source = f"https://github.com/{UPSTREAM}/tree/{rel['upstream_tag']}"
    notice = (f"{NAME} là bản đổi tên của Camoucat {rel['upstream_tag']} (dựa trên Mozilla Firefox).\n"
              "Giấy phép: Mozilla Public License 2.0 - https://www.mozilla.org/MPL/2.0/\n\n"
              f"Mã nguồn bản gốc: {source}\n"
              "Phần đã sửa (chỉ tên hiển thị) và cách sửa: fox.py, engine_brand.py ở "
              "https://github.com/snopvsreal/no1tdBrowser-engine\n\n"
              "Không phải sản phẩm của Mozilla hay của nhóm Camoucat; họ không bảo trợ bản này.\n"
              "Firefox là nhãn hiệu của Mozilla Foundation.\n")
    dest = out / OUT_NAME
    with tempfile.TemporaryDirectory(prefix="fox-", dir=work, ignore_cleanup_errors=True) as t:
        brand_zip(src, dest, notice, Path(t))
        if dest.stat().st_size > MAX_ASSET:
            raise SystemExit(f"{OUT_NAME} nặng {dest.stat().st_size / 1e9:.2f} GB, quá giới hạn 2 GiB / file của GitHub")
        tree = Path(t) / "app"
        with zipfile.ZipFile(dest) as z:            # giải nén bằng thư viện chuẩn: kiểm luôn CRC từng file
            z.extractall(tree)
        try_run(tree)
    (out / NOTICE).write_text(notice, "utf-8")
    print(f"Xong: {dest} ({dest.stat().st_size / 1e6:.0f} MB)")


def publish(work: Path, repo: str) -> None:
    rel = json.loads((work / "release.json").read_text("utf-8"))
    tag, files = rel["tag"], [work / "out" / OUT_NAME, work / "out" / NOTICE]
    with files[0].open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()

    def ours() -> list[dict]:
        rows = json.loads(gh("release", "list", "--repo", repo, "--limit", "100", "--json", "tagName,isDraft,createdAt"))
        return [r for r in rows if r["tagName"].startswith(TAG_PREFIX)]
    if any(r["tagName"] == tag and r["isDraft"] for r in ours()):       # lần trước đăng dở
        gh("release", "delete", tag, "--repo", repo, "--yes")
    notes = (f"Nhân Firefox **{NAME}**, đổi tên từ [Camoucat {rel['upstream_tag']}]"
             f"(https://github.com/{UPSTREAM}/releases/tag/{rel['upstream_tag']}) (giấy phép MPL-2.0).\n\n"
             "- Chỉ sửa tên hiển thị (fox.py). Các file khác giữ nguyên từng byte.\n"
             f"- Mã nguồn bản gốc: https://github.com/{UPSTREAM}/tree/{rel['upstream_tag']}\n"
             f"- SHA256: `{sha}`\n\n"
             "Không phải sản phẩm của Mozilla hay của nhóm Camoucat. Firefox là nhãn hiệu của Mozilla Foundation.")
    gh("release", "create", tag, *map(str, files), "--repo", repo, "--draft", "--latest=false",
       "--title", f"{NAME} {tag.removeprefix(TAG_PREFIX)}", "--notes", notes)
    assets = json.loads(gh("release", "view", tag, "--repo", repo, "--json", "assets"))["assets"]
    if {a["name"]: a.get("digest") for a in assets}.get(OUT_NAME) != f"sha256:{sha}":
        raise SystemExit("File trên GitHub không khớp file vừa làm — để nguyên bản nháp, chưa đăng")
    gh("release", "edit", tag, "--repo", repo, "--draft=false", "--latest=false")
    print(f"Đã đăng {tag}")
    done = sorted((r for r in ours() if not r["isDraft"] and r["tagName"] != tag), key=lambda r: r["createdAt"], reverse=True)
    for r in done[KEEP - 1:]:
        gh("release", "delete", r["tagName"], "--repo", repo, "--cleanup-tag", "--yes")
        print(f"Bỏ bản cũ {r['tagName']}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=("check", "build", "publish"))
    ap.add_argument("--work", required=True, type=Path)
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    a = ap.parse_args()
    a.work = a.work.resolve()
    a.work.mkdir(parents=True, exist_ok=True)
    if a.step == "publish" and not (a.repo and shutil.which("gh")):
        raise SystemExit("Đăng bài cần --repo <chủ>/<kho> và lệnh gh")
    {"check": lambda: check(a.work, a.repo), "build": lambda: build(a.work), "publish": lambda: publish(a.work, a.repo)}[a.step]()


if __name__ == "__main__":
    main()
