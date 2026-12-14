import os
import re
import time
import json
import smtplib
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from webdriver_manager.chrome import ChromeDriverManager

# ==============================================================================
# 1. CẤU HÌNH BIẾN MÔI TRƯỜNG & BỘ TỪ KHÓA LỌC CHÍNH XÁC TBYT / PACS
# ==============================================================================
RAW_GEMINI_KEYS = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_API_KEYS = [k.strip() for k in RAW_GEMINI_KEYS.split(",") if k.strip()]
current_key_index = 0

SENDER_EMAIL = os.environ.get("SENDER_EMAIL", "").strip()
SENDER_PASSWORD = os.environ.get("SENDER_PASSWORD", "").strip()
RECEIVER_EMAIL = os.environ.get("RECEIVER_EMAIL", "").strip() or SENDER_EMAIL

LAST_RUN_ENV = os.environ.get("LAST_RUN_TIMESTAMP", "").strip()
EVENT_NAME_ENV = os.environ.get("GITHUB_EVENT_NAME", "").strip()

# Nhóm 1: Từ khóa thiết bị y tế & giải pháp PACS đặc thù (khớp trực tiếp)
SPECIFIC_DEVICE_KEYWORDS = [
    # Nội soi - Phẫu thuật - Laser
    "nội soi", "ống soi", "optic nội soi", "dụng cụ nội soi", "ercp",
    "robot phẫu thuật", "tán sỏi laser", "máy tán sỏi", "dao mổ",
    "bộ xử lý hình ảnh",
    # Phòng mổ - Gây mê - Hồi sức - Giường
    "bàn mổ", "đèn mổ", "thiết bị phòng mổ", "máy gây mê",
    "monitor theo dõi bệnh nhân", "máy theo dõi bệnh nhân",
    "bơm tiêm điện", "máy truyền dịch",
    "giường icu", "giường cấp cứu", "giường đa năng", "giường bệnh",
    "hồi sức cấp cứu", "hồi sức sơ sinh", "máy thở", "máy phá rung tim",
    # Khí y tế - Vận chuyển - Tiệt trùng
    "hệ thống khí y tế", "bồn oxy lỏng", "oxy trung tâm", "vận chuyển mẫu",
    "máy hấp tiệt trùng", "nhiệt độ thấp", "máy hấp ướt", "nồi hấp",
    # Sản khoa - Chẩn đoán hình ảnh - PACS - Chuyên khoa
    "bàn khám sản", "monitor sản khoa", "c-arm", "c arm", "x-quang",
    "máy siêu âm", "siêu âm màu", "siêu âm chẩn đoán", "đầu dò",
    "thận nhân tạo", "máy chạy thận", "hdf online",
    "pacs", "ris/pacs", "ris - pacs", "lưu trữ và truyền tải hình ảnh",
    # Gói mua sắm / sửa chữa thiết bị y tế tổng thể
    "thiết bị y tế chuyên môn", "thiết bị y tế chuyên dùng",
    "thiết bị y tế cấp thiết", "mua sắm thiết bị chuyên môn",
    "mua sắm thiết bị y tế", "mua thiết bị y tế",
    "cung cấp, lắp đặt thiết bị y tế", "cung cấp lắp đặt thiết bị y tế",
    "trang thiết bị y tế", "sửa chữa thiết bị y tế", "sửa chữa máy"
]

# Từ khóa loại trừ các dự án ngoài ngành y tế, dịch vụ thuê/khám sức khỏe, duy tu nhỏ
EXCLUDE_NON_MEDICAL_PATTERNS = [
    "thẩm định giá đất", "thi hành bản án", "tuần tra, kiểm tra rừng",
    "dây chuyền kiểm định phương tiện", "cầu đi bộ", "tái định cư",
    "công viên", "nhà văn hóa", "trường tiểu học", "trường thcs", "trường thpt",
    "cao đẳng kỹ thuật", "trụ sở văn phòng", "hệ thống chiếu sáng",
    "mở rộng, nâng cấp tuyến đường", "kiểm định máy x-quang",
    "kiểm xạ an toàn", "liều kế cá nhân", "khám sức khỏe",
    "dịch vụ chụp x-quang", "xe lưu động", "ốp gạch", "sơn tường",
    "chống thấm", "lợp mái", "vệ sinh công nghiệp", "giặt là", "cây xanh"
]

# Cụm từ nhận diện gói VẬT TƯ TIÊU HAO thuần túy (không phải thiết bị y tế)
CONSUMABLE_MEDICAL_TERMS = [
    "phim x-quang", "phim chụp", "bơm, kim tiêm", "bơm kim tiêm",
    "dây truyền", "găng tay", "bông, dung dịch", "băng, gạc",
    "vật tư tiêu hao", "hóa chất xét nghiệm", "sinh phẩm",
    "vật tư y tế sử dụng trong", "vật tư dùng trong"
]

# Cụm từ nhận diện gói THUÊ PACS / THUÊ THIẾT BỊ / THUÊ PHẦN MỀM (loại trừ tuyệt đối)
RENTAL_TERMS = [
    "thuê dịch vụ sử dụng phần mềm", "thuê dịch vụ phần mềm",
    "thuê dịch vụ hệ thống", "thuê hệ thống ris", "thuê hệ thống pacs",
    "thuê hệ thống phần mềm", "thuê phần mềm", "thuê pacs", "thuê ris/pacs",
    "dịch vụ hệ thống thông tin", "ca chụp/tháng",
    "thuê máy", "cho thuê máy", "thuê thiết bị", "cho thuê thiết bị",
    "sl: 12 tháng", "sl: 24 tháng", "sl: 36 tháng", "sl: 6 tháng"
]

BROAD_QUERIES = [
    "thiết bị y tế", "trang thiết bị y tế", "bệnh viện",
    "trung tâm y tế", "ngành y tế", "mua sắm"
]

