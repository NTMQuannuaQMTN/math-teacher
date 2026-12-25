# Preview gate: lessons to grade

Grade each shown lesson as a Grade 9 / chuyên teacher would: `dung` only if it is right from start to end (every step, the final answer, in curriculum); otherwise `sai`, with a note. Write grades in the CSV.

## hanoi-2025-chuyen/V.1 (combinatorics) — best_effort

**Đề.** Hai trường trung học cơ sở $A$ và $B$ tổ chức chung một buổi liên hoan cho các học sinh tiêu biểu. Biết rằng trong buổi liên hoan này: (i) mỗi học sinh trường $A$ quen với đúng 5 học sinh khác cũng của trường $A$; (ii) mỗi học sinh trường $A$ quen với đúng 4 học sinh trường $B$; (iii) mỗi học sinh trường $B$ quen với đúng 3 học sinh trường $A$; (iv) tổng số học sinh của hai trường tham dự không vượt quá 80. Số học sinh trường $A$ tham dự buổi liên hoan có thể là 25 học sinh được không? Vì sao?

**Đáp án tham khảo.** Không

**Ý —**
1. Gọi $a$ là số học sinh của trường $A$ và $b$ là số học sinh của trường $B$ tham dự buổi liên hoan. Theo đề bài, $a, b$ là các số nguyên dương và $a + b \le 80$.
2. Xét các mối quan hệ quen biết giữa các học sinh của trường $A$ và trường $B$. Mỗi học sinh trường $A$ quen với đúng $4$ học sinh trường $B$, nên tổng số cặp quen biết $(A, B)$ tính từ phía trường $A$ là $4a$.
3. Mặt khác, mỗi học sinh trường $B$ quen với đúng $3$ học sinh trường $A$, nên tổng số cặp quen biết $(A, B)$ tính từ phía trường $B$ là $3b$.
4. Vì mỗi cặp quen biết $(A, B)$ được đếm đúng một lần từ mỗi phía, ta có phương trình: $4a = 3b$.
5. Từ phương trình $4a = 3b$, suy ra $b = \frac{4a}{3}$. Để $b$ là số nguyên, $a$ phải chia hết cho $3$ (vì $4$ và $3$ nguyên tố cùng nhau).
6. Giả sử số học sinh trường $A$ tham dự là $25$ học sinh, tức là $a = 25$.
7. Thay $a = 25$ vào công thức $b = \frac{4a}{3}$, ta được $b = \frac{4 \cdot 25}{3} = \frac{100}{3}$.
8. Vì $100$ không chia hết cho $3$ (vì $1 + 0 + 0 = 1$ không chia hết cho $3$), nên $b = \frac{100}{3}$ không phải là số nguyên.
9. Điều này mâu thuẫn với giả thiết $b$ là số học sinh (phải là số nguyên dương).
10. Do đó, không tồn tại số học sinh trường $B$ nguyên dương thỏa mãn các điều kiện đề bài khi $a = 25$.
11. Vậy số học sinh trường $A$ tham dự buổi liên hoan không thể là $25$ học sinh.

Kết luận: Số học sinh trường $A$ tham dự buổi liên hoan không thể là $25$ học sinh.

## hanoi-2025-chuyen/III.2 (number_theory) — best_effort

**Đề.** Tìm tất cả các số hữu tỉ dương $m$ và $n$ sao cho các biểu thức $m+n+mn$; $\frac1m+\frac1n+\frac1{mn}$ và $\frac mn$ đều nhận giá trị là số nguyên.

**Đáp án tham khảo.** $(m,n)\in\{(1,1);(1,\tfrac12);(2,1);(2,\tfrac13);(3,\tfrac12)\}$

**Ý —**
1. Gọi $x=mn$ và $s=m+n$. Theo đề bài, $x$ là số nguyên dương. Vì $m+n+mn=s+x$ là số nguyên nên $s$ là số nguyên dương.
2. Ta có $\frac1m+\frac1n+\frac1{mn}=\frac{m+n+1}{mn}=\frac{s+1}{x}$, nên $\frac{s+1}{x}$ là số nguyên dương.
3. Đặt $d=|m-n|$. Vì $m,n$ hữu tỉ nên $d$ hữu tỉ. Hơn nữa $d^2=(m-n)^2=(m+n)^2-4mn=s^2-4x$ là số nguyên.
4. Bổ đề: Nếu $d$ hữu tỉ và $d^2$ là số nguyên thì $d$ là số nguyên. Chứng minh: Nếu $d=0$ thì hiển nhiên. Nếu $d>0$, viết $d=\frac{u}{v}$ với $u,v\in\mathbb{N}^*$, $(u;v)=1$. Khi đó $u^2=d^2 v^2$, suy ra $u^2\vdots v^2$. Vì $(u;v)=1$, nên $v=1$, do đó $d$ nguyên. Áp dụng bổ đề, ta có $d\in\mathbb{N}$.
5. Từ $s^2-d^2=4x$, nếu $s,d$ khác chẵn lẻ thì $s^2-d^2$ lẻ, mâu thuẫn. Vậy $s,d$ cùng chẵn lẻ, do đó $s+d$ và $s-d$ đều chẵn.
6. Từ $m+n=s$ và $|m-n|=d$, ta có $m,n=\frac{s\pm d}{2}$ (theo một thứ tự nào đó). Vì $s\pm d$ chẵn, $m,n$ là các số nguyên dương.
7. Giả sử $1\le m\le n$. Vì $\frac{s+1}{x}$ nguyên, tồn tại $k\in\mathbb{Z}^+$ sao cho $m+n+1=k mn$.
8. Trường hợp $m=1$: $n+2=kn$, suy ra $(k-1)n=2$. Nếu $k=1$ thì $2=0$ (vô lí). Do đó $k-1$ là ước dương của $2$. Ta có $(k-1;n)=(1;2)$ hoặc $(2;1)$, cho $(m;n)=(1;2)$ hoặc $(1;1)$.
9. Trường hợp $m\ge2$: Từ $m+n+1=k mn\ge mn$ suy ra $n(m-1)\le m+1$. Vì $n\ge m$, nên $m(m-1)\le m+1$, tức là $(m-1)^2\le2$. Với $m$ nguyên, $m\ge2$, suy ra $m=2$.
10. Với $m=2$: $n+3=2kn$, suy ra $(2k-1)n=3$. Vì $2k-1$ là ước dương của $3$, ta có $(2k-1;n)=(1;3)$ hoặc $(3;1)$. Trường hợp $(3;1)$ cho $n=1<m$, loại. Vậy $(m;n)=(2;3)$.
11. Do vai trò của $m,n$ đối xứng, từ $(1;2)$ và $(2;3)$ ta còn có $(2;1)$ và $(3;2)$. Các cặp $(1;1),(1;2),(2;1),(2;3),(3;2)$ đều thỏa mãn đề bài vì ba biểu thức tương ứng là $3,3,1$; $5,2,2$; $5,2,2$; $11,1,6$; $11,1,6$.

Kết luận: Vậy các cặp số hữu tỉ dương $(m; n)$ thỏa mãn là $(1; 1), (1; 2), (2; 1), (2; 3), (3; 2)$.

## hanoi-2025-chuyen/V.2 (combinatorics) — best_effort

**Đề.** Hai trường trung học cơ sở $A$ và $B$ tổ chức chung một buổi liên hoan cho các học sinh tiêu biểu. Biết rằng trong buổi liên hoan này: (i) mỗi học sinh trường $A$ quen với đúng 5 học sinh khác cũng của trường $A$; (ii) mỗi học sinh trường $A$ quen với đúng 4 học sinh trường $B$; (iii) mỗi học sinh trường $B$ quen với đúng 3 học sinh trường $A$; (iv) tổng số học sinh của hai trường tham dự không vượt quá 80. Tổng số học sinh của hai trường tham dự buổi liên hoan có thể nhiều nhất là bao nhiêu? Vì sao?

**Đáp án tham khảo.** 70

