"""실습 13.3 - 서울 공공자전거 대여소 현황 앱 (Streamlit).

실행:  streamlit run app.py
인증키: .env 에 SEOUL_API_KEY=발급받은키 를 적는다(.env.example 참고).
        Streamlit Community Cloud 에서는 Secrets 칸에 SEOUL_API_KEY = "발급받은키" 를 적는다.
        키가 없으면 sample 키로 대여소 5곳만 받는다.
디자인: 색은 .streamlit/config.toml, 카드·글꼴 모양은 아래 STYLE 에서 바꾼다.
        캐릭터 그림은 assets/penguins.png 이다.
"""

import base64
import os
import re
from urllib.parse import quote
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st
from dotenv import load_dotenv

from bike_api import SAMPLE_KEY, BikeApiError, fetch_stations, search, summarize

# ===================== 학생이 바꿔 볼 값 =====================
APP_TITLE = "따르릉야르릉"
APP_SUBTITLE = "서울시가 공개한 실시간 값으로, 대여소마다 자전거가 몇 대 남았는지 보여 줍니다."
APP_LIMITS = [
    "남은 자전거 수는 서울시가 공개한 실시간 값이며, 화면을 연 뒤에도 계속 바뀐다.",
    "이 화면의 숫자는 AI 예측값이 아니라 서울시 API의 응답값이다.",
    "대여소에 도착했을 때 자전거가 있다는 보장은 없다.",
]
# ============================================================

NAVY = "#1B2F5F"     # 안경 쓴 펭귄 색
MINT = "#5FCFA4"     # 책 읽는 펭귄 색
YELLOW = "#F7B52C"   # 부리·발 색
PINK = "#F9C9CF"     # 볼 색
MASCOT = Path(__file__).parent / "assets" / "penguins.png"


def image_tag(path: Path, css_class: str) -> str:
    """그림 파일을 HTML 안에 바로 넣을 수 있게 바꾼다. 파일이 없으면 빈 문자열."""
    if not path.exists():
        return ""
    data = base64.b64encode(path.read_bytes()).decode()
    return f'<img class="{css_class}" src="data:image/png;base64,{data}">'


def naver_map_url(station: str) -> str:
    """대여소 이름으로 네이버 지도 검색 주소를 만든다. 앞의 번호("104. ")는 뺀다."""
    name = re.sub(r"^\d+\.\s*", "", station).strip()
    return "https://map.naver.com/p/search/" + quote(name)


def bike_status(count: int) -> tuple[str, str, str]:
    """남은 자전거 수에 따라 (말, 이모지, 색 이름)을 돌려준다."""
    if count == 0:
        return "지금은 없어요", "😢", "none"
    if count <= 3:
        return "얼마 안 남았어요", "😮", "few"
    return "넉넉해요", "😆", "many"


