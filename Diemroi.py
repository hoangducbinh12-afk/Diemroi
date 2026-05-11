import streamlit as st
import easyocr
import pandas as pd
import json
import numpy as np
from PIL import Image

# --- HẰNG SỐ HIỆU QUY ƯỚC ---
HIEU_CHART = {0: [0,11,22,33,44,55,66,77,88,99], 1: [9,10,21,32,43,54,65,76,87,98],
              2: [8,19,20,31,42,53,64,75,86,97], 3: [7,18,29,30,41,52,63,74,85,96],
              4: [6,17,28,39,40,51,62,73,84,95], 5: [5,16,27,38,49,50,61,72,83,94],
              6: [4,15,26,37,48,59,60,71,82,93], 7: [3,14,25,36,47,58,69,70,81,92],
              8: [2,13,24,35,46,57,68,79,80,91], 9: [1,12,23,34,45,56,67,78,89,90]}

st.set_page_config(page_title="App Thống Kê Rơi - Tuấn Phong", layout="wide")

# --- KHỞI TẠO BỘ NHỚ ---
if 'db' not in st.session_state:
    st.session_state.db = {"bang_b_points": [], "current_raw": [], "history": []}

# Nút RESET ALL
if st.sidebar.button("❌ RESET ALL", use_container_width=True):
    st.session_state.db = {"bang_b_points": [], "current_raw": [], "history": []}
    st.rerun()

@st.cache_resource
def load_ocr():
    return easyocr.Reader(['en'])

def analyze_gdb_result(num):
    s = f"{num:02d}"
    x, y = int(s[0]), int(s[1])
    h_val = next((h for h, nums in HIEU_CHART.items() if num in nums), 0)
    return {"dau": x, "duoi": y, "tong": (x + y) % 10, "hieu": h_val, "cham": [x, y]}

# --- SIDEBAR ---
with st.sidebar:
    st.header("⚙️ Cấu hình App Rơi")
    uploaded_file = st.file_uploader("1. Tải ảnh kết quả", type=["png", "jpg", "jpeg"])
    uploaded_json = st.file_uploader("📂 Nạp dữ liệu cũ", type=["json"])
    if uploaded_json:
        st.session_state.db = json.load(uploaded_json)
    
    run_btn = st.button("🔥 CẬP NHẬT TỔNG LỰC", use_container_width=True)

# --- XỬ LÝ LOGIC ---
if uploaded_file and run_btn:
    reader = load_ocr()
    image = Image.open(uploaded_file)
    results = reader.readtext(np.array(image))
    results.sort(key=lambda x: x[0][0][1]) # Đọc từ trên xuống
    
    all_digits_list, detected_gdb = [], None
    for (bbox, text, prob) in results:
        clean_text = "".join([d for d in text if d.isdigit()])
        if clean_text:
            if detected_gdb is None and len(clean_text) in [5, 6]:
                detected_gdb = int(clean_text[-2:])
            for digit in clean_text: all_digits_list.append(int(digit))

    if detected_gdb is not None:
        raw = all_digits_list
        target = analyze_gdb_result(detected_gdb)
        
        # 1. Tính Rank (Vị trí) dựa trên Bảng C "Đếm 0" cũ trước khi cập nhật điểm mới
        rank_val, loai_val = "N/A", "N/A"
        if st.session_state.db["current_raw"] and st.session_state.db["bang_b_points"]:
            old_raw, old_pts = st.session_state.db["current_raw"], st.session_state.db["bang_b_points"]
            df_temp = pd.DataFrame([{"S": old_raw[i], **old_pts[i]} for i in range(len(old_raw))])
            
            # Logic Bảng C mới: Đếm ô = 0
            list_c_temp = []
            for i in range(10):
                m = df_temp[df_temp["S"] == i]
                list_c_temp.append({
                    "S": i, 
                    "c_dau": (m["dau"] == 0).sum(), "c_duoi": (m["duoi"] == 0).sum(),
                    "c_tong": (m["tong"] == 0).sum(), "c_hieu": (m["hieu"] == 0).sum(), "c_cham": (m["cham"] == 0).sum()
                })
            df_c_temp = pd.DataFrame(list_c_temp)
            
            dan_scores = []
            for i in range(100):
                t = analyze_gdb_result(i)
                score = df_c_temp.iloc[t["dau"]]["c_dau"] + df_c_temp.iloc[t["duoi"]]["c_duoi"] + \
                        df_c_temp.iloc[t["tong"]]["c_tong"] + df_c_temp.iloc[t["hieu"]]["c_hieu"]
                score += (df_c_temp.iloc[t["dau"]]["c_cham"] * 2) if t["dau"]==t["duoi"] else \
                         (df_c_temp.iloc[t["dau"]]["c_cham"] + df_c_temp.iloc[t["duoi"]]["c_cham"])
                dan_scores.append({"SO": f"{i:02d}", "DIEM": score})
            
            # Sắp xếp thấp lên cao để lấy Rank
            df_rank = pd.DataFrame(dan_scores).sort_values("DIEM", ascending=True).reset_index(drop=True)
            rank_found = df_rank[df_rank["SO"] == f"{detected_gdb:02d}"].index
            if len(rank_found) > 0:
                rank_val = int(rank_found[0]) + 1
                loai_val = "A" if rank_val <= 70 else "T"

        # 2. Cập nhật điểm cho Bảng B (Cuốn chiếu)
        if not st.session_state.db["current_raw"]:
            st.session_state.db["bang_b_points"] = [{"dau":1,"duoi":1,"tong":1,"hieu":1,"cham":1} for _ in range(len(raw))]
        else:
            points, old_raw = st.session_state.db["bang_b_points"], st.session_state.db["current_raw"]
            for i in range(min(len(old_raw), len(points))):
                val, p = old_raw[i], points[i]
                p["dau"] = 0 if val == target["dau"] else p["dau"] + 1
                p["duoi"] = 0 if val == target["duoi"] else p["duoi"] + 1
                p["tong"] = 0 if val == target["tong"] else p["tong"] + 1
                p["hieu"] = 0 if val == target["hieu"] else p["hieu"] + 1
                p["cham"] = 0 if val in target["cham"] else p["cham"] + 1

        # 3. Lưu lịch sử
        st.session_state.db["history"].insert(0, {"Kỳ": len(st.session_state.db["history"]) + 1, "Số về": f"{detected_gdb:02d}", "Vị trí": rank_val, "Loại": loai_val})
        st.session_state.db["current_raw"] = raw
        st.success(f"Đã cập nhật GĐB: {detected_gdb:02d}")
    else:
        st.error("Không nhận diện được GĐB trên ảnh!")

