"""Claude API 呼び出しと、各ライティング機能のプロンプト定義。"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Iterator

import anthropic
from dotenv import load_dotenv
from google import genai
from google.genai import types as genai_types

load_dotenv()

# プロバイダごとのモデル。Gemini は AI Studio の無料枠で使える安定版(2026-12 時点で確認)。
PROVIDER_GEMINI = "Gemini(AI Studio・無料枠あり)"
PROVIDER_CLAUDE = "Claude(Anthropic・有料)"
PROVIDERS = [PROVIDER_GEMINI, PROVIDER_CLAUDE]

GEMINI_MODELS = {
    "Gemini 3.5 Flash-Lite(最速・軽い・既定)": "gemini-3.5-flash-lite",
    "Gemini 3.6 Flash": "gemini-3.6-flash",
    "Gemini 3.8 Flash(高品質)": "gemini-3.8-flash",
}

CLAUDE_MODELS = {
    "Opus 5.5(高品質・既定)": "claude-opus-5-5",
    "Sonnet 5.5(速い・安い)": "claude-sonnet-5-5",
    "Haiku 5.5(最速・最安)": "claude-haiku-5-5",
}

MODELS_BY_PROVIDER = {PROVIDER_GEMINI: GEMINI_MODELS, PROVIDER_CLAUDE: CLAUDE_MODELS}
KEY_ENV = {PROVIDER_GEMINI: "GEMINI_API_KEY", PROVIDER_CLAUDE: "ANTHROPIC_API_KEY"}
MODELS = CLAUDE_MODELS  # 互換用

BASE_SYSTEM = (
    "あなたは優秀な日本語ライターです。指示された形式の本文だけを出力し、"
    "前置き・あとがき・「以下が〜です」のような説明は書かないでください。"
    "事実を捏造せず、不明な点は[要確認]と記してください。"
)


@dataclass
class Field:
    key: str
    label: str
    kind: str = "text"  # text | area | select
    options: list[str] = field(default_factory=list)
    default: str = ""
    help: str = ""


@dataclass
class Feature:
    name: str
    icon: str
    description: str
    fields: list[Field]
    instruction: str  # {key} 形式で入力値を差し込む


TONES = ["丁寧", "カジュアル", "フォーマル", "親しみやすい", "専門的", "簡潔"]
LENGTHS = ["短め", "標準", "長め"]

FEATURES: dict[str, Feature] = {
    f.name: f
    for f in [
        Feature(
            "ブログ記事", "📝", "テーマからSEOを意識したブログ記事を書きます",
            [
                Field("topic", "テーマ・キーワード", "text"),
                Field("reader", "想定読者", "text", default="一般の読者"),
                Field("tone", "文体", "select", TONES, "丁寧"),
                Field("length", "長さ", "select", ["〜1000字", "〜2000字", "〜4000字"], "〜2000字"),
                Field("memo", "盛り込みたい内容・メモ(任意)", "area"),
            ],
            "次の条件でSEOを意識したブログ記事を書いてください。\n"
            "出力はMarkdownで、次の順にしてください。\n"
            "1. タイトル(メインキーワードを前方に入れ、32字前後)\n"
            "2. メタディスクリプション(120字前後。キーワードを含め、クリックしたくなる内容)\n"
            "3. 導入(読者の悩みに共感し、記事で得られることを示す)\n"
            "4. 本文(H2・H3の見出しを使い、見出しにも関連キーワードを自然に入れる)\n"
            "5. まとめ(要点の整理と次の行動の案内)\n"
            "守ること: キーワードを不自然に詰め込まない。検索する人の疑問に先回りして答える。"
            "具体例や手順を入れる。事実が不明な数字や固有名詞は[要確認]とする。\n"
            "テーマ・メインキーワード: {topic}\n想定読者: {reader}\n文体: {tone}\n長さ: {length}\n盛り込みたい内容:\n{memo}",
        ),
        Feature(
            "メール返信", "✉️", "受信メールへの返信文を作ります",
            [
                Field("received", "受信したメール", "area"),
                Field("intent", "返信で伝えたいこと(例: 日程は水曜で承諾)", "area"),
                Field("tone", "文体", "select", ["丁寧(ビジネス)", "フォーマル", "カジュアル", "簡潔"], "丁寧(ビジネス)"),
            ],
            "次の受信メールへの返信を書いてください。件名(Re:)と本文を出力。署名は[署名]としてください。\n"
            "【受信メール】\n{received}\n\n【返信で伝えたいこと】\n{intent}\n文体: {tone}",
        ),
        Feature(
            "要約", "📋", "長い文章を要点にまとめます",
            [
                Field("text", "要約したい文章", "area"),
                Field("style", "形式", "select", ["箇条書き", "1段落", "見出し付き要約", "3行要約"], "箇条書き"),
                Field("length", "長さ", "select", LENGTHS, "標準"),
            ],
            "次の文章を要約してください。形式: {style}、長さ: {length}。原文にない情報は加えないこと。\n\n{text}",
        ),
        Feature(
            "推敲・校正", "🔍", "誤字脱字・文法・読みやすさを直します",
            [
                Field("text", "校正したい文章", "area"),
                Field("level", "修正の強さ", "select", ["誤字脱字のみ", "読みやすさも改善", "大幅にリライト"], "読みやすさも改善"),
            ],
            "次の文章を校正してください。修正の強さ: {level}。\n"
            "出力は(1)修正後の文章 (2)主な修正点の箇条書き、の順で。\n\n{text}",
        ),
        Feature(
            "リライト・文体変換", "🔄", "意味を保ったまま文体や雰囲気を変えます",
            [
                Field("text", "元の文章", "area"),
                Field("tone", "変換後の文体", "select", TONES, "丁寧"),
                Field("note", "追加指示(任意)", "text"),
            ],
            "次の文章を「{tone}」な文体に書き換えてください。意味は変えないこと。追加指示: {note}\n\n{text}",
        ),
        Feature(
            "翻訳", "🌐", "自然な日英(他言語も)翻訳をします",
            [
                Field("text", "翻訳したい文章", "area"),
                Field("target", "翻訳先", "select", ["英語", "日本語", "中国語", "韓国語", "フランス語", "スペイン語"], "英語"),
                Field("tone", "トーン", "select", ["自然・標準", "ビジネス", "カジュアル"], "自然・標準"),
            ],
            "次の文章を{target}に翻訳してください。トーン: {tone}。直訳ではなく自然な表現で。\n\n{text}",
        ),
        Feature(
            "タイトル・キャッチコピー", "💡", "案を10個まとめて出します",
            [
                Field("subject", "内容の説明", "area"),
                Field("kind", "種類", "select", ["ブログタイトル", "キャッチコピー", "商品名", "動画タイトル"], "ブログタイトル"),
                Field("tone", "雰囲気", "select", TONES, "親しみやすい"),
            ],
            "次の内容に対する「{kind}」の案を、切り口の違うものを10個、番号付きで出してください。雰囲気: {tone}\n\n{subject}",
        ),
        Feature(
            "SNS投稿", "📣", "プラットフォーム別の投稿文を作ります",
            [
                Field("content", "投稿したい内容", "area"),
                Field("sns", "媒体", "select", ["X(Twitter)", "Instagram", "LinkedIn", "Threads"], "X(Twitter)"),
                Field("tone", "雰囲気", "select", TONES, "カジュアル"),
            ],
            "次の内容を{sns}向けの投稿にしてください。雰囲気: {tone}。媒体の文字数・慣習に合わせ、"
            "ハッシュタグ案も付けて、案を3パターン出してください。\n\n{content}",
        ),
        Feature(
            "アイデア出し・構成案", "🧭", "記事やスピーチの構成を考えます",
            [
                Field("theme", "テーマ・目的", "area"),
                Field("kind", "種類", "select", ["ブログ記事の構成", "プレゼン構成", "企画案", "ネタ出し"], "ブログ記事の構成"),
            ],
            "次のテーマについて「{kind}」を作ってください。見出しと各項目の要点を階層付きで。\n\n{theme}",
        ),
    ]
}


class _Safe(dict):
    def __missing__(self, key):  # 未入力の項目は空文字に
        return ""


def build_prompt(feature: Feature, values: dict[str, str]) -> str:
    return feature.instruction.format_map(_Safe({k: (v or "なし") for k, v in values.items()}))


def get_client(api_key: str | None = None, provider: str = PROVIDER_CLAUDE):
    key = api_key or os.getenv(KEY_ENV[provider])
    if not key:
        raise RuntimeError("APIキーが未設定です。.env か画面のサイドバーで設定してください。")
    if provider == PROVIDER_GEMINI:
        return genai.Client(api_key=key)
    return anthropic.Anthropic(api_key=key)


def stream_text(
    client,
    prompt: str,
    model: str,
    effort: str = "medium",
    system_extra: str = "",
    provider: str = PROVIDER_CLAUDE,
) -> Iterator[str]:
    """テキストを逐次 yield する。refusal / 上限到達は例外で通知。"""
    system = BASE_SYSTEM + ("\n" + system_extra if system_extra else "")
    if provider == PROVIDER_GEMINI:
        yield from _stream_gemini(client, prompt, model, system)
        return
    with client.messages.stream(
        model=model,
        max_tokens=32000,
        system=system,
        output_config={"effort": effort},
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        yield from stream.text_stream
        final = stream.get_final_message()
    if final.stop_reason == "refusal":
        raise RuntimeError("安全上の理由でこの依頼には回答できませんでした。")
    if final.stop_reason == "max_tokens":
        yield "\n\n(※長さの上限に達したため途中で終了しました)"


def _stream_gemini(client: genai.Client, prompt: str, model: str, system: str) -> Iterator[str]:
    """Gemini のストリーミング。effort は Gemini 側では使わない。"""
    finish = None
    for chunk in client.models.generate_content_stream(
        model=model,
        contents=prompt,
        config=genai_types.GenerateContentConfig(system_instruction=system, max_output_tokens=32000),
    ):
        if chunk.text:
            yield chunk.text
        if chunk.candidates and chunk.candidates[0].finish_reason:
            finish = chunk.candidates[0].finish_reason.name
    if finish in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "RECITATION"):
        raise RuntimeError("安全上の理由でこの依頼には回答できませんでした。")
    if finish == "MAX_TOKENS":
        yield "\n\n(※長さの上限に達したため途中で終了しました)"