STYLE = f"""
<style>
@import url('https://cdn.jsdelivr.net/gh/innks/NanumSquareRound@master/nanumsquareround.min.css');
/* 둥근 글꼴(나눔스퀘어라운드)을 화면 전체에 쓴다. 아이콘 글꼴은 건드리지 않는다 */
.stApp, .stApp p, .stApp li, .stApp label, .stApp input, .stApp button, .stApp textarea,
.stApp h1, .stApp h2, .stApp h3, .stApp div[data-testid="stMarkdownContainer"],
.stApp [data-baseweb="tab"], .stApp summary p {{
    font-family: 'NanumSquareRound', '나눔스퀘어라운드', sans-serif;
}}
.stApp p, .stApp li {{ font-weight: 400; letter-spacing: -0.2px; }}
.block-container {{ padding-top: 1.6rem; max-width: 980px; }}
header[data-testid="stHeader"] {{ background: transparent; }}

/* ---------- 제목 카드 ---------- */
.hero {{
    position: relative; overflow: hidden;
    background: linear-gradient(120deg, #E9FAF2 0%, #DDF3FB 100%);
    border: 3px solid {NAVY}; border-radius: 28px;
    padding: 30px 34px; margin-bottom: 22px; min-height: 210px;
    box-shadow: 6px 6px 0 {NAVY};
}}
.hero .text {{ position: relative; z-index: 2; max-width: 58%; }}
.hero .tag {{
    display: inline-block; background: {NAVY}; color: white; font-family: 'NanumSquareRound', sans-serif; font-weight: 800;
    font-size: 0.85rem; padding: 4px 12px; border-radius: 999px; margin-bottom: 10px;
}}
.hero h1 {{
    font-family: 'NanumSquareRound', sans-serif; font-weight: 800; color: {NAVY}; font-size: 2.8rem; line-height: 1.2; letter-spacing: -0.5px;
    margin: 0 0 8px 0; padding: 0;
}}
.hero h1 .mint {{ color: {MINT}; }}
.hero p {{ color: #3E4C6B; margin: 0; font-size: 0.97rem; }}
.hero .time {{
    display: inline-block; margin-top: 16px; padding: 6px 14px; border-radius: 999px;
    background: {YELLOW}; color: {NAVY}; font-weight: 700; font-size: 0.85rem;
    border: 2px solid {NAVY};
}}
.hero .mascot {{
    position: absolute; right: 18px; bottom: -6px; width: 300px; z-index: 1;
    animation: bob 3s ease-in-out infinite;
}}
.hero .bubble {{
    position: absolute; right: 250px; top: 22px; z-index: 3;
    background: white; border: 2px solid {NAVY}; border-radius: 16px;
    padding: 6px 12px; font-family: 'NanumSquareRound', sans-serif; font-weight: 800; color: {NAVY}; font-size: 0.95rem;
}}
@keyframes bob {{ 0%,100% {{ transform: translateY(0); }} 50% {{ transform: translateY(-6px); }} }}

/* ---------- 숫자 카드 ---------- */
.cards {{ display: flex; gap: 14px; margin: 8px 0 20px 0; }}
.card {{
    flex: 1; background: white; border-radius: 20px; padding: 16px 20px;
    border: 2.5px solid {NAVY}; box-shadow: 4px 4px 0 {NAVY};
}}
.card .label {{ font-family: 'NanumSquareRound', sans-serif; font-weight: 700; color: #5A6785; font-size: 0.95rem; }}
.card .value {{ font-family: 'NanumSquareRound', sans-serif; font-weight: 800; font-size: 2rem; color: {NAVY}; margin-top: 4px; }}
.card .unit {{ font-size: 1rem; color: #5A6785; margin-left: 3px; }}
.card.mint {{ background: #E9FAF2; }}
.card.pink {{ background: #FFF0F2; }}
.card.pink .value {{ color: #E0566B; }}

/* ---------- 입력칸·버튼·탭 ---------- */
div[data-testid="stTextInput"] input {{
    border-radius: 14px; border: 2.5px solid {NAVY}; padding: 10px 14px; background: white;
}}
div[data-testid="stTextInput"] label p {{ font-family: 'NanumSquareRound', sans-serif; font-weight: 800; color: {NAVY}; font-size: 1.05rem; }}
.stButton > button {{
    border-radius: 14px; border: 2.5px solid {NAVY}; background: {YELLOW}; color: {NAVY};
    font-family: 'NanumSquareRound', sans-serif; font-weight: 800; font-size: 1rem; box-shadow: 3px 3px 0 {NAVY};
}}
.stButton > button:hover {{ background: #FFC94D; color: {NAVY}; border-color: {NAVY}; }}
.stTabs [data-baseweb="tab-list"] {{ gap: 8px; }}
.stTabs [data-baseweb="tab"] {{
    font-family: 'NanumSquareRound', sans-serif; font-weight: 800; font-size: 1.05rem; background: white;
    border: 2px solid {NAVY}; border-radius: 14px 14px 0 0; padding: 6px 18px;
}}
.stTabs [aria-selected="true"] {{ background: {MINT}; color: {NAVY}; }}
div[data-testid="stExpander"] {{ border: 2px solid {NAVY}; border-radius: 16px; background: white; }}

/* ---------- 대여소 안내 카드 ---------- */
.pick {{
    display: flex; align-items: center; gap: 18px; background: white;
    border: 2.5px solid {NAVY}; border-radius: 22px; padding: 18px 22px;
    box-shadow: 4px 4px 0 {NAVY}; margin: 4px 0 12px 0;
}}
.pick .emoji {{ font-size: 2.8rem; line-height: 1; }}
.pick .name {{ font-family: 'NanumSquareRound', sans-serif; font-weight: 800; font-size: 1.25rem; color: {NAVY}; }}
.pick .count {{ font-family: 'NanumSquareRound', sans-serif; font-weight: 800; font-size: 1.05rem; margin-top: 4px; }}
.pick .count b {{ font-size: 1.6rem; }}
.pick .sub {{ color: #6B7896; font-size: 0.88rem; margin-top: 2px; }}
.pick.many {{ background: #E9FAF2; }} .pick.many .count b {{ color: #1E9E6A; }}
.pick.few  {{ background: #FFF8E6; }} .pick.few  .count b {{ color: #D98E00; }}
.pick.none {{ background: #FFF0F2; }} .pick.none .count b {{ color: #E0566B; }}
div[data-testid="stLinkButton"] a {{
    border-radius: 14px; border: 2.5px solid {NAVY}; background: {MINT}; color: {NAVY} !important;
    font-family: 'NanumSquareRound', sans-serif; font-weight: 800; box-shadow: 3px 3px 0 {NAVY};
}}
div[data-testid="stLinkButton"] a:hover {{ background: #7FE0BA; border-color: {NAVY}; }}
div[data-testid="stSelectbox"] label p {{ font-family: 'NanumSquareRound', sans-serif; font-weight: 800; color: {NAVY}; font-size: 1.05rem; }}

/* ---------- 지도 색 설명 ---------- */
.legend {{ display: flex; gap: 16px; flex-wrap: wrap; margin-top: 8px; font-size: 0.88rem; color: {NAVY}; font-weight: 700; }}
.legend i {{ display: inline-block; width: 12px; height: 12px; border-radius: 50%; margin-right: 6px; vertical-align: -1px; border: 1.5px solid {NAVY}; }}

.foot {{ color: #7A86A0; font-size: 0.8rem; margin-top: 10px; text-align: center; }}

@media (max-width: 700px) {{
    .hero .text {{ max-width: 100%; }}
    .hero .mascot {{ position: static; width: 200px; display: block; margin: 10px auto -10px; }}
    .hero .bubble {{ display: none; }}
    .cards {{ flex-direction: column; }}
}}
</style>
"""