**Ý —**
1. Gọi $a$ là số học sinh trường $A$ và $b$ là số học sinh trường $B$ tham dự buổi liên hoan. Theo đề bài, $a$ và $b$ là các số nguyên dương.
2. Xét số cặp học sinh quen biết nhau, trong đó một học sinh thuộc trường $A$ và một học sinh thuộc trường $B$.
3. Theo điều kiện (ii), mỗi học sinh trường $A$ quen với đúng $4$ học sinh trường $B$. Do đó, tổng số cặp quen biết giữa hai trường là $4a$.
4. Theo điều kiện (iii), mỗi học sinh trường $B$ quen với đúng $3$ học sinh trường $A$. Do đó, tổng số cặp quen biết giữa hai trường cũng là $3b$.
5. Vì cùng đếm một đại lượng, ta có phương trình: $4a = 3b$.
6. Từ $4a = 3b$, suy ra $\frac{a}{3} = \frac{b}{4}$. Vì $a, b$ là các số nguyên dương, tồn tại số nguyên dương $k$ sao cho $a = 3k$ và $b = 4k$.
7. Xét quan hệ quen biết trong nội bộ trường $A$. Mỗi học sinh trường $A$ quen với đúng $5$ học sinh khác cũng của trường $A$ (điều kiện i). Quan hệ quen biết là quan hệ đối xứng (nếu $X$ quen $Y$ thì $Y$ quen $X$).
8. Tổng số "cặp quen biết" trong nội bộ trường $A$ tính theo tổng bậc của các học sinh là $5a$. Vì mỗi cặp quen biết được tính đúng hai lần (một lần cho mỗi học sinh trong cặp), nên $5a$ phải là một số chẵn.
9. Vì $5$ là số lẻ, để $5a$ chẵn thì $a$ phải là số chẵn.
10. Thay $a = 3k$ vào điều kiện $a$ chẵn: $3k$ chẵn. Vì $3$ lẻ, nên $k$ phải là số chẵn.
11. Tổng số học sinh của hai trường là $S = a + b = 3k + 4k = 7k$.
12. Theo điều kiện (iv), tổng số học sinh không vượt quá $80$, tức là $7k \le 80$.
13. Suy ra $k \le \frac{80}{7} = 11{,}428\ldots$.
14. Vì $k$ là số nguyên dương và chẵn, các giá trị có thể của $k$ là $2, 4, 6, 8, 10, \ldots$.
15. Kiểm tra giá trị lớn nhất có thể: $k=12$ thì $7 \cdot 12 = 84 > 80$ (không thỏa mãn).
16. Kiểm tra giá trị tiếp theo: $k=10$ thì $7 \cdot 10 = 70 \le 80$ (thỏa mãn).
17. Vậy giá trị lớn nhất của $k$ là $10$.
18. Khi $k = 10$, ta có $a = 3 \cdot 10 = 30$ và $b = 4 \cdot 10 = 40$.
19. Để khẳng định $S=70$ là giá trị có thể đạt được, ta cần chứng minh tồn tại cấu hình quen biết thỏa mãn tất cả các điều kiện (i), (ii), (iii) với $a=30, b=40$.
20. Chia $30$ học sinh trường $A$ thành $10$ nhóm $A_1, A_2, \ldots, A_{10}$, mỗi nhóm có $3$ học sinh. Chia $40$ học sinh trường $B$ thành $10$ nhóm $B_1, B_2, \ldots, B_{10}$, mỗi nhóm có $4$ học sinh.
21. Xây dựng quan hệ quen biết giữa hai trường (điều kiện ii và iii): Với mỗi $i \in \{1, 2, \ldots, 10\}$, ta quy ước rằng $3$ học sinh trong nhóm $A_i$ quen với $4$ học sinh trong nhóm $B_i$. Cụ thể, mỗi học sinh trong $A_i$ quen với cả $4$ học sinh trong $B_i$.
22. Kiểm tra điều kiện (ii): Mỗi học sinh thuộc $A_i$ quen với đúng $4$ học sinh thuộc $B_i$ (và không quen với học sinh $B$ nào khác). Vậy mỗi học sinh $A$ quen đúng $4$ học sinh $B$. Điều kiện (ii) được thỏa mãn.
23. Kiểm tra điều kiện (iii): Mỗi học sinh thuộc $B_i$ quen với $3$ học sinh thuộc $A_i$ (vì cả $3$ học sinh trong $A_i$ đều quen với $B_i$). Vậy mỗi học sinh $B$ quen đúng $3$ học sinh $A$. Điều kiện (iii) được thỏa mãn.
24. Xây dựng quan hệ quen biết trong nội bộ trường $A$ (điều kiện i): Ta sắp xếp $30$ học sinh của trường $A$ thành một vòng tròn theo thứ tự $1, 2, \ldots, 30$.
25. Quy ước quan hệ quen biết trong nội bộ trường $A$ như sau: Mỗi học sinh quen với $2$ học sinh đứng liền kề bên trái, $2$ học sinh đứng liền kề bên phải và $1$ học sinh đối diện (cách $15$ vị trí) trong vòng tròn.
26. Kiểm tra điều kiện (i): Với mỗi học sinh, số người quen trong nội bộ trường $A$ là $2 + 2 + 1 = 5$. Các vị trí này là phân biệt vì $1, 2, 15, 29, 28$ là các số khác nhau modulo $30$ (với $30 > 5$). Do đó, mỗi học sinh quen đúng $5$ học sinh khác trong trường $A$. Điều kiện (i) được thỏa mãn.
27. Như vậy, ta đã xây dựng được một cấu hình hợp lệ với $a=30, b=40$ thỏa mãn tất cả các điều kiện đề bài.
28. Vậy tổng số học sinh nhiều nhất là $70$.

Kết luận: Tổng số học sinh của hai trường tham dự buổi liên hoan có thể nhiều nhất là $70$.

## hcm-2025-chuyen/2a (other) — best_effort

**Đề.** Một ô tô và một xe tải chuyển động cùng tốc độ không đổi $a$ (km/h) dọc theo hai con đường giao nhau hướng đến giao lộ ($a>0$). Biết rằng vào các thời điểm 14 giờ và 15 giờ cùng ngày, khoảng cách từ ô tô đến giao lộ đều gấp đôi khoảng cách từ xe tải đến giao lộ. Hỏi xe tải đến giao lộ lúc mấy giờ?

**Đáp án tham khảo.** 14 giờ 45 phút

**Ý —**
1. Gọi $x$ (km) là khoảng cách từ xe tải đến giao lộ lúc 14 giờ. Vì xe tải đang hướng về giao lộ nên $x>0$. Theo đề bài, lúc 14 giờ khoảng cách từ ô tô đến giao lộ là $2x$ (km).
2. Trong 1 giờ, mỗi xe đi được $a$ km. Nếu lúc 14 giờ một xe cách giao lộ $d$ km và đang hướng về giao lộ, thì lúc 15 giờ: nếu $d\ge a$ thì xe chưa qua giao lộ, khoảng cách là $d-a$ km; nếu $d<a$ thì xe đã qua giao lộ, khoảng cách là $a-d$ km.
3. Xét trường hợp $x\ge a$ (lúc 15 giờ xe tải chưa qua giao lộ). Khi đó $2x\ge 2a>a$, nên ô tô cũng chưa qua giao lộ. Khoảng cách lúc 15 giờ của xe tải và ô tô lần lượt là $x-a$ và $2x-a$. Theo đề bài: $2x-a=2(x-a)\Leftrightarrow a=0$, mâu thuẫn với $a>0$. Loại.
4. Xét trường hợp $x<a$ (lúc 15 giờ xe tải đã qua giao lộ). Khi đó khoảng cách của xe tải lúc 15 giờ là $a-x$.
5. Nếu $2x\ge a$ (ô tô chưa qua giao lộ), khoảng cách của ô tô lúc 15 giờ là $2x-a$. Theo đề bài: $2x-a=2(a-x)\Leftrightarrow 4x=3a\Leftrightarrow x=\frac{3a}{4}$. Giá trị này thỏa mãn $x<a$ và $2x\ge a$.
6. Nếu $2x<a$ (ô tô cũng đã qua giao lộ), khoảng cách của ô tô lúc 15 giờ là $a-2x$. Theo đề bài: $a-2x=2(a-x)\Leftrightarrow a=0$, mâu thuẫn với $a>0$. Loại.
7. Vậy $x=\frac{3a}{4}$ (km).
8. Thời gian để xe tải đi hết quãng đường $x$ với tốc độ $a$ là $\frac{x}{a}=\frac{3}{4}$ giờ, tức $45$ phút.
9. Từ 14 giờ, sau $45$ phút là 14 giờ 45 phút. Vậy xe tải đến giao lộ lúc $14$ giờ $45$ phút.

Kết luận: Xe tải đến giao lộ lúc $14$ giờ $45$ phút.

## khtn-2025-vong2/II.1 (number_theory) — best_effort

**Đề.** Tìm tất cả các cặp số nguyên dương $(x;y)$ thỏa mãn $25^y+\left(4^x+1\right)\left(4x^2+3x+3\right)=\left(4^x+4x^2+3x+4\right)5^y$.

**Đáp án tham khảo.** $(x;y)\in\{(1;1);(2;2)\}$

**Ý —**
1. Đặt $A=4^x+1$, $B=4x^2+3x+3$ và $k=5^y$. Khi đó $4^x+4x^2+3x+4=A+B$ và $25^y=k^2$. Phương trình đã cho trở thành $$k^2+AB=(A+B)k.$$
2. Chuyển vế và phân tích thành nhân tử: $$k^2-(A+B)k+AB=0 \iff (k-A)(k-B)=0.$$ Do đó $k=A$ hoặc $k=B$, tức là $$5^y=4^x+1 \quad \text{hoặc} \quad 5^y=4x^2+3x+3.$$
3. Xét trường hợp 1: $5^y=4^x+1$. Xét theo số dư khi chia cho 3, ta có $5^y\equiv (-1)^y\pmod 3$ và $4^x+1\equiv 2\pmod 3$. Do đó $(-1)^y\equiv -1\pmod 3$, suy ra $y$ lẻ.
4. Khi đó $5^y-1=4^x$. Vì $y$ lẻ, $$5^y-1=(5-1)(5^{y-1}+5^{y-2}+\cdots+1).$$ Tổng trong ngoặc là tổng $y$ số lẻ nên lẻ. Do đó $5^y-1$ chia hết cho $4$ nhưng không chia hết cho $8$.
5. Nếu $x\ge 2$ thì $4^x=2^{2x}$ chia hết cho $16$, suy ra chia hết cho $8$, mâu thuẫn. Vậy $x=1$. Thay vào $5^y=4^1+1=5$, suy ra $y=1$. Cặp $(1;1)$ thỏa mãn phương trình ban đầu vì $25+5\cdot10=15\cdot5$.
6. Xét trường hợp 2: $5^y=4x^2+3x+3$. Xét theo số dư khi chia cho 3, ta có $5^y\equiv (-1)^y\pmod 3$ và $4x^2+3x+3\equiv x^2\pmod 3$. Nếu $y$ lẻ thì vế trái $\equiv -1\pmod 3$, còn vế phải bằng $0$ hoặc $1$, vô lý. Vậy $y$ chẵn.
7. Đặt $y=2n$ với $n\in\mathbb N^*$. Khi đó $5^y=(5^n)^2$ là số chính phương, nên $4x^2+3x+3$ là số chính phương.
8. Với $x=1$, $4x^2+3x+3=10$ không phải số chính phương. Với $x=2$, $4x^2+3x+3=25=5^2$, suy ra $5^y=25$, do đó $y=2$. Cặp $(2;2)$ thỏa mãn phương trình ban đầu vì $25^2+17\cdot25=42\cdot25$.
9. Với $x\ge 3$, ta có $4x^2<4x^2+3x+3<4x^2+4x+1$, tức là $$(2x)^2<4x^2+3x+3<(2x+1)^2.$$ Số $4x^2+3x+3$ nằm giữa hai số chính phương liên tiếp nên không thể là số chính phương, mâu thuẫn. Vậy trường hợp 2 chỉ cho cặp $(2;2)$.
10. Kết hợp hai trường hợp, ta được hai cặp nghiệm $(1;1)$ và $(2;2)$.

Kết luận: Vậy tập nghiệm là $S = \{(1; 1); (2; 2)\}$.

## hcm-2025-chuyen/2b (other) — best_effort