# ==============================================================================
# 2. DANH SÁCH 14 TỈNH / THÀNH PHỐ MỤC TIÊU PHỤ TRÁCH
# ==============================================================================
LOCATION_ALIASES = {
    "Thành phố Đà Nẵng": ["đà nẵng", "quảng nam", "tam kỳ", "hội an", "việt - hàn đà nẵng"],
    "Tỉnh Quảng Ngãi": ["quảng ngãi", "kon tum"],
    "Tỉnh Đắk Lắk": ["đắk lắk", "đắc lắc", "tây nguyên", "buôn ma thuột", "phú yên", "tuy hòa"],
    "Tỉnh Gia Lai": ["gia lai", "pleiku", "bình định", "quy nhơn"],
    "Tỉnh Khánh Hòa": ["khánh hòa", "nha trang", "ninh thuận", "phan rang"],
    "Tỉnh Lâm Đồng": ["lâm đồng", "đà lạt", "bảo lộc", "đắk nông", "bình thuận", "phan thiết"],
    "Thành phố Hồ Chí Minh": [
        "hồ chí minh", "tp.hcm", "tphcm", "tp hcm", "sài gòn", "thủ đức",
        "bình dương", "bà rịa", "vũng tàu", "phú mỹ", "nhi đồng", "bình dân",
        "viện tim", "nhân ái", "đại học y dược", "ung bướu", "gò vấp",
        "bệnh nhiệt đới", "phạm ngọc thạch", "chấn thương", "lê văn thịnh",
        "thuận an", "tân uyên", "bệnh viện 30-4"
    ],
    "Thành phố Đồng Nai": ["đồng nai", "biên hòa", "long khánh", "bình phước", "đồng xoài", "long thành"],
    "Tỉnh Tây Ninh": ["tây ninh", "long an", "tân an", "thủ thừa", "tân hưng"],
    "Tỉnh Đồng Tháp": ["đồng tháp", "cao lãnh", "sa đéc", "tiền giang", "mỹ tho", "quân y 120"],
    "Tỉnh Vĩnh Long": ["vĩnh long", "bến tre", "trà vinh", "nguyễn đình chiểu"],
    "Tỉnh An Giang": ["an giang", "long xuyên", "châu đốc", "kiên giang", "rạch giá", "phú quốc", "ung bướu kiên giang"],
    "Thành phố Cần Thơ": ["cần thơ", "hậu giang", "sóc trăng", "thốt nốt"],
    "Tỉnh Cà Mau": ["cà mau", "bạc liêu"]
}

TZ_VN = timezone(timedelta(hours=7))
NOW_VN = datetime.now(TZ_VN)
TODAY_STR = NOW_VN.strftime("%H:%M %d/%m/%Y")

if LAST_RUN_ENV:
    try:
        parsed_last_run = datetime.fromisoformat(LAST_RUN_ENV.replace("Z", "+00:00")).astimezone(TZ_VN)
        START_TIME = parsed_last_run - timedelta(minutes=15)
    except Exception:
        START_TIME = NOW_VN - timedelta(hours=48)
else:
    START_TIME = NOW_VN - timedelta(hours=48)

BASE_DOMAIN = "muasamcong.mof.gov.vn"
PRIMARY_MODEL = "gemini-3.8-flash"
FALLBACK_MODEL = "gemini-3.5-flash-lite"

SERVER_MAX_PAGE_SIZE = 50
SPECIFIC_MAX_RECORDS = 150
BROAD_MAX_RECORDS = 500

# ==============================================================================
# 3. KHỞI TẠO CHROME HEADLESS & ĐỌC LỊCH SỬ CHỐNG TRÙNG TỪ GOOGLE SHEET
# ==============================================================================
def init_driver():
    chrome_options = Options()
    chrome_options.add_argument("--headless=new")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--window-size=1920,1080")
    chrome_options.add_argument("--disable-blink-features=AutomationControlled")
    chrome_options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    )
    return webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_options)

def get_existing_keys_from_gsheet():
    gsheet_id = os.environ.get("GSHEET_ID", "").strip()
    sa_json = os.environ.get("GCP_SERVICE_ACCOUNT_JSON", "").strip()
    if not gsheet_id or not sa_json:
        return set()
    try:
        import gspread
        from google.oauth2.service_account import Credentials

        creds_dict = json.loads(sa_json)
        scopes = ["https://www.googleapis.com/auth/spreadsheets.readonly"]
        creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
        gc = gspread.authorize(creds)
        sh = gc.open_by_key(gsheet_id)

        existing_keys = set()
        for ws in sh.worksheets():
            all_vals = ws.get_all_values()
            for row in all_vals[1:]:
                if row and str(row[0]).strip():
                    existing_keys.add(str(row[0]).strip())
        print(f"-> Đã tải {len(existing_keys)} khóa lịch sử từ Google Sheet để chống trùng.")
        return existing_keys
    except Exception as e:
        print(f"[CẢNH BÁO ĐỌC LỊCH SỬ GSHEET] {e}")
        return set()

# ==============================================================================
# 4. LỌC THỜI GIAN ĐĂNG & ĐỊNH DẠNG GIÁ TRỊ GÓI THẦU
# ==============================================================================
def is_published_in_time_window(item):
    pub_date_str = item.get("publicDate") or item.get("originalPublicDate") or ""
    if not pub_date_str:
        return True
    try:
        clean_date_str = pub_date_str.split(".")[0].replace("Z", "")
        dt_obj = datetime.strptime(clean_date_str, "%Y-%m-%dT%H:%M:%S").replace(tzinfo=TZ_VN)
        return START_TIME <= dt_obj <= NOW_VN
    except Exception:
        return True

def format_date_str(date_str):
    if not date_str:
        return "Chưa xác định"
    try:
        clean_str = date_str.split(".")[0].replace("Z", "")
        dt_obj = datetime.strptime(clean_str, "%Y-%m-%dT%H:%M:%S")
        return dt_obj.strftime("%H:%M %d/%m/%Y")
    except Exception:
        return str(date_str)

def format_currency(val):
    if val is None or val == "":
        return "0.00"
    try:
        if isinstance(val, list) and len(val) > 0:
            val = val[0]
        num = float(val)
        if num <= 0:
            return "0.00"
        return f"{int(num):,} VND".replace(",", ".")
    except Exception:
        return str(val)