st.set_page_config(page_title=APP_TITLE, page_icon="🚲", layout="centered")
st.markdown(STYLE, unsafe_allow_html=True)

load_dotenv(Path(__file__).parent / ".env")       # .env 의 값을 환경변수로 읽는다
key = os.getenv("SEOUL_API_KEY") or SAMPLE_KEY   # 키가 없으면 5곳만 받는다


@st.cache_data(ttl=60)  # 1분 동안은 API를 다시 호출하지 않는다
def load(api_key: str):
    return fetch_stations(api_key), datetime.now(ZoneInfo("Asia/Seoul"))


try:
    df, fetched_at = load(key)
except BikeApiError as exc:
    st.error(f"데이터를 받지 못했다. {exc}")
    st.stop()

# ---------- 맨 위 제목 카드 ----------
st.markdown(
    f"""
    <div class="hero">
      <div class="text">
        <span class="tag">🚲 서울 따릉이 실시간</span>
        <h1>따르릉<span class="mint">야르릉</span> 🔔</h1>
        <p>{APP_SUBTITLE}</p>
        <span class="time">🕒 {fetched_at:%m월 %d일 %H:%M:%S} 기준</span>
      </div>
      <div class="bubble">어디서 탈까? 🐧</div>
      {image_tag(MASCOT, "mascot")}
    </div>
    """,
    unsafe_allow_html=True,
)

if key == SAMPLE_KEY:
    st.warning("인증키가 없어 sample 키로 대여소 5곳만 받았다.")

# ---------- 검색 + 새로 받기 ----------
col_search, col_button = st.columns([4, 1], vertical_alignment="bottom")
with col_search:
    word = st.text_input(
        "🔍 어느 대여소를 찾을까요?",
        placeholder="예: 합정역",
        help="대여소 이름만 적는다. 이름·전화번호 같은 개인정보는 적지 않는다.",
    )
with col_button:
    if st.button("🔄 새로 받기", width="stretch"):
        load.clear()
        st.rerun()

found = search(df, word)

# ---------- 숫자 카드 3개 ----------
summary = summarize(found)
st.markdown(
    f"""
    <div class="cards">
      <div class="card"><div class="label">📍 대여소 수</div>
        <div class="value">{summary['대여소 수']:,}<span class="unit">곳</span></div></div>
      <div class="card mint"><div class="label">🚲 남은 자전거 합계</div>
        <div class="value">{summary['남은 자전거 합계']:,}<span class="unit">대</span></div></div>
      <div class="card pink"><div class="label">😢 자전거가 0대인 대여소</div>
        <div class="value">{summary['자전거가 0대인 대여소']:,}<span class="unit">곳</span></div></div>
    </div>
    """,
    unsafe_allow_html=True,
)