**Đề.** Anh Hà dự định làm một cái máng nước có dạng hình lăng trụ đứng có đáy là hình thang cân từ một miếng tôn có dạng hình chữ nhật $ABCD$ với chiều dài 2 (m) và chiều rộng 1 (m). Anh Hà thực hiện làm máng nước bằng cách gấp đều hai bên chiều rộng $AB$ của miếng tôn, mỗi bên $x$ (m), lên một góc $60^\circ$ như hình vẽ. Tìm $x$ để hình thang cân $EFGH$ có diện tích lớn nhất?

**Đáp án tham khảo.** $x=\tfrac13$ (m)

**Ý —**
1. Trên cạnh $AB = 1$ m, gọi $E, F$ là hai điểm gấp sao cho $AE = BF = x$ (m). Khi đó $EF = 1 - 2x$ (m) và $0 < x < \frac12$.
2. Khi gấp, hai đoạn $AE$ và $BF$ trở thành hai cạnh bên $HE$ và $FG$ của hình thang cân $EFGH$, mỗi cạnh dài $x$ (m) và tạo với đường thẳng $EF$ một góc $60^\circ$.
3. Gọi $M, N$ lần lượt là hình chiếu của $H, G$ trên đường thẳng $EF$. Trong tam giác vuông $HEM$ (vuông tại $M$) có góc $HEM = 60^\circ$, nên $EM = x \cos 60^\circ = \frac{x}{2}$ và $HM = x \sin 60^\circ = \frac{x\sqrt3}{2}$.
4. Tương tự, $FN = \frac{x}{2}$ và $GN = \frac{x\sqrt3}{2}$. Vì $HM \perp EF$, $GN \perp EF$ và $GH // EF$ nên $HGMN$ là hình chữ nhật, do đó $GH = MN$. Theo hình vẽ, $M, E, F, N$ thẳng hàng theo thứ tự đó nên $GH = EM + EF + FN = \frac{x}{2} + (1 - 2x) + \frac{x}{2} = 1 - x$ (m). Chiều cao của hình thang là $h = HM = \frac{x\sqrt3}{2}$ (m).
5. Diện tích hình thang cân $EFGH$ là $S = \frac{GH + EF}{2}h = \frac{(1 - x) + (1 - 2x)}{2} \cdot \frac{x\sqrt3}{2} = \frac{\sqrt3}{4}x(2 - 3x)$ (m$^2$).
6. Ta có $S = \frac{\sqrt3}{4}(2x - 3x^2) = -\frac{\sqrt3}{4}\left(x - \frac13\right)^2 + \frac{\sqrt3}{12}$.
7. Vì $\left(x - \frac13\right)^2 \ge 0$ nên $S \le \frac{\sqrt3}{12}$. Dấu bằng xảy ra khi $x = \frac13$, giá trị này thỏa mãn $0 < x < \frac12$.
8. Vậy $x = \frac13$ (m) để hình thang cân $EFGH$ có diện tích lớn nhất; diện tích lớn nhất là $\frac{\sqrt3}{12}$ (m$^2$).

Kết luận: Vậy $x = \frac{1}{3}$ (m) để hình thang cân $EFGH$ có diện tích lớn nhất; khi đó diện tích lớn nhất là $\frac{\sqrt{3}}{12}$ (m$^2$).

## ptnk-2023-chuyen/1 (algebra) — best_effort

**Đề.** Giải hệ phương trình $\begin{cases}(x+y)\left(4+\frac{1}{xy}\right)=1\\ \left(4x+\frac{1}{x}\right)\left(4y+\frac{1}{y}\right)=-20\end{cases}$.

**Đáp án tham khảo.** $(x,y)\in\{(1,-\tfrac12),(\tfrac14,-\tfrac12),(-\tfrac12,1),(-\tfrac12,\tfrac14)\}$

**Ý —**
1. Điều kiện xác định: $x \neq 0$ và $y \neq 0$.
2. Đặt $a = 4x + \frac{1}{x}$ và $b = 4y + \frac{1}{y}$.
3. Ta có $(x+y)\left(4+\frac{1}{xy}\right) = 4x + 4y + \frac{1}{y} + \frac{1}{x} = \left(4x+\frac{1}{x}\right)+\left(4y+\frac{1}{y}\right)=a+b$.
4. Do đó phương trình thứ nhất tương đương với $a+b=1$, còn phương trình thứ hai là $ab=-20$.
5. Theo hệ thức Vi-ét, vì $a+b=1$ và $ab=-20$ nên $a, b$ là hai nghiệm của phương trình $t^2 - (a+b)t + ab = 0$, tức là $t^2 - t - 20 = 0$.
6. Giải phương trình: $t^2 - t - 20 = (t-5)(t+4)=0$, suy ra $t=5$ hoặc $t=-4$. Vậy $a$ và $b$ nhận hai giá trị $5$ và $-4$ theo một thứ tự nào đó.
7. Trường hợp 1: $a=5$ và $b=-4$. Khi đó $4x+\frac{1}{x}=5$ và $4y+\frac{1}{y}=-4$.
8. Giải $4x+\frac{1}{x}=5$: nhân hai vế với $x \neq 0$ được $4x^2 - 5x + 1 = 0 \Leftrightarrow (4x-1)(x-1)=0$, suy ra $x=1$ hoặc $x=\frac{1}{4}$.
9. Giải $4y+\frac{1}{y}=-4$: nhân hai vế với $y \neq 0$ được $4y^2 + 4y + 1 = 0 \Leftrightarrow (2y+1)^2=0$, suy ra $y=-\frac{1}{2}$.
10. Trường hợp 1 cho hai cặp nghiệm $(x; y) = (1; -\frac{1}{2})$ và $(x; y) = (\frac{1}{4}; -\frac{1}{2})$.
11. Trường hợp 2: $a=-4$ và $b=5$. Khi đó $4x+\frac{1}{x}=-4$ và $4y+\frac{1}{y}=5$.
12. Giải $4x+\frac{1}{x}=-4$: nhân hai vế với $x \neq 0$ được $4x^2 + 4x + 1 = 0 \Leftrightarrow (2x+1)^2=0$, suy ra $x=-\frac{1}{2}$.
13. Giải $4y+\frac{1}{y}=5$: nhân hai vế với $y \neq 0$ được $4y^2 - 5y + 1 = 0 \Leftrightarrow (4y-1)(y-1)=0$, suy ra $y=1$ hoặc $y=\frac{1}{4}$.
14. Trường hợp 2 cho hai cặp nghiệm $(x; y) = (-\frac{1}{2}; 1)$ và $(x; y) = (-\frac{1}{2}; \frac{1}{4})$.
15. Các cặp trên đều thỏa mãn điều kiện xác định. Vì các bước biến đổi đều tương đương, đây là toàn bộ nghiệm của hệ.

Kết luận: Vậy hệ phương trình có bốn nghiệm $(x; y) = (1; -\frac{1}{2}), (-\frac{1}{2}; 1), (\frac{1}{4}; -\frac{1}{2}), (-\frac{1}{2}; \frac{1}{4})$.

## ptnk-2025-chuyen/2a (algebra) — best_effort

**Đề.** Người ta muốn ghi bốn số thực ở bốn đỉnh của hình vuông $ABCD$ (mỗi đỉnh một số) thỏa mãn: i) Bốn số được ghi là đôi một phân biệt; ii) Tổng hai số được ghi ở hai đầu của cạnh $AB$ là 0; iii) Tổng hai số được ghi ở hai đầu của ba cạnh còn lại là ba giá trị phân biệt: 1, 2, 3. Hãy chỉ ra một cách ghi thỏa mãn các điều kiện trên.

**Đáp án tham khảo.** ví dụ $A=\tfrac14,\ B=-\tfrac14,\ C=\tfrac54,\ D=\tfrac74$

**Ý —**
1. Gọi bốn số được ghi tại các đỉnh $A, B, C, D$ lần lượt là $a, b, c, d$.
2. Theo điều kiện (ii), tổng hai số ở hai đầu cạnh $AB$ bằng $0$, nên $a + b = 0$, suy ra $b = -a$.
3. Ta chọn $a = 2$, khi đó $b = -2$.
4. Khi đó tổng hai số ở hai đầu ba cạnh còn lại $BC, CD, DA$ lần lượt là $b + c = c - 2$, $c + d$, $d + a = d + 2$.
5. Ta chọn $c = 3$ và $d = 0$.
6. Bốn số $2, -2, 3, 0$ là bốn số thực đôi một phân biệt.
7. Tổng hai số ở hai đầu cạnh $AB$ là $a + b = 2 + (-2) = 0$.
8. Tổng hai số ở hai đầu ba cạnh còn lại là: $b + c = -2 + 3 = 1$, $c + d = 3 + 0 = 3$, $d + a = 0 + 2 = 2$.
9. Ba tổng $1, 3, 2$ là ba giá trị phân biệt và đúng là $1, 2, 3$.
10. Vậy cách ghi trên thỏa mãn tất cả các điều kiện của bài toán.

Kết luận: Một cách ghi thỏa mãn là: tại $A$ ghi $2$, tại $B$ ghi $-2$, tại $C$ ghi $3$, tại $D$ ghi $0$.

## ptnk-2025-chuyen/3a (number_theory) — best_effort

**Đề.** Cho các số nguyên dương $m,n$ thỏa mãn: $m^2+m+n^2$ chia hết cho tích $mn$ (1). Chứng minh không tồn tại $m,n$ thỏa mãn (1) khi $n=3$.

**Đáp án tham khảo.** proof

