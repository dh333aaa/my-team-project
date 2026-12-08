import datetime
import platform
import re
import urllib.parse
import requests
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import streamlit as st

st.set_page_config(page_title="영화 흥행 추이 분석", layout="wide")


def set_korean_font():
    """운영체제별 한글 폰트를 설정하여 matplotlib 그래프의 한글 깨짐을 방지합니다."""
    system_name = platform.system()
    if system_name == "Windows":
        plt.rc("font", family="Malgun Gothic")
    elif system_name == "Darwin":  # macOS
        plt.rc("font", family="AppleGothic")
    else:
        font_list = [f.name for f in fm.fontManager.ttflist if "Nanum" in f.name]
        if font_list:
            plt.rc("font", family=font_list[0])
    plt.rcParams["axes.unicode_minus"] = False


def get_genre_benchmarks_dict():
    """장르별 평균 흥행 배수(최종 누적 관객 / 개봉 첫 주 관객) 및 흥행 성향 기준 데이터를 반환합니다."""
    return {
        "공포(호러)": (1.85, "초반 팬덤 집중형"),
        "범죄": (1.90, "초반 화력 집중형"),
        "액션": (1.95, "초반 화력 집중형"),
        "SF": (2.00, "초반 화력 집중형"),
        "스릴러": (2.05, "초중반 집중형"),
        "판타지": (2.10, "초중반 집중형"),
        "미스터리": (2.25, "중장기 입소문형"),
        "코미디": (2.35, "중장기 입소문형"),
        "사극": (2.40, "중장기 흥행형"),
        "멜로/로맨스": (2.45, "중장기 입소문형"),
        "드라마": (2.65, "입소문 장기 흥행형"),
        "가족": (2.75, "가족·장기 흥행형"),
        "애니메이션": (2.80, "가족·N차 장기 흥행형"),
        "다큐멘터리": (2.90, "입소문 장기 흥행형"),
    }


def get_genre_benchmark(genre_name):
    """특정 대표 장르의 평균 흥행 배수와 성향을 반환합니다."""
    benchmarks = get_genre_benchmarks_dict()
    return benchmarks.get(genre_name, (2.20, "일반 흥행형"))


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_daily_boxoffice(api_key, target_dt):
    """KOBIS 일별 박스오피스 OpenAPI에서 특정 날짜(YYYYMMDD) 데이터를 호출합니다."""
    url = "http://www.kobis.or.kr/kobisopenapi/webservice/rest/boxoffice/searchDailyBoxOfficeList.json"
    params = {"key": api_key, "targetDt": target_dt}
    res = requests.get(url, params=params, timeout=10)
    res.raise_for_status()
    data = res.json()

    if "faultInfo" in data:
        raise ValueError(data["faultInfo"].get("message", "API 인증키 오류입니다."))

    return data.get("boxOfficeResult", {}).get("dailyBoxOfficeList", [])


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_movie_list_by_year(api_key, open_year):
    """KOBIS 영화목록 API에서 특정 개봉 연도(2023~2026)의 영화 목록을 조회합니다."""
    url = "http://www.kobis.or.kr/kobisopenapi/webservice/rest/movie/searchMovieList.json"
    params = {
        "key": api_key,
        "openStartDt": str(open_year),
        "openEndDt": str(open_year),
        "itemPerPage": "100",
    }
    res = requests.get(url, params=params, timeout=10)
    res.raise_for_status()
    data = res.json()

    if "faultInfo" in data:
        raise ValueError(data["faultInfo"].get("message", "API 인증키 오류입니다."))

    return data.get("movieListResult", {}).get("movieList", [])


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_movie_detail(api_key, movie_cd):
    """KOBIS 영화 상세정보 OpenAPI에서 개봉일, 제작 국가, 대표 장르를 조회합니다."""
    url = "http://www.kobis.or.kr/kobisopenapi/webservice/rest/movie/searchMovieInfo.json"
    params = {"key": api_key, "movieCd": movie_cd}
    res = requests.get(url, params=params, timeout=10)
    res.raise_for_status()
    data = res.json()

    if "faultInfo" in data:
        return "", "기타", "기타"

    movie_info = data.get("movieInfoResult", {}).get("movieInfo", {})
    open_dt = movie_info.get("openDt", "")
    if len(open_dt) == 8:
        open_dt = f"{open_dt[:4]}-{open_dt[4:6]}-{open_dt[6:]}"

    nations = [n.get("nationNm", "") for n in movie_info.get("nations", [])]
    genres = [g.get("genreNm", "") for g in movie_info.get("genres", [])]

    nation_str = ", ".join(nations) if nations else "기타"
    genre_str = genres[0] if genres else "기타"
    return open_dt, nation_str, genre_str


@st.cache_data(ttl=86400, show_spinner=False)
def get_poster_url(movie_nm, open_dt, kmdb_key=""):
    """KMDB API 키가 있으면 실제 포스터 URL을 가져오고, 없으면 포스터 스타일 카드 이미지를 생성합니다."""
    if kmdb_key.strip():
        try:
            url = "http://api.koreafilm.or.kr/openapi-data2/wisenut/search_api/search_json2.jsp"
            params = {
                "collection": "kmdb_new2",
                "ServiceKey": kmdb_key.strip(),
                "title": movie_nm,
                "releaseDts": re.sub(r"[^0-9]", "", str(open_dt))[:4],
                "listCount": 1,
            }
            res = requests.get(url, params=params, timeout=5)
            data = res.json()
            results = data.get("Data", [{}])[0].get("Result", [])
            if results:
                posters = results[0].get("posters", "")
                if posters:
                    return posters.split("|")[0]
        except Exception:
            pass

    safe_title = urllib.parse.quote(movie_nm[:14])
    safe_date = urllib.parse.quote(str(open_dt))
    return f"https://placehold.co/300x420/1E293B/F8FAFC?text={safe_title}%0A({safe_date})"


def classify_season(month_num):
    """개봉 월을 기준으로 성수기/비수기 시즌을 분류합니다."""
    if month_num in (7, 8):
        return "여름 성수기\n(7~8월)"
    if month_num in (12, 1, 2):
        return "겨울 성수기\n(12~2월)"
    if month_num in (3, 4, 5, 6):
        return "봄 비수기\n(3~6월)"
    return "가을 비수기\n(9~11월)"


