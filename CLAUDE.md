# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 言語ルール

ユーザーへの説明、質問、作業報告、ドキュメントの作成は、原則として日本語で行うこと。

## 概要

個人用の日本語AIライティングツール。Anthropic APIを呼び出すStreamlit製のUIです。画面の文言とプロンプトはすべて日本語です。テスト、リンター設定、ビルド手順はなく、ディレクトリはgitリポジトリではありません。

## コマンド

```
pip install -r requirements.txt          # anthropic, streamlit, python-dotenv(バージョン固定なし)
Copy-Item .env.example .env              # PowerShell の場合(bash なら cp)。ANTHROPIC_API_KEY を設定(任意。サイドバーからキーを入力しても可)
streamlit run app.py
python -m py_compile app.py writer_core.py   # テストがないため、変更後はまず構文チェック
```

実際の動作確認は `streamlit run app.py` で画面を開いて行う(APIキーが必要で、生成のたびにAPI料金がかかる)。

## 開発方針

- 開発環境は Windows(PowerShell)。コマンドを案内するときは PowerShell の構文にする。
- 機能の追加・変更は `writer_core.py` の `FEATURES` のみで完結させ、`app.py` に機能ごとの分岐を書かない。
- プロンプト(`instruction`、`BASE_SYSTEM`)は日本語で書く。`BASE_SYSTEM` を変えると全機能の出力に影響するので、慎重に扱う。
- モデルIDと `output_config` などのAPIパラメータは、変更前に必ず最新の仕様を確認する(推測で書き換えない)。
- `.env` と、画面に入力されたAPIキーは、ログ・コミット・ファイル出力に含めない。`.env.example` にはダミー値だけを置く。
- 新しい依存パッケージを追加したら `requirements.txt` にも書く。
- DBやファイル保存は使わない方針(履歴はセッション内のみ)。永続化を足す場合は先に相談する。

## アーキテクチャ

ファイルは2つだけです。

- `writer_core.py` — UI以外のロジックをすべて持ちます。`FEATURES` レジストリ(`Feature` / `Field` データクラス)、`build_prompt`、`get_client`、`stream_text`(Claudeのストリーミング呼び出し)があります。
- `app.py` — Streamlitのスクリプト。UIを `FEATURES` から**汎用的に描画**します。サイドバーのラジオボタンで機能を選び、入力フォームは `feature.fields` をループして組み立てます(`kind` は `text`、`area`、`select`)。

### 機能の追加・変更

編集するのは `writer_core.py` の `FEATURES` だけで、`app.py` は変更不要です。分かりにくい制約は次のとおりです。

- `Feature.instruction` は `str.format_map` で埋め込まれるため、各 `{key}` は `Field.key` と一致させる必要があります。空の値は `"なし"` になり、未定義のキーは `""` になります(`_Safe` による)。指示文の中で波括弧をそのまま使いたい場合は `{{ }}` とエスケープします。
- 機能の**最初のフィールド**は必須扱いです。`app.py` は生成前に `feature.fields[0]` だけを検証します。
- `select` フィールドの `default` は `options` に含めてください。含まれていない場合、`app.py` は先頭の選択肢にフォールバックします。

### API呼び出し(`stream_text`)

- テキストの断片を yield するジェネレータで、`st.write_stream` が受け取ります。
- `client.messages.stream` を使い、`output_config={"effort": ...}`(サイドバーのスライダーで low/medium/high)と `max_tokens=32000` を指定します。
- stop reason はストリーム終了後に処理します。`refusal` は `RuntimeError` を送出し、`app.py` がエラーとして表示します。`max_tokens` の場合は末尾に注記を出力します。
- システムプロンプトは `BASE_SYSTEM` に、サイドバーの任意の「守らせたいルール」を連結したものです。`BASE_SYSTEM` は、本文のみを出力すること、不明点は `[要確認]` と記すことを指示します。
- `MODELS` はUIのラベルをモデルID(`claude-opus-5-5`、`claude-sonnet-5-5`、`claude-haiku-5-5`)に対応づけます。

### 状態とキー

- データベースはありません。履歴は `st.session_state.history` にあり、セッション終了で消えます。
- APIキーの優先順位は、サイドバーの入力、次に環境変数 `ANTHROPIC_API_KEY`(インポート時に `load_dotenv()` が `.env` から読み込む)の順です。サイドバーのキーは保存されません。
- `app.py` は `anthropic` の例外(認証、レート制限、接続、ステータス)を捕捉し、日本語のエラーメッセージを表示します。新しいエラー処理もこの形式に合わせてください。