# ==============================================================================
# 5. KIỂM TRA & CHUẨN HÓA ĐỊA PHƯƠNG TRONG 14 TỈNH / THÀNH PHỐ MỤC TIÊU
# ==============================================================================
# Danh sách tỉnh/thành phố cũ được sáp nhập/quy hoạch vào 14 địa bàn mục tiêu
PROV_NAME_NORMALIZE_MAP = {
    "thành phố đà nẵng": "Thành phố Đà Nẵng",
    "tỉnh quảng nam": "Thành phố Đà Nẵng",
    "tỉnh quảng ngãi": "Tỉnh Quảng Ngãi",
    "tỉnh kon tum": "Tỉnh Quảng Ngãi",
    "tỉnh đắk lắk": "Tỉnh Đắk Lắk",
    "tỉnh phú yên": "Tỉnh Đắk Lắk",
    "tỉnh gia lai": "Tỉnh Gia Lai",
    "tỉnh bình định": "Tỉnh Gia Lai",
    "tỉnh khánh hòa": "Tỉnh Khánh Hòa",
    "tỉnh ninh thuận": "Tỉnh Khánh Hòa",
    "tỉnh lâm đồng": "Tỉnh Lâm Đồng",
    "tỉnh đắk nông": "Tỉnh Lâm Đồng",
    "tỉnh bình thuận": "Tỉnh Lâm Đồng",
    "thành phố hồ chí minh": "Thành phố Hồ Chí Minh",
    "tỉnh bình dương": "Thành phố Hồ Chí Minh",
    "tỉnh bà rịa - vũng tàu": "Thành phố Hồ Chí Minh",
    "tỉnh bà rịa vũng tàu": "Thành phố Hồ Chí Minh",
    "tỉnh đồng nai": "Thành phố Đồng Nai",
    "tỉnh bình phước": "Thành phố Đồng Nai",
    "tỉnh tây ninh": "Tỉnh Tây Ninh",
    "tỉnh long an": "Tỉnh Tây Ninh",
    "tỉnh đồng tháp": "Tỉnh Đồng Tháp",
    "tỉnh tiền giang": "Tỉnh Đồng Tháp",
    "tỉnh vĩnh long": "Tỉnh Vĩnh Long",
    "tỉnh bến tre": "Tỉnh Vĩnh Long",
    "tỉnh trà vinh": "Tỉnh Vĩnh Long",
    "tỉnh an giang": "Tỉnh An Giang",
    "tỉnh kiên giang": "Tỉnh An Giang",
    "thành phố cần thơ": "Thành phố Cần Thơ",
    "tỉnh hậu giang": "Thành phố Cần Thơ",
    "tỉnh sóc trăng": "Thành phố Cần Thơ",
    "tỉnh cà mau": "Tỉnh Cà Mau",
    "tỉnh bạc liêu": "Tỉnh Cà Mau",
}

def check_location(item, raw_str=""):
    found_locs = []

    # BƯỚC 1: Ưu tiên kiểm tra trường tỉnh/thành phố chính thức từ API (locations / bidLocation)
    locations_arr = item.get("locations") or item.get("bidLocation") or []
    has_structured_prov = False

    if isinstance(locations_arr, list):
        for loc in locations_arr:
            if isinstance(loc, dict):
                prov_name = str(loc.get("provName") or "").strip().lower()
                if prov_name:
                    has_structured_prov = True
                    if prov_name in PROV_NAME_NORMALIZE_MAP:
                        found_locs.append(PROV_NAME_NORMALIZE_MAP[prov_name])

    # Nếu API đã trả về rõ ràng tỉnh thực hiện gói thầu (ví dụ: "Tỉnh Lai Châu"):
    # -> Tin tưởng 100% kết quả này, KHÔNG dò đoán theo text nữa để tránh bắt nhầm đơn vị tư vấn!
    if has_structured_prov:
        return list(dict.fromkeys(found_locs))

    # BƯỚC 2: Dự phòng (chỉ chạy khi API không có mảng locations)
    # Chỉ kiểm tra trên tên Chủ đầu tư / Bên mời thầu và Tên gói thầu (TUYỆT ĐỐI không dùng raw_str)
    investor = str(item.get("investorName") or item.get("procuringEntityName") or "").lower()
    title_raw = item.get("bidName")
    title = str(title_raw[0] if isinstance(title_raw, list) and title_raw else (title_raw or item.get("name") or "")).lower()
    clean_header_text = f"{investor} {title}".lower()

    for canonical_name, aliases in LOCATION_ALIASES.items():
        if any(alias in clean_header_text for alias in aliases):
            found_locs.append(canonical_name)

    return list(dict.fromkeys(found_locs))

# ==============================================================================
# 6. BÓC TÁCH DEEP-SCAN SÂU BIỂU MẪU 10B / HSMT & CHÀO GIÁ TRỰC TUYẾN (CGTTRG)
# ==============================================================================
def get_hsmt_form_values(driver, notify_id, notify_no, notify_version="00", bid_field="HH", bid_form="DTRR", step_code=""):
    clean_bid_field = (bid_field or "").strip() or "HH"
    is_reoffer = (bid_form in ["CGTTRG", "CGTT"]) or ("reoffer" in (step_code or "").lower())

    js_get_hsmt_all = """
    var callback = arguments[arguments.length - 1];
    var notifyId = arguments[0];
    var notifyNo = arguments[1];
    var notifyVersion = arguments[2];
    var bidField = arguments[3];
    var isReoffer = arguments[4];

    async function fetchDetails() {
        let collected = [];

        if (isReoffer && notifyId) {
            try {
                let r1 = await fetch('/o/egp-portal-contractor-selection-v2/services/lcnt_tbmcgtt_hsmt', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', 'Accept': 'application/json, text/plain, */*' },
                    body: JSON.stringify({ id: notifyId, processApply: "LDT" })
                });
                let d1 = await r1.json();
                if (d1) collected.push(d1);
            } catch (e) {}

            try {
                let r2 = await fetch('/o/egp-portal-contractor-selection-v2/services/online-reoffer/detail', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', 'Accept': 'application/json, text/plain, */*' },
                    body: JSON.stringify({ id: notifyId })
                });
                let d2 = await r2.json();
                if (d2) collected.push(d2);
            } catch (e) {}
        }

        if (collected.length === 0) {
            try {
                let r3 = await fetch('/api/unau/portal/ebidinv/get-all-hsmt', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', 'Accept': 'application/json, text/plain, */*' },
                    body: JSON.stringify({
                        body: {
                            notifyNo: notifyNo,
                            notifyVersion: notifyVersion,
                            bidField: bidField,
                            processType: "LDT"
                        }
                    })
                });
                let d3 = await r3.json();
                if (d3) collected.push(d3);
            } catch (e) {}
        }

        callback(collected);
    }

    fetchDetails();
    """
    try:
        res = driver.execute_async_script(
            js_get_hsmt_all,
            notify_id,
            notify_no,
            notify_version,
            clean_bid_field,
            is_reoffer
        )
        if isinstance(res, list) and res:
            # Trích xuất gọn các dòng hàng hóa trong formValue (bỏ formContent schema cồng kềnh)
            extracted_items = []
            for block in res:
                if not isinstance(block, dict):
                    continue
                bidding_list = block.get("bidInvBiddingDTO") or []
                for dto in bidding_list:
                    if isinstance(dto, dict) and dto.get("formValue"):
                        try:
                            fv = json.loads(dto["formValue"])
                            tbl = fv.get("Table") or []
                            for row in tbl:
                                if isinstance(row, dict):
                                    extracted_items.append({
                                        "ten_hang_hoa": row.get("name", ""),
                                        "don_vi": row.get("uom", ""),
                                        "so_luong": row.get("qty", ""),
                                        "model": row.get("code", ""),
                                        "hang_sx": row.get("manufacture", ""),
                                        "xuat_xu": row.get("goodsOrigin", ""),
                                        "cau_hinh_tom_tat": str(row.get("specification", ""))[:500]
                                    })
                        except Exception:
                            extracted_items.append(str(dto.get("formValue"))[:1500])

                if block.get("bidPlan") and isinstance(block["bidPlan"], dict):
                    extracted_items.append({"planName": block["bidPlan"].get("name", "")})

            if extracted_items:
                return json.dumps(extracted_items, ensure_ascii=False).lower()
            return json.dumps(res, ensure_ascii=False).lower()
    except Exception:
        pass
    return ""