**Ý —**
1. Giả sử tồn tại các số nguyên dương $m, n$ thỏa mãn (1) với $n=3$.
2. Thay $n=3$ vào (1), ta có $m^2 + m + 3^2 = m^2 + m + 9$ chia hết cho $m \cdot 3 = 3m$.
3. Vì $m^2 + m + 9 \vdots 3m$ nên $m^2 + m + 9 \vdots m$.
4. Ta có $m^2 + m + 9 = m(m+1) + 9$. Vì $m(m+1) \vdots m$ nên $m^2 + m + 9 \vdots m \Leftrightarrow 9 \vdots m$.
5. Do $m$ là số nguyên dương và $9 \vdots m$, nên $m \in \{1; 3; 9\}$.
6. Mặt khác, từ $m^2 + m + 9 \vdots 3m$, ta có $m^2 + m + 9 = 3mk$ với $k$ là số nguyên dương.
7. Chia hai vế cho $m$ (vì $m > 0$), ta được $m + 1 + \frac{9}{m} = 3k$.
8. Vì $m \in \{1; 3; 9\}$ nên $\frac{9}{m}$ là số nguyên. Ta xét từng trường hợp:
9. TH1: $m=1$. Khi đó $1 + 1 + 9 = 11$. Ta cần $11 = 3k \Rightarrow k = \frac{11}{3}$, không phải số nguyên. Loại.
10. TH2: $m=3$. Khi đó $3 + 1 + 3 = 7$. Ta cần $7 = 3k \Rightarrow k = \frac{7}{3}$, không phải số nguyên. Loại.
11. TH3: $m=9$. Khi đó $9 + 1 + 1 = 11$. Ta cần $11 = 3k \Rightarrow k = \frac{11}{3}$, không phải số nguyên. Loại.
12. Mọi trường hợp đều không thỏa mãn, mâu thuẫn với giả thiết.
13. Vậy không tồn tại các số nguyên dương $m, n$ thỏa mãn (1) khi $n=3$.

Kết luận: Vậy không tồn tại các số nguyên dương $m, n$ thỏa mãn (1) khi $n=3$.

## ptnk-2025-chuyen/2b (algebra) — best_effort

**Đề.** Người ta muốn ghi bốn số thực ở bốn đỉnh của hình vuông $ABCD$ (mỗi đỉnh một số) thỏa mãn: i) Bốn số được ghi là đôi một phân biệt; ii) Tổng hai số được ghi ở hai đầu của cạnh $AB$ là 0; iii) Tổng hai số được ghi ở hai đầu của ba cạnh còn lại là ba giá trị phân biệt: 1, 2, 3. Trong các cách ghi thỏa mãn các điều kiện trên, tìm cách ghi có tổng bình phương của các số ở bốn đỉnh là nhỏ nhất.

**Đáp án tham khảo.** giá trị nhỏ nhất $\tfrac{19}{4}$, tại $(A,B,C,D)=(\tfrac14,-\tfrac14,\tfrac54,\tfrac74)$ hoặc $(-\tfrac14,\tfrac14,\tfrac74,\tfrac54)$

**Ý —**
1. Gọi $a,b,c,d$ là các số thực được ghi tại các đỉnh $A,B,C,D$. Theo đề bài, bốn số này đôi một phân biệt.
2. Vì tổng hai số ở hai đầu cạnh $AB$ bằng $0$ nên $a+b=0$, suy ra $b=-a$.
3. Ba tổng ở ba cạnh còn lại là: cạnh $BC$: $b+c=c-a$; cạnh $CD$: $c+d$; cạnh $DA$: $d+a$. Gọi $x=c-a$, $y=c+d$, $z=d+a$. Theo điều kiện (iii), $\{x,y,z\}=\{1,2,3\}$.
4. Ta có $x+z=(c-a)+(d+a)=c+d=y$. Do đó $y$ bằng tổng của $x$ và $z$.
5. Trong ba số $1,2,3$, chỉ có $3=1+2$. Vì $y$ là một trong ba số đó và bằng tổng của hai số còn lại, nên $y=3$ và $\{x,z\}=\{1,2\}$.
6. Trường hợp 1: $x=1$ và $z=2$. Khi đó $c-a=1$ và $d+a=2$, suy ra $c=a+1$, $d=2-a$, $b=-a$.
7. Trong trường hợp 1, bốn số là $a, -a, a+1, 2-a$. So sánh từng cặp, để chúng đôi một phân biệt ta cần $a\ne 0$, $a\ne 1$, $a\ne -\frac{1}{2}$, $a\ne \frac{1}{2}$; hai đẳng thức $a=a+1$ và $-a=2-a$ vô lý.
8. Tổng bình phương trong trường hợp 1 là $S=a^2+(-a)^2+(a+1)^2+(2-a)^2=4a^2-2a+5$.
9. Ta biến đổi $S=4a^2-2a+5=4\left(a-\frac{1}{4}\right)^2+\frac{19}{4}\ge \frac{19}{4}$. Dấu bằng xảy ra khi $a=\frac{1}{4}$, giá trị này không thuộc tập bị loại ở trên.
10. Với $a=\frac{1}{4}$, ta có $b=-\frac{1}{4}$, $c=\frac{5}{4}$, $d=\frac{7}{4}$. Các số này đôi một phân biệt và thỏa mãn đề bài.
11. Trường hợp 2: $x=2$ và $z=1$. Khi đó $c-a=2$ và $d+a=1$, suy ra $c=a+2$, $d=1-a$, $b=-a$.
12. Trong trường hợp 2, bốn số là $a, -a, a+2, 1-a$. So sánh từng cặp, để chúng đôi một phân biệt ta cần $a\ne 0$, $a\ne \frac{1}{2}$, $a\ne -1$, $a\ne -\frac{1}{2}$; hai đẳng thức $a=a+2$ và $-a=1-a$ vô lý.
13. Tổng bình phương trong trường hợp 2 là $S=a^2+(-a)^2+(a+2)^2+(1-a)^2=4a^2+2a+5$.
14. Ta biến đổi $S=4a^2+2a+5=4\left(a+\frac{1}{4}\right)^2+\frac{19}{4}\ge \frac{19}{4}$. Dấu bằng xảy ra khi $a=-\frac{1}{4}$, giá trị này không thuộc tập bị loại ở trên.
15. Với $a=-\frac{1}{4}$, ta có $b=\frac{1}{4}$, $c=\frac{7}{4}$, $d=\frac{5}{4}$. Các số này đôi một phân biệt và thỏa mãn đề bài.
16. Vậy tổng bình phương nhỏ nhất là $\frac{19}{4}$, đạt được ở hai cách ghi: các số tại $A,B,C,D$ lần lượt là $\frac{1}{4}, -\frac{1}{4}, \frac{5}{4}, \frac{7}{4}$ hoặc $-\frac{1}{4}, \frac{1}{4}, \frac{7}{4}, \frac{5}{4}$.

Kết luận: Tổng bình phương nhỏ nhất là $\frac{19}{4}$. Nó đạt được ở hai cách ghi: các số tại $A,B,C,D$ lần lượt là $\frac{1}{4}, -\frac{1}{4}, \frac{5}{4}, \frac{7}{4}$ hoặc $-\frac{1}{4}, \frac{1}{4}, \frac{7}{4}, \frac{5}{4}$.

## ptnk-2025-chuyen/3b (number_theory) — best_effort

**Đề.** Cho các số nguyên dương $m,n$ thỏa mãn: $m^2+m+n^2$ chia hết cho tích $mn$ (1). Tìm $m,n$ thỏa mãn (1) biết $m$ chia hết cho $n$.

**Đáp án tham khảo.** $(m,n)\in\{(1,1);(4,2)\}$

**Ý —**
1. Vì $m$ chia hết cho $n$ và $m, n$ là các số nguyên dương, ta đặt $m=kn$ với $k$ là số nguyên dương.
2. Khi đó $mn=kn^2$ và $m^2+m+n^2=k^2n^2+kn+n^2$.
3. Điều kiện (1) tương đương với $k^2n^2+kn+n^2 \vdots kn^2$.
4. Vì $k^2n^2 \vdots kn^2$, nên điều kiện trên tương đương với $kn+n^2 \vdots kn^2$, tức $n(n+k) \vdots kn^2$.
5. Do $kn^2=n(kn)$, nên $n(n+k) \vdots kn^2 \Leftrightarrow n+k \vdots kn$.
6. Vì $n+k>0$, từ $n+k \vdots kn$ suy ra $n+k \ge kn$.
7. Suy ra $n(k-1) \le k$.
8. Xét $k=1$: điều kiện $n+k \vdots kn$ thành $n+1 \vdots n$, tức $1 \vdots n$, nên $n=1$ và $m=1$.
9. Xét $k \ge 2$: từ $n(k-1) \le k$ suy ra $n \le \frac{k}{k-1}$.
10. Với $k \ge 2$, ta có $\frac{k}{k-1}=1+\frac{1}{k-1} \le 2$, nên $n=1$ hoặc $n=2$.
11. Nếu $n=1$: điều kiện $n+k \vdots kn$ thành $1+k \vdots k$, tức $1 \vdots k$, nên $k=1$, mâu thuẫn với $k \ge 2$.
12. Nếu $n=2$: điều kiện $n+k \vdots kn$ thành $2+k \vdots 2k$. Vì $2+k>0$, suy ra $2+k \ge 2k$, tức $k \le 2$. Kết hợp $k \ge 2$ được $k=2$. Khi đó $2+k=2k=4$, nên điều kiện đúng.
13. Với $k=2, n=2$ ta có $m=kn=4$.
14. Vậy các cặp số nguyên dương $(m; n)$ thỏa mãn là $(1; 1)$ và $(4; 2)$.

Kết luận: Vậy các cặp số nguyên dương $(m; n)$ thỏa mãn là $(1; 1)$ và $(4; 2)$.

## ptnk-2025-chuyen/3c (number_theory) — best_effort

**Đề.** Cho các số nguyên dương $m,n$ thỏa mãn: $m^2+m+n^2$ chia hết cho tích $mn$ (1). Ký hiệu $d$ là ước chung lớn nhất của $m$ và $n$. Chứng minh nếu $m,n$ thỏa mãn (1) thì $m=d^2$.

**Đáp án tham khảo.** proof

