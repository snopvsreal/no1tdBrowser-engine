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

`engine_brand.py` và `browser_home.html` giống hệt 2 file cùng tên trong thư mục `dytool/` của kho dytool — sửa một nơi
thì chép sang nơi kia. Icon trang web trong trang chủ: Simple Icons (CC0); phông Be Vietnam Pro (OFL).

Nhân dựa trên Chromium (giấy phép BSD và các thành phần bên thứ ba). Giấy phép ShardBrowser: `LICENSE-ShardBrowser.txt`
trong mỗi bản phát hành.