# ==============================================================================
# 7. HÀM TẠO URL CHI TIẾT CHUẨN V2 (HỖ TRỢ CẢ ĐẤU THẦU THƯỜNG & CHÀO GIÁ TRỰC TUYẾN)
# ==============================================================================
def build_detail_url(item, code, notify_ver):
    notify_id = str(item.get("id") or item.get("notifyId") or "")
    plan_no = str(item.get("planNo") or item.get("khlcntNo") or "")
    bid_form = str(item.get("bidForm") or "DTRR")
    step_code = str(item.get("stepCode") or "notify-contractor-step-1-tbmt")

    url = (
        f"https://{BASE_DOMAIN}/web/guest/contractor-selection?"
        f"p_p_id=egpportalcontractorselectionv2_WAR_egpportalcontractorselectionv2"
        f"&p_p_lifecycle=0&p_p_state=normal&p_p_mode=view"
        f"&_egpportalcontractorselectionv2_WAR_egpportalcontractorselectionv2_render=detail-v2"
        f"&type=es-notify-contractor"
        f"&stepCode={step_code}"
        f"&notifyNo={code}"
        f"&notifyVersion={notify_ver}"
    )
    if notify_id:
        url += f"&id={notify_id}&notifyId={notify_id}"
    if plan_no:
        url += f"&planNo={plan_no}"
    if bid_form:
        url += f"&bidForm={bid_form}"
    url += "&processApply=LDT&bidMode=1_MTHS&isInternet=1"
    return url

# ==============================================================================
# 8. TRÍCH XUẤT & LÀM MỚI RECAPTCHA TOKEN TỪ SESSION TRÌNH DUYỆT
# ==============================================================================
def get_latest_token_from_perf(driver):
    js_get_token = """
    let token = '';
    let entries = window.performance.getEntriesByType('resource');
    for (let i = entries.length - 1; i >= 0; i--) {
        let e = entries[i];
        if (e.name && e.name.includes('token=')) {
            let match = e.name.match(/token=([^&]+)/);
            if (match) {
                token = match[1];
                break;
            }
        }
    }
    return token;
    """
    return driver.execute_script(js_get_token) or ""

def refresh_session_token(driver, kw_hint="y tế"):
    driver.execute_script("window.performance.clearResourceTimings();")
    try:
        inputs = driver.find_elements(By.CSS_SELECTOR, "input[type='text'], input[placeholder*='tìm'], input[placeholder*='Tìm'], input[placeholder*='từ khóa']")
        for inp in inputs:
            if inp.is_displayed():
                inp.click()
                inp.send_keys(Keys.CONTROL, "a")
                inp.send_keys(Keys.BACKSPACE)
                inp.send_keys(kw_hint)
                inp.send_keys(Keys.RETURN)
                time.sleep(5)
                new_tok = get_latest_token_from_perf(driver)
                if new_tok:
                    return new_tok
                break
    except Exception:
        pass

    driver.get(f"https://{BASE_DOMAIN}/web/guest/contractor-selection?render=index")
    time.sleep(8)
    return get_latest_token_from_perf(driver)

# ==============================================================================
# 9. BỘ LỌC 2 LỚP: LOẠI BỎ VẬT TƯ TIÊU HAO, THUÊ MÁY/PACS, SỬA CHỮA NHỎ
# ==============================================================================
def is_consumable_text(text_lower):
    return any(c in text_lower for c in CONSUMABLE_MEDICAL_TERMS)

def is_rental_text(text_lower):
    if any(r in text_lower for r in RENTAL_TERMS):
        return True
    if re.search(r"\bthuê\s+\d*\s*(máy|thiết bị|hệ thống)", text_lower):
        return True
    return False

