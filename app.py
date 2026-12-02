"""AIライティングツール(個人用)。起動: streamlit run app.py"""
import os

import anthropic
import streamlit as st
from google.genai import errors as genai_errors

from writer_core import (
    FEATURES, KEY_ENV, MODELS_BY_PROVIDER, PROVIDER_GEMINI, PROVIDERS,
    build_prompt, get_client, stream_text,
)

st.set_page_config(page_title="AIライティングツール", page_icon="✍️", layout="wide")

if "history" not in st.session_state:
    st.session_state.history = []  # DBは使わず、ブラウザを閉じるまでメモリ上に保持

# ---------- サイドバー ----------
with st.sidebar:
    st.title("✍️ AIライティング")

    st.subheader("🔑 APIキー")
    provider = st.radio("使うAI", PROVIDERS)
    key_env = KEY_ENV[provider]
    api_key = st.text_input(
        "Gemini APIキー(AI Studio)" if provider == PROVIDER_GEMINI else "Anthropic APIキー",
        type="password",
        placeholder="AIza..." if provider == PROVIDER_GEMINI else "sk-ant-...",
        key=f"api_key_input_{key_env}",
        help=f"入力したキーはこの画面のメモリ上だけで使い、保存しません。空欄なら .env の {key_env} を使います。",
    )
    if api_key:
        st.success("入力されたキーを使用します", icon="✅")
    elif os.getenv(key_env):
        st.info(".env のキーを使用します", icon="ℹ️")
    else:
        st.warning("APIキーを入力してください", icon="⚠️")
    st.divider()

    name = st.radio(
        "機能を選択",
        list(FEATURES),
        format_func=lambda n: f"{FEATURES[n].icon} {n}",
    )
    st.divider()
    models = MODELS_BY_PROVIDER[provider]
    model_label = st.selectbox("モデル", list(models))
    effort = st.select_slider(
        "考える深さ", ["low", "medium", "high"], value="medium",
        help="高いほど丁寧ですが遅く・高くなります(Claude のみ有効)",
        disabled=provider == PROVIDER_GEMINI,
    )
    system_extra = st.text_area(
        "常に守らせたいルール(任意)", placeholder="例: 一人称は「私」。絵文字は使わない。"
    )

feature = FEATURES[name]
st.header(f"{feature.icon} {feature.name}")
st.caption(feature.description)

# ---------- 入力フォーム ----------
values: dict[str, str] = {}
for f in feature.fields:
    if f.kind == "area":
        values[f.key] = st.text_area(f.label, value=f.default, height=180, help=f.help or None)
    elif f.kind == "select":
        idx = f.options.index(f.default) if f.default in f.options else 0
        values[f.key] = st.selectbox(f.label, f.options, index=idx, help=f.help or None)
    else:
        values[f.key] = st.text_input(f.label, value=f.default, help=f.help or None)

if st.button("生成する", type="primary"):
    main_key = feature.fields[0].key
    if not values[main_key].strip():
        st.warning(f"「{feature.fields[0].label}」を入力してください。")
    else:
        try:
            client = get_client(api_key or None, provider)
            prompt = build_prompt(feature, values)
            with st.spinner("生成中…"):
                result = st.write_stream(
                    stream_text(client, prompt, models[model_label], effort, system_extra, provider)
                )
            st.session_state.history.insert(0, {"feature": name, "text": result})
            st.download_button("テキストで保存", result, file_name=f"{name}.txt")
            with st.expander("コピー用テキスト"):
                st.code(result, language=None, wrap_lines=True)
        except RuntimeError as e:
            st.error(str(e))
        except anthropic.AuthenticationError:
            st.error("APIキーが正しくありません。")
        except anthropic.RateLimitError:
            st.error("リクエストが多すぎます。少し待ってから再実行してください。")
        except anthropic.APIConnectionError:
            st.error("ネットワークに接続できません。")
        except anthropic.APIStatusError as e:
            st.error(f"APIエラー({e.status_code}): {e.message}")
        except genai_errors.APIError as e:
            if e.code == 429:
                st.error("無料枠の上限に達したか、リクエストが多すぎます。少し待ってから再実行してください。")
            elif e.code in (400, 401, 403) and "API key" in str(e.message):
                st.error("APIキーが正しくありません。")
            else:
                st.error(f"APIエラー({e.code}): {e.message}")

# ---------- 履歴(セッション内のみ) ----------
if st.session_state.history:
    st.divider()
    st.subheader("この画面での生成履歴")
    for i, h in enumerate(st.session_state.history[:10]):
        with st.expander(f"{h['feature']} - {h['text'][:30].replace(chr(10), ' ')}…"):
            st.markdown(h["text"])
