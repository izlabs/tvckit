# TVCKit: làm TVC 3D sản phẩm bằng Blender

[English](README.md) · **Tiếng Việt**

[![Giấy phép: GPL v3](https://img.shields.io/badge/gi%E1%BA%A5y_ph%C3%A9p-GPL_v3-a8230f)](LICENSE) [![Phiên bản](https://img.shields.io/github/v/release/izlabs/tvckit?label=phi%C3%AAn%20b%E1%BA%A3n&color=a8230f)](https://github.com/izlabs/tvckit/releases) [![Blender 5](https://img.shields.io/badge/Blender-5.x-a8230f)](https://www.blender.org/download/)

TVCKit là agent skill mã nguồn mở, biến ảnh chụp sản phẩm thành một video quảng cáo 3D (TVC) hoàn chỉnh trong Blender. Skill dành cho Claude Code, Codex và các coding agent khác (trợ lý AI viết code) chạy được lệnh trên máy bạn.

Agent dựng sản phẩm thành mô hình 3D thật, đặt đèn, làm chuyển động rồi render ra TVC Full HD có nhạc và chữ. Bạn không cần biết dùng Blender. **Không dùng AI tạo ảnh hay video.**

[Showcase](#showcase) · [Cài đặt](#cai-dat) · [Cách làm việc](#cach-lam-viec) · [Bạn cần những gì](#can-gi) · [Hỏi đáp](#hoi-dap)

<a name="showcase"></a>

## Showcase

<p align="center">
<a href="https://tvckit.pages.dev/vi/#films"><img src="media/shoe-commercial.webp" width="48%" alt="TVC 3D giày thể thao: chiếc giày lơ lửng với các lớp tách rời, khép lại rồi đáp xuống mặt bàn"></a>
<a href="https://tvckit.pages.dev/vi/#films"><img src="media/jewelry-commercial.webp" width="48%" alt="TVC 3D trang sức: cận cảnh mặt dây chuyền thiên nga màu bạc đính đá trong suốt, rồi toàn cảnh trên nền đen"></a>
<a href="https://tvckit.pages.dev/vi/#films"><img src="media/food-commercial.webp" width="23.5%" alt="TVC 3D món ăn: nhịp loa hất hộp gà popcorn lên không, từng miếng gà bay ra"></a>
<a href="https://tvckit.pages.dev/vi/#films"><img src="media/drink-commercial.webp" width="23.5%" alt="TVC 3D nước uống: lon đỏ vàng bật nắp, nước phun lên, tia sét châm dây pháo"></a>
<a href="https://tvckit.pages.dev/vi/#films"><img src="media/coffee-commercial.webp" width="23.5%" alt="TVC 3D cà phê: sữa rót vào ly latte, vẽ thành hình chiếc lá"></a>
<a href="https://tvckit.pages.dev/vi/#films"><img src="media/tech-product-commercial.webp" width="23.5%" alt="TVC 3D đồ công nghệ: hai thẻ nhớ trượt vào đầu đọc thẻ bằng kim loại xám dưới nắng"></a>
</p>

**[Xem cả sáu TVC, có tiếng](https://tvckit.pages.dev/vi/#films)**, mỗi TVC 15 giây, Full HD.

<sub>Đây là các TVC chúng tôi tự làm để thử nghiệm, không phải quảng cáo chính thức. TVCKit không liên kết với các hãng xuất hiện trong đó. Tên và logo là của các hãng đó.</sub>

Quy trình được đúc kết từ TVC giày và TVC dây chuyền. Bốn TVC còn lại làm bằng các bản trước của skill. Những hiệu ứng nâng cao bạn thấy ở đây, như chất lỏng, hơi nước, bột, lớp vỏ giòn và đá quý lấp lánh, chưa có trong bản này và sẽ ra mắt sau. Nếu TVC của bạn cần tới một hiệu ứng như vậy, skill sẽ báo trước khi bạn duyệt ý tưởng.

<a name="cai-dat"></a>

## Cài đặt

Trước tiên, bạn cài coding agent và [Git](https://git-scm.com/downloads). Những thứ còn lại trong phần [Bạn cần những gì](#can-gi), agent sẽ giúp bạn cài. Sau đó mở terminal rồi chạy hai dòng lệnh dành cho agent của bạn.

**Claude Code**

```
claude plugin marketplace add izlabs/tvckit
claude plugin install tvckit@tvckit
```

**Codex**

```
codex plugin marketplace add izlabs/tvckit
codex plugin add tvckit@tvckit
```

Nếu dùng agent khác, bạn chạy `npx skills add izlabs/tvckit -g`, lệnh này tự đặt skill vào đúng chỗ. Máy cần có [Node.js](https://nodejs.org). Bạn cũng có thể [cài tay](#cai-tay). Extension Codex trong trình soạn thảo code như VS Code cũng cài bằng một trong hai cách này.

Sau đó mở phiên mới và nhắn:

> Thiết lập skill product-tvc-blender: cài các gói Python nó cần, kiểm tra Blender và ffmpeg, thiếu gì thì giúp tôi cài, rồi chạy bài tự kiểm tra (self-test).

Bài tự kiểm tra chạy khoảng 10 phút và cho biết máy bạn còn thiếu gì.

Riêng với Codex, bước thiết lập cần quyền truy cập mạng và quyền ghi ra ngoài thư mục bạn đang mở. Khi Codex hỏi, bạn cho phép cả hai nhé.

## Làm một TVC

Tạo thư mục mới, bỏ ảnh sản phẩm vào, mở agent ở đó và nhắn:

> Làm một TVC dọc 15 giây cho sản phẩm này. Sản phẩm cao 12 cm.

<a name="cach-lam-viec"></a>

## Cách làm việc

Bạn xem hình và quyết định. Phần làm trong Blender là của agent.

| | Bạn xem | Bạn quyết định |
| --- | --- | --- |
| 1 | Ảnh của bạn đặt cạnh mô hình xám | Hình khối đúng chưa? |
| 2 | Cận cảnh đặt cạnh ảnh của bạn | Chất liệu, chữ và logo đúng chưa? |
| 3 | Mỗi cảnh một ảnh tĩnh hoàn chỉnh | Đúng ý bạn chưa? |
| 4 | Cả TVC trên một bảng hình, mỗi giây bốn khung hình | Render được chưa? |

Giữa bước 2 và bước 3, bạn còn chọn ý tưởng, thường là một trong hai hướng, mỗi hướng có hai hoặc ba ảnh tĩnh hoàn chỉnh để xem. Chỉ khi bạn đồng ý rõ ràng, máy mới bắt đầu render cả TVC.

![Chiếc radio gỗ óc chó trong studio dựng bằng Blender: bản hoàn chỉnh, rồi mô hình 3D màu xám, rồi tách rời và ráp lại](media/blender-radio-breakdown.webp)

<sub>Chiếc radio này do chúng tôi tự nghĩ ra. Radio, studio và chuyển động máy quay đều viết tay bằng Python cho Blender, không dùng các script của skill, để minh họa cách dựng một cảnh như vậy.</sub>

Bạn nhận được cả dự án 3D, không chỉ một đoạn video. Khi bạn đổi một bộ phận, chỉ bộ phận đó và những gì gắn lên nó được dựng lại. Cảnh nào trông không đổi thì giữ nguyên, các cảnh khác render lại.

## Skill có gì

- **Trọn quy trình**, từ tấm ảnh đầu tiên đến TVC Full HD có tiếng, viết cho agent theo từng bước.
- **Tính góc máy từ ảnh của bạn**, để đặt mô hình chồng lên từng tấm ảnh và so từng đường viền.
- **Một trang kiến thức làm TVC**: ý tưởng, chất liệu, ánh sáng, máy quay, chuyển động, màu, cắt dựng, âm thanh, và điều gì khiến hình trông thật.
- **Kiểm tra trước khi render cả TVC**: bộ phận đâm xuyên vào nhau, vật lơ lửng, giật hay tự nhiên biến mất, sản phẩm quá nhỏ trong khung hình hoặc bị cắt mất một phần, chữ khó đọc.
- **Render tiếp được từ chỗ đã dừng**. Khi bạn sửa, chỉ những cảnh đổi hình hoặc bị dời sang thời điểm khác mới phải render lại.
- **Nhạc, tiếng động và chữ đều tạo bằng code**, nên không phải mua bản quyền nhạc có sẵn.

<a name="can-gi"></a>

## Bạn cần những gì

- Một coding agent chạy được lệnh trên máy bạn: [Claude Code](https://code.claude.com/docs/en/setup), [Codex](https://developers.openai.com/codex) của ChatGPT, hoặc agent khác đọc được skill.
- [Blender](https://www.blender.org/download/) 5.x (đã thử trên 5.3.1), [Python](https://www.python.org/downloads/) 3.10 trở lên, [Git](https://git-scm.com/downloads) và [ffmpeg](https://ffmpeg.org/download.html) 5.1 trở lên để ghép hình và tiếng thành file video. Cả bốn đều miễn phí.
- Ảnh sản phẩm nét, chụp đủ các mặt sẽ xuất hiện trong TVC, thêm cận cảnh các chi tiết. Nếu chụp bằng điện thoại, bạn lùi ra xa rồi zoom vào, đừng dí máy lại gần.
- Một kích thước thật của sản phẩm, ví dụ chiều cao.

Không bắt buộc phải có card đồ họa, vì Blender render được cả bằng CPU. Có card thì nhanh hơn nhiều.

<a name="hoi-dap"></a>

## Hỏi đáp

**Đây có phải công cụ tạo video bằng AI không?**
Không. Đây là CGI: agent viết code Blender rồi chạy, và bạn giữ code đó. Mọi cảnh đều dùng chung một mô hình 3D, nên hình dáng, nhãn và logo không đổi từ cảnh này sang cảnh khác. Muốn tự sửa cảnh nào, bạn bảo agent lưu cảnh đó thành file `.blend` để mở trong Blender, chỉnh rồi render. Chữ, hiệu ứng sáng và âm thanh của TVC được thêm sau khi render.

**Tôi không biết dùng Blender thì có làm được không?**
Được. Máy cần cài Blender, còn viết code và chạy là việc của agent. Bạn xem hình rồi nói chỗ nào đúng, chỗ nào chưa.

**Làm TVC cho khách được không?**
Được. TVC bạn render là của bạn. Bạn cần có quyền dùng sản phẩm, logo, ảnh và font chữ đưa vào.

**TVCKit dùng với agent nào?**
Skill chỉ gồm Markdown và Python, dành cho mọi agent đọc được file và chạy được lệnh. Chúng tôi xây dựng TVCKit và làm các TVC trên bằng Claude Code. Nếu agent của bạn vướng ở đâu, [báo cho chúng tôi](https://github.com/izlabs/tvckit/issues/new/choose) nhé.

**Chạy trên Mac hay Linux được không?**
Skill được viết để chạy trên cả hai. Các TVC ở phần Showcase đều làm trên Windows, bài tự kiểm tra cũng đã chạy đạt trên Linux. Nếu dùng Mac hoặc Linux, bạn chạy bài tự kiểm tra trước khi bắt đầu nhé.

**Cập nhật bản mới thế nào?**
Bấm Watch ở đầu trang này để biết khi có bản mới. Với Claude Code, chạy `claude plugin marketplace update tvckit` trong terminal, rồi `claude plugin update tvckit@tvckit`. Với Codex, chạy `codex plugin marketplace upgrade tvckit`. Nếu cài bằng `npx skills`, chạy `npx skills update product-tvc-blender -g`. Nếu cài tay, bạn pull lại repo này, xóa thư mục `product-tvc-blender` cũ trong thư mục `skills` của agent rồi chép bản mới vào. Đừng cập nhật khi đang làm dở một TVC.

## Liên hệ

Hỏi đáp và tin mới: [TVCKit trên Facebook](https://www.facebook.com/TVCKit/). Khi có lỗi, hoặc sản phẩm của bạn cần thứ skill chưa làm được, bạn [điền form trên GitHub](https://github.com/izlabs/tvckit/issues/new/choose). Form bằng tiếng Anh, nhưng bạn viết tiếng Việt cũng được. Nhờ vậy chúng tôi biết skill còn thiếu gì.

## Giấy phép

Copyright (C) 2026 izlabs. Code và tài liệu theo giấy phép [GPL, phiên bản 3 trở lên](LICENSE), không kèm bảo hành. TVC và hình bạn làm ra bằng skill là của bạn.

Hình trong `media/` không theo GPL, xem [ghi chú](media/README.md). "TVCKit" là tên của dự án này, giấy phép không bao gồm cái tên. TVCKit là dự án độc lập, không liên kết với Blender Foundation, Anthropic hay OpenAI.

<a name="cai-tay"></a>

## Cài tay

Mỗi agent tìm skill trong một thư mục riêng. Claude Code đọc `~/.claude/skills`, Codex đọc `~/.agents/skills`. Các dòng dưới đây dành cho Claude Code. Nếu dùng Codex, bạn thay `.claude` bằng `.agents`.

<details>
<summary>Mac và Linux</summary>

```
git clone https://github.com/izlabs/tvckit
mkdir -p ~/.claude/skills
cp -r tvckit/skills/product-tvc-blender ~/.claude/skills/
python3 -m pip install numpy scipy opencv-python pillow shapely
python3 ~/.claude/skills/product-tvc-blender/scripts/self_test.py
```

Nếu `pip` báo "externally managed environment", bạn dùng môi trường ảo thay cho hai dòng cuối. Skill sẽ tìm môi trường này ở đúng chỗ sau:

```
python3 -m venv ~/.tvckit-venv
~/.tvckit-venv/bin/python -m pip install numpy scipy opencv-python pillow shapely
~/.tvckit-venv/bin/python ~/.claude/skills/product-tvc-blender/scripts/self_test.py
```

</details>

<details>
<summary>Windows, trong PowerShell</summary>

```
git clone https://github.com/izlabs/tvckit
New-Item -ItemType Directory -Force "$HOME\.claude\skills"
Copy-Item -Recurse -Force "tvckit\skills\product-tvc-blender" "$HOME\.claude\skills\"
python -m pip install numpy scipy opencv-python pillow shapely
python "$HOME\.claude\skills\product-tvc-blender\scripts\self_test.py"
```

</details>

## Biểu đồ số sao

<a href="https://www.star-history.com/?type=date&repos=izlabs%2Ftvckit">
<picture>
<source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=izlabs/tvckit&type=date&theme=dark&legend=top-left">
<img src="https://api.star-history.com/chart?repos=izlabs/tvckit&type=date&legend=top-left" width="640" alt="Biểu đồ số sao của TVCKit trên GitHub theo thời gian">
</picture>
</a>