**Ý —**
1. Gọi $d = \gcd(m,n)$. Viết $m = da$, $n = db$ với $a,b$ là các số nguyên dương và $(a,b)=1$.
2. Điều kiện (1) trở thành $d^2a^2 + da + d^2b^2 \vdots d^2ab$. Vì vế trái bằng $d(da^2 + a + db^2)$ và $d^2ab = d(dab)$, nên chia cho $d$ ta được $da^2 + a + db^2 \vdots dab$.
3. Đặt $S = da^2 + a + db^2$. Vì $S \vdots dab$ nên $S \vdots a$. Ta viết $S = a(da + 1) + db^2$. Do $S \vdots a$ và $a(da + 1) \vdots a$, suy ra $db^2 \vdots a$.
4. Do $(a,b)=1$ nên $(a,b^2)=1$. Từ $db^2 \vdots a$ suy ra $d \vdots a$. Vì vậy tồn tại số nguyên dương $k$ sao cho $d = ak$.
5. Thay $d=ak$ vào $S \vdots dab$: $dab = a^2kb$ và $S = a(ka^2 + 1 + kb^2)$. Vì $a(ka^2 + 1 + kb^2) \vdots a^2kb$, nên chia cho $a$ ta được $ka^2 + 1 + kb^2 \vdots akb$.
6. Từ $ka^2 + 1 + kb^2 \vdots akb$ suy ra $ka^2 + 1 + kb^2 \vdots k$. Mà $ka^2 + 1 + kb^2 = k(a^2+b^2)+1$. Vì $k(a^2+b^2) \vdots k$, nên $1 \vdots k$.
7. Vì $k$ là số nguyên dương và $1 \vdots k$, suy ra $k=1$. Do đó $d=a$.
8. Khi đó $m = da = a^2 = d^2$. Vậy $m=d^2$.

Kết luận: Vậy $m=d^2$.

## ptnk-2026-chuyen/5 (combinatorics) — best_effort

**Đề.** Câu 5. Cho bảng ô vuông kích thước $3 \times 3$ gồm 3 hàng, 3 cột và 2 đường chéo. Một số nguyên dương $n$ được gọi là số tốt nếu ta tìm được 9 số nguyên dương phân biệt và điền vào các ô của bảng, mỗi ô một số, sao cho tổng các số trên mỗi hàng, mỗi cột và mỗi đường chéo đều bằng $n$.
a) Hãy chỉ ra một cách điền các số nguyên dương từ 1 đến 9 vào các ô của bảng sao cho tổng các số trên mỗi hàng, mỗi cột và mỗi đường chéo đều bằng nhau.
b) Chứng minh nếu $n \ge 15$ và $n$ chia hết cho 3 thì $n$ là số tốt.
c) Chứng minh nếu $n$ là số tốt thì $n \ge 15$ và $n$ chia hết cho 3.

**Đáp án tham khảo.** a) ví dụ 2 7 6 / 9 5 1 / 4 3 8. b), c) (chứng minh)

**Ý a)**
1. Ta cần điền 9 số nguyên dương phân biệt vào bảng $3 \times 3$ sao cho tổng mỗi hàng, cột, đường chéo bằng nhau. Tổng của 9 số nguyên dương phân biệt nhỏ nhất là $1+2+\dots+9 = 45$. Nếu tổng mỗi hàng là $S$, thì $3S = 45 \Rightarrow S = 15$.
2. Xét bảng ma phương bậc 3. Số ở ô trung tâm phải là trung bình cộng của 9 số, tức là $5$.
3. Các cặp số đối xứng qua tâm phải có tổng bằng $2 \times 5 = 10$. Các cặp là $(1,9), (2,8), (3,7), (4,6)$.
4. Ta thử điền số $1$ vào góc. Hai số còn lại trên hàng/cột chứa $1$ phải có tổng $14$. Các cặp có tổng $14$ là $(5,9)$ (không được vì $5$ ở tâm), $(6,8)$. Vậy hàng chứa $1$ có thể là $1, 6, 8$ hoặc $1, 8, 6$.
5. Giả sử hàng trên cùng là $4, 9, 2$ (tổng $15$). Cột giữa có $9, 5, x \Rightarrow x = 1$. Hàng dưới cùng có $y, 1, z$. Cột trái có $4, u, y$. Cột phải có $2, v, z$.
6. Xét đường chéo chính: $4 + 5 + z = 15 \Rightarrow z = 6$. Xét đường chéo phụ: $2 + 5 + y = 15 \Rightarrow y = 8$.
7. Hàng dưới cùng là $8, 1, 6$. Cột trái: $4 + u + 8 = 15 \Rightarrow u = 3$. Cột phải: $2 + v + 6 = 15 \Rightarrow v = 7$.
8. Hàng giữa là $3, 5, 7$. Kiểm tra: Tổng hàng $3+5+7=15$. Tổng cột $4+3+8=15$, $9+5+1=15$, $2+7+6=15$. Tổng chéo $4+5+6=15$, $2+5+8=15$.
9. Vậy bảng điền số là:
$$
\begin{array}{|c|c|c|}
\hline
4 & 9 & 2 \\
\hline
3 & 5 & 7 \\
\hline
8 & 1 & 6 \\
\hline
\end{array}
$$

Kết luận: Một cách điền số là:
$$
\begin{array}{|c|c|c|}
\hline
4 & 9 & 2 \\
\hline
3 & 5 & 7 \\
\hline
8 & 1 & 6 \\
\hline
\end{array}
$$
Tổng mỗi hàng, cột, đường chéo đều bằng $15$.

**Ý b)**
1. Gọi $x_{ij}$ là số ở hàng $i$, cột $j$ ($i,j \in \{1,2,3\}$). Gọi $S$ là tổng mỗi hàng, cột, đường chéo. Ta có $S = n$.
Tổng 3 hàng là $3n$. Tổng 3 cột là $3n$. Tổng 2 đường chéo là $2n$.
2. Xét tổng các số ở 4 góc: $x_{11} + x_{13} + x_{31} + x_{33}$. Ta có $x_{11} + x_{13} + x_{31} + x_{33} = (x_{11} + x_{12} + x_{13}) + (x_{31} + x_{32} + x_{33}) - (x_{12} + x_{32}) = 2n - (x_{12} + x_{32})$.
Mặt khác, $x_{12} + x_{32} = (x_{12} + x_{22} + x_{32}) - x_{22} = n - x_{22}$. Vậy tổng 4 góc là $2n - (n - x_{22}) = n + x_{22}$.
3. Xét tổng 2 đường chéo: $x_{11} + x_{22} + x_{33} + x_{13} + x_{22} + x_{31} = 2n$. Suy ra $(x_{11} + x_{13} + x_{31} + x_{33}) + 2x_{22} = 2n$. Thay tổng 4 góc: $(n + x_{22}) + 2x_{22} = 2n \Rightarrow 3x_{22} = n \Rightarrow x_{22} = \frac{n}{3}$.
Vì $n \vdots 3$, nên $x_{22}$ là số nguyên. Đặt $k = \frac{n}{3}$. Ta có $n = 3k$. Vì $n \ge 15$, nên $k \ge 5$.
4. Ta xây dựng bảng với tâm là $k$. Các cặp đối xứng qua tâm có tổng $2k$. Ta chọn 4 cặp số nguyên dương phân biệt $(a_i, b_i)$ sao cho $a_i + b_i = 2k$ và các số này cùng với $k$ là phân biệt.
Chọn $a_1 = k-4, b_1 = k+4$; $a_2 = k-3, b_2 = k+3$; $a_3 = k-2, b_3 = k+2$; $a_4 = k-1, b_4 = k+1$. Vì $k \ge 5$, các số này đều là số nguyên dương và phân biệt với $k$ và với nhau.
5. Ta cần điền 4 cặp này vào 4 góc và 4 cạnh sao cho tổng mỗi hàng/cột là $3k$.
Gọi 4 góc là $A, B, C, D$ (theo thứ tự: trên-trái, trên-phải, dưới-trái, dưới-phải). Gọi 4 cạnh là $E, F, G, H$ (trên-giữa, phải-giữa, dưới-giữa, trái-giữa).
6. Ta có $A+E+B = 3k$, $B+F+C = 3k$, $C+G+D = 3k$, $D+H+A = 3k$. Và $A+C = 2k$ (đường chéo), $B+D = 2k$ (đường chéo).
7. Từ $A+C=2k$ và $B+D=2k$, ta thấy tổng 4 góc là $4k$. Nhưng ta đã chứng minh tổng 4 góc là $n+x_{22} = 3k+k=4k$. Điều này nhất quán.
8. Ta chọn cụ thể: $A = k-4, C = k+4$; $B = k-3, D = k+3$.
9. Tính $E = 3k - A - B = 3k - (k-4) - (k-3) = k+7$.
10. Tính $F = 3k - B - C = 3k - (k-3) - (k+4) = k-1$.
11. Tính $G = 3k - C - D = 3k - (k+4) - (k+3) = k-7$.
12. Tính $H = 3k - D - A = 3k - (k+3) - (k-4) = k+1$.
13. Các số trong bảng là: $k-4, k+4, k-3, k+3, k, k+7, k-1, k-7, k+1$.
14. Ta cần các số này là nguyên dương và phân biệt.
15. Số nhỏ nhất là $k-7$. Để $k-7 \ge 1$, ta cần $k \ge 8$. Nhưng đề bài chỉ cho $k \ge 5$.
16. Nếu $k=5$, số nhỏ nhất là $5-7=-2$ (không được). Vậy cách chọn trên chỉ đúng khi $k \ge 8$.
17. Xét lại. Ta cần 9 số phân biệt. Tổng là $9k$. Trung bình là $k$.
18. Ta chọn 8 số: $k-4, k-3, k-2, k-1, k+1, k+2, k+3, k+4$. Tổng là $8k$. Cộng với $k$ là $9k$. Đúng.
19. Số nhỏ nhất là $k-4$. Để $k-4 \ge 1$, ta cần $k \ge 5$. Điều này luôn đúng vì $n \ge 15 \Rightarrow k \ge 5$.
20. Vậy ta dùng 8 số $k-4, k-3, k-2, k-1, k+1, k+2, k+3, k+4$ và $k$.
21. Ta dùng cấu trúc ma phương bậc 3. Trong ma phương bậc 3, nếu ta thay mỗi số $x$ bằng $x + c$, tổng mỗi hàng tăng $3c$. Nhưng ở đây ta không cộng hằng số, ta dùng các số cụ thể.
22. Ta có thể ánh xạ các số $1..9$ sang các số $k-4, ..., k+4$ (bỏ $k$) và $k$.
23. Các số còn lại trong ma phương 1..9 là $1,2,3,4,6,7,8,9$. Chúng có tổng $40$. Tổng các số ta có là $8k$.
24. Thực ra, tập hợp $\{k-4, k-3, k-2, k-1, k, k+1, k+2, k+3, k+4\}$ chính là một cấp số cộng với công sai 1, từ $k-4$ đến $k+4$.
25. Gọi $y_i = x_i - (k-4)$. Khi đó $y_i$ chạy từ $0$ đến $8$. Nhưng ta cần số nguyên dương, nên $y_i$ chạy từ $1$ đến $9$ nếu ta dịch chuyển.
26. Đặt $z_i = x_i - (k-5)$. Khi đó $z_i$ chạy từ $1$ đến $9$.
27. Cụ thể: $x_i = z_i + k - 5$.
28. Nếu ta điền các số $z_i$ (từ 1 đến 9) vào bảng theo cách của câu a) (ma phương tổng 15), thì tổng mỗi hàng là $15$.
29. Tổng mỗi hàng của $x_i$ là $\sum (z_i + k - 5) = \sum z_i + 3(k-5) = 15 + 3k - 15 = 3k = n$.
30. Các số $x_i$ là $z_i + k - 5$. Vì $z_i$ phân biệt, nên $x_i$ phân biệt.
31. Các số $x_i$ là nguyên dương vì $z_i \ge 1 \Rightarrow x_i \ge 1 + k - 5 = k - 4$. Vì $k \ge 5$, nên $x_i \ge 1$.
32. Vậy với mọi $k \ge 5$, ta có thể điền các số $z_i + k - 5$ (với $z_i$ là các số trong ma phương câu a) vào bảng. Tổng mỗi hàng/cột/chéo là $3k = n$.
33. Do đó, $n$ là số tốt.

