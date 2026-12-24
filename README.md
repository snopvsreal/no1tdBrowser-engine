# no1tdBrowser-engine

Nhân trình duyệt **no1tdBrowser** để [dytool](https://github.com/snopvsreal/dytool) tải về. Dựa trên nhân ShardX của
[ShardBrowser](https://github.com/ProxyShard/ShardBrowser) (giấy phép MIT).

- **Tự động**: GitHub Actions (`.github/workflows/mirror.yml`) 6 giờ / lần xem ShardBrowser có nhân mới chưa. Có thì tải
  về, đổi tên, chạy thử rồi đăng bản phát hành mới (`mirror.py`). Chạy ngay: tab **Actions** → *Tạo bản no1tdBrowser mới*
  → **Run workflow**.
- **Sửa gì so với bản gốc** (chỉ bản Windows, `engine_brand.py`): tên hiển thị trong giao diện, thông tin `chrome.exe`,
  trang chủ (`browser_home.html`) và địa chỉ của nó (`chrome://no1td`). Bản macOS và thư viện dấu vân tay giữ nguyên nội dung.
- Đổi tên không hết hoặc nhân không mở được thì không đăng, GitHub gửi email.
- `runtime.json` chép nguyên từ ProxyShard/ShardBrowser. Không chứa Widevine CDM (của Google): SDK `shardx` tự tải từ
  Google.
- dytool kiểm tra SHA256 của từng file (mã GitHub công bố) trước khi dùng.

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

`engine_brand.py` và `browser_home.html` giống hệt 2 file cùng tên trong thư mục `dytool/` của kho dytool — sửa một nơi
thì chép sang nơi kia. Icon trang web trong trang chủ: Simple Icons (CC0); phông Be Vietnam Pro (OFL).

Nhân dựa trên Chromium (giấy phép BSD và các thành phần bên thứ ba). Giấy phép ShardBrowser: `LICENSE-ShardBrowser.txt`
trong mỗi bản phát hành.