def evaluate_tbmt_medical_relevance(title, investor, hsmt_str, raw_str):
    title_lower = title.lower()
    investor_lower = investor.lower()
    core_text = f"{title_lower} {investor_lower} {hsmt_str}"

    # 1. Chốt chặn loại trừ các dự án ngoài ngành y tế, khám sức khỏe, duy tu/ốp gạch/sơn sửa nhỏ
    if any(excl in core_text for excl in EXCLUDE_NON_MEDICAL_PATTERNS):
        return False, []

    if any(infra in title_lower for infra in ["cầu đi bộ", "tuyến đường", "khu tái định cư", "hệ thống chiếu sáng", "trụ sở", "nhà văn hóa", "công viên"]):
        return False, []

    # 2. Loại trừ TUYỆT ĐỐI các gói THUÊ máy / THUÊ thiết bị / THUÊ PACS / THUÊ phần mềm
    if is_rental_text(f"{title_lower} {hsmt_str}"):
        return False, []

    # 3. Loại trừ gói thuần vật tư tiêu hao nếu tiêu đề rõ ràng là vật tư tiêu hao
    if is_consumable_text(title_lower) and not any(
        dev in title_lower for dev in ["máy ", "hệ thống ", "bàn mổ", "đèn mổ", "nội soi", "giường ", "monitor"]
    ):
        return False, []

    # 4. Nếu chỉ là phần mềm bệnh án điện tử / HIS đơn thuần mà không có mua PACS hoặc TBYT thì bỏ qua
    if ("bệnh án điện tử" in title_lower or "phần mềm quản lý bệnh viện" in title_lower) and not any(
        p in f"{title_lower} {hsmt_str}" for p in ["pacs", "ris/pacs", "ris - pacs", "lưu trữ và truyền tải hình ảnh", "thiết bị y tế"]
    ):
        return False, []

    # 5. Khớp từ khóa thiết bị y tế & mua đứt PACS đặc thù
    search_scope = f"{title_lower} {hsmt_str}" if hsmt_str.strip() else raw_str
    matched_kws = [k for k in SPECIFIC_DEVICE_KEYWORDS if k in search_scope]

    # Loại bỏ khớp nhầm "x-quang" nếu chỉ là "phim x-quang"
    if "x-quang" in matched_kws and "phim x-quang" in search_scope and not any(
        dev in search_scope for dev in ["máy x-quang", "hệ thống x-quang", "x-quang kỹ thuật số", "x-quang di động", "x-quang cao tần", "c-arm"]
    ):
        matched_kws = [k for k in matched_kws if k != "x-quang"]

    return bool(matched_kws), list(dict.fromkeys(matched_kws))

