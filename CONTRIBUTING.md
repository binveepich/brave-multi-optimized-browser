# Đóng góp

1. Mở Issue gồm ba phần: mô tả, kết quả mong muốn, cách kiểm tra.
2. Tạo nhánh `fix/...` hoặc `feat/...`. Không push thẳng lên nhánh chính.
3. Chạy `python -m unittest`. Nếu sửa cách mở Brave hoặc extension, chạy thêm `python tests/check_brave.py`.
4. Kiểm tra không có token, mật khẩu, email, địa chỉ IP nội bộ hay dữ liệu profile trong thay đổi.
5. Commit theo Conventional Commits và mở Pull Request có `Closes #<số issue>`.