if found.empty:
    st.info(f"'{word}'(이)가 들어간 대여소가 없어요. 다른 이름으로 검색해 보세요.")
    st.stop()

# ---------- 대여소 하나 골라 보기 ----------
st.markdown("#### 🐧 대여소를 골라 보세요")
pick_word = st.text_input(
    "대여소 이름으로 찾기",
    placeholder="🔎 대여소 이름을 넣어 보세요 (예: 망원, 홍대입구)",
    label_visibility="collapsed",
    key="pick_word",
)
pick_list = search(found, pick_word)

if pick_list.empty:
    st.info(f"'{pick_word}'(이)가 들어간 대여소가 없어요. 다른 이름으로 찾아보세요.")
else:
    if pick_word.strip():
        st.caption(f"🐧 {len(pick_list):,}곳을 찾았어요. 아래에서 골라 주세요.")
    choice = st.selectbox(
        "대여소 고르기",
        pick_list["대여소"].tolist(),
        index=0,
        label_visibility="collapsed",
        help="목록을 연 뒤 글자를 쳐도 바로 찾아져요.",
    )
    row = pick_list[pick_list["대여소"] == choice].iloc[0]
    bikes, racks = int(row["남은 자전거"]), int(row["거치대 수"])
    status_text, status_emoji, status_class = bike_status(bikes)
    st.markdown(
        f"""
        <div class="pick {status_class}">
          <div class="emoji">{status_emoji}</div>
          <div>
            <div class="name">{choice}</div>
            <div class="count">자전거 <b>{bikes}</b>대 · {status_text}</div>
            <div class="sub">거치대 {racks}개 · {fetched_at:%H:%M:%S} 기준 값이라 지금은 다를 수 있어요</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.link_button("🧭 네이버 지도로 길찾기", naver_map_url(choice), width="stretch")

# ---------- 지도 / 표 ----------
tab_map, tab_table = st.tabs(["🗺️ 지도", "📋 표"])

with tab_map:
    # 남은 자전거 수에 따라 점 색을 다르게 칠한다 (카드 색과 같은 기준)
    map_df = found[["lat", "lon", "남은 자전거"]].dropna(subset=["lat", "lon"]).copy()
    map_df["color"] = map_df["남은 자전거"].map(
        lambda n: "#E0566B" if n == 0 else ("#F7B52C" if n <= 3 else "#1E9E6A")
    )
    st.map(map_df, latitude="lat", longitude="lon", size=35, color="color")
    st.markdown(
        '<div class="legend">'
        '<span><i style="background:#1E9E6A"></i>넉넉해요 (4대 이상)</span>'
        '<span><i style="background:#F7B52C"></i>얼마 안 남았어요 (1~3대)</span>'
        '<span><i style="background:#E0566B"></i>지금은 없어요 (0대)</span>'
        "</div>",
        unsafe_allow_html=True,
    )

with tab_table:
    table = found[["대여소", "남은 자전거", "거치대 수"]].copy()
    table["네이버 지도"] = table["대여소"].map(naver_map_url)
    st.dataframe(
        table,
        hide_index=True,
        width="stretch",
        column_config={
            "대여소": st.column_config.TextColumn("대여소", width="large"),
            "남은 자전거": st.column_config.ProgressColumn(
                "남은 자전거",
                format="%d대",
                min_value=0,
                max_value=max(int(found["남은 자전거"].max()), 1),
            ),
            "거치대 수": st.column_config.NumberColumn("거치대 수", format="%d개"),
            "네이버 지도": st.column_config.LinkColumn("네이버 지도", display_text="길찾기 🔗"),
        },
    )

# ---------- 출처와 한계 ----------
with st.expander("⚠️ 이 화면의 한계"):
    for line in APP_LIMITS:
        st.write("- " + line)

st.markdown(
    f'<div class="foot">받은 시각: {fetched_at:%Y-%m-%d %H:%M:%S} (한국 시각) · '
    "출처: 서울 열린데이터광장, 서울시 공공자전거 실시간 대여정보</div>",
    unsafe_allow_html=True,
)
