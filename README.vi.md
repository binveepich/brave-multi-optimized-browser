[English](README.md) | **Tiếng Việt**

![Brave Multi-Optimized Browser (BmoB)](docs/images/banner.png)

**Brave Multi-Optimized Browser (BmoB)** là phần mềm all-in-one để quản lý nhiều tài khoản trên Windows, mỗi tài khoản một trình duyệt Brave tách biệt.

![Màn hình chính của BmoB](docs/images/main-vi.png)

Lần đầu mở, giao diện là tiếng Anh. Chọn **Tiếng Việt** ở góc dưới bên trái để đổi.

## Bắt đầu

Cần Windows 10/11 64-bit và [Python](https://www.python.org/downloads/) 3.10 trở lên. Không cần cài thư viện nào khác.

1. Tải mã nguồn về: bấm **Code → Download ZIP** rồi giải nén, hoặc dùng `git clone`.
2. Chạy `start.cmd`. Lần đầu, phần mềm tải Brave từ kho phát hành chính thức của Brave (khoảng 260 MB) và kiểm tra SHA-256.

Chạy `update.cmd` để cập nhật Brave. Hãy làm việc này thường xuyên: Brave không tự cập nhật khi chạy theo cách này.

## Tính năng

- **Thẻ có ảnh** cho từng profile: ảnh riêng, biểu tượng, màu, nhãn, nhóm, ghi chú. Cửa sổ Brave mang màu của profile.
- **Làm hàng loạt:** tạo, mở, đóng, đổi nhóm, đổi nhãn, xóa nhiều profile một lần; xếp các cửa sổ đang mở thành lưới.
- **Extension chung:** thêm từ Chrome Web Store hoặc file `.crx`/`.zip` một lần, mọi profile đều có. Tắt riêng được cho từng profile.
- **Môi trường riêng:** proxy, ngôn ngữ và trang mở sẵn của từng profile.
- **Thùng rác:** profile đã xóa khôi phục được, kèm đăng nhập.
- **Tự tối ưu theo máy:** chọn mức phù hợp với RAM, bộ xử lý và ổ cứng; chỉnh tay được hiệu ứng và chế độ tab ngủ.
- **Giao diện theo ý bạn:** nền sáng hoặc tối, màu chủ đạo, cỡ thẻ, ẩn hoặc hiện ghi chú trên thẻ.

## Hiệu năng

Mục **Hiệu năng** mặc định là **Tự động theo máy**. Thay đổi có hiệu lực với profile ở lần mở sau.

| Mức | Tự chọn khi | Hiệu ứng | Tab lâu không dùng | Mở nhiều profile |
|---|---|---|---|---|
| Nhẹ | RAM từ 8 GB hoặc bộ xử lý từ 4 luồng trở xuống | Tắt | Ngủ, mức tối đa | Lần lượt, nghỉ 2,5 giây |
| Cân bằng | RAM từ 16 GB hoặc bộ xử lý từ 8 luồng trở xuống | Nhanh gọn | Ngủ, mức vừa | Lần lượt, nghỉ 1 giây |
| Đầy đủ | Máy mạnh hơn | Đầy đủ | Để Brave tự quyết | Ngay |

Khi dữ liệu nằm trên ổ HDD, phần mềm nghỉ ít nhất 1,5 giây giữa hai lần mở. Khi RAM trống sắp hết, phần mềm hỏi trước khi mở thêm.

Brave bị đen màn hình hoặc tự tắt thì bật **Chế độ tương thích** trong mục này. Nếu chính cửa sổ quản lý bị đen,
hãy chạy `safe-mode.cmd`.

## Các profile tách biệt thế nào

![Mỗi profile là một Brave riêng, có thư mục dữ liệu riêng](docs/images/how-it-works.svg)

Mỗi profile là một Brave riêng với thư mục dữ liệu riêng: cookie, mật khẩu, lịch sử, bộ nhớ đệm, dữ liệu extension
và tiến trình đều không dùng chung.

```text
workspace/
├── profiles/<id>/
│   ├── profile.json    tên, nhóm, nhãn, proxy...
│   ├── avatar
│   └── browser/        toàn bộ dữ liệu Brave của profile này
├── extensions/         mã extension dùng chung
├── settings.json       hiệu năng và ngôn ngữ
└── trash/
```

Khi đặt proxy, phần mềm cũng chặn WebRTC đi vòng qua proxy.

**Giới hạn cần biết**

- Brave tự làm nhiễu một số dấu vân tay (như canvas) khác nhau ở mỗi profile. Phần mềm không giả mạo thêm thông tin
  thiết bị, nên các trang web vẫn có thể nhận ra các profile chạy trên cùng một máy.
- Khi tắt hiệu ứng, trang web biết trình duyệt đang chọn giảm chuyển động.
- Không đặt proxy thì mọi profile dùng chung địa chỉ IP.
- Brave mã hóa đăng nhập theo tài khoản Windows. Chép `workspace/` sang máy khác thì phải đăng nhập lại.
- Tuân thủ điều khoản của dịch vụ bạn dùng; nhiều nơi giới hạn số tài khoản mỗi người.

## Phát triển

```text
brave_multi/
├── store.py         kho profile
├── browser.py       chạy và điều khiển cửa sổ Brave
├── performance.py   cài đặt và mức tối ưu theo máy
├── extensions.py    kho extension chung
├── server.py        API nội bộ, chỉ nghe trên 127.0.0.1
├── fetch.py         tải và cập nhật Brave
├── i18n.py          ngôn ngữ giao diện
└── ui/              giao diện HTML, CSS, JavaScript và bản dịch
tests/
```

```powershell
python -m unittest              # test nhanh, không cần Brave
python tests/check_brave.py     # thử với Brave thật, mở vài cửa sổ rồi tự đóng
python tests/check_ui.py        # kiểm tra mọi chức năng giao diện bằng Edge (cần: pip install playwright pillow)
python docs/make_images.py      # vẽ lại hình ảnh từ dữ liệu mẫu
python exe/build.py             # đóng gói BmoB.exe vào dist/ (cần: pip install pyinstaller)
```

Xem [CONTRIBUTING.md](CONTRIBUTING.md) trước khi gửi thay đổi.

## Giấy phép

[MIT](LICENSE). Dự án bắt đầu từ một bản fork của [portapps/brave-portable](https://github.com/portapps/brave-portable);
phiên bản hiện tại được viết lại và không còn dùng mã của dự án đó.

Dự án độc lập, không liên kết với Brave Software. Brave là nhãn hiệu của Brave Software, Inc.
