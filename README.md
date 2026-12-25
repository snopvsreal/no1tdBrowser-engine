# no1tdBrowser-engine

2 nhân trình duyệt cho app [no1tdBrowser](https://github.com/snopvsreal/no1td-browser) và [dytool](https://github.com/snopvsreal/dytool):

| Nhân | Dựa trên | Tag bản phát hành | CI |
|---|---|---|---|
| **no1tdChromium** | ShardX (Chromium), nguyên gốc | `no1tdchromium-…` | `mirror.yml` |
| **no1tdFox** | Camoucat (Firefox), đổi tên | `no1tdfox-…` | `fox.yml` |

App tự tải về và so SHA256 (mã GitHub công bố) trước khi dùng.

## no1tdChromium (Chromium)

- **Tự động**: `.github/workflows/mirror.yml` 6 giờ / lần xem [ShardBrowser](https://github.com/ProxyShard/ShardBrowser) có nhân
  mới chưa. Có thì tải về, thử đổi tên và mở lên, rồi đăng **bản nguyên gốc** (`mirror.py`). Chạy ngay: **Actions** → *Tạo bản
  no1tdChromium mới* → **Run workflow**.
- **Không đăng bản đã sửa**: nhân ShardX là phần mềm đóng, điều khoản cấm phát hành lại bản sửa. Tên hiển thị + trang chủ do
  app ghi vào nhân trên máy người dùng (`engine_brand.py`, `browser_home.html`).
- Thử đổi tên không được hoặc nhân không mở được thì không đăng, GitHub gửi email.
- `runtime.json` chép nguyên từ ProxyShard/ShardBrowser. Không chứa Widevine CDM (của Google): SDK `shardx` tự tải từ Google.
- Bản cũ tag `no1tdbrowser-…` / `shardx-…` giữ lại cho app chưa cập nhật.

## no1tdFox (Firefox)

Nhân Firefox, đổi tên từ [Camoucat](https://github.com/daijro/camoucat) (giấy phép MPL-2.0). Bản phát hành có tag `no1tdfox-…`.

- **Tự động**: `.github/workflows/fox.yml` 6 giờ / lần lấy bản Camoucat Windows x86_64 mới nhất (kể cả bản beta), so SHA256,
  đổi tên, mở thử rồi đăng (`fox.py`). Chạy ngay: **Actions** → *Tạo bản no1tdFox mới* → **Run workflow** (bỏ chọn ô đăng =
  chỉ làm thử). Giữ 3 bản mới nhất.
- **Chỉ sửa tên hiển thị**: file thương hiệu trong `browser/omni.ja` (mọi ngôn ngữ) và thông tin `camoucat.exe`. Tên file
  `camoucat.exe` và mã bên trong giữ nguyên để driver Python vẫn điều khiển được.
- Mã nguồn: bản gốc ở kho Camoucat theo đúng tag ghi trong từng bản phát hành, phần đã sửa là `fox.py` + `engine_brand.py`.
- Không phải sản phẩm của Mozilla hay của nhóm Camoucat. Firefox là nhãn hiệu của Mozilla Foundation.

## Ghi chú chung

`engine_brand.py` và `browser_home.html` giống hệt 2 file cùng tên trong thư mục `dytool/` của kho dytool — sửa một nơi thì chép
sang nơi kia. Icon trang web trong trang chủ: Simple Icons (CC0); phông Be Vietnam Pro (OFL).

Giấy phép: nhân ShardX theo [điều khoản của ProxyShard](https://github.com/ProxyShard/ShardBrowser#licensing) (`LICENSE-ShardBrowser.txt`,
MIT, chỉ cho launcher + SDK); Camoucat theo MPL-2.0. Kho này không thuộc ProxyShard, Mozilla hay nhóm Camoucat.