def classify_scale_tier(total_audi):
    """최종 누적 관객 수를 기준으로 흥행 규모(등급)를 분류합니다."""
    if total_audi >= 5_000_000:
        return "메가히트\n(500만↑)"
    if total_audi >= 1_000_000:
        return "중박 흥행\n(100~500만)"
    return "소규모\n(100만↓)"


def classify_screen_tier(avg_scrn):
    """초기(첫 주) 평균 상영 스크린 수를 기준으로 배급 규모 구간을 분류합니다."""
    if avg_scrn >= 1000:
        return "대규모 배급\n(1,000관↑)"
    if avg_scrn >= 500:
        return "중규모 배급\n(500~1,000관)"
    return "소규모 배급\n(500관↓)"


def draw_stacked_ratio_chart(ax, group_df, title_text):
    """최종 성적 100% 기준 [개봉 첫 주 유입 비율(%)] vs [7일 이후 뒷심 추가 비율(%)] 누적 막대그래프를 그립니다."""
    x_pos = np.arange(len(group_df))
    w1_pct = group_df["첫주비중"].values
    after_pct = 100.0 - w1_pct

    bars1 = ax.bar(x_pos, w1_pct, width=0.52, color="#3498DB", label="개봉 첫 주(1~7일) 유입 비율")
    bars2 = ax.bar(x_pos, after_pct, bottom=w1_pct, width=0.52, color="#F39C12", label="7일 이후 뒷심 추가 비율")

    for idx, (_, row) in enumerate(group_df.iterrows()):
        # 첫 주 영역 내부 텍스트
        if row["첫주비중"] >= 14:
            ax.text(
                idx,
                row["첫주비중"] / 2,
                f"첫 주\n{row['첫주비중']:.1f}%",
                ha="center",
                va="center",
                color="white",
                fontsize=8.5,
                fontweight="bold",
            )
        # 7일 이후 뒷심 영역 내부 텍스트
        after_val = 100.0 - row["첫주비중"]
        if after_val >= 14:
            ax.text(
                idx,
                row["첫주비중"] + after_val / 2,
                f"이후 추가\n+{after_val:.1f}%",
                ha="center",
                va="center",
                color="white",
                fontsize=8.5,
                fontweight="bold",
            )
        # 막대 상단 종합 요약 (편수 및 최종 확장 배수)
        ax.text(
            idx,
            102.5,
            f"최종 {row['평균배수']:.2f}배 확장\n({int(row['영화수'])}편 평균)",
            ha="center",
            va="bottom",
            color="#2C3E50",
            fontsize=8,
            fontweight="bold",
        )

    ax.set_xticks(x_pos)
    ax.set_xticklabels(group_df.index, fontsize=8.5)
    ax.set_ylim(0, 122)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.set_ylabel("최종 성적 대비 구성 비율 (%)")
    ax.legend(loc="lower right", fontsize=7.8, framealpha=0.9)
    ax.grid(axis="y", linestyle="--", alpha=0.4)


def collect_bulk_movies(api_key, start_date, end_date, max_detail_movies=120):
    """지정된 기간의 일별 박스오피스를 일괄 수집하고 영화별 첫 주·누적·스크린·시기 비율 지표를 집계합니다."""
    total_days = (end_date - start_date).days + 1
    if total_days <= 0:
        return pd.DataFrame()

    progress_bar = st.progress(0, text="1/2단계: 일별 박스오피스 대량 데이터 수집 중...")
    raw_records = []

    for i in range(total_days):
        cur_dt = start_date + datetime.timedelta(days=i)
        dt_str = cur_dt.strftime("%Y%m%d")
        daily_list = fetch_daily_boxoffice(api_key, dt_str)

        for item in daily_list:
            open_dt = item.get("openDt", "").strip()
            if not open_dt or open_dt == " ":
                continue
            raw_records.append({
                "movieCd": item.get("movieCd"),
                "movieNm": item.get("movieNm"),
                "openDt": open_dt,
                "viewDt": cur_dt,
                "audiCnt": int(item.get("audiCnt", 0)),
                "audiAcc": int(item.get("audiAcc", 0)),
                "scrnCnt": int(item.get("scrnCnt", 0)),
                "showCnt": int(item.get("showCnt", 0)),
                "rank": int(item.get("rank", 10)),
            })

        if (i + 1) % 3 == 0 or (i + 1) == total_days:
            progress_bar.progress(
                ((i + 1) / total_days) * 0.7,
                text=f"1/2단계: 일별 박스오피스 수집 중 ({i + 1}/{total_days}일 완료)",
            )

    if not raw_records:
        progress_bar.empty()
        return pd.DataFrame()

    df_raw = pd.DataFrame(raw_records)
    df_raw["openDt_dt"] = pd.to_datetime(df_raw["openDt"], errors="coerce")
    df_raw["viewDt_dt"] = pd.to_datetime(df_raw["viewDt"])
    df_raw = df_raw.dropna(subset=["openDt_dt"])

    df_raw = df_raw[
        (df_raw["openDt_dt"].dt.date >= start_date)
        & (df_raw["openDt_dt"].dt.date <= end_date - datetime.timedelta(days=6))
    ]
    if df_raw.empty:
        progress_bar.empty()
        return pd.DataFrame()

    df_raw["elapsed_days"] = (df_raw["viewDt_dt"] - df_raw["openDt_dt"]).dt.days + 1

    movie_rows = []
    for (m_cd, m_nm), grp in df_raw.groupby(["movieCd", "movieNm"]):
        grp = grp.sort_values("viewDt_dt")
        w1 = grp[(grp["elapsed_days"] >= 1) & (grp["elapsed_days"] <= 7)]
        if w1.empty:
            continue

        week1_audi = int(w1["audiCnt"].sum())
        total_audi = int(grp["audiAcc"].max())
        if week1_audi <= 0 or total_audi < week1_audi:
            total_audi = max(total_audi, week1_audi)

        after_audi = max(0, total_audi - week1_audi)
        avg_scrn = round(float(w1["scrnCnt"].mean()), 1)
        scrn_eff = round(week1_audi / avg_scrn, 1) if avg_scrn > 0 else 0.0
        week1_share = round((week1_audi / total_audi) * 100, 1) if total_audi > 0 else 0.0
        after_share = round(100.0 - week1_share, 1)
        multiplier = round(total_audi / week1_audi, 2) if week1_audi > 0 else 0.0
        open_dt_obj = grp["openDt_dt"].iloc[0]

        movie_rows.append({
            "영화코드": m_cd,
            "영화명": m_nm,
            "개봉일": open_dt_obj.strftime("%Y-%m-%d"),
            "개봉월": int(open_dt_obj.month),
            "개봉시즌": classify_season(int(open_dt_obj.month)),
            "개봉첫주관객수": week1_audi,
            "7일이후관객수": after_audi,
            "최종누적관객수": total_audi,
            "첫주관객비중(%)": week1_share,
            "7일이후비중(%)": after_share,
            "흥행배수(누적/첫주)": multiplier,
            "흥행규모등급": classify_scale_tier(total_audi),
            "초기평균스크린수": avg_scrn,
            "스크린배급등급": classify_screen_tier(avg_scrn),
            "첫주스크린당관객수": scrn_eff,
        })

    if not movie_rows:
        progress_bar.empty()
        return pd.DataFrame()

    df_movies = pd.DataFrame(movie_rows).sort_values("최종누적관객수", ascending=False).head(max_detail_movies).reset_index(drop=True)

    genres_list = []
    nations_list = []
    total_m = len(df_movies)

    for idx, row in df_movies.iterrows():
        _, nation, genre = fetch_movie_detail(api_key, row["영화코드"])
        genres_list.append(genre)
        nations_list.append(nation)
        if (idx + 1) % 5 == 0 or (idx + 1) == total_m:
            progress_bar.progress(
                0.7 + ((idx + 1) / total_m) * 0.3,
                text=f"2/2단계: 영화별 장르 정보 매핑 중 ({idx + 1}/{total_m}편)",
            )

    progress_bar.empty()
    df_movies["장르"] = genres_list
    df_movies["제작국가"] = nations_list
    return df_movies