Kết luận: Với mọi $n \ge 15$ và $n \vdots 3$, ta luôn tìm được 9 số nguyên dương phân biệt thỏa mãn điều kiện, do đó $n$ là số tốt.

**Ý c)**
1. Giả sử $n$ là số tốt. Khi đó tồn tại 9 số nguyên dương phân biệt $x_{ij}$ điền vào bảng sao cho tổng mỗi hàng, cột, đường chéo bằng $n$.
2. Gọi $S$ là tổng của 9 số trong bảng. Ta có $S = x_{11} + \dots + x_{33}$.
3. Tổng 3 hàng là $3n$. Vậy $S = 3n$.
4. Vì 9 số là các số nguyên dương phân biệt, nên tổng nhỏ nhất của chúng là $1 + 2 + \dots + 9 = 45$.
5. Do đó $S \ge 45 \Rightarrow 3n \ge 45 \Rightarrow n \ge 15$.
6. Tiếp theo, ta chứng minh $n \vdots 3$.
7. Gọi $x_{22}$ là số ở ô trung tâm.
8. Xét tổng 2 đường chéo: $x_{11} + x_{22} + x_{33} + x_{13} + x_{22} + x_{31} = 2n$.
9. Suy ra $x_{11} + x_{13} + x_{31} + x_{33} + 2x_{22} = 2n$.
10. Xét tổng 4 góc: $x_{11} + x_{13} + x_{31} + x_{33}$.
11. Ta có $x_{11} + x_{13} + x_{31} + x_{33} = (x_{11} + x_{12} + x_{13}) + (x_{31} + x_{32} + x_{33}) - (x_{12} + x_{32}) = 2n - (x_{12} + x_{32})$.
12. Mặt khác, $x_{12} + x_{32} = (x_{12} + x_{22} + x_{32}) - x_{22} = n - x_{22}$.
13. Vậy tổng 4 góc là $2n - (n - x_{22}) = n + x_{22}$.
14. Thay vào phương trình đường chéo: $(n + x_{22}) + 2x_{22} = 2n \Rightarrow 3x_{22} = n$.
15. Vì $x_{22}$ là số nguyên, nên $n$ chia hết cho 3.
16. Vậy $n \ge 15$ và $n \vdots 3$.

Kết luận: Nếu $n$ là số tốt thì $n \ge 15$ và $n \vdots 3$.

## hcm-2025-thuong/3b (other) — best_effort

**Đề.** Biểu đồ tròn cho biết tỉ lệ về số lượng các loại bảo hiểm đã bán được trong tháng 4/2025 của một công ty: loại A 25%, loại B 15%, loại C 33%, loại D 27%. Biết rằng trong tháng này, công ty đã bán được 300 gói bảo hiểm các loại cho 300 khách hàng khác nhau. Bộ phận chăm sóc khách hàng chọn ngẫu nhiên một khách hàng đã mua bảo hiểm của công ty trong tháng 4/2025 để khảo sát. Tính xác suất của biến cố: "Khách hàng được chọn không mua loại bảo hiểm B".

**Đáp án tham khảo.** $\frac{17}{20}$

**Ý —**
1. Tổng số khách hàng đã mua bảo hiểm trong tháng 4/2025 là $300$ người.
2. Số khách hàng mua loại bảo hiểm B là $300 \cdot 15\% = 300 \cdot \dfrac{15}{100} = 45$ (khách hàng).
3. Số khách hàng không mua loại bảo hiểm B là $300 - 45 = 255$ (khách hàng).
4. Vì mỗi khách hàng được chọn có khả năng như nhau, nên xác suất để khách hàng được chọn không mua loại bảo hiểm B là $\dfrac{255}{300} = \dfrac{17}{20}$.

Kết luận: Xác suất để khách hàng được chọn không mua loại bảo hiểm B là $\dfrac{17}{20}$.

## hcm-2024-thuong/1b (algebra) — best_effort

**Đề.** Cho parabol $(P): y=-x^2$ và đường thẳng $(d): y=-3x+2$. Tìm tọa độ giao điểm của $(P)$ và $(d)$ bằng phép tính.

**Đáp án tham khảo.** $(1;-1)$ và $(2;-4)$

**Ý —**
1. Phương trình hoành độ giao điểm của $(P)$ và $(d)$ là $-x^2 = -3x + 2$.
2. Chuyển vế, ta được $x^2 - 3x + 2 = 0$.
3. Ta có $\Delta = (-3)^2 - 4 \cdot 1 \cdot 2 = 9 - 8 = 1 > 0$, nên phương trình có hai nghiệm phân biệt $x_1 = \frac{3 - 1}{2} = 1$ và $x_2 = \frac{3 + 1}{2} = 2$.
4. Với $x = 1$ thì $y = -1^2 = -1$.
5. Với $x = 2$ thì $y = -2^2 = -4$.

Kết luận: Vậy tọa độ giao điểm của $(P)$ và $(d)$ là $(1; -1)$ và $(2; -4)$.

## hcm-2023-thuong/2 (algebra) — best_effort

**Đề.** Cho phương trình $2x^2-13x-6=0$ có 2 nghiệm là $x_1,x_2$. Không giải phương trình, hãy tính giá trị của biểu thức $A=(x_1+x_2)(x_1+2x_2)-x_2^2$.

**Đáp án tham khảo.** $A=\frac{157}{4}$

**Ý —**
1. Xét phương trình $2x^2 - 13x - 6 = 0$. Ta có $a = 2$, $b = -13$, $c = -6$.
2. Tính biệt thức: $\Delta = b^2 - 4ac = (-13)^2 - 4 \cdot 2 \cdot (-6) = 169 + 48 = 217 > 0$.
3. Vì $\Delta > 0$ nên phương trình có hai nghiệm phân biệt $x_1, x_2$.
4. Theo định lí Vi-ét, ta có: $x_1 + x_2 = -\dfrac{b}{a} = \dfrac{13}{2}$ và $x_1x_2 = \dfrac{c}{a} = -3$.
5. Biến đổi biểu thức $A$: $A = (x_1 + x_2)(x_1 + 2x_2) - x_2^2 = x_1^2 + 3x_1x_2 + 2x_2^2 - x_2^2 = x_1^2 + 3x_1x_2 + x_2^2$.
6. Sử dụng hằng đẳng thức $x_1^2 + x_2^2 = (x_1 + x_2)^2 - 2x_1x_2$, ta được: $A = (x_1 + x_2)^2 - 2x_1x_2 + 3x_1x_2 = (x_1 + x_2)^2 + x_1x_2$.
7. Thay các giá trị từ hệ thức Vi-ét vào: $A = \left(\dfrac{13}{2}\right)^2 + (-3) = \dfrac{169}{4} - \dfrac{12}{4} = \dfrac{157}{4}$.
8. Vậy giá trị của biểu thức là $A = \dfrac{157}{4}$.

Kết luận: Vậy giá trị của biểu thức là $A = \dfrac{157}{4}$.

## angiang-2023-chuyen/3 (algebra) — best_effort

**Đề.** Phương trình $x^2+ax+b=0$ (với $a;b$ là các số nguyên) có một nghiệm là $5+\sqrt{21}$. Tính nghiệm còn lại.

**Đáp án tham khảo.** $5-\sqrt{21}$

**Ý —**
1. Gọi hai nghiệm của phương trình $x^2+ax+b=0$ là $x_1$ và $x_2$.
2. Theo đề bài, một nghiệm là $x_1 = 5+\sqrt{21}$.
3. Vì $a, b$ là các số nguyên nên phương trình có hệ số nguyên. Khi đó, nếu phương trình có một nghiệm là $m+\sqrt{n}$ (với $m, n$ là các số nguyên, $n$ không phải là số chính phương) thì nghiệm còn lại phải là $m-\sqrt{n}$ để tổng hai nghiệm $x_1+x_2 = -a$ là một số nguyên.
4. Áp dụng vào bài toán, với $x_1 = 5+\sqrt{21}$, ta có $m=5$ và $n=21$. Vì $21$ không phải là số chính phương nên nghiệm còn lại là $x_2 = 5-\sqrt{21}$.
5. Kiểm tra: $x_1+x_2 = (5+\sqrt{21})+(5-\sqrt{21}) = 10$, là một số nguyên, thỏa mãn điều kiện $-a=10 \Rightarrow a=-10 \in \mathbb{Z}$.
6. Vậy nghiệm còn lại của phương trình là $5-\sqrt{21}$.

Kết luận: Nghiệm còn lại của phương trình là $5-\sqrt{21}$.

## ptnk-2026-chuyen/3 (number_theory) — best_effort

