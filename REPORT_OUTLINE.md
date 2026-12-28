# Khung báo cáo và cách nhóm đã triển khai

Tài liệu này ghi lại cấu trúc báo cáo theo nội dung giảng viên trình bày trên bảng và cách nhóm đã cụ thể hóa thành các chương, mục để viết báo cáo. Có thể dùng làm khung tham khảo cho đề tài khác bằng cách thay nội dung và sơ đồ theo bài toán của nhóm.

## 1. Khung cấu trúc theo giảng viên

### Phần đầu báo cáo

- Trang bìa
- Nhận xét của giảng viên
- Lời cam đoan
- Lời cảm ơn
- Tóm tắt
- Danh mục ký hiệu và từ viết tắt
- Mục lục
- Danh mục bảng và hình

### Chương 1. Tổng quan

1.1. Giới thiệu đề tài  
1.2. Nội dung nghiên cứu  
1.3. Giới hạn và phạm vi nghiên cứu  
1.4. Phương pháp thực hiện  
1.5. Bố cục báo cáo  
1.6. Tổng kết chương 1

### Chương 2. Cơ sở lý thuyết

2.1. **Công nghệ liên quan** *(tên tạm thời, cần xác nhận lại)*

- Công nghệ và công cụ được sử dụng
- Khái niệm, thuật toán và phương pháp làm nền tảng cho đề tài

2.2. Công trình liên quan  
2.3. Các vấn đề tồn đọng  
2.4. Tổng kết chương 2

### Chương 3. Phân tích hệ thống

3.1. Pipeline đề xuất

- Kiến trúc tổng thể và luồng dữ liệu
- Thiết kế các thành phần lưu trữ và xử lý
- Mô tả các bước chính của phương pháp đề xuất
- Thiết kế API hoặc giao diện, nếu đề tài có ứng dụng

3.2. Các độ đo đánh giá  
3.3. Sequence Diagram

- Sơ đồ luồng xử lý chính
- Sơ đồ luồng người dùng tra cứu hoặc sử dụng hệ thống
- Sơ đồ luồng xử lý ngoại lệ hoặc cập nhật kết quả, nếu có

3.4. Tổng kết chương 3

### Chương 4. Thực nghiệm và đánh giá

4.1. Môi trường thực nghiệm và dữ liệu  
4.2. Thiết kế thực nghiệm  
4.3. Kết quả thực nghiệm và so sánh

- Kết quả theo từng câu hỏi hoặc mục tiêu thực nghiệm
- So sánh với phương pháp hoặc mốc tham chiếu
- Biểu đồ, bảng số liệu và nhận xét dựa trên kết quả đã chạy

4.4. Thảo luận kết quả và giới hạn  
4.5. Tổng kết chương 4

### Chương 5. Kết luận

5.1. Kết quả đạt được  
5.2. Hạn chế và hướng phát triển

### Phần cuối báo cáo

- Tài liệu tham khảo
- Phụ lục

## 2. Cách nhóm đã cụ thể hóa khung

- Giữ nguyên mạch năm chương trên bảng, sau đó đặt các mục nhỏ theo nội dung thực tế cần trình bày. Tên mục chưa đọc rõ được ghi tạm và đánh dấu để xác nhận sau, thay vì đoán đó là nguyên văn yêu cầu của giảng viên.
- Chương 1 giới thiệu vấn đề, mục tiêu, phạm vi và cách thực hiện để người đọc hiểu bài toán trước khi đi vào kỹ thuật.
- Chương 2 tách phần công nghệ và kiến thức nền khỏi phần nghiên cứu trước. Mục “Các vấn đề tồn đọng” nêu rõ khoảng trống mà đề tài muốn giải quyết.
- Chương 3 chuyển phần mô tả giải pháp thành luồng có thứ tự: kiến trúc, thành phần, các bước xử lý, độ đo và tương tác giữa các thành phần. Các Sequence Diagram được vẽ theo những luồng thực sự có trong hệ thống, gồm xử lý chính, tra cứu và xử lý ngoại lệ/cập nhật khi phù hợp.
- Chương 4 trình bày cách thử nghiệm trước khi đưa ra kết quả. Bảng và biểu đồ đi kèm nhận xét có mẫu số, điều kiện đo và giới hạn cần thiết; phân biệt kết quả quan sát được với cách diễn giải.
- Chương 5 tóm tắt kết quả, nêu hạn chế còn lại và hướng phát triển. Không trình bày các hướng dự kiến như thể đã triển khai.
- Thêm mục tổng kết ở cuối các Chương 1–4 để nối ý sang chương kế tiếp. Phần kết luận bắt đầu trực tiếp bằng mục kết quả đạt được.

## 3. Những điểm nhóm đã rà soát khi hoàn thiện

- Đối chiếu tiêu đề chương, mục với khung đã thống nhất và mục lục sau biên dịch.
- Giữ số liệu, bảng, công thức và trích dẫn theo nội dung đã có; kiểm tra lại tham chiếu sau khi chuyển vị trí giữa các chương.
- Viết sơ đồ tuần tự từ tương tác thực tế giữa người dùng, giao diện, dịch vụ và nơi lưu trữ/xử lý; không dùng sơ đồ chung chung thay cho luồng của hệ thống.
- Đọc lại phần thảo luận để tránh kết luận mạnh hơn bằng chứng; ghi rõ phạm vi và giới hạn của từng thực nghiệm.
- Biên dịch PDF, kiểm tra log và xem trang đã chỉnh cùng các trang lân cận để phát hiện trang gần trống, hình nhỏ hoặc nội dung bị đẩy lệch.
- Giữ bản nguồn có thể sửa được bên cạnh PDF cuối cùng.

## 4. Tệp nguồn LaTeX tham khảo

Nếu viết bằng LaTeX, có thể tổ chức tệp theo cách sau rồi điều chỉnh cho phù hợp với mẫu của môn học:

| Nội dung | Tệp tham khảo |
|---|---|
| Ghép bìa, phần đầu, các chương và phụ lục | `report/main.tex` |
| Chương 1–5 | `report/chuong1.tex` đến `report/chuong5.tex` |
| Các Sequence Diagram | `report/sequence_diagrams.tex` |
| Bìa, nhận xét, cam đoan, cảm ơn và tóm tắt | Các tệp riêng trong thư mục `report/` |
| Tài liệu tham khảo và phụ lục | Tệp tài liệu tham khảo và `report/phuluc.tex` |

> **Ghi chú:** Các tiêu đề chi tiết trong tài liệu là cách nhóm triển khai khung báo cáo. Tên chính xác của mục 2.1 vẫn cần được xác nhận với giảng viên; hiện tạm ghi “Công nghệ liên quan”. Luôn ưu tiên đề cương, biểu mẫu và yêu cầu chính thức của môn học khi áp dụng cho đề tài khác.
