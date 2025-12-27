import streamlit as st
import requests
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import time
import hashlib
import hmac
import base64
import json
from datetime import datetime, timedelta
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

# 페이지 설정
st.set_page_config(
    page_title="네이버 키워드 분석 도구",
    page_icon="🔍",
    layout="wide"
)

# 사이드바 메뉴
st.sidebar.title("📊 네이버 키워드 분석 도구")
menu = st.sidebar.radio(
    "메뉴 선택",
    ["🔍 키워드 검색", "📈 검색 트렌드", "📝 블로그 순위"],
    index=0
)

st.sidebar.markdown("---")

# API 인증 정보 (사이드바)
st.sidebar.header("⚙️ API 설정")

# 기본값 설정 - 네이버 광고 API
DEFAULT_API_KEY = "0100000000720b8601623b92e92433440258a31062add47df692c70524dafe0f8ae5328e67"
DEFAULT_SECRET_KEY = "AQAAAAByC4YBYjuS6SQzRAJYoxBiCN4uEZ491Ehq4pbZ9AAvWw=="
DEFAULT_CUSTOMER_ID = "2365830"

# 네이버 데이터랩 API
DEFAULT_CLIENT_ID = "fHjJAVxRgpzKA4OXJNIk"
DEFAULT_CLIENT_SECRET = "GbnwMKnLCE"

api_key = st.sidebar.text_input("API Key (엑세스라이선스)", value=DEFAULT_API_KEY, type="password")
secret_key = st.sidebar.text_input("Secret Key (비밀키)", value=DEFAULT_SECRET_KEY, type="password")
customer_id = st.sidebar.text_input("Customer ID (계정번호)", value=DEFAULT_CUSTOMER_ID)

st.sidebar.markdown("---")
st.sidebar.subheader("📈 데이터랩 API")
client_id = st.sidebar.text_input("Client ID", value=DEFAULT_CLIENT_ID, type="password")
client_secret = st.sidebar.text_input("Client Secret", value=DEFAULT_CLIENT_SECRET, type="password")

# 로그 저장을 위한 세션 상태 초기화
if 'logs' not in st.session_state:
    st.session_state.logs = []

# 로그 추가 함수
def add_log(message, log_type="INFO"):
    timestamp = datetime.now().strftime("%H:%M:%S")
    icon = {"INFO": "ℹ️", "SUCCESS": "✅", "ERROR": "❌", "WARNING": "⚠️"}.get(log_type, "📝")
    log_entry = f"[{timestamp}] {icon} {message}"
    st.session_state.logs.append(log_entry)
    if len(st.session_state.logs) > 50:
        st.session_state.logs = st.session_state.logs[-50:]

# 사이드바 로그창
st.sidebar.markdown("---")
st.sidebar.header("📋 로그")

if st.sidebar.button("🗑️ 로그 지우기"):
    st.session_state.logs = []

log_container = st.sidebar.container(height=300)
with log_container:
    if st.session_state.logs:
        for log in reversed(st.session_state.logs):
            st.text(log)
    else:
        st.text("로그가 없습니다.")

# ============================================
# 공통 함수들
# ============================================

class Signature:
    @staticmethod
    def generate(timestamp, method, uri, secret_key):
        message = "{}.{}.{}".format(timestamp, method, uri)
        hash = hmac.new(bytes(secret_key, "utf-8"), bytes(message, "utf-8"), hashlib.sha256)
        hash.hexdigest()
        return base64.b64encode(hash.digest())

def get_header(method, uri, api_key, secret_key, customer_id):
    timestamp = str(round(time.time() * 1000))
    signature = Signature.generate(timestamp, method, uri, secret_key)
    return {
        'Content-Type': 'application/json; charset=UTF-8',
        'X-Timestamp': timestamp,
        'X-API-KEY': api_key,
        'X-Customer': str(customer_id),
        'X-Signature': signature
    }