**Đề.** Câu 3. Với mỗi số nguyên dương $n$, đặt $f(n)=(n+4)^{4}-n^{4}$.
a) Chứng minh $f(n)$ chia hết cho $16$ với mọi $n$.
b) Tìm $n$ để $f(n)$ chia hết cho $3$.
c) Tìm $n$ để $f(n)$ chia hết cho $24^{2}$.

**Đáp án tham khảo.** a) (chứng minh) b) n chia 3 dư 1 (n = 3k + 1). c) n chia 18 dư 16 (n = 18k + 16).

**Ý a)**
1. Mở rộng biểu thức $f(n)$ theo hằng đẳng thức $(a+b)^4 = a^4 + 4a^3b + 6a^2b^2 + 4ab^3 + b^4$ với $a=n, b=4$:
$$f(n) = (n+4)^4 - n^4 = 4n^3 \cdot 4 + 6n^2 \cdot 4^2 + 4n \cdot 4^3 + 4^4$$
$$f(n) = 16n^3 + 96n^2 + 256n + 256$$
2. Ta thấy mỗi số hạng trong biểu thức trên đều chia hết cho $16$:
$16n^3 = 16 \cdot n^3 \vdots 16$.
$96n^2 = 16 \cdot 6n^2 \vdots 16$.
$256n = 16 \cdot 16n \vdots 16$.
$256 = 16 \cdot 16 \vdots 16$.
3. Theo tính chất chia hết của tổng, tổng của các số chia hết cho $16$ cũng chia hết cho $16$.
Vậy $f(n) \vdots 16$ với mọi $n \in \mathbb{N}^*$.

Kết luận: Vậy $f(n)$ chia hết cho $16$ với mọi số nguyên dương $n$.

**Ý b)**
1. Từ câu a), ta có $f(n) = 16n^3 + 96n^2 + 256n + 256$.
Xét tính chia hết của $f(n)$ cho $3$.
Ta có $16 = 3 \cdot 5 + 1 \Rightarrow 16 \equiv 1 \pmod 3$.
$96 = 3 \cdot 32 \Rightarrow 96 \equiv 0 \pmod 3$.
$256 = 3 \cdot 85 + 1 \Rightarrow 256 \equiv 1 \pmod 3$.
Do đó, $f(n) \equiv 1 \cdot n^3 + 0 \cdot n^2 + 1 \cdot n + 1 \pmod 3$.
$$f(n) \equiv n^3 + n + 1 \pmod 3$$
2. Ta xét ba trường hợp theo số dư của $n$ khi chia cho $3$:

TH1: $n \equiv 0 \pmod 3$. Khi đó $n^3 + n + 1 \equiv 0^3 + 0 + 1 = 1 \not\equiv 0 \pmod 3$. (Loại)

TH2: $n \equiv 1 \pmod 3$. Khi đó $n^3 + n + 1 \equiv 1^3 + 1 + 1 = 3 \equiv 0 \pmod 3$. (Nhận)

TH3: $n \equiv 2 \pmod 3$. Khi đó $n^3 + n + 1 \equiv 2^3 + 2 + 1 = 8 + 2 + 1 = 11 \equiv 2 \not\equiv 0 \pmod 3$. (Loại)
3. Từ các trường hợp trên, $f(n) \vdots 3$ khi và chỉ khi $n \equiv 1 \pmod 3$.
Vậy $n$ có dạng $3k + 1$ với $k \in \mathbb{N}$.

Kết luận: Vậy $f(n)$ chia hết cho $3$ khi và chỉ khi $n \equiv 1 \pmod 3$ (hay $n = 3k + 1$ với $k \in \mathbb{N}$).

**Ý c)**
1. Ta cần $f(n) \vdots 24^2 = 576$. Vì $576 = 64 \cdot 9$ và $(64, 9) = 1$, nên $f(n) \vdots 576 \Leftrightarrow \begin{cases} f(n) \vdots 64 \\ f(n) \vdots 9 \end{cases}$.
2. Xét điều kiện $f(n) \vdots 9$.
Ta có $f(n) = 16n^3 + 96n^2 + 256n + 256$.
$16 \equiv 7 \equiv -2 \pmod 9$.
$96 = 9 \cdot 10 + 6 \equiv 6 \equiv -3 \pmod 9$.
$256 = 9 \cdot 28 + 4 \equiv 4 \pmod 9$.
$$f(n) \equiv -2n^3 - 3n^2 + 4n + 4 \pmod 9$$
Ta xét $n \pmod 9$:
- Nếu $n \equiv 0$: $f(n) \equiv 4 \not\equiv 0$.
- Nếu $n \equiv 1$: $f(n) \equiv -2 - 3 + 4 + 4 = 3 \not\equiv 0$.
- Nếu $n \equiv 2$: $f(n) \equiv -2(8) - 3(4) + 4(2) + 4 = -16 - 12 + 8 + 4 = -16 \equiv 2 \not\equiv 0$.
- Nếu $n \equiv 3$: $f(n) \equiv -2(27) - 3(9) + 4(3) + 4 = -54 - 27 + 12 + 4 = -65 \equiv 1 \not\equiv 0$.
- Nếu $n \equiv 4$: $f(n) \equiv -2(64) - 3(16) + 4(4) + 4 = -128 - 48 + 16 + 4 = -156$. Vì $-156 = 9 \cdot (-18) + 6$, nên $-156 \equiv 6 \not\equiv 0 \pmod 9$.
- Nếu $n \equiv 5$: $f(n) \equiv -2(125) - 3(25) + 4(5) + 4 = -250 - 75 + 20 + 4 = -301$. Vì $-301 = 9 \cdot (-34) + 5$, nên $-301 \equiv 5 \not\equiv 0 \pmod 9$.
- Nếu $n \equiv 6$: $f(n) \equiv -2(216) - 3(36) + 4(6) + 4 = -432 - 108 + 24 + 4 = -512$. Vì $-512 = 9 \cdot (-57) + 1$, nên $-512 \equiv 1 \not\equiv 0 \pmod 9$.
- Nếu $n \equiv 7$: $f(n) \equiv -2(343) - 3(49) + 4(7) + 4 = -686 - 147 + 28 + 4 = -801$. Vì $-801 = 9 \cdot (-89)$, nên $-801 \equiv 0 \pmod 9$.
- Nếu $n \equiv 8$: $f(n) \equiv -2(512) - 3(64) + 4(8) + 4 = -1024 - 192 + 32 + 4 = -1180$. Vì $-1180 = 9 \cdot (-132) + 8$, nên $-1180 \equiv 8 \not\equiv 0 \pmod 9$.
Vậy $f(n) \vdots 9 \Leftrightarrow n \equiv 7 \pmod 9$.
3. Xét điều kiện $f(n) \vdots 64$.
Ta có $f(n) = 16n^3 + 96n^2 + 256n + 256 = 16(n^3 + 6n^2 + 16n + 16)$.
Để $f(n) \vdots 64$, cần $16(n^3 + 6n^2 + 16n + 16) \vdots 64 \Leftrightarrow n^3 + 6n^2 + 16n + 16 \vdots 4$.
Ta xét $n \pmod 4$:
- Nếu $n \equiv 0$: $0 + 0 + 0 + 16 \equiv 0 \pmod 4$.
- Nếu $n \equiv 1$: $1 + 6 + 16 + 16 = 39 \equiv 3 \not\equiv 0 \pmod 4$.
- Nếu $n \equiv 2$: $8 + 6(4) + 16(2) + 16 = 8 + 24 + 32 + 16 = 80 \equiv 0 \pmod 4$.
- Nếu $n \equiv 3$: $27 + 6(9) + 16(3) + 16 = 27 + 54 + 48 + 16 = 145 \equiv 1 \not\equiv 0 \pmod 4$.
Vậy $f(n) \vdots 64 \Leftrightarrow n \equiv 0 \pmod 4$ hoặc $n \equiv 2 \pmod 4$ (tức $n$ chẵn).
4. Kết hợp hai điều kiện:
1. $n \equiv 7 \pmod 9$.
2. $n$ chẵn.

Từ $n \equiv 7 \pmod 9$, ta có $n = 9k + 7$ với $k \in \mathbb{N}$.
Để $n$ chẵn, ta cần $9k + 7$ chẵn.
Vì $7$ là số lẻ, nên $9k$ phải là số lẻ, suy ra $k$ là số lẻ.
Đặt $k = 2m + 1$ với $m \in \mathbb{N}$.
Khi đó $n = 9(2m + 1) + 7 = 18m + 9 + 7 = 18m + 16$.
Vậy $n$ có dạng $18m + 16$ với $m \in \mathbb{N}$.

Kết luận: Vậy $f(n)$ chia hết cho $24^2$ khi và chỉ khi $n \equiv 16 \pmod{18}$ (hay $n = 18k + 16$ với $k \in \mathbb{N}$).

## phuyen-2023-chuyen/2a (algebra) — verified

**Đề.** Giải phương trình $(x-\sqrt3)^3+(x+\sqrt5)^3+(\sqrt3-\sqrt5-2x)^3=0$.

**Đáp án tham khảo.** $S=\{\frac{\sqrt3-\sqrt5}{2};\sqrt3;-\sqrt5\}$

**Ý —**
1. Đặt $a = x - \sqrt{3}$, $b = x + \sqrt{5}$, $c = \sqrt{3} - \sqrt{5} - 2x$. Khi đó phương trình đã cho trở thành $a^3 + b^3 + c^3 = 0$.
2. Ta có $a + b + c = (x - \sqrt{3}) + (x + \sqrt{5}) + (\sqrt{3} - \sqrt{5} - 2x) = 0$.
3. Sử dụng hằng đẳng thức $a^3 + b^3 + c^3 - 3abc = (a+b+c)(a^2+b^2+c^2-ab-bc-ca)$, ta có $a^3 + b^3 + c^3 = 3abc + (a+b+c)(a^2+b^2+c^2-ab-bc-ca)$.
4. Vì $a + b + c = 0$ nên $a^3 + b^3 + c^3 = 3abc$.
5. Phương trình $a^3 + b^3 + c^3 = 0$ tương đương với $3abc = 0$, hay $abc = 0$.
6. Do đó, ít nhất một trong các số $a, b, c$ bằng $0$. Ta xét ba trường hợp:
7. Trường hợp 1: $a = 0 \Leftrightarrow x - \sqrt{3} = 0 \Leftrightarrow x = \sqrt{3}$.
8. Trường hợp 2: $b = 0 \Leftrightarrow x + \sqrt{5} = 0 \Leftrightarrow x = -\sqrt{5}$.
9. Trường hợp 3: $c = 0 \Leftrightarrow \sqrt{3} - \sqrt{5} - 2x = 0 \Leftrightarrow 2x = \sqrt{3} - \sqrt{5} \Leftrightarrow x = \frac{\sqrt{3} - \sqrt{5}}{2}$.
10. Vậy phương trình có ba nghiệm là $x = \sqrt{3}$, $x = -\sqrt{5}$ và $x = \frac{\sqrt{3} - \sqrt{5}}{2}$.