def render_bulk_analysis_dashboard(df_bulk):
    """대량 수집된 다수 영화 데이터를 비율 중심으로 전환하여 4대 핵심 분석 시각화를 출력합니다."""
    st.subheader("🎛️ 대량 데이터 비교 조건 필터 (장르 & 초기 관객 수 범위)")

    f1, f2 = st.columns([1.3, 1.2])
    all_genres = sorted(df_bulk["장르"].unique().tolist())
    with f1:
        selected_genres = st.multiselect(
            "비교할 장르 선택 (복수 선택 가능)",
            options=all_genres,
            default=all_genres,
        )

    max_w1_man = max(1, int(np.ceil(df_bulk["개봉첫주관객수"].max() / 10000)))
    with f2:
        w1_range_man = st.slider(
            "개봉 첫 주 관객 수 범위 필터 (만 명)",
            min_value=0,
            max_value=max_w1_man,
            value=(0, max_w1_man),
        )

    filtered_df = df_bulk[
        (df_bulk["장르"].isin(selected_genres))
        & (df_bulk["개봉첫주관객수"] >= w1_range_man[0] * 10000)
        & (df_bulk["개봉첫주관객수"] <= w1_range_man[1] * 10000)
    ].copy()

    if filtered_df.empty:
        st.warning("선택한 장르 및 초기 관객 수 범위에 해당하는 영화가 없습니다. 필터 조건을 넓혀 주세요.")
        return

    if len(filtered_df) >= 2 and filtered_df["개봉첫주관객수"].std() > 0 and filtered_df["최종누적관객수"].std() > 0:
        corr_r = float(np.corrcoef(filtered_df["개봉첫주관객수"], filtered_df["최종누적관객수"])[0, 1])
        r_squared = corr_r ** 2
    else:
        corr_r, r_squared = 0.0, 0.0

    avg_w1_share = filtered_df["첫주관객비중(%)"].mean()
    avg_after_share = 100.0 - avg_w1_share
    avg_mult = filtered_df["흥행배수(누적/첫주)"].mean()

    # 1. 상단 핵심 비율 요약 지표 4종
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("분석 대상 영화 수", f"{len(filtered_df)} 편", f"전체 {len(df_bulk)}편 중 선택")
    k2.metric("첫 주 vs 최종 누적 상관계수(r)", f"{corr_r:.3f}", f"설명력 R² = {r_squared:.1%}")
    k3.metric("최종 성적 구성 비율 (첫 주 : 이후)", f"{avg_w1_share:.1f}% : {avg_after_share:.1f}%", f"첫 주 대비 평균 {avg_mult:.2f}배 확장")
    k4.metric("평균 스크린당 첫 주 효율", f"{filtered_df['첫주스크린당관객수'].mean():,.0f} 명/관", f"평균 {filtered_df['초기평균스크린수'].mean():,.0f}관 배급")

    st.divider()

    # 2. 4대 핵심 분석 그래프 (비율 및 확장 배수 중심 2x2 그리드)
    row1_col1, row1_col2 = st.columns(2)

    # [분석 1] 개봉 첫 주 관객 수와 최종 누적 관객 수 상관관계 (배수 가이드라인 포함)
    with row1_col1:
        st.markdown("#### 1. 첫 주 관객 수 → 최종 누적 관객 확장 상관관계")
        fig1, ax1 = plt.subplots(figsize=(6, 4.4))

        top_genres = filtered_df["장르"].value_counts().head(6).index.tolist()
        palette = ["#E74C3C", "#3498DB", "#2ECC71", "#9B59B6", "#F39C12", "#1ABC9C"]

        for idx, g_name in enumerate(top_genres):
            sub = filtered_df[filtered_df["장르"] == g_name]
            ax1.scatter(
                sub["개봉첫주관객수"] / 10000,
                sub["최종누적관객수"] / 10000,
                label=g_name,
                color=palette[idx % len(palette)],
                alpha=0.82,
                s=48,
            )

        other_sub = filtered_df[~filtered_df["장르"].isin(top_genres)]
        if not other_sub.empty:
            ax1.scatter(
                other_sub["개봉첫주관객수"] / 10000,
                other_sub["최종누적관객수"] / 10000,
                label="기타 장르",
                color="#95A5A6",
                alpha=0.6,
                s=35,
            )

        x_all = filtered_df["개봉첫주관객수"] / 10000
        y_all = filtered_df["최종누적관객수"] / 10000
        x_max = max(x_all.max(), 1)
        x_grid = np.linspace(0, x_max, 100)

        # 배수 기준 가이드라인 (1배: 첫 주 이후 추가 유입 없음, 2배: 첫 주 비중 50%, 3배: 첫 주 비중 33%)
        ax1.plot(x_grid, x_grid * 1.0, color="#BDC3C7", linestyle=":", linewidth=1.2, label="1배선 (첫 주 100%)")
        ax1.plot(x_grid, x_grid * 2.0, color="#7F8C8D", linestyle="-.", linewidth=1.2, label="2배선 (첫 주 50%)")
        ax1.plot(x_grid, x_grid * 3.0, color="#34495E", linestyle="--", linewidth=1.2, label="3배선 (첫 주 33%)")

        ax1.set_xlabel("개봉 첫 주 관객 수 (만 명)")
        ax1.set_ylabel("최종 누적 관객 수 (만 명)")
        ax1.legend(fontsize=7.5, loc="upper left", ncol=2)
        ax1.grid(True, linestyle="--", alpha=0.4)
        plt.tight_layout()
        st.pyplot(fig1)

    # [분석 2] 흥행 규모(등급)별 최종 성적 구성 비율 (첫 주 % vs 7일 이후 %)
    with row1_col2:
        st.markdown("#### 2. 흥행 규모(등급)별 최종 성적 구성 비율 (첫 주 vs 7일 이후)")
        tier_order = ["메가히트\n(500만↑)", "중박 흥행\n(100~500만)", "소규모\n(100만↓)"]
        tier_grp = filtered_df.groupby("흥행규모등급").agg(
            영화수=("영화코드", "count"),
            첫주비중=("첫주관객비중(%)", "mean"),
            평균배수=("흥행배수(누적/첫주)", "mean"),
        ).reindex(tier_order).dropna()

        fig2, ax2 = plt.subplots(figsize=(6, 4.4))
        draw_stacked_ratio_chart(ax2, tier_grp, "흥행 규모(등급)별 구성 비율")
        plt.tight_layout()
        st.pyplot(fig2)

    row2_col1, row2_col2 = st.columns(2)

    # [분석 3] 초기 스크린 수 규모별 최종 성적 구성 비율 (첫 주 % vs 7일 이후 %)
    with row2_col1:
        st.markdown("#### 3. 초기 스크린 수 규모별 최종 성적 구성 비율 (첫 주 vs 7일 이후)")
        scrn_order = ["대규모 배급\n(1,000관↑)", "중규모 배급\n(500~1,000관)", "소규모 배급\n(500관↓)"]
        scrn_grp = filtered_df.groupby("스크린배급등급").agg(
            영화수=("영화코드", "count"),
            첫주비중=("첫주관객비중(%)", "mean"),
            평균배수=("흥행배수(누적/첫주)", "mean"),
        ).reindex(scrn_order).dropna()

        fig3, ax3 = plt.subplots(figsize=(6, 4.4))
        draw_stacked_ratio_chart(ax3, scrn_grp, "초기 스크린 수 규모별 구성 비율")
        plt.tight_layout()
        st.pyplot(fig3)

    # [분석 4] 개봉 시기(성수기·비수기)별 최종 성적 구성 비율 (첫 주 % vs 7일 이후 %)
    with row2_col2:
        st.markdown("#### 4. 개봉 시기(성수기·비수기)별 최종 성적 구성 비율 (첫 주 vs 7일 이후)")
        season_order = ["여름 성수기\n(7~8월)", "겨울 성수기\n(12~2월)", "봄 비수기\n(3~6월)", "가을 비수기\n(9~11월)"]
        season_grp = filtered_df.groupby("개봉시즌").agg(
            영화수=("영화코드", "count"),
            첫주비중=("첫주관객비중(%)", "mean"),
            평균배수=("흥행배수(누적/첫주)", "mean"),
        ).reindex(season_order).dropna()

        fig4, ax4 = plt.subplots(figsize=(6, 4.4))
        draw_stacked_ratio_chart(ax4, season_grp, "개봉 시기별 구성 비율")
        plt.tight_layout()
        st.pyplot(fig4)

    # 3. 장르별 비율 요약 표 & 전체 영화 원본 데이터 표 + CSV 다운로드
    st.divider()
    t_genre, t_movies = st.tabs(["🎭 장르별 첫 주 vs 최종 성적 비율 요약 표", "📋 필터링된 전체 영화 데이터 목록"])

    with t_genre:
        genre_summary = filtered_df.groupby("장르").agg(
            분석영화수=("영화코드", "count"),
            평균첫주비중=("첫주관객비중(%)", "mean"),
            평균7일이후비중=("7일이후비중(%)", "mean"),
            평균흥행배수=("흥행배수(누적/첫주)", "mean"),
            평균스크린당관객=("첫주스크린당관객수", "mean"),
            평균최종누적=("최종누적관객수", "mean"),
        ).sort_values("평균흥행배수", ascending=False).reset_index()

        genre_summary["평균첫주비중"] = genre_summary["평균첫주비중"].round(1)
        genre_summary["평균7일이후비중"] = genre_summary["평균7일이후비중"].round(1)
        genre_summary["평균흥행배수"] = genre_summary["평균흥행배수"].round(2)
        genre_summary["평균스크린당관객"] = genre_summary["평균스크린당관객"].round(0).astype(int)
        genre_summary["평균최종누적"] = genre_summary["평균최종누적"].round(0).astype(int)
        genre_summary.columns = [
            "장르",
            "분석 영화 수(편)",
            "첫 주 유입 비율(%)",
            "7일 이후 추가 비율(%)",
            "최종 확장 배수(누적÷첫주)",
            "스크린당 첫 주 관객(명)",
            "평균 최종 누적 관객(명)",
        ]
        st.dataframe(genre_summary, use_container_width=True, hide_index=True)

    with t_movies:
        clean_df = filtered_df.copy()
        clean_df["개봉시즌"] = clean_df["개봉시즌"].str.replace("\n", " ")
        clean_df["흥행규모등급"] = clean_df["흥행규모등급"].str.replace("\n", " ")
        display_cols = [
            "영화명", "개봉일", "개봉시즌", "장르", "흥행규모등급",
            "첫주관객비중(%)", "7일이후비중(%)", "흥행배수(누적/첫주)",
            "개봉첫주관객수", "최종누적관객수", "초기평균스크린수", "첫주스크린당관객수",
        ]
        st.dataframe(clean_df[display_cols], use_container_width=True, hide_index=True)

        csv_export = clean_df[display_cols].to_csv(index=False).encode("utf-8-sig")
        st.download_button(
            label="📥 대량 비율 분석 결과 CSV 다운로드",
            data=csv_export,
            file_name="kobis_ratio_movie_analysis.csv",
            mime="text/csv",
        )