def get_keyword_results(hint_keywords, api_key, secret_key, customer_id):
    BASE_URL = 'https://api.naver.com'
    uri = '/keywordstool'
    method = 'GET'
    
    add_log(f"API 요청 시작: {hint_keywords}", "INFO")
    
    params = {'hintKeywords': hint_keywords, 'showDetail': '1'}
    
    try:
        start_time = time.time()
        response = requests.get(BASE_URL + uri, params=params,
                                headers=get_header(method, uri, api_key, secret_key, customer_id))
        elapsed_time = round(time.time() - start_time, 2)
        
        add_log(f"응답 수신 완료 (소요시간: {elapsed_time}초)", "INFO")
        
        if response.status_code == 200:
            data = response.json()
            if 'keywordList' in data:
                add_log(f"데이터 파싱 성공: {len(data['keywordList'])}개 키워드 발견", "SUCCESS")
                return pd.DataFrame(data['keywordList']), None
            else:
                add_log("키워드 리스트를 찾을 수 없습니다.", "ERROR")
                return None, "키워드 리스트를 찾을 수 없습니다."
        else:
            add_log(f"API 오류: {response.status_code}", "ERROR")
            return None, f"API 오류: {response.status_code} - {response.text}"
    except Exception as e:
        add_log(f"요청 오류: {str(e)}", "ERROR")
        return None, f"요청 오류: {str(e)}"

def get_naver_autocomplete_keywords(keyword_list):
    add_log("네이버 자동완성어 추출 시작", "INFO")
    
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
    final = {}
    
    for keyword in keyword_list:
        add_log(f"'{keyword}' 자동완성어 수집 중...", "INFO")
        url = f'https://ac.search.naver.com/nx/ac?q={keyword}&con=0&frm=nv&ans=2&r_format=json&r_enc=UTF-8&r_unicode=0&t_koreng=1&run=2&rev=4&q_enc=UTF-8&st=100&_callback=_jsonp_5'
        
        try:
            response = requests.get(url, headers=headers)
            if response.status_code == 200:
                json_string = response.text.split('(', 1)[1].rsplit(')', 1)[0]
                auto_keywords = json.loads(json_string)
                
                keywords = []
                for auto_words in auto_keywords.get('items', []):
                    for word in auto_words:
                        if word[0] and word[0] != keyword:
                            keywords.append(word[0])
                
                keywords = list(dict.fromkeys(keywords))
                if keywords:
                    add_log(f"'{keyword}': {len(keywords)}개 자동완성어 발견", "SUCCESS")
                final[keyword] = keywords
            else:
                final[keyword] = []
        except Exception as e:
            add_log(f"'{keyword}' 오류: {str(e)}", "ERROR")
            final[keyword] = []
    
    add_log("자동완성어 추출 완료", "SUCCESS")
    
    if final:
        max_len = max(len(v) for v in final.values()) if any(final.values()) else 0
        if max_len > 0:
            for key in final:
                final[key] = final[key] + [''] * (max_len - len(final[key]))
            return pd.DataFrame(final), None
    return None, "자동완성어를 찾을 수 없습니다."

def get_naver_related_keywords(keyword_list):
    add_log("네이버 연관검색어 크롤링 시작", "INFO")
    
    chrome_options = Options()
    chrome_options.add_argument("--headless")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
    
    try:
        driver = webdriver.Chrome(options=chrome_options)
        add_log("Chrome 드라이버 시작 성공", "SUCCESS")
    except Exception as e:
        add_log(f"Chrome 드라이버 시작 실패: {str(e)}", "ERROR")
        return None, f"Chrome 드라이버 오류: {str(e)}"
    
    final = {}
    
    try:
        for keyword in keyword_list:
            add_log(f"'{keyword}' 연관검색어 수집 중...", "INFO")
            driver.get(f"https://search.naver.com/search.naver?query={keyword}")
            time.sleep(2)
            
            temp = []
            selectors = [".lst_related_srch li", ".related_srch .keyword", "[class*='related'] li"]
            
            for selector in selectors:
                try:
                    searches = driver.find_elements(By.CSS_SELECTOR, selector)
                    if searches:
                        for item in searches:
                            result = item.text.strip()
                            if result and result != keyword:
                                temp.append(result)
                        break
                except:
                    continue
            
            if temp:
                add_log(f"'{keyword}': {len(temp)}개 연관검색어 발견", "SUCCESS")
            final[keyword] = temp
        
        driver.quit()
        add_log("크롤링 완료", "SUCCESS")
        
        max_len = max(len(v) for v in final.values()) if final else 0
        for key in final:
            final[key] = final[key] + [''] * (max_len - len(final[key]))
        
        return pd.DataFrame(final), None
    except Exception as e:
        driver.quit()
        add_log(f"크롤링 오류: {str(e)}", "ERROR")
        return None, f"크롤링 오류: {str(e)}"

