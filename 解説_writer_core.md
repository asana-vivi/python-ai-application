# `writer_core.py` を読み解く:AIライティングツールの「頭脳」

`app.py` が画面を作る担当なら、`writer_core.py` は**中身を決める担当**です。何をAIに頼むか(プロンプト)と、AIをどう呼ぶかを、このファイルが持っています。画面の記述は、1行もありません。

## 1. このファイルの構成

上から順に、次のように並んでいます。

```
モデルの一覧 → 共通の指示文 → 部品の型(Field/Feature) → 機能の一覧(FEATURES)
→ プロンプトの組み立て → AIの窓口づくり → AIの呼び出し
```

## 2. AIの種類とモデルの一覧

```python
PROVIDER_GEMINI = "Gemini(AI Studio・無料枠あり)"
PROVIDER_CLAUDE = "Claude(Anthropic・有料)"

GEMINI_MODELS = {"Gemini 3.5 Flash-Lite(...)": "gemini-3.5-flash-lite", ...}
CLAUDE_MODELS = {"Opus 5.5(...)": "claude-opus-5-5", ...}
```

辞書の左側が**画面に出る名前**で、右側が**APIに渡す本物のモデルID**です。画面の表示は分かりやすい日本語にして、中身は正確なIDにする、という分け方です。

`MODELS_BY_PROVIDER` と `KEY_ENV` は、AIごとの対応表です。

- どのモデル一覧を使うか
- どの環境変数(`GEMINI_API_KEY` など)からキーを読むか

## 3. 共通の指示文 `BASE_SYSTEM`

```python
BASE_SYSTEM = (
    "あなたは優秀な日本語ライターです。指示された形式の本文だけを出力し、"
    "前置き・あとがき…は書かないでください。"
    "事実を捏造せず、不明な点は[要確認]と記してください。"
)
```

**すべての機能の前に付く、AIへの共通ルール**です。ポイントは3つあります。

- 日本語ライターとして振る舞わせる
- 「以下が〜です」のような余計な前置きを書かせない
- 分からないことは、作り話をせず `[要確認]` と書かせる

ここを変えると全機能の出力が変わるので、慎重に扱う場所です。

## 4. 部品の型:`Field` と `Feature`

```python
@dataclass
class Field:       # 入力欄1つ分
    key, label, kind("text"|"area"|"select"), options, default, help

@dataclass
class Feature:     # 機能1つ分
    name, icon, description, fields, instruction
```

`Field` は入力欄の設計図で、`Feature` は機能の設計図です。`app.py` が `fields` をループして画面を作れるのは、ここで形が決まっているからです。

## 5. 機能の一覧 `FEATURES`

ブログ記事、メール返信、要約、推敲・校正、リライト、翻訳、タイトル案、SNS投稿、構成案の9機能が入っています。例として、「要約」を見てみます。

```python
Feature(
    "要約", "📋", "長い文章を要点にまとめます",
    [ Field("text", "要約したい文章", "area"),
      Field("style", "形式", "select", [...], "箇条書き"),
      Field("length", "長さ", "select", LENGTHS, "標準") ],
    "次の文章を要約してください。形式: {style}、長さ: {length}。...\n\n{text}",
)
```

最後の文字列が `instruction` で、`{style}` などが**穴**になっています。穴の名前は、`Field` の `key` と一致させます。

注意点が3つあります。

- 最初のフィールドは**必須扱い**です(`app.py` がそこだけ検証します)。
- `select` の `default` は、`options` の中に含めてください。
- 指示文の中で波括弧をそのまま使いたいときは、`{{ }}` と書きます。

## 6. プロンプトの組み立て `build_prompt`

```python
def build_prompt(feature, values):
    return feature.instruction.format_map(_Safe({k: (v or "なし") for k, v in values.items()}))
```

ユーザーが入力した値を、指示文の穴に埋め込みます。工夫が2つあります。

- 空欄は `"なし"` になります。AIに「空っぽ」と伝わるのを避けるためです。
- 穴の名前がどのフィールドにもないときは、`_Safe` が空文字に置き換えます。エラーで止まりません。

## 7. AIの窓口づくり `get_client`

```python
key = api_key or os.getenv(KEY_ENV[provider])
```

キーの探し方は、**画面に入力されたキー → 環境変数(`.env`)**の順です。どちらもなければ、日本語のエラーを出します。そのあと、GeminiかClaudeの窓口を作って返します。

## 8. AIを呼ぶ `stream_text`

このファイルの中心です。AIの返事を、**少しずつ yield(順に返す)**します。そのおかげで、画面に文字が流れるように出ます。

最初に、システムプロンプトを作ります。

```python
system = BASE_SYSTEM + ("\n" + system_extra if system_extra else "")
```

共通の指示に、サイドバーで入力した「守らせたいルール」をつなげたものです。

### Claudeの場合

`client.messages.stream` を使い、`max_tokens=32000` と、考える深さ(`effort`)を渡します。終わったあとで、終了理由を見ます。

- `refusal`(拒否)→ エラーとして知らせる
- `max_tokens`(長さの上限)→ 末尾に「途中で終了しました」と注記する

### Geminiの場合

別の関数 `_stream_gemini` が担当します。

- システムプロンプトは、`GenerateContentConfig(system_instruction=...)` で渡します。
- 文字は `chunk.text` で受け取ります。
- 最後の終了理由が `SAFETY` などなら、エラーにします。`MAX_TOKENS` なら注記を付けます。

Claudeの `effort` は、Geminiには渡しません。Gemini側にはその設定がないためです。

## まとめ

- **機能を足すときは、`FEATURES` に1つ書き足すだけ**です。画面は自動で増えます。
- 入力値は、`build_prompt` で指示文の穴に埋め込まれ、`BASE_SYSTEM` と一緒にAIへ渡ります。
- AIごとの違い(呼び方、エラー、終了理由)は、`stream_text` の中に閉じ込めてあります。

`app.py` と合わせて読むと、「入力 → プロンプト → AI → 画面」の流れが、全部つながります。