def fetch_single_movie_timeseries(api_key, movie_nm, open_dt, movie_cd="", track_days=21):
    """선택한 단일 영화 1편에 대해 KOBIS OpenAPI로 개봉 직후부터 일자별 관객 수 및 순위 추이를 수집합니다."""
    open_dt_clean = re.sub(r"[^0-9]", "", str(open_dt))
    if len(open_dt_clean) != 8:
        return pd.DataFrame()

    start_date = datetime.datetime.strptime(open_dt_clean, "%Y%m%d").date()
    yesterday = datetime.date.today() - datetime.timedelta(days=1)
    end_date = min(start_date + datetime.timedelta(days=track_days - 1), yesterday)

    if start_date > yesterday:
        return pd.DataFrame()

    total_days = (end_date - start_date).days + 1
    progress_bar = st.progress(0, text=f"[{movie_nm}] 개봉 직후 일별 박스오피스 및 순위 수집 중...")
    records = []

    for i in range(total_days):
        cur_dt = start_date + datetime.timedelta(days=i)
        dt_str = cur_dt.strftime("%Y%m%d")
        daily_list = fetch_daily_boxoffice(api_key, dt_str)

        for item in daily_list:
            is_same_code = movie_cd and (item.get("movieCd") == movie_cd)
            is_same_name = item.get("movieNm", "").strip() == movie_nm.strip()
            if is_same_code or is_same_name:
                records.append({
                    "영화명": item.get("movieNm"),
                    "개봉일": item.get("openDt"),
                    "조회일_dt": pd.to_datetime(cur_dt),
                    "개봉경과일": i + 1,
                    "순위": int(item.get("rank", 0)),
                    "일별관객수": int(item.get("audiCnt", 0)),
                    "누적관객수": int(item.get("audiAcc", 0)),
                    "매출액": int(item.get("salesAmt", 0)),
                    "상영횟수": int(item.get("showCnt", 0)),
                })
                break

        progress_bar.progress((i + 1) / total_days, text=f"[{movie_nm}] 일별 추이·순위 수집 중 ({i + 1}/{total_days}일차)")

    progress_bar.empty()
    if not records:
        return pd.DataFrame()

    df_trend = pd.DataFrame(records).sort_values("조회일_dt").reset_index(drop=True)
    df_trend["일별증감률"] = df_trend["일별관객수"].pct_change() * 100
    return df_trend