# ==============================================================================
# 10. TRÍCH XUẤT THÔNG TIN TBMT THEO KHUNG THỜI GIAN PHÂN TẦNG (150 - 500)
# ==============================================================================
def fetch_tbmt_today(driver):
    print(f"-> Chế độ chạy: {EVENT_NAME_ENV or 'local'} | Mốc lịch sử gốc: {LAST_RUN_ENV or 'Mặc định 48h'}")
    print(f"-> Mở Session Mua Sắm Công TBMT (Khung quét có đệm: {START_TIME.strftime('%H:%M %d/%m/%Y')} -> {TODAY_STR})...")
    driver.get(f"https://{BASE_DOMAIN}/web/guest/contractor-selection?render=index")
    time.sleep(9)

    token_val = get_latest_token_from_perf(driver)
    if not token_val:
        token_val = refresh_session_token(driver, "y tế")

    if token_val:
        print(f"-> Token bảo mật trích xuất từ Session: {token_val[:20]}...")
    else:
        print(f"-> [CẢNH BÁO SESSION] Chưa trích xuất được token (Page Title: '{driver.title}').")

    unique_matches = {}
    scanned_keys = set()
    api_calls_since_refresh = 0

    from_date_str = START_TIME.strftime("%Y-%m-%dT%H:%M:%S.000")
    to_date_str = NOW_VN.strftime("%Y-%m-%dT%H:%M:%S.999")

    js_fetch_search = """
    var callback = arguments[arguments.length - 1];
    var kw = arguments[0];
    var pageNum = arguments[1];
    var pageSize = arguments[2];
    var token = arguments[3];
    var fromDate = arguments[4];
    var toDate = arguments[5];

    let url = '/o/egp-portal-contractor-selection-v2/services/smart/search';
    if (token) {
        url += '?token=' + token;
    }

    const baseFilter = [
        { fieldName: "type", searchType: "in", fieldValues: ["es-notify-contractor"] },
        { fieldName: "caseKHKQ", searchType: "not_in", fieldValues: ["1"] },
        { fieldName: "publicDate", searchType: "range", from: fromDate, to: toDate }
    ];

    const payloadObj = [
        {
            pageSize: pageSize,
            pageNumber: String(pageNum),
            query: [{
                index: "es-contractor-selection",
                keyWord: kw,
                matchType: "all-1",
                matchFields: ["notifyNo", "bidName"],
                filters: baseFilter
            }]
        },
        {
            pageSize: pageSize,
            pageNumber: String(pageNum),
            query: [{
                index: "es-contractor-selection",
                keyWord: kw,
                matchType: "all-1",
                matchFields: ["generalTasks"],
                filters: baseFilter
            }]
        }
    ];

    fetch(url, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'Accept': 'application/json, text/plain, */*'
        },
        body: JSON.stringify(payloadObj)
    })
    .then(async response => {
        const rawText = await response.text();
        try {
            callback({
                status: response.status,
                body: JSON.parse(rawText)
            });
        } catch (e) {
            callback({
                status: response.status,
                rawText: rawText.substring(0, 300)
            });
        }
    })
    .catch(err => callback({ error: err.toString() }));
    """

    query_plan = []
    for kw in SPECIFIC_DEVICE_KEYWORDS:
        query_plan.append((kw, SPECIFIC_MAX_RECORDS))
    for kw in BROAD_QUERIES:
        query_plan.append((kw, BROAD_MAX_RECORDS))

    for kw, max_records in query_plan:
        if api_calls_since_refresh >= 12:
            new_tok = refresh_session_token(driver, kw)
            if new_tok:
                token_val = new_tok
            api_calls_since_refresh = 0

        print(f"-> Truy vấn API Smart Search TBMT cho: '{kw}' (Mục tiêu tối đa {max_records} bản ghi/nhóm)...")
        matched_in_kw = 0
        province_in_kw = 0
        fetched_per_block = 0
        total_fetched_in_kw = 0
        max_total_elements = None
        page_num = 0
        retried_token_for_kw = False

        while fetched_per_block < max_records:
            current_page_size = min(SERVER_MAX_PAGE_SIZE, max_records - fetched_per_block)
            try:
                raw_res = driver.execute_async_script(
                    js_fetch_search,
                    kw,
                    page_num,
                    current_page_size,
                    token_val,
                    from_date_str,
                    to_date_str
                )
                api_calls_since_refresh += 1

                res = raw_res.get("body") if isinstance(raw_res, dict) else raw_res
                data_list = []
                max_block_len = 0
                block_totals = []

                if isinstance(res, list):
                    for block in res:
                        if isinstance(block, dict):
                            page_obj = block.get("page", {})
                            content = page_obj.get("content", [])
                            t_el = page_obj.get("totalElements")
                            if isinstance(t_el, int):
                                block_totals.append(t_el)
                            if isinstance(content, list):
                                data_list.extend(content)
                                if len(content) > max_block_len:
                                    max_block_len = len(content)
                elif isinstance(res, dict):
                    page_obj = res.get("page", {})
                    data_list = page_obj.get("content", [])
                    max_block_len = len(data_list)
                    t_el = page_obj.get("totalElements")
                    if isinstance(t_el, int):
                        block_totals.append(t_el)

                if max_total_elements is None and block_totals:
                    max_total_elements = max(block_totals)

                if not data_list and page_num == 0 and max_total_elements is None and not retried_token_for_kw:
                    retried_token_for_kw = True
                    new_tok = refresh_session_token(driver, kw)
                    if new_tok and new_tok != token_val:
                        token_val = new_tok
                        api_calls_since_refresh = 0
                        continue

                if not data_list:
                    break

                fetched_per_block += current_page_size
                total_fetched_in_kw += len(data_list)

                for item in data_list:
                    if not isinstance(item, dict):
                        continue

                    if not is_published_in_time_window(item):
                        continue

                    notify_id = str(item.get("id") or item.get("notifyId") or "").strip()
                    code = str(item.get("notifyNo") or item.get("notifyNoStand") or item.get("bidNo") or notify_id).strip()
                    notify_ver = str(item.get("notifyVersion") or "00").strip()
                    u_key = f"{code}-{notify_ver}"

                    if not code or u_key in unique_matches or u_key in scanned_keys:
                        continue

                    scanned_keys.add(u_key)

                    bid_field = str(item.get("bidField") or "HH").strip() or "HH"
                    bid_form = str(item.get("bidForm") or "DTRR").strip()
                    step_code = str(item.get("stepCode") or "").strip()
                    bid_close_date = format_date_str(item.get("bidCloseDate"))

                    bid_name_raw = item.get("bidName")
                    if isinstance(bid_name_raw, list) and len(bid_name_raw) > 0:
                        title = str(bid_name_raw[0]).replace("\n", " ").strip()
                    else:
                        title = str(bid_name_raw or item.get("name") or "").replace("\n", " ").strip()

                    investor = str(item.get("investorName") or item.get("procuringEntityName") or "").strip()
                    # Đọc chính xác giá trị gói thầu từ bidPrice (theo payload thực tế) trước rồi mới tới estAmount/priceInit
                    est_amount_raw = item.get("bidPrice") or item.get("estAmount") or item.get("priceInit") or item.get("investTotal")
                    formatted_amount = format_currency(est_amount_raw)
                    detail_url = build_detail_url(item, code, notify_ver)

                    raw_str = json.dumps(item, ensure_ascii=False).lower()

                    matched_province = check_location(item, raw_str)
                    if not matched_province:
                        continue

                    province_in_kw += 1

                    hsmt_str = ""
                    if code or notify_id:
                        hsmt_str = get_hsmt_form_values(
                            driver,
                            notify_id=notify_id,
                            notify_no=code,
                            notify_version=notify_ver,
                            bid_field=bid_field,
                            bid_form=bid_form,
                            step_code=step_code
                        )
                        if hsmt_str:
                            raw_str += " " + hsmt_str

                    is_relevant, matched_kws = evaluate_tbmt_medical_relevance(
                        title, investor, hsmt_str, raw_str
                    )

                    if is_relevant:
                        matched_in_kw += 1
                        location_detail = (
                            "Tiêu đề"
                            if any(k.lower() in f"{code} {title}".lower() for k in matched_kws)
                            else "Chi tiết Hàng hóa / Biểu mẫu 10B"
                        )
                        stage_label = (
                            "TBMT (Chào giá trực tuyến rút gọn)"
                            if bid_form in ["CGTTRG", "CGTT"]
                            else "TBMT (Mời thầu chính thức)"
                        )
                        unique_matches[u_key] = {
                            "code": code,
                            "notify_ver": notify_ver,
                            "stage": stage_label,
                            "title": title,
                            "amount": formatted_amount,
                            "bid_close_date": bid_close_date,
                            "investor": investor,
                            "province": ", ".join(matched_province),
                            "matched_kw": ", ".join(matched_kws),
                            "location": location_detail,
                            "detail_url": detail_url,
                            "snippet": (hsmt_str[:2200] if hsmt_str else raw_str[:1500])
                        }

                if max_block_len < current_page_size:
                    break
                if isinstance(max_total_elements, int) and fetched_per_block >= max_total_elements:
                    break

                page_num += 1
                time.sleep(0.35)
            except Exception as e:
                print(f"[CẢNH BÁO FETCH TBMT] Từ khóa '{kw}' (Trang {page_num}): {e}")
                break

        total_label = f" (tổng max/nhóm: {max_total_elements})" if isinstance(max_total_elements, int) else ""
        print(f"    + Đã tải {total_fetched_in_kw} TBMT{total_label} (thuộc 14 tỉnh: {province_in_kw}) -> Khớp TBYT / Mua PACS: {matched_in_kw} gói thầu.")
        time.sleep(0.35)

    print(f"=== TỔNG KẾT QUÉT TBMT 14 TỈNH/TP: {len(unique_matches)} GÓI SẠCH KHỚP TIÊU CHÍ ===")
    return list(unique_matches.values())

# ==============================================================================
# 11. TỰ ĐỘNG DÒ TÌM MODEL GEMINI MỚI NHẤT & PHÂN TÍCH DỮ LIỆU
# ==============================================================================
_CACHED_GEMINI_MODELS = None