Kết luận: Vậy tập nghiệm của phương trình là $S = \left\{\sqrt{3}; -\sqrt{5}; \frac{\sqrt{3} - \sqrt{5}}{2}\right\}$.

## phuyen-2023-chuyen/2b (algebra) — verified

**Đề.** Giải hệ phương trình $\begin{cases}(xy)^3+3xy^3+2=6y^2\\3xy^3=y^2+2\end{cases}$.

**Đáp án tham khảo.** $(x;y)\in\{(1;1);(-1;-1)\}$

**Ý —**
1. Từ phương trình thứ hai $3xy^3 = y^2 + 2$, nếu $y = 0$ thì $0 = 2$ (vô lý), nên $y \neq 0$. Do đó $x = \frac{y^2 + 2}{3y^3}$.
2. Đặt $t = y^2$. Vì $y \neq 0$ nên $t > 0$. Khi đó $xy = \frac{y^2+2}{3y^2} = \frac{t+2}{3t}$ và $3xy^3 = y^2 + 2 = t + 2$.
3. Thay vào phương trình thứ nhất $(xy)^3 + 3xy^3 + 2 = 6y^2$, ta được $\left(\frac{t+2}{3t}\right)^3 + (t+2) + 2 = 6t$.
4. Rút gọn: $\frac{(t+2)^3}{27t^3} + t + 4 = 6t \Leftrightarrow \frac{(t+2)^3}{27t^3} = 5t - 4$.
5. Vì vế trái $\frac{(t+2)^3}{27t^3} > 0$ với mọi $t > 0$, nên vế phải phải dương: $5t - 4 > 0 \Leftrightarrow t > \frac{4}{5}$.
6. Nhân hai vế với $27t^3$ (luôn dương với $t > 0$): $(t+2)^3 = 27t^3(5t - 4)$.
7. Khai triển hai vế: $t^3 + 6t^2 + 12t + 8 = 135t^4 - 108t^3$.
8. Chuyển vế về một vế: $135t^4 - 109t^3 - 6t^2 - 12t - 8 = 0$.
9. Phân tích đa thức thành nhân tử: $135t^4 - 109t^3 - 6t^2 - 12t - 8 = (t-1)(135t^3 + 26t^2 + 20t + 8)$.
10. Vì $t > 0$ nên $135t^3 + 26t^2 + 20t + 8 > 0$. Do đó phương trình có nghiệm duy nhất $t = 1$.
11. Kiểm tra điều kiện: $t = 1 > \frac{4}{5}$ (thỏa mãn).
12. Từ $t = y^2 = 1$ ta có $y = 1$ hoặc $y = -1$.
13. Thay vào $x = \frac{y^2 + 2}{3y^3}$: nếu $y = 1$ thì $x = 1$; nếu $y = -1$ thì $x = -1$.
14. Các phép biến đổi trên là tương đương (khi $y \neq 0$ và $t > 4/5$), nên hệ có hai nghiệm $(x; y) = (1; 1)$ và $(-1; -1)$.

Kết luận: Vậy hệ phương trình có hai nghiệm $(x; y) = (1; 1)$ và $(-1; -1)$.

## dongnai-2024-chuyen/2.2 (algebra) — best_effort

**Đề.** Giải hệ phương trình $\begin{cases}x^2-2xy+6x-12y=0\\(x-y+5)^4+(y+5)^2=2\end{cases}$.

**Đáp án tham khảo.** $(x;y)\in\{(-12;-6);(-8;-4)\}$

**Ý —**
1. Phương trình thứ nhất: $x^2-2xy+6x-12y = x(x-2y)+6(x-2y) = (x+6)(x-2y)=0$. Do đó $x=-6$ hoặc $x=2y$.
2. Trường hợp 1: $x=-6$. Phương trình thứ hai trở thành $(y+1)^4+(y+5)^2=2$. Đặt $t=y+3$, ta có $(t-2)^4+(t+2)^2=2$. Vì hai số hạng không âm nên $(t+2)^2 \le 2$, suy ra $t+2 \le \sqrt2$. Do đó $t-2 \le -4+\sqrt2 < -2$ (vì $\sqrt2<2$), nên $(t-2)^4 > 16$. Nhưng từ phương trình lại có $(t-2)^4 \le 2$, mâu thuẫn. Vậy trường hợp này vô nghiệm.
3. Trường hợp 2: $x=2y$. Phương trình thứ hai trở thành $(y+5)^4+(y+5)^2=2$. Đặt $t=y+5$, ta có $t^4+t^2=2$. Đặt $u=t^2$ ($u\ge 0$), phương trình trở thành $u^2+u-2=0 \Leftrightarrow (u+2)(u-1)=0$. Vì $u\ge0$ nên $u=1$ (loại $u=-2$). Suy ra $t^2=1 \Leftrightarrow t=1$ hoặc $t=-1$.
4. Với $t=1$ thì $y+5=1 \Rightarrow y=-4$, $x=2y=-8$. Với $t=-1$ thì $y+5=-1 \Rightarrow y=-6$, $x=2y=-12$. Do các biến đổi ở trường hợp 2 đều tương đương, hai cặp này là nghiệm của hệ.

Kết luận: Vậy hệ phương trình có hai nghiệm $(x; y) = (-8; -4)$ và $(x; y) = (-12; -6)$. Tập nghiệm là $S = \{(-8; -4); (-12; -6)\}$.

## thainguyen-2022-chuyen/2 (algebra) — best_effort

**Đề.** Tìm tất cả các giá trị nguyên dương của tham số $m$ để phương trình $x^2-(m+3)x+m+1=0$ có hai nghiệm $x_1,x_2$ phân biệt, khác không thoả mãn giá trị của biểu thức $A=\left(\frac{x_1}{x_2}\right)^2+\left(\frac{x_2}{x_1}\right)^2$ là một số nguyên.

**Đáp án tham khảo.** $m\in\{1;3\}$

**Ý —**
1. Gọi $x_1, x_2$ là hai nghiệm của phương trình $x^2-(m+3)x+m+1=0$.
2. Điều kiện để phương trình có hai nghiệm phân biệt khác không là:\n$\begin{cases} \Delta > 0 \\\frac{c}{a} \neq 0 \end{cases}$
3. Tính biệt thức: $\Delta = (m+3)^2 - 4(m+1) = m^2 + 6m + 9 - 4m - 4 = m^2 + 2m + 5 = (m+1)^2 + 4$.
4. Vì $m$ là số nguyên dương ($m \ge 1$) nên $(m+1)^2 + 4 > 0$ luôn đúng. Vậy điều kiện $\Delta > 0$ luôn thỏa mãn.
5. Điều kiện $x_1, x_2 \neq 0$ tương đương $x_1x_2 \neq 0$. Theo Vi-ét, $x_1x_2 = m+1$. Vì $m \ge 1$ nên $m+1 \ge 2 \neq 0$. Vậy điều kiện này luôn thỏa mãn.
6. Theo định lí Vi-ét, ta có:\n$\begin{cases} x_1 + x_2 = m+3 \\\ x_1 x_2 = m+1 \end{cases}$
7. Biến đổi biểu thức $A$:\n$A = \left(\frac{x_1}{x_2}\right)^2 + \left(\frac{x_2}{x_1}\right)^2 = \frac{x_1^4 + x_2^4}{x_1^2 x_2^2}$
8. Đặt $t = \frac{x_1}{x_2} + \frac{x_2}{x_1} = \frac{x_1^2 + x_2^2}{x_1 x_2}$. Khi đó $A = \left(\frac{x_1}{x_2} + \frac{x_2}{x_1}\right)^2 - 2 = t^2 - 2$.
9. Tính $t$ theo $m$:\n$x_1^2 + x_2^2 = (x_1+x_2)^2 - 2x_1x_2 = (m+3)^2 - 2(m+1) = m^2 + 6m + 9 - 2m - 2 = m^2 + 4m + 7$.
10. Vậy $t = \frac{m^2 + 4m + 7}{m+1}$.
11. Thực hiện phép chia đa thức $m^2 + 4m + 7$ cho $m+1$:\n$m^2 + 4m + 7 = (m+1)(m+3) + 4$.
12. Suy ra $t = m + 3 + \frac{4}{m+1}$.
13. Vì $m$ là số nguyên nên $t$ là số hữu tỉ. Để $A = t^2 - 2$ là số nguyên, ta cần $t^2$ là số nguyên. Vì $t \in \mathbb{Q}$ và $t^2 \in \mathbb{Z}$, nên $t$ phải là số nguyên.
14. Để $t$ là số nguyên, ta cần $\frac{4}{m+1}$ là số nguyên, tức là $m+1$ là ước dương của $4$.
15. Các ước dương của $4$ là $1, 2, 4$. Ta xét các trường hợp:\n- Nếu $m+1 = 1 \Rightarrow m = 0$ (loại vì $m$ nguyên dương).\n- Nếu $m+1 = 2 \Rightarrow m = 1$ (thỏa mãn).\n- Nếu $m+1 = 4 \Rightarrow m = 3$ (thỏa mãn).
16. Với $m=1$: $t = 1+3+\frac{4}{2} = 6$, $A = 6^2 - 2 = 34$ (nguyên).\nVới $m=3$: $t = 3+3+\frac{4}{4} = 7$, $A = 7^2 - 2 = 47$ (nguyên).

Kết luận: Vậy các giá trị nguyên dương của $m$ thỏa mãn là $m = 1$ và $m = 3$.