def get_naver_trend(keywords_groups, start_date, end_date, time_unit, device, gender, ages, client_id, client_secret):
    add_log("네이버 데이터랩 API 요청 시작", "INFO")
    
    url = "https://openapi.naver.com/v1/datalab/search"
    
    keyword_groups = []
    for group in keywords_groups:
        keyword_groups.append({
            "groupName": group["name"],
            "keywords": group["keywords"]
        })
    
    body = {
        "startDate": start_date,
        "endDate": end_date,
        "timeUnit": time_unit,
        "keywordGroups": keyword_groups
    }
    
    if device != "전체":
        body["device"] = "pc" if device == "PC" else "mo"
    if gender != "전체":
        body["gender"] = "m" if gender == "남성" else "f"
    if ages:
        body["ages"] = ages
    
    headers = {
        "X-Naver-Client-Id": client_id,
        "X-Naver-Client-Secret": client_secret,
        "Content-Type": "application/json"
    }
    
    try:
        response = requests.post(url, headers=headers, data=json.dumps(body))
        
        if response.status_code == 200:
            add_log("데이터랩 API 요청 성공", "SUCCESS")
            return response.json(), None
        else:
            add_log(f"API 오류: {response.status_code}", "ERROR")
            return None, f"API 오류: {response.status_code} - {response.text}"
    except Exception as e:
        add_log(f"요청 오류: {str(e)}", "ERROR")
        return None, f"요청 오류: {str(e)}"

def get_blog_rank(search_queries, target_blog_links, max_scroll_attempts=7):
    """네이버 View 탭에서 블로그 순위를 확인하는 함수"""
    from selenium.common.exceptions import NoSuchElementException
    
    add_log("블로그 순위 확인 시작", "INFO")
    
    chrome_options = Options()
    chrome_options.add_argument("--headless")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
    
    try:
        driver = webdriver.Chrome(options=chrome_options)
        add_log("Chrome 드라이버 시작 성공", "SUCCESS")
    except Exception as e:
        add_log(f"Chrome 드라이버 시작 실패: {str(e)}", "ERROR")
        return None, f"Chrome 드라이버 오류: {str(e)}"
    
    results = []
    
    try:
        for search_query, target_blog_link in zip(search_queries, target_blog_links):
            add_log(f"키워드: '{search_query}' 순위 확인 중...", "INFO")
            
            search_link = f"https://search.naver.com/search.naver?where=view&sm=tab_jum&query={search_query}"
            driver.get(search_link)
            time.sleep(2)
            
            blog_found = False
            current_rank = -1
            link_selector = f'a[href^="{target_blog_link}"]'
            
            for attempt in range(max_scroll_attempts):
                try:
                    element = driver.find_element(By.CSS_SELECTOR, link_selector)
                    add_log(f"시도 {attempt+1}: 타겟 블로그 발견!", "SUCCESS")
                    
                    # 부모 요소를 거슬러 올라가며 순위 찾기
                    while True:
                        try:
                            rank_text = element.get_attribute("data-cr-rank")
                            if rank_text is not None:
                                current_rank = int(rank_text)
                                add_log(f"순위 발견: {current_rank}등", "SUCCESS")
                                blog_found = True
                                break
                            else:
                                element = element.find_element(By.XPATH, "./..")
                        except NoSuchElementException:
                            add_log("순위 정보를 포함한 부모 요소를 찾지 못함", "WARNING")
                            break
                    
                    if blog_found:
                        break
                        
                except NoSuchElementException:
                    add_log(f"시도 {attempt+1}: 블로그 못 찾음 -> 스크롤", "INFO")
                    driver.execute_script("window.scrollBy(0, 10000);")
                    time.sleep(3)
            
            # 결과 저장
            result = {
                "키워드": search_query,
                "블로그 URL": target_blog_link,
                "순위": current_rank if blog_found else "순위권 외",
                "상태": "발견" if blog_found else "미발견",
                "확인 시간": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }
            results.append(result)
            
            if blog_found:
                add_log(f"'{search_query}': {current_rank}등", "SUCCESS")
            else:
                add_log(f"'{search_query}': 순위권 밖 또는 미발견", "WARNING")
        
        driver.quit()
        add_log("블로그 순위 확인 완료", "SUCCESS")
        
        return pd.DataFrame(results), None
        
    except Exception as e:
        driver.quit()
        add_log(f"블로그 순위 확인 오류: {str(e)}", "ERROR")
        return None, f"오류: {str(e)}"

