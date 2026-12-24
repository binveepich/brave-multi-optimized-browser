# Brave Multi Optimized Browser

Trình quản lý nhiều profile cho Brave Portable: tìm, mở, tạo và phân nhóm profile thật nhanh,
không phải qua màn hình chọn profile của trình duyệt.

## Bắt đầu

Cần Windows 10/11 64-bit, Git và [Python](https://www.python.org/downloads/) 3.9 trở lên.

```powershell
git clone https://github.com/binveepich/brave-multi-optimized-browser.git
cd brave-multi-optimized-browser
python get_brave.py              # chỉ lần đầu: tải Brave Portable (khoảng 168 MB)
python brave_profile_manager.py
```

## Tính năng

- Tìm theo tên, nhóm hoặc ghi chú, rồi nhấn `Enter` để mở.
- Tạo nhiều profile một lần; chọn nhiều profile để mở, ghim, đổi nhóm hoặc xóa.
- Đặt nhóm, ghi chú và các trang tự mở cho từng profile.
- Đổi tên được cả khi Brave đang chạy; tên mới hiện trong Brave sau khi đóng nó.

| Phím | Thao tác |
|---|---|
| `Enter` | Mở profile đang chọn |
| `Ctrl+1` … `Ctrl+9` | Mở theo thứ tự trong danh sách |
| `Ctrl+N` / `F2` / `Del` | Thêm / sửa / xóa |
| `Ctrl+P` | Ghim hoặc bỏ ghim |
| `Ctrl+F` | Tìm |

## Dữ liệu của bạn

- `Data/` chứa cookie, mật khẩu và lịch sử. `profiles.json` chứa nhóm và ghi chú. Git bỏ qua cả hai.
- Chỉ xóa được profile khi Brave đã tắt. Dữ liệu được chuyển vào `Profile-Trash/`;
  hãy tự xóa thư mục này để lấy lại dung lượng.
- Cookie và mật khẩu có thể không dùng được khi chép sang máy khác. Đây là
  [hạn chế đã biết của bản portable](https://github.com/portapps/brave-portable/issues/33).

Chạy test: `python -m unittest`

---

Dự án này là fork của [portapps/brave-portable](https://github.com/portapps/brave-portable) (giấy phép MIT).
Phần dưới là README gốc.

<p align="center"><a href="https://portapps.io/app/brave-portable/" target="_blank"><img width="100" src="https://github.com/portapps/brave-portable/blob/master/res/papp.png"></a></p>

<p align="center">
  <a href="https://portapps.io/app/brave-portable/#download"><img src="https://img.shields.io/github/release/portapps/brave-portable.svg?style=flat-square" alt="GitHub release"></a>
  <a href="https://portapps.io/app/brave-portable/#download"><img src="https://img.shields.io/github/downloads/portapps/brave-portable/total.svg?style=flat-square" alt="Total downloads"></a>
  <a href="https://github.com/portapps/brave-portable/actions?workflow=build"><img src="https://img.shields.io/github/actions/workflow/status/portapps/brave-portable/build.yml?label=build&logo=github&style=flat-square" alt="Build Status"></a>
  <br /><a href="https://github.com/sponsors/crazy-max"><img src="https://img.shields.io/badge/sponsor-crazy--max-181717.svg?logo=github&style=flat-square" alt="Become a sponsor"></a>
  <a href="https://www.paypal.me/crazyws"><img src="https://img.shields.io/badge/donate-paypal-00457c.svg?logo=paypal&style=flat-square" alt="Donate Paypal"></a>
</p>

## Notice of Non-Affiliation and Disclaimer

Portapps is not affiliated, associated, authorized, endorsed by, or in any way officially connected with Brave™, or any of its subsidiaries or its affiliates.

The official Brave™ website can be found at https://brave.com.

The name Brave™ as well as related names, marks, emblems and images are registered trademarks of their respective owners.

## About

Brave™ portable app made with 🚀 [Portapps](https://github.com/portapps).<br />
Documentation and downloads can be found on https://portapps.io/app/brave-portable/

## Contributing

Want to contribute? Awesome! The most basic way to show your support is to star the project, or to raise issues. If
you want to open a pull request, please read the [contributing guidelines](https://portapps.io/doc/contribute/).

You can also support this project by [**becoming a sponsor on GitHub**](https://github.com/sponsors/crazy-max) or by
making a [Paypal donation](https://www.paypal.me/crazyws) to ensure this journey continues indefinitely!

Thanks again for your support, it is much appreciated! :pray:

## License

MIT. See `LICENSE` for more details.<br />
Rocket icon credit to [Squid Ink](http://thesquid.ink).
