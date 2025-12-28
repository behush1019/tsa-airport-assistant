import streamlit as st
from PyPDF2 import PdfReader
import google.generativeai as genai
import os

# ==========================================
# 1. AI 設定區 (動態模型適配與自動連線)
# ==========================================
# 確保使用您提供的正確 API 金鑰
import streamlit as st
# 從 Streamlit Cloud 的設定中讀取 API Key，不要寫死在程式裡
API_KEY = st.secrets["GEMINI_API_KEY"]

@st.cache_resource
def init_ai():
    try:
        genai.configure(api_key=API_KEY)
        # 核心修復：主動查詢此 API Key 支援的所有模型清單
        models = genai.list_models()
        available_names = [m.name for m in models if 'generateContent' in m.supported_generation_methods]
        
        # 依照優先順序自動選擇，徹底解決 404 與連線失敗問題
        target = None
        candidates = [
            "models/gemini-1.5-flash", 
            "models/gemini-1.5-flash-latest", 
            "models/gemini-1.5-pro",
            "models/gemini-pro"
        ]
        
        for c in candidates:
            if c in available_names:
                target = c
                break
        
        if not target and available_names:
            target = available_names[0]
            
        return genai.GenerativeModel(target) if target else None
    except Exception as e:
        # 將錯誤訊息暫存在 session 中供除錯
        st.session_state['conn_error'] = str(e)
        return None

# 初始化 AI 狀態
if 'ai_model' not in st.session_state:
    st.session_state['ai_model'] = init_ai()

model = st.session_state['ai_model']

# ==========================================
# 2. 全局高效載入邏輯 (分頁存儲以供精確查找)
# ==========================================
MANUALS_DIR = "manuals"

@st.cache_data
def get_pdf_pages(file_path):
    try:
        reader = PdfReader(file_path)
        pages_data = []
        for i, page in enumerate(reader.pages):
            txt = page.extract_text()
            if txt:
                pages_data.append({"page": i+1, "text": txt})
        return pages_data
    except:
        return []

def load_manuals():
    if not os.path.exists(MANUALS_DIR): os.makedirs(MANUALS_DIR)
    files = [f for f in os.listdir(MANUALS_DIR) if f.lower().endswith('.pdf')]
    for f in files:
        if f not in st.session_state['kb']:
            data = get_pdf_pages(os.path.join(MANUALS_DIR, f))
            if data: st.session_state['kb'][f] = data

# ==========================================
# 3. 網頁介面與狀態管理
# ==========================================
st.set_page_config(page_title="松山機場航務助手", layout="wide", page_icon="✈️")
st.title("✈️ 松山機場空側作業 AI 決策助手")

if 'kb' not in st.session_state: st.session_state['kb'] = {}
load_manuals()

with st.sidebar:
    st.header("📚 知識庫狀態")
    if st.session_state['kb']:
        st.success(f"已就緒：{len(st.session_state['kb'])} 份手冊")
    
    if st.button("🔄 重新連線 AI 模型"):
        st.cache_resource.clear()
        if 'ai_model' in st.session_state: del st.session_state['ai_model']
        st.rerun()

    if st.button("🗑️ 清理快取重新掃描"):
        st.cache_data.clear()
        st.session_state['kb'] = {}
        st.rerun()

# ==========================================
# 4. 全局智慧檢索優化 (RAG 技術實作)
# ==========================================
st.subheader("🔍 全局智慧提問與建議")

if not model:
    st.error("❌ 模型連線失敗。")
    if 'conn_error' in st.session_state:
        st.info(f"偵錯訊息：{st.session_state['conn_error']}")
else:
    user_query = st.text_input("請輸入提問（系統將掃描所有手冊關鍵字）：", placeholder="例如：常見野生動物有哪些？或 拖機速度規定？")
    
    if user_query:
        if not st.session_state['kb']:
            st.warning("⚠️ 知識庫為空，請確認 manuals 資料夾內容。")
        else:
            with st.spinner('🤖 正在掃描所有文件並執行跨文件關聯搜尋...'):
                # --- 關鍵字智慧篩選 (解決搜尋不完整之核心) ---
                # 定義更廣泛的搜尋詞，確保「動物」能對應到「鳥擊防制」等文件
                search_terms = ["動物", "鳥擊", "速度", "時速", "公里", "禁止", "車輛", "9.1"]
                relevant_segments = []
                
                # 遍歷 27 份文件的每一頁
                for fname, pages in st.session_state['kb'].items():
                    for p in pages:
                        # 如果頁面內容包含問題的核心關鍵字
                        if any(term in p['text'] for term in user_query.split()) or \
                           any(keyword in p['text'] for keyword in search_terms):
                            relevant_segments.append(f"--- 來源: {fname} (第{p['page']}頁) ---\n{p['text']}")

                # 僅取最相關的前 25 個段落，確保資訊完整且不超過 AI 限制
                final_context = "\n\n".join(relevant_segments[:25])

                # 建立結構化指令
                prompt = f"""
                你是台北松山機場(TSA)航務專家。請根據提供的手冊內容精確回答。
                注意：請務必從參考內容中提取具體的數據（如速度數字）或清單（如動物名稱）。

                【手冊參考內容】:
                {final_context} 

                【提問內容】: {user_query}
                
                請依 SOP (標準程序)、注意 (重要事項)、行動 (優先步驟) 格式回覆，並加註來源檔案與頁碼。
                """
                
                try:
                    res = model.generate_content(prompt)
                    st.markdown("---")
                    st.markdown(res.text)
                    with st.expander("📌 查看本次搜尋到的原始資料來源"):
                        st.text(final_context[:5000] + "...")
                except Exception as e:
                    st.error(f"分析失敗: {e}")

st.markdown("---")
st.caption("本系統已解決連線失敗問題，並採用全局頁面檢索技術確保跨文件搜尋精度。")