def get_prioritized_gemini_models(client):
    """Tự động gọi API list models của Google, lọc dòng Flash/Pro hỗ trợ generateContent
    và sắp xếp từ phiên bản mới nhất đến cũ nhất."""
    global _CACHED_GEMINI_MODELS
    if _CACHED_GEMINI_MODELS:
        return _CACHED_GEMINI_MODELS

    default_fallback = [
        PRIMARY_MODEL,
        FALLBACK_MODEL,
        "gemini-3.5-flash",
        "gemini-2.5-flash",
        "gemini-3.1-pro-preview"
    ]

    try:
        flash_candidates = []
        pro_candidates = []

        for m in client.models.list():
            raw_name = getattr(m, "name", "") or ""
            model_id = raw_name.replace("models/", "").strip()
            supported = getattr(m, "supported_actions", []) or []

            if supported and "generateContent" not in supported:
                continue
            if any(x in model_id.lower() for x in ["embedding", "imagen", "veo", "tts", "audio", "live", "robotics", "computer-use"]):
                continue

            ver_match = re.search(r"gemini-(\d+)(?:\.(\d+))?", model_id.lower())
            if not ver_match:
                continue

            major = int(ver_match.group(1))
            minor = int(ver_match.group(2) or 0)
            is_stable = 0 if "preview" in model_id.lower() or "exp" in model_id.lower() else 1
            is_lite = 0 if "lite" in model_id.lower() else 1

            score = (major, minor, is_stable, is_lite)

            if "flash" in model_id.lower():
                flash_candidates.append((score, model_id))
            elif "pro" in model_id.lower():
                pro_candidates.append((score, model_id))

        flash_candidates.sort(key=lambda x: x[0], reverse=True)
        pro_candidates.sort(key=lambda x: x[0], reverse=True)

        ordered_models = []
        for _, m_id in flash_candidates[:4] + pro_candidates[:2]:
            if m_id not in ordered_models:
                ordered_models.append(m_id)

        if ordered_models:
            _CACHED_GEMINI_MODELS = ordered_models
            print(f"-> Danh sách Model Gemini tự động xếp hạng (Mới -> Cũ): {ordered_models}")
            return ordered_models
    except Exception as e:
        print(f"[CẢNH BÁO LẤY DANH SÁCH MODEL GEMINI] {e} -> Dùng danh sách dự phòng.")

    _CACHED_GEMINI_MODELS = list(dict.fromkeys(default_fallback))
    return _CACHED_GEMINI_MODELS


def analyze_batch_with_gemini(batch_items):
    global current_key_index, GEMINI_API_KEYS
    from google import genai
    from google.genai import types

    if not GEMINI_API_KEYS:
        return batch_items

    init_client = genai.Client(api_key=GEMINI_API_KEYS[current_key_index])
    models_to_try = get_prioritized_gemini_models(init_client)

    prompt = f"""
Bạn là chuyên gia thẩm định dữ liệu Thông báo mời thầu (TBMT) Trang thiết bị Y tế và Hệ thống PACS (chỉ mua đứt/đầu tư, KHÔNG lấy gói thuê).
Dưới đây là danh sách các TBMT phát hành từ {START_TIME.strftime('%H:%M %d/%m/%Y')} đến {TODAY_STR} tại 14 tỉnh/thành phố phụ trách.

Yêu cầu BẮT BUỘC:
1. Giữ nguyên toàn bộ các gói thầu trong danh sách đầu vào và mọi thuộc tính gốc.
2. Thêm trường boolean "is_medical_relevant":
   - Đặt true NẾU TBMT này liên quan đến mua sắm/sửa chữa Trang thiết bị y tế hoặc MUA SẮM/ĐẦU TƯ hệ thống PACS (RIS/PACS).
   - Đặt false nếu thuộc một trong các trường hợp sau:
     + Gói thầu ngoài ngành y tế (trường học, giao thông, công viên, UBND xã, công an, điện lực).
     + Gói THUÊ thiết bị y tế, THUÊ hệ thống RIS/PACS, dịch vụ chụp X-quang lưu động phục vụ khám sức khỏe.
     + Gói mua sắm thuần vật tư y tế tiêu hao (bơm kim tiêm, găng tay, bông băng gạc, phim X-quang, hóa chất xét nghiệm, sinh phẩm).
     + Gói sửa chữa nhỏ/duy tu cơ sở hạ tầng bệnh viện (ốp gạch, sơn tường, chống thấm, lợp mái).
3. Viết 1-2 câu tóm tắt rõ ràng mặt hàng thiết bị / hệ thống PACS chính trong gói thầu (kèm số lượng, model/hãng nếu có trong "snippet", và thời điểm đóng thầu) vào trường "reason".
4. Giữ nguyên trường "stage".
5. Thêm trường "bu_group": phân loại vào 1 trong các nhóm [Nội soi - Tiêu hóa, Phòng mổ - Gây mê, Hồi sức - Giường bệnh, Tiệt trùng, Khí y tế, Chẩn đoán hình ảnh, Đa chuyên khoa / TBYT tổng hợp].
6. Trả về đúng mảng JSON thuần túy (không kèm markdown).

Danh sách:
{json.dumps(batch_items, ensure_ascii=False, indent=2)}
"""

    retry_delays = [5]

    for model_name in models_to_try:
        key_idx = current_key_index
        while key_idx < len(GEMINI_API_KEYS):
            key = GEMINI_API_KEYS[key_idx]
            client = genai.Client(api_key=key)

            for attempt in range(len(retry_delays) + 1):
                try:
                    response = client.models.generate_content(
                        model=model_name,
                        contents=prompt,
                        config=types.GenerateContentConfig(response_mime_type="application/json")
                    )
                    if response and response.text:
                        current_key_index = key_idx
                        parsed = json.loads(response.text.strip())
                        if isinstance(parsed, list):
                            return [x for x in parsed if x.get("is_medical_relevant", True) is not False]
                except Exception as e:
                    error_msg = str(e)
                    print(f"[CẢNH BÁO AI GOOGLE-GENAI ({model_name})] {error_msg}")

                    if "404" in error_msg or "not_found" in error_msg.lower():
                        key_idx = len(GEMINI_API_KEYS)
                        break

                    if any(k in error_msg.lower() for k in ["429", "resource_exhausted", "quota"]):
                        key_idx += 1
                        if key_idx < len(GEMINI_API_KEYS):
                            print(f"🔄 Đã đổi sang Gemini API Key thứ [{key_idx + 1}/{len(GEMINI_API_KEYS)}]")
                        break

                    if "503" in error_msg or "unavailable" in error_msg.lower():
                        if attempt < len(retry_delays):
                            wait_sec = retry_delays[attempt]
                            print(f"⏳ Model {model_name} đang quá tải (503), thử lại sau {wait_sec}s...")
                            time.sleep(wait_sec)
                            continue
                        print(f"↪️ Model {model_name} tiếp tục quá tải (503), chuyển sang model dự phòng kế tiếp...")
                        key_idx = len(GEMINI_API_KEYS)
                        break

                    key_idx = len(GEMINI_API_KEYS)
                    break

    return batch_items


def analyze_with_gemini(candidates):
    if not candidates or not GEMINI_API_KEYS:
        return candidates

    batch_size = 15
    analyzed_results = []
    for i in range(0, len(candidates), batch_size):
        batch = candidates[i:i + batch_size]
        print(f"   Đang phân tích & thẩm định AI lô {i // batch_size + 1} ({len(batch)} TBMT)...")
        analyzed_batch = analyze_batch_with_gemini(batch)
        if isinstance(analyzed_batch, list):
            analyzed_results.extend(analyzed_batch)
        else:
            analyzed_results.extend(batch)
        time.sleep(1)
    return analyzed_results