# --- HIỂN THỊ KẾT QUẢ ---
if st.session_state.db["current_raw"] and st.session_state.db["bang_b_points"]:
    raw, pts = st.session_state.db["current_raw"], st.session_state.db["bang_b_points"]
    df_b = pd.DataFrame([{"SO VE": raw[i], **pts[i]} for i in range(len(raw))])
    
    # BẢNG C MỚI: Đếm số lượng ô điểm = 0
    list_c = []
    for i in range(10):
        m = df_b[df_b["SO VE"] == i]
        list_c.append({
            "SO": i,
            "C DAU": (m["dau"] == 0).sum(), "C DUOI": (m["duoi"] == 0).sum(),
            "C TONG": (m["tong"] == 0).sum(), "C HIEU": (m["hieu"] == 0).sum(), "C CHAM": (m["cham"] == 0).sum()
        })
    df_c = pd.DataFrame(list_c)

    # BẢNG D & DÀN (Sắp xếp: THẤP -> CAO)
    dan_final = []
    for i in range(100):
        t = analyze_gdb_result(i)
        score = df_c.iloc[t["dau"]]["C DAU"] + df_c.iloc[t["duoi"]]["C DUOI"] + df_c.iloc[t["tong"]]["C TONG"] + df_c.iloc[t["hieu"]]["C HIEU"]
        score += (df_c.iloc[t["dau"]]["C CHAM"] * 2) if t["dau"]==t["duoi"] else (df_c.iloc[t["dau"]]["C CHAM"] + df_c.iloc[t["duoi"]]["C CHAM"])
        dan_final.append({"SO": f"{i:02d}", "DIEM": int(score)})
    
    df_dan = pd.DataFrame(dan_final).sort_values("DIEM", ascending=True)

    # UI DÀN SỐ
    st.write("### 🎯 DÀN SỐ (ƯU TIÊN ĐIỂM THẤP)")
    c1, c2 = st.columns(2)
    with c1:
        n1 = st.number_input("Số quân Dàn 1:", 1, 100, 49)
        st.text_area("Dàn 1 (Copy):", value=" ".join(df_dan.head(n1)["SO"].tolist()), height=150)
    with c2:
        n2 = st.number_input("Số quân Dàn 2:", 1, 100, 100)
        st.text_area("Dàn 2 (Toàn bộ):", value=" ".join(df_dan.head(n2)["SO"].tolist()), height=150)

    # TABS CHI TIẾT
    t_hist, t_c, t_b, t_a = st.tabs(["🕒 Lịch sử", "🗂️ Bảng C & D", "🎲 Bảng B (Điểm)", "📊 Bảng A (Cơ sở)"])
    
    with t_hist:
        st.subheader("Lịch sử thống kê (Loại A: Vị trí 1-70)")
        st.table(pd.DataFrame(st.session_state.db["history"]))
    
    with t_c:
        st.subheader("Bảng C: Đếm số vị trí 0 điểm (vừa nổ)")
        st.table(df_c)
        st.subheader("Bảng D: Ma trận điểm 100 số (Thấp -> Cao)")
        st.dataframe(df_dan.set_index("SO").T, use_container_width=True)

    with t_b:
        st.dataframe(df_b.rename(columns={"dau":"DIEM DAU","duoi":"DIEM DUOI","tong":"DIEM TONG","hieu":"DIEM HIEU","cham":"DIEM CHAM"}), use_container_width=True)

    with t_a:
        with st.expander("Nhấn để xem 107 vị trí gốc"):
            st.dataframe(pd.DataFrame([{"VT": i+1, "Số": raw[i]} for i in range(len(raw))]), use_container_width=True)

    st.sidebar.download_button("💾 SAO LƯU", json.dumps(st.session_state.db), "loto_roi_data.json")
else:
    st.info("Chào bạn! Hãy nạp ảnh kết quả đầu tiên để bắt đầu hành trình săn số rơi.")