# ============================================
# 페이지 1: 키워드 검색
# ============================================

if menu == "🔍 키워드 검색":
    st.title("🔍 네이버 키워드 검색 도구")
    st.markdown("---")
    
    st.subheader("📝 키워드 입력")
    
    keyword_input = st.text_input(
        "검색할 키워드를 입력하세요 (여러 개는 쉼표로 구분)",
        placeholder="예: 강원도풀빌라, 제주도펜션"
    )
    
    search_mode = st.radio(
        "검색 모드 선택",
        ["🔍 네이버 광고 API (키워드 도구)", "📝 네이버 자동완성어 (API)", "🌐 네이버 연관검색어 (크롤링)"],
        horizontal=True
    )
    
    max_keywords_display = st.slider(
        "🏷️ 연관 검색어 표시 개수",
        min_value=5, max_value=100, value=20, step=5
    )
    
    if st.button("🔍 검색", type="primary"):
        if not keyword_input.strip():
            st.warning("⚠️ 키워드를 입력해주세요.")
        elif search_mode == "🔍 네이버 광고 API (키워드 도구)" and (not api_key or not secret_key or not customer_id):
            st.warning("⚠️ API 설정을 완료해주세요.")
        else:
            keywords = [kw.strip().replace(' ', '') for kw in keyword_input.split(',') if kw.strip()]
            
            if search_mode == "📝 네이버 자동완성어 (API)":
                with st.spinner("🔄 네이버 자동완성어를 수집하는 중..."):
                    df, error = get_naver_autocomplete_keywords(keywords)
                
                if error:
                    st.error(f"❌ {error}")
                elif df is not None and not df.empty:
                    st.success(f"✅ {len(keywords)}개 키워드의 자동완성어를 수집했습니다!")
                    
                    st.markdown("---")
                    st.subheader("🏷️ 자동완성 검색어")
                    
                    all_keywords = []
                    for col in df.columns:
                        all_keywords.extend([kw for kw in df[col].tolist() if kw])
                    
                    if all_keywords:
                        tags_html = " ".join([f'<span style="background-color: #fff3e0; padding: 5px 10px; margin: 3px; border-radius: 15px; display: inline-block; font-size: 14px;">#{kw}</span>' for kw in all_keywords[:max_keywords_display]])
                        st.markdown(f'<div style="line-height: 2.5;">{tags_html}</div>', unsafe_allow_html=True)
                    
                    st.markdown("---")
                    st.subheader("📊 검색 결과")
                    st.dataframe(df, use_container_width=True, height=400)
                    
                    csv = df.to_csv(index=False, encoding='utf-8-sig')
                    st.download_button("📥 CSV 다운로드", data=csv.encode('utf-8-sig'),
                                       file_name=f"autocomplete_{time.strftime('%Y%m%d_%H%M%S')}.csv",
                                       mime="text/csv; charset=utf-8-sig")
                else:
                    st.info("검색 결과가 없습니다.")
            
            elif search_mode == "🌐 네이버 연관검색어 (크롤링)":
                with st.spinner("🔄 네이버 연관검색어를 수집하는 중..."):
                    df, error = get_naver_related_keywords(keywords)
                
                if error:
                    st.error(f"❌ {error}")
                elif df is not None and not df.empty:
                    st.success(f"✅ {len(keywords)}개 키워드의 연관검색어를 수집했습니다!")
                    
                    st.markdown("---")
                    st.subheader("🏷️ 연관 검색어")
                    
                    all_keywords = []
                    for col in df.columns:
                        all_keywords.extend([kw for kw in df[col].tolist() if kw])
                    
                    if all_keywords:
                        tags_html = " ".join([f'<span style="background-color: #e8f5e9; padding: 5px 10px; margin: 3px; border-radius: 15px; display: inline-block; font-size: 14px;">#{kw}</span>' for kw in all_keywords[:max_keywords_display]])
                        st.markdown(f'<div style="line-height: 2.5;">{tags_html}</div>', unsafe_allow_html=True)
                    
                    st.markdown("---")
                    st.subheader("📊 검색 결과")
                    st.dataframe(df, use_container_width=True, height=400)
                    
                    csv = df.to_csv(index=False, encoding='utf-8-sig')
                    st.download_button("📥 CSV 다운로드", data=csv.encode('utf-8-sig'),
                                       file_name=f"related_{time.strftime('%Y%m%d_%H%M%S')}.csv",
                                       mime="text/csv; charset=utf-8-sig")
                else:
                    st.info("검색 결과가 없습니다.")
            
            else:  # 네이버 광고 API
                with st.spinner("🔄 데이터를 가져오는 중..."):
                    df, error = get_keyword_results(keywords, api_key, secret_key, customer_id)
                
                if error:
                    st.error(f"❌ {error}")
                elif df is not None and not df.empty:
                    st.success(f"✅ {len(df)}개의 키워드 결과를 찾았습니다!")
                    
                    st.markdown("---")
                    st.subheader("🏷️ 연관 검색어")
                    if 'relKeyword' in df.columns:
                        top_keywords = df['relKeyword'].head(max_keywords_display).tolist()
                        tags_html = " ".join([f'<span style="background-color: #e1f5fe; padding: 5px 10px; margin: 3px; border-radius: 15px; display: inline-block; font-size: 14px;">#{kw}</span>' for kw in top_keywords])
                        st.markdown(f'<div style="line-height: 2.5;">{tags_html}</div>', unsafe_allow_html=True)
                    
                    st.markdown("---")
                    st.subheader("📊 검색 결과")
                    st.dataframe(df, use_container_width=True, height=400)
                    
                    # 통계 정보
                    st.markdown("---")
                    st.subheader("📈 통계 정보")
                    col1, col2, col3 = st.columns(3)
                    
                    with col1:
                        st.metric("총 키워드 수", len(df))
                    
                    if 'monthlyPcQcCnt' in df.columns:
                        pc_counts = pd.to_numeric(df['monthlyPcQcCnt'], errors='coerce').fillna(0)
                        with col2:
                            st.metric("PC 총 검색량", f"{int(pc_counts.sum()):,}")
                    
                    if 'monthlyMobileQcCnt' in df.columns:
                        mobile_counts = pd.to_numeric(df['monthlyMobileQcCnt'], errors='coerce').fillna(0)
                        with col3:
                            st.metric("모바일 총 검색량", f"{int(mobile_counts.sum()):,}")
                    
                    # 시각화
                    if 'relKeyword' in df.columns and 'monthlyPcQcCnt' in df.columns:
                        st.markdown("---")
                        st.subheader("📉 검색량 시각화")
                        
                        df_chart = df.copy()
                        df_chart['PC검색량'] = pd.to_numeric(df_chart['monthlyPcQcCnt'], errors='coerce').fillna(0)
                        df_chart['모바일검색량'] = pd.to_numeric(df_chart['monthlyMobileQcCnt'], errors='coerce').fillna(0)
                        df_chart['총검색량'] = df_chart['PC검색량'] + df_chart['모바일검색량']
                        
                        df_top = df_chart.nlargest(15, '총검색량')
                        
                        fig_bar = px.bar(df_top.sort_values('총검색량', ascending=True),
                                         x='총검색량', y='relKeyword', orientation='h',
                                         title='상위 15개 키워드 검색량', color='총검색량',
                                         color_continuous_scale='Blues')
                        fig_bar.update_layout(height=500, showlegend=False)
                        st.plotly_chart(fig_bar, use_container_width=True)
                    
                    csv = df.to_csv(index=False, encoding='utf-8-sig')
                    st.download_button("📥 CSV 다운로드", data=csv.encode('utf-8-sig'),
                                       file_name=f"keyword_results_{time.strftime('%Y%m%d_%H%M%S')}.csv",
                                       mime="text/csv; charset=utf-8-sig")
                else:
                    st.info("검색 결과가 없습니다.")