def render_genre_section(movie_nm, genre, nation, multiplier):
    """단일 영화 분석 내 장르 연관성 전용 섹션을 출력합니다."""
    genre_avg_mult, genre_type = get_genre_benchmark(genre)
    diff_mult = round(multiplier - genre_avg_mult, 2)
    genre_eval = (
        f"동일 장르 평균({genre_avg_mult}배)보다 +{diff_mult}배 높아 장기 흥행(뒷심)이 강한 편입니다."
        if diff_mult >= 0
        else f"동일 장르 평균({genre_avg_mult}배) 대비 {diff_mult}배로 개봉 초반 화력에 더 집중된 흐름입니다."
    )

    with st.container(border=True):
        st.subheader(f"🎭 장르 연관성 분석: [{genre}]")
        left_col, right_col = st.columns([1.15, 1.35])

        with left_col:
            gm1, gm2, gm3 = st.columns(3)
            gm1.metric("대표 장르", genre, nation)
            gm2.metric("장르 흥행 성향", genre_type)
            gm3.metric("흥행 배수 비교", f"{multiplier}배", f"장르평균 {genre_avg_mult}배 ({diff_mult:+.2f})")

            genre_table = pd.DataFrame([
                {"구분": f"선택 영화 《{movie_nm}》", "장르": genre, "흥행 배수 (누적÷첫주)": f"{multiplier}배", "특징": "실제 측정치"},
                {"구분": f"[{genre}] 장르 평균 기준", "장르": genre, "흥행 배수 (누적÷첫주)": f"{genre_avg_mult}배", "특징": genre_type},
            ])
            st.dataframe(genre_table, use_container_width=True, hide_index=True)
            st.info(f"💡 **장르 분석 요약:** {genre_eval}")

        with right_col:
            benchmarks = get_genre_benchmarks_dict()
            if genre not in benchmarks:
                benchmarks[genre] = (genre_avg_mult, genre_type)

            g_names = list(benchmarks.keys())
            g_vals = [benchmarks[g][0] for g in g_names]
            bar_colors = ["#E74C3C" if g == genre else "#BDC3C7" for g in g_names]

            fig_g, ax_g = plt.subplots(figsize=(6, 3.6))
            bars = ax_g.barh(g_names, g_vals, color=bar_colors, height=0.65)
            ax_g.axvline(multiplier, color="#2980B9", linestyle="--", linewidth=1.8, label=f"《{movie_nm}》 실제 배수 ({multiplier}배)")

            for bar, val, g_name in zip(bars, g_vals, g_names):
                weight = "bold" if g_name == genre else "normal"
                ax_g.text(val + 0.04, bar.get_y() + bar.get_height() / 2, f"{val:.2f}배", va="center", fontsize=8, fontweight=weight)

            ax_g.set_xlim(0, max(max(g_vals), multiplier) + 0.55)
            ax_g.set_xlabel("흥행 배수 (최종 누적 관객 ÷ 개봉 첫 주 관객)")
            ax_g.set_title(f"장르별 평균 흥행 배수 비교 (빨간색: 선택 영화 장르 [{genre}])", fontsize=10)
            ax_g.tick_params(axis="y", labelsize=8.5)
            ax_g.legend(loc="lower right", fontsize=8.5)
            ax_g.grid(axis="x", linestyle="--", alpha=0.4)
            plt.tight_layout()
            st.pyplot(fig_g)