# ==============================================================================
# 12. GỬI EMAIL BÁO CÁO
# ==============================================================================
def send_email_report(matched_list):
    if not RECEIVER_EMAIL:
        print("[LỖI CẤU HÌNH] Chưa khai báo email nhận.")
        return

    receiver_list = [e.strip() for e in RECEIVER_EMAIL.replace("\n", "").split(",") if e.strip()]
    if not receiver_list:
        print("[LỖI CẤU HÌNH] Danh sách email nhận không hợp lệ.")
        return

    matched_list_sorted = sorted(matched_list, key=lambda x: x.get("province", ""))
    email_subject = f"[TBMT TBYT & PACS - Địa bàn phụ trách] Phát hiện {len(matched_list_sorted)} gói thầu ({START_TIME.strftime('%H:%M %d/%m')} - {TODAY_STR})"

    if not matched_list_sorted:
        html_body = f"""
        <div style="font-family: Arial, sans-serif; padding: 20px;">
            <h3 style="color: #d9534f;">BÁO CÁO THÔNG BÁO MỜI THẦU (TBMT)</h3>
            <p>Hệ thống đã quét dữ liệu từ <b>{START_TIME.strftime('%H:%M %d/%m/%Y')}</b> đến <b>{TODAY_STR}</b> nhưng chưa phát hiện gói thầu mới khớp tiêu chí tại 14 địa phương theo dõi.</p>
        </div>
        """
    else:
        rows = ""
        for idx, item in enumerate(matched_list_sorted, 1):
            code = item.get("code", "")
            notify_ver = item.get("notify_ver", "00")
            title = item.get("title", "")
            amount = item.get("amount", "0.00")
            bid_close = item.get("bid_close_date", "Chưa xác định")
            investor = item.get("investor", "")
            province = item.get("province", "Theo dõi")
            location = item.get("location", "Biểu mẫu / Hàng hóa")
            reason = item.get("reason") or "Khớp từ khóa theo dõi y tế trong Biểu mẫu 10B/HSMT"
            matched_kw = item.get("matched_kw", "")
            detail_url = item.get("detail_url") or f"https://{BASE_DOMAIN}/web/guest/contractor-selection?render=index"

            rows += f"""
            <tr>
                <td align="center">{idx}</td>
                <td><b>{code}</b><br><small style="color:#666;">PB: {notify_ver}</small><br><small style="color:#d9534f;">Đóng thầu: {bid_close}</small></td>
                <td><b>{title}</b></td>
                <td align="right"><b><span style="color: #2e7d32;">{amount}</span></b></td>
                <td>{investor}</td>
                <td align="center"><b><span style="color: #d9534f;">{province}</span></b></td>
                <td align="center"><span style="background-color: #ffffcc; padding: 3px 6px; border-radius: 3px;">{matched_kw}</span></td>
                <td align="center"><i>{location}</i></td>
                <td><small style="color: #333;">{reason}</small></td>
                <td align="center"><a href="{detail_url}" target="_blank" style="color: #0275d8; font-weight: bold;">Xem ngay</a></td>
            </tr>
            """

        html_body = f"""
        <div style="font-family: Arial, sans-serif; padding: 20px;">
            <h2 style="color: #0275d8;">BÁO CÁO THÔNG BÁO MỜI THẦU (TBMT)</h2>
            <p>Khung thời gian quét: từ <b>{START_TIME.strftime('%H:%M %d/%m/%Y')}</b> đến <b>{TODAY_STR}</b></p>
            <p>Đã lọc phát hiện <b>{len(matched_list_sorted)}</b> gói thầu Y tế (TBYT & Mua PACS) thuộc địa bàn phụ trách:</p>
            <table border="1" cellpadding="8" cellspacing="0" style="border-collapse: collapse; width: 100%; border-color: #ddd;">
                <tr style="background-color: #fff2e6;">
                    <th align="center">STT</th>
                    <th>Mã TBMT / Hạn Đóng</th>
                    <th>Tên Gói Thầu</th>
                    <th align="right">Giá Trị Gói Thầu (VND)</th>
                    <th>Bên Mời Thầu</th>
                    <th align="center">Tỉnh / TP</th>
                    <th align="center">Từ Khóa Khớp</th>
                    <th align="center">Vị Trí Khớp</th>
                    <th>Phân Tích Chi Tiết</th>
                    <th align="center">Chi Tiết</th>
                </tr>
                {rows}
            </table>
        </div>
        """

    if SENDER_EMAIL and SENDER_PASSWORD:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = email_subject
        msg["From"] = SENDER_EMAIL
        msg["To"] = ", ".join(receiver_list)
        msg.attach(MIMEText(html_body, "html"))
        try:
            with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
                server.login(SENDER_EMAIL, SENDER_PASSWORD)
                server.sendmail(SENDER_EMAIL, receiver_list, msg.as_string())
            print(f"[SUCCESS] Đã gửi báo cáo TBMT ({len(matched_list_sorted)} gói) tới các email: {', '.join(receiver_list)}!")
        except Exception as e:
            print(f"[LỖI GỬI EMAIL SMTP] {e}")

def main():
    print(f"=== CRAWL & DEEP-SCAN TBMT 14 TỈNH/TP (Khung quét: {START_TIME.strftime('%H:%M %d/%m/%Y')} -> {TODAY_STR}) ===")
    driver = init_driver()
    try:
        matched_list = fetch_tbmt_today(driver)
        existing_keys = get_existing_keys_from_gsheet()
        if existing_keys:
            matched_list = [
                m for m in matched_list
                if f"{m.get('code', '')}-{m.get('notify_ver', '00')}" not in existing_keys
            ]
            print(f"-> Sau khi đối chiếu chống trùng với Google Sheet: còn {len(matched_list)} TBMT mới hoàn toàn.")

        final_matches = analyze_with_gemini(matched_list)
        with open("latest_results.json", "w", encoding="utf-8") as f:
            json.dump(final_matches, f, ensure_ascii=False, indent=2)
        send_email_report(final_matches)
    finally:
        driver.quit()

if __name__ == "__main__":
    main()