# ============================================
# 페이지 2: 검색 트렌드
# ============================================

elif menu == "📈 검색 트렌드":
    st.title("📈 네이버 검색 트렌드 분석")
    st.markdown("---")
    
    st.subheader("🔧 검색 설정")
    
    # 키워드 그룹 입력
    st.markdown("### 📝 키워드 그룹 설정")
    st.info("최대 5개의 키워드 그룹을 비교할 수 있습니다. 각 그룹에서 여러 키워드는 쉼표(,)로 구분하세요.")
    
    num_groups = st.number_input("비교할 키워드 그룹 수", min_value=1, max_value=5, value=2)
    
    keyword_groups = []
    cols = st.columns(num_groups)
    
    for i in range(num_groups):
        with cols[i]:
            group_name = st.text_input(f"그룹 {i+1} 이름", value=f"키워드{i+1}", key=f"group_name_{i}")
            group_keywords = st.text_input(f"그룹 {i+1} 키워드", placeholder="예: 한글, korean", key=f"group_keywords_{i}")
            if group_keywords:
                keyword_groups.append({
                    "name": group_name,
                    "keywords": [kw.strip() for kw in group_keywords.split(',') if kw.strip()]
                })
    
    st.markdown("---")
    st.markdown("### 📅 기간 및 필터 설정")
    
    col1, col2 = st.columns(2)
    
    with col1:
        start_date = st.date_input("시작 날짜", value=datetime.now() - timedelta(days=365))
        end_date = st.date_input("종료 날짜", value=datetime.now() - timedelta(days=1))
    
    with col2:
        time_unit = st.selectbox("시간 단위", ["date", "week", "month"], 
                                  format_func=lambda x: {"date": "일별", "week": "주별", "month": "월별"}[x])
        device = st.selectbox("디바이스", ["전체", "PC", "모바일"])
    
    col3, col4 = st.columns(2)
    
    with col3:
        gender = st.selectbox("성별", ["전체", "남성", "여성"])
    
    with col4:
        age_options = {
            "1": "0-12세", "2": "13-18세", "3": "19-24세", 
            "4": "25-29세", "5": "30-34세", "6": "35-39세",
            "7": "40-44세", "8": "45-49세", "9": "50-54세",
            "10": "55-59세", "11": "60세 이상"
        }
        selected_ages = st.multiselect("연령대 (선택사항)", options=list(age_options.keys()),
                                        format_func=lambda x: age_options[x])
    
    st.markdown("---")
    
    if st.button("📊 트렌드 분석", type="primary"):
        if not keyword_groups:
            st.warning("⚠️ 최소 1개의 키워드 그룹을 입력해주세요.")
        elif not client_id or not client_secret:
            st.warning("⚠️ 데이터랩 API 설정을 완료해주세요.")
        else:
            with st.spinner("🔄 트렌드 데이터를 가져오는 중..."):
                data, error = get_naver_trend(
                    keyword_groups,
                    start_date.strftime("%Y-%m-%d"),
                    end_date.strftime("%Y-%m-%d"),
                    time_unit,
                    device,
                    gender,
                    selected_ages if selected_ages else None,
                    client_id,
                    client_secret
                )
            
            if error:
                st.error(f"❌ {error}")
            elif data and 'results' in data:
                st.success("✅ 트렌드 데이터를 성공적으로 가져왔습니다!")
                
                # 데이터 처리
                all_data = []
                for result in data['results']:
                    group_name = result['title']
                    for item in result['data']:
                        all_data.append({
                            '날짜': item['period'],
                            '그룹': group_name,
                            '검색량 지수': item['ratio']
                        })
                
                df = pd.DataFrame(all_data)
                
                # 라인 차트
                st.markdown("---")
                st.subheader("📈 검색 트렌드 그래프")
                
                fig = px.line(df, x='날짜', y='검색량 지수', color='그룹',
                              title='키워드 검색 트렌드 비교',
                              labels={'검색량 지수': '상대적 검색량 (0-100)', '날짜': '기간'})
                fig.update_layout(height=500, legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
                st.plotly_chart(fig, use_container_width=True)
                
                # 데이터 테이블
                st.markdown("---")
                st.subheader("📊 상세 데이터")
                
                # 피벗 테이블로 변환
                df_pivot = df.pivot(index='날짜', columns='그룹', values='검색량 지수').reset_index()
                st.dataframe(df_pivot, use_container_width=True, height=400)
                
                # 통계 요약
                st.markdown("---")
                st.subheader("📈 통계 요약")
                
                cols = st.columns(len(keyword_groups))
                for i, group in enumerate(keyword_groups):
                    group_data = df[df['그룹'] == group['name']]['검색량 지수']
                    with cols[i]:
                        st.metric(f"{group['name']} 평균", f"{group_data.mean():.1f}")
                        st.metric(f"{group['name']} 최대", f"{group_data.max():.1f}")
                
                # CSV 다운로드
                st.markdown("---")
                csv = df_pivot.to_csv(index=False, encoding='utf-8-sig')
                st.download_button("📥 CSV 다운로드", data=csv.encode('utf-8-sig'),
                                   file_name=f"trend_{time.strftime('%Y%m%d_%H%M%S')}.csv",
                                   mime="text/csv; charset=utf-8-sig")
            else:
                st.info("검색 결과가 없습니다.")
    
    # 사용 안내
    with st.expander("ℹ️ 사용 방법"):
        st.markdown("""
        ### 네이버 검색 트렌드란?
        네이버 데이터랩의 통합검색어 트렌드 API를 사용하여 키워드의 검색량 변화를 분석합니다.
        
        ### 사용 방법
        1. **키워드 그룹 설정**: 비교하고 싶은 키워드 그룹을 설정합니다. (최대 5개)
        2. **기간 설정**: 분석할 기간을 선택합니다.
        3. **필터 설정**: 디바이스, 성별, 연령대를 선택할 수 있습니다.
        4. **트렌드 분석**: 버튼을 클릭하여 결과를 확인합니다.
        
        ### 검색량 지수
        - 0~100 사이의 상대적인 값으로 표시됩니다.
        - 100은 해당 기간 내 가장 높은 검색량을 의미합니다.
        """)

# ============================================
# 페이지 3: 블로그 순위
# ============================================

elif menu == "📝 블로그 순위":
    st.title("📝 네이버 블로그 순위 확인")
    st.markdown("---")
    
    st.markdown("""
    ### 📌 기능 설명
    네이버 View 탭에서 특정 키워드로 검색했을 때 내 블로그 글의 순위를 확인합니다.
    여러 개의 키워드와 블로그 URL 쌍을 동시에 확인할 수 있습니다.
    """)
    
    st.markdown("---")
    st.subheader("🔧 검색 설정")
    
    # 입력 방식 선택
    input_mode = st.radio(
        "입력 방식 선택",
        ["📝 직접 입력", "📊 CSV 파일 업로드"],
        horizontal=True
    )
    
    search_queries = []
    target_blog_links = []
    
    if input_mode == "📝 직접 입력":
        st.markdown("### 📝 키워드-블로그 URL 쌍 입력")
        st.info("키워드와 해당 키워드에 순위를 확인할 블로그 URL을 입력하세요.")
        
        num_pairs = st.number_input("확인할 키워드 개수", min_value=1, max_value=20, value=1)
        
        for i in range(num_pairs):
            col1, col2 = st.columns([1, 2])
            with col1:
                keyword = st.text_input(f"키워드 {i+1}", placeholder="예: python flask", key=f"kw_{i}")
            with col2:
                url = st.text_input(f"블로그 URL {i+1}", placeholder="https://blog.naver.com/...", key=f"url_{i}")
            
            if keyword and url:
                search_queries.append(keyword.strip())
                target_blog_links.append(url.strip())
    
    else:  # CSV 업로드
        st.markdown("### 📊 CSV 파일 업로드")
        st.info("CSV 파일은 '키워드'와 '블로그URL' 열이 있어야 합니다.")
        
        # 샘플 다운로드
        sample_df = pd.DataFrame({
            "키워드": ["python flask", "python selenium"],
            "블로그URL": ["https://blog.naver.com/example/123", "https://blog.naver.com/example/456"]
        })
        sample_csv = sample_df.to_csv(index=False, encoding='utf-8-sig')
        st.download_button("📥 샘플 CSV 다운로드", data=sample_csv.encode('utf-8-sig'),
                           file_name="blog_rank_sample.csv", mime="text/csv")
        
        uploaded_file = st.file_uploader("CSV 파일 선택", type=['csv'])
        
        if uploaded_file is not None:
            try:
                df_upload = pd.read_csv(uploaded_file, encoding='utf-8-sig')
                if '키워드' in df_upload.columns and '블로그URL' in df_upload.columns:
                    st.success(f"✅ {len(df_upload)}개의 키워드-URL 쌍을 불러왔습니다.")
                    st.dataframe(df_upload, use_container_width=True)
                    
                    search_queries = df_upload['키워드'].tolist()
                    target_blog_links = df_upload['블로그URL'].tolist()
                else:
                    st.error("❌ CSV 파일에 '키워드'와 '블로그URL' 열이 있어야 합니다.")
            except Exception as e:
                st.error(f"❌ 파일 읽기 오류: {str(e)}")
    
    st.markdown("---")
    
    # 고급 설정
    with st.expander("⚙️ 고급 설정"):
        max_scroll = st.slider("최대 스크롤 횟수", min_value=1, max_value=15, value=7,
                               help="순위를 찾기 위해 페이지를 스크롤할 최대 횟수입니다. 높을수록 더 낮은 순위까지 확인할 수 있습니다.")
    
    if st.button("🔍 순위 확인", type="primary"):
        if not search_queries or not target_blog_links:
            st.warning("⚠️ 키워드와 블로그 URL을 모두 입력해주세요.")
        elif len(search_queries) != len(target_blog_links):
            st.warning("⚠️ 키워드와 블로그 URL의 개수가 일치하지 않습니다.")
        else:
            with st.spinner("🔄 블로그 순위를 확인하는 중... (시간이 걸릴 수 있습니다)"):
                df_result, error = get_blog_rank(search_queries, target_blog_links, max_scroll)
            
            if error:
                st.error(f"❌ {error}")
            elif df_result is not None and not df_result.empty:
                st.success(f"✅ {len(df_result)}개 키워드의 순위 확인 완료!")
                
                # 결과 요약
                st.markdown("---")
                st.subheader("📊 순위 결과")
                
                # 카드 형식으로 결과 표시
                found_count = len(df_result[df_result['상태'] == '발견'])
                not_found_count = len(df_result[df_result['상태'] == '미발견'])
                
                col1, col2, col3 = st.columns(3)
                with col1:
                    st.metric("총 검색 키워드", len(df_result))
                with col2:
                    st.metric("순위 확인됨", found_count)
                with col3:
                    st.metric("순위권 외", not_found_count)
                
                st.markdown("---")
                
                # 결과 테이블
                st.dataframe(df_result, use_container_width=True)
                
                # 순위 시각화 (발견된 것만)
                df_found = df_result[df_result['상태'] == '발견'].copy()
                if not df_found.empty:
                    df_found['순위_숫자'] = df_found['순위'].astype(int)
                    
                    st.markdown("---")
                    st.subheader("📈 순위 시각화")
                    
                    fig = px.bar(df_found.sort_values('순위_숫자'),
                                 x='키워드', y='순위_숫자',
                                 title='키워드별 블로그 순위',
                                 labels={'순위_숫자': '순위', '키워드': '검색 키워드'},
                                 color='순위_숫자',
                                 color_continuous_scale='RdYlGn_r')
                    fig.update_layout(height=400)
                    fig.update_yaxes(autorange="reversed")  # 1위가 위에 오도록
                    st.plotly_chart(fig, use_container_width=True)
                
                # CSV 다운로드
                st.markdown("---")
                csv = df_result.to_csv(index=False, encoding='utf-8-sig')
                st.download_button("📥 결과 CSV 다운로드", data=csv.encode('utf-8-sig'),
                                   file_name=f"blog_rank_{time.strftime('%Y%m%d_%H%M%S')}.csv",
                                   mime="text/csv; charset=utf-8-sig")
            else:
                st.info("검색 결과가 없습니다.")
    
    # 사용 안내
    with st.expander("ℹ️ 사용 방법"):
        st.markdown("""
        ### 블로그 순위 확인이란?
        네이버 View 탭에서 특정 키워드로 검색했을 때 내 블로그 글이 몇 번째에 노출되는지 확인합니다.
        
        ### 사용 방법
        1. **키워드 입력**: 검색할 키워드를 입력합니다.
        2. **블로그 URL 입력**: 순위를 확인할 블로그 글의 전체 URL을 입력합니다.
        3. **순위 확인**: 버튼을 클릭하여 결과를 확인합니다.
        
        ### 주의사항
        - 블로그 URL은 전체 주소를 입력해야 합니다. (예: https://blog.naver.com/아이디/글번호)
        - 순위는 스크롤을 통해 추가 로딩되는 결과까지 포함합니다.
        - 검색 결과는 네이버 검색 알고리즘에 따라 실시간으로 변경될 수 있습니다.
        - 많은 키워드를 한번에 확인하면 시간이 오래 걸릴 수 있습니다.
        
        ### CSV 파일 형식
        CSV 파일로 여러 개의 키워드를 한번에 확인할 수 있습니다.
        - **키워드**: 검색할 키워드
        - **블로그URL**: 순위를 확인할 블로그 URL
        """)

# 푸터
st.markdown("---")
st.markdown(
    "<div style='text-align: center; color: gray;'>"
    "네이버 키워드 분석 도구 | Made with Streamlit"
    "</div>",
    unsafe_allow_html=True
)