def render_single_movie_analysis(api_key, selected_movie, track_days):
    """선택한 단 하나의 영화에 대해 비율 구성 그래프, 장르 전용 섹션, 상세 표 및 추이 그래프를 출력합니다."""
    movie_nm = selected_movie["movieNm"]
    movie_cd = selected_movie.get("movieCd", "")
    open_dt = selected_movie.get("openDt", "")

    if movie_cd:
        detail_open_dt, nation, genre = fetch_movie_detail(api_key, movie_cd)
        if detail_open_dt:
            open_dt = detail_open_dt
    else:
        nation, genre = "기타", "기타"

    df_trend = fetch_single_movie_timeseries(api_key, movie_nm, open_dt, movie_cd, track_days)

    st.divider()
    st.subheader(f"🎬 선택 영화 집중 분석: 《{movie_nm}》 ({open_dt} 개봉)")

    if df_trend.empty:
        st.warning(
            f"《{movie_nm}》({open_dt} 개봉)의 일별 박스오피스 상위권 집계 기록이 없습니다. "
            "미개봉작이거나 개봉 당시 일별 박스오피스 10위권 밖이었던 작품일 수 있습니다."
        )
        return

    day1_df = df_trend[df_trend["개봉경과일"] == 1]
    day1_audi = int(day1_df["일별관객수"].sum()) if not day1_df.empty else int(df_trend["일별관객수"].iloc[0])

    week1_df = df_trend[(df_trend["개봉경과일"] >= 1) & (df_trend["개봉경과일"] <= 7)]
    week1_audi = int(week1_df["일별관객수"].sum()) if not week1_df.empty else int(df_trend.head(7)["일별관객수"].sum())

    after_df = df_trend[df_trend["개봉경과일"] > 7]
    total_audi = int(df_trend["누적관객수"].max())
    after_week1_audi = max(0, total_audi - week1_audi)

    w1_pct = round((week1_audi / total_audi) * 100, 1) if total_audi > 0 else 0.0
    after_pct = round(100.0 - w1_pct, 1)
    multiplier = round(total_audi / week1_audi, 2) if week1_audi > 0 else 0.0

    valid_ranks = df_trend["순위"].dropna()
    best_rank = f"{int(valid_ranks.min())}위" if not valid_ranks.empty else "-"
    day1_rank = f"{int(day1_df['순위'].iloc[0])}위" if (not day1_df.empty and pd.notna(day1_df["순위"].iloc[0])) else (
        f"{int(valid_ranks.iloc[0])}위" if not valid_ranks.empty else "-"
    )
    week1_ranks = week1_df["순위"].dropna()
    week1_avg_rank = f"{week1_ranks.mean():.1f}위" if not week1_ranks.empty else "-"

    after_ranks = after_df["순위"].dropna()
    after_avg_rank = f"{after_ranks.mean():.1f}위" if not after_ranks.empty else "집계기간 외"

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("개봉 첫날 성적 / 순위", f"{day1_audi:,} 명", f"첫날 {day1_rank}")
    m2.metric("첫 주(1~7일) 유입 비율", f"{w1_pct}% ({week1_audi:,}명)", f"평균 {week1_avg_rank}")
    m3.metric("7일 이후 추가 유입 비율", f"{after_pct}% ({after_week1_audi:,}명)", f"이후 {after_avg_rank}")
    m4.metric("최종 누적 / 확장 배수", f"{total_audi:,} 명", f"첫 주 대비 {multiplier}배 (최고 {best_rank})")

    render_genre_section(movie_nm, genre, nation, multiplier)

    tab_sum, tab_daily = st.tabs(["📊 구간별 비율 요약 표", "📅 일자별 관객 수 및 순위 상세 기록"])

    with tab_sum:
        summary_df = pd.DataFrame([{
            "영화명": movie_nm,
            "개봉일": open_dt,
            "장르": genre,
            "첫주유입비율(%)": w1_pct,
            "7일이후추가비율(%)": after_pct,
            "흥행배수(누적/첫주)": multiplier,
            "첫날순위": day1_rank,
            "첫주평균순위": week1_avg_rank,
            "7일이후평균순위": after_avg_rank,
            "개봉첫주관객수": week1_audi,
            "7일이후관객수": after_week1_audi,
            "누적관객수": total_audi,
        }])
        st.dataframe(summary_df, use_container_width=True, hide_index=True)

    with tab_daily:
        daily_view = df_trend[["개봉경과일", "조회일_dt", "순위", "일별관객수", "누적관객수", "일별증감률"]].copy()
        daily_view["조회일_dt"] = daily_view["조회일_dt"].dt.strftime("%Y-%m-%d")
        daily_view["순위"] = daily_view["순위"].apply(lambda r: f"{int(r)}위" if pd.notna(r) else "-")
        daily_view["일별증감률"] = daily_view["일별증감률"].apply(lambda g: f"{g:.1f}%" if pd.notna(g) else "-")
        daily_view.columns = ["개봉경과일(일차)", "날짜", "박스오피스 순위", "일별 관객 수", "누적 관객 수", "전일 대비 증감률"]
        st.dataframe(daily_view, use_container_width=True, hide_index=True)

    g1, g2, g3 = st.columns(3)

    # 그래프 1: 최종 성적 100% 구성 비율 막대그래프 (첫 주 % vs 7일 이후 %)
    with g1:
        st.markdown("#### 1. 최종 성적 구성 비율 (첫 주 vs 이후)")
        fig1, ax1 = plt.subplots(figsize=(5, 4))
        ax1.bar(["최종 성적\n구성 비율"], [w1_pct], width=0.42, color="#3498DB", label=f"첫 주 유입 ({w1_pct}%)")
        ax1.bar(["최종 성적\n구성 비율"], [after_pct], bottom=[w1_pct], width=0.42, color="#F39C12", label=f"7일 이후 추가 ({after_pct}%)")

        if w1_pct >= 10:
            ax1.text(0, w1_pct / 2, f"첫 주 유입\n{w1_pct}%\n({week1_audi/10000:,.1f}만)", ha="center", va="center", color="white", fontsize=9, fontweight="bold")
        if after_pct >= 10:
            ax1.text(0, w1_pct + after_pct / 2, f"7일 이후 추가\n+{after_pct}%\n({after_week1_audi/10000:,.1f}만)", ha="center", va="center", color="white", fontsize=9, fontweight="bold")

        ax1.text(0, 102, f"최종 누적 {total_audi/10000:,.1f}만명 (첫 주 대비 {multiplier}배)", ha="center", va="bottom", fontsize=8.5, fontweight="bold")
        ax1.set_ylim(0, 118)
        ax1.set_ylabel("구성 비율 (%)")
        ax1.legend(loc="lower right", fontsize=8)
        ax1.grid(axis="y", linestyle="--", alpha=0.4)
        plt.tight_layout()
        st.pyplot(fig1)

    with g2:
        st.markdown("#### 2. 일자별 관객 수 추이")
        fig2, ax2_bar = plt.subplots(figsize=(5, 4))
        max_day_idx = len(df_trend)
        first_week_end = min(6.5, max_day_idx - 0.5)
        if max_day_idx > 0:
            ax2_bar.axvspan(-0.5, first_week_end, color="#FEF9E7", alpha=0.8)

        x_labels = df_trend["개봉경과일"].astype(str) + "일차"
        ax2_bar.bar(x_labels, df_trend["일별관객수"] / 10000, color="#AED6F1", alpha=0.85, label="일별 관객")
        ax2_bar.set_ylabel("일별 관객 (만 명)", color="#2874A6")
        ax2_bar.tick_params(axis="x", rotation=45, labelsize=8)

        ax2_line = ax2_bar.twinx()
        ax2_line.plot(x_labels, df_trend["누적관객수"] / 10000, color="#D35400", marker="o", markersize=4, linewidth=2, label="누적 관객")
        ax2_line.set_ylabel("누적 관객 (만 명)", color="#D35400")
        ax2_bar.grid(True, linestyle="--", alpha=0.4)
        plt.tight_layout()
        st.pyplot(fig2)

    with g3:
        st.markdown("#### 3. 일자별 박스오피스 순위 추이")
        fig3, ax3 = plt.subplots(figsize=(5, 4))
        if max_day_idx > 0:
            ax3.axvspan(-0.5, first_week_end, color="#FEF9E7", alpha=0.8, label="개봉 첫 주(1~7일)")

        x_labels = df_trend["개봉경과일"].astype(str) + "일차"
        ranks_series = df_trend["순위"]
        ax3.plot(x_labels, ranks_series, color="#8E44AD", marker="s", markersize=5, linewidth=2.2)

        for idx, r_val in enumerate(ranks_series):
            if pd.notna(r_val):
                ax3.text(idx, r_val - 0.35, f"{int(r_val)}위", ha="center", va="bottom", fontsize=8, color="#5B2C6F", fontweight="bold")

        ax3.set_ylim(10.8, 0.3)
        ax3.set_yticks(range(1, 11))
        ax3.set_ylabel("박스오피스 순위 (위)")
        ax3.tick_params(axis="x", rotation=45, labelsize=8)
        ax3.grid(True, linestyle="--", alpha=0.5)
        plt.tight_layout()
        st.pyplot(fig3)


