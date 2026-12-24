# Brave Multi

Quản lý nhiều tài khoản trên Windows, mỗi tài khoản một trình duyệt Brave tách biệt.

![Màn hình chính của Brave Multi](docs/screenshot.jpg)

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

## Các profile tách biệt thế nào

Mỗi profile là một Brave riêng với thư mục dữ liệu riêng: cookie, mật khẩu, lịch sử, bộ nhớ đệm, dữ liệu extension
và tiến trình đều không dùng chung.

```text
workspace/
├── profiles/<id>/
│   ├── profile.json    tên, nhóm, nhãn, proxy...
│   ├── avatar
│   └── browser/        toàn bộ dữ liệu Brave của profile này
├── extensions/         mã extension dùng chung
└── trash/
```

Khi đặt proxy, phần mềm cũng chặn WebRTC đi vòng qua proxy.

**Giới hạn cần biết**

- Brave tự làm nhiễu một số dấu vân tay (như canvas) khác nhau ở mỗi profile. Phần mềm không giả mạo thêm thông tin
  thiết bị, nên các trang web vẫn có thể nhận ra các profile chạy trên cùng một máy.
- Không đặt proxy thì mọi profile dùng chung địa chỉ IP.
- Brave mã hóa đăng nhập theo tài khoản Windows. Chép `workspace/` sang máy khác thì phải đăng nhập lại.
- Tuân thủ điều khoản của dịch vụ bạn dùng; nhiều nơi giới hạn số tài khoản mỗi người.

## Phát triển

```text
brave_multi/
├── store.py         kho profile
├── browser.py       chạy và điều khiển cửa sổ Brave
├── extensions.py    kho extension chung
├── server.py        API nội bộ, chỉ nghe trên 127.0.0.1
├── fetch.py         tải và cập nhật Brave
└── ui/              giao diện HTML, CSS, JavaScript
tests/
```

```powershell
python -m unittest              # test nhanh, không cần Brave
python tests/check_brave.py     # thử với Brave thật, mở vài cửa sổ rồi tự đóng
```

Xem [CONTRIBUTING.md](CONTRIBUTING.md) trước khi gửi thay đổi.

## Giấy phép

[MIT](LICENSE). Dự án bắt đầu từ một bản fork của [portapps/brave-portable](https://github.com/portapps/brave-portable);
phiên bản hiện tại được viết lại và không còn dùng mã của dự án đó.

Dự án độc lập, không liên kết với Brave Software. Brave là nhãn hiệu của Brave Software, Inc.