# ================= 메인 실행 영역 =================
set_korean_font()
st.title("🎬 영화 흥행 추이 분석")
st.caption("KOBIS OpenAPI 실시간 연동 — 첫 주 유입 비율(%) 대비 최종 성적 확장 구조 및 단일 영화 심층 분석")

if "selected_movie" not in st.session_state:
    st.session_state["selected_movie"] = None
if "bulk_df" not in st.session_state:
    st.session_state["bulk_df"] = pd.DataFrame()

with st.sidebar:
    st.header("⚙️ 공통 API 설정")
    api_key = st.text_input(
        "KOBIS API 인증키",
        value="cb4c899f3a92463b0f2245084c4bbe57",
        type="password",
    )
    kmdb_key = st.text_input(
        "KMDB 포스터 API 키 (선택)",
        value="",
        type="password",
    )

if not api_key.strip():
    st.info("왼쪽 사이드바에 KOBIS 인증키를 입력하고 버튼을 눌러주세요.")
else:
    mode_tab1, mode_tab2 = st.tabs(["📊 다수 영화 대량 비율 비교 (상관관계·등급·스크린·시기)", "🎬 단일 영화 심층 분석"])

    # ================= [탭 1] 다수 영화 대량 비교 분석 =================
    with mode_tab1:
        st.markdown("기간이나 영화 수가 달라져도 왜곡 없이 비교할 수 있도록 **최종 성적 100% 기준 [첫 주 유입 비율 %] vs [7일 이후 뒷심 추가 비율 %]**로 분석합니다.")
        yesterday = datetime.date.today() - datetime.timedelta(days=1)
        default_start = yesterday - datetime.timedelta(days=180)

        c1, c2, c3, c4 = st.columns([1.2, 1.2, 1.1, 1.1])
        bulk_start = c1.date_input("수집 시작일", value=default_start, max_value=yesterday)
        bulk_end = c2.date_input("수집 종료일", value=yesterday, max_value=yesterday)
        max_movies = c3.slider("최대 장르 매핑 영화 수", min_value=20, max_value=150, value=60, step=10)
        with c4:
            st.write("")
            st.write("")
            bulk_run_btn = st.button("🚀 대량 데이터 수집 및 비율 분석", type="primary", use_container_width=True)

        if bulk_run_btn:
            if bulk_start >= bulk_end:
                st.warning("수집 시작일은 종료일보다 이전 날짜여야 합니다.")
            else:
                try:
                    st.session_state["bulk_df"] = collect_bulk_movies(api_key.strip(), bulk_start, bulk_end, max_movies)
                except ValueError as ve:
                    st.error(f"인증키 또는 API 응답 오류: {ve}")
                except requests.exceptions.RequestException as re_err:
                    st.error(f"네트워크 연결 오류가 발생했습니다: {re_err}")
                except Exception as e:
                    st.error(f"대량 데이터 처리 중 오류가 발생했습니다: {e}")

        if not st.session_state["bulk_df"].empty:
            render_bulk_analysis_dashboard(st.session_state["bulk_df"])
        else:
            st.info("위에서 수집 기간을 설정하고 [🚀 대량 데이터 수집 및 비율 분석] 버튼을 눌러주세요.")

    # ================= [탭 2] 단일 영화 심층 분석 =================
    with mode_tab2:
        sc1, sc2 = st.columns([1, 2])
        with sc1:
            track_days = st.slider("개봉 후 추적 분석 일수", min_value=7, max_value=30, value=21)
            select_mode = st.radio(
                "영화 선택 방법",
                ["① 영화명 직접 검색", "② 개봉 연도(2023~2026)·월 포스터 선택"],
            )

        with sc2:
            if select_mode == "① 영화명 직접 검색":
                search_keyword = st.text_input("영화 제목 입력", placeholder="예: 파묘, 범죄도시4, 서울의 봄")
                search_btn = st.button("영화 검색 및 분석", type="primary")
                if search_btn:
                    if not search_keyword.strip():
                        st.warning("검색할 영화 제목을 입력해 주세요.")
                    else:
                        try:
                            url = "http://www.kobis.or.kr/kobisopenapi/webservice/rest/movie/searchMovieList.json"
                            res = requests.get(
                                url,
                                params={"key": api_key.strip(), "movieNm": search_keyword.strip(), "itemPerPage": "20"},
                                timeout=10,
                            )
                            res.raise_for_status()
                            data = res.json()
                            if "faultInfo" in data:
                                raise ValueError(data["faultInfo"].get("message", "API 인증키 오류입니다."))

                            candidates = []
                            for m in data.get("movieListResult", {}).get("movieList", []):
                                o_dt = m.get("openDt", "")
                                if o_dt and o_dt[:4] >= "2023":
                                    fmt_dt = f"{o_dt[:4]}-{o_dt[4:6]}-{o_dt[6:]}" if len(o_dt) == 8 else o_dt
                                    candidates.append({
                                        "movieCd": m.get("movieCd", ""),
                                        "movieNm": m.get("movieNm", ""),
                                        "openDt": fmt_dt,
                                    })

                            if not candidates:
                                st.warning(f"2023년 이후 개봉작 중 '{search_keyword}'에 해당하는 영화를 찾지 못했습니다.")
                            elif len(candidates) == 1:
                                st.session_state["selected_movie"] = candidates[0]
                            else:
                                st.markdown(f"**🔍 '{search_keyword}' 검색 결과 (분석할 영화 1편을 선택하세요)**")
                                cols = st.columns(min(len(candidates), 4))
                                for idx, cand in enumerate(candidates[:8]):
                                    with cols[idx % 4]:
                                        poster_url = get_poster_url(cand["movieNm"], cand["openDt"], kmdb_key)
                                        st.image(poster_url, use_container_width=True)
                                        st.markdown(f"**{cand['movieNm']}**  \n개봉일: {cand['openDt']}")
                                        if st.button("이 영화 분석하기", key=f"search_sel_{idx}", use_container_width=True):
                                            st.session_state["selected_movie"] = cand
                        except Exception as e:
                            st.error(f"검색 중 오류가 발생했습니다: {e}")
            else:
                cy, cm = st.columns(2)
                sel_year = cy.selectbox("개봉 연도", [2023, 2024, 2025, 2026], index=1)
                sel_month = cm.selectbox("개봉 월", list(range(1, 13)), index=0)

                try:
                    target_ym_compact = f"{sel_year}{sel_month:02d}"
                    movie_cards = []
                    api_movies = fetch_movie_list_by_year(api_key.strip(), sel_year)
                    for m in api_movies:
                        o_dt = m.get("openDt", "")
                        if o_dt.startswith(target_ym_compact):
                            fmt_dt = f"{o_dt[:4]}-{o_dt[4:6]}-{o_dt[6:]}" if len(o_dt) == 8 else o_dt
                            movie_cards.append({
                                "movieCd": m.get("movieCd", ""),
                                "movieNm": m.get("movieNm", ""),
                                "openDt": fmt_dt,
                            })

                    if not movie_cards:
                        st.warning(f"{sel_year}년 {sel_month}월에 등록된 개봉 영화 데이터가 없습니다.")
                    else:
                        cols = st.columns(4)
                        for idx, m_item in enumerate(movie_cards[:12]):
                            with cols[idx % 4]:
                                poster_url = get_poster_url(m_item["movieNm"], m_item["openDt"], kmdb_key)
                                st.image(poster_url, use_container_width=True)
                                st.markdown(f"**{m_item['movieNm']}**  \n개봉일: {m_item['openDt']}")
                                if st.button("이 영화 분석하기", key=f"poster_sel_{sel_year}_{sel_month}_{idx}", use_container_width=True):
                                    st.session_state["selected_movie"] = m_item
                except Exception as e:
                    st.error(f"목록 조회 중 오류가 발생했습니다: {e}")

        if st.session_state["selected_movie"] is not None:
            try:
                render_single_movie_analysis(
                    api_key.strip(),
                    st.session_state["selected_movie"],
                    track_days,
                )
            except Exception as e:
                st.error(f"단일 영화 분석 중 오류가 발생했습니다: {e}")