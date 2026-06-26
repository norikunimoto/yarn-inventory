import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

from flask import Flask, request, jsonify
from flask_cors import CORS
from google.oauth2 import service_account
from googleapiclient.discovery import build
from dotenv import load_dotenv
from pathlib import Path
import anthropic
import os
import json
import re
from datetime import datetime

# app.py と同じディレクトリの .env を明示的に読み込む
load_dotenv(Path(__file__).parent / '.env', override=True)

app = Flask(__name__, static_folder='.', static_url_path='')
CORS(app)

SPREADSHEET_ID = os.getenv('SPREADSHEET_ID')
SHEET_NAME = '在庫'
SHEET_RANGE = f"'{SHEET_NAME}'"
SCOPES = ['https://www.googleapis.com/auth/spreadsheets']
HEADERS = ['登録日時', 'メーカー', '商品名', '色番号', '色名', 'ロット番号', '太さ', '素材', '重量(g)', '糸長(m)', '推奨針サイズ', '数量', '状態', 'メモ']


def get_sheets_service():
    creds_json = os.getenv('GOOGLE_CREDENTIALS_JSON')
    if not creds_json:
        raise RuntimeError('GOOGLE_CREDENTIALS_JSON が環境変数に設定されていません')
    credentials = service_account.Credentials.from_service_account_info(
        json.loads(creds_json), scopes=SCOPES
    )
    return build('sheets', 'v4', credentials=credentials).spreadsheets()


def ensure_sheet_and_header():
    sheets = get_sheets_service()
    spreadsheet = sheets.get(spreadsheetId=SPREADSHEET_ID).execute()
    existing = [s['properties']['title'] for s in spreadsheet['sheets']]

    if SHEET_NAME not in existing:
        sheets.batchUpdate(
            spreadsheetId=SPREADSHEET_ID,
            body={'requests': [{'addSheet': {'properties': {'title': SHEET_NAME}}}]}
        ).execute()

    result = sheets.values().get(
        spreadsheetId=SPREADSHEET_ID,
        range=f'{SHEET_RANGE}!A1:N1'
    ).execute()

    values = result.get('values', [])
    if not values or values[0] != HEADERS:
        sheets.values().update(
            spreadsheetId=SPREADSHEET_ID,
            range=f'{SHEET_RANGE}!A1',
            valueInputOption='USER_ENTERED',
            body={'values': [HEADERS]}
        ).execute()


@app.route('/')
def index():
    return app.send_static_file('index.html')


@app.route('/api/analyze-label', methods=['POST'])
def analyze_label():
    try:
        data = request.json
        image_data = data.get('image', '')

        if not image_data:
            return jsonify({'error': '画像データがありません'}), 400

        # "data:image/jpeg;base64,..." → media_type + base64 data
        if ',' in image_data:
            header, b64_data = image_data.split(',', 1)
            media_type = header.split(':')[1].split(';')[0] if ':' in header else 'image/jpeg'
        else:
            b64_data = image_data
            media_type = 'image/jpeg'

        api_key = os.getenv('ANTHROPIC_API_KEY')
        if not api_key:
            return jsonify({'error': 'ANTHROPIC_API_KEY が .env に設定されていません'}), 500
        client = anthropic.Anthropic(api_key=api_key)

        KEYS = ['メーカー', '商品名', '色番号', '色名', 'ロット番号', '太さ', '素材', '重量', '糸長', '推奨針サイズ']
        prompt = (
            'これは毛糸（ニット用糸）のラベル画像です。'
            '画像に写っているすべての文字をよく読み、以下の項目を抽出してください。\n'
            'ラベルには日本語・英語・数字が混在していることがあります。\n'
            '・メーカー: 製造会社名（例: ハマナカ、ダルマ、Opal）\n'
            '・商品名: 糸の製品名（例: アメリー、毛糸だま）\n'
            '・色番号: 色を識別する番号やコード（例: 20、Col.5）\n'
            '・色名: 色の名前（例: サーモンピンク、ネイビー）\n'
            '・ロット番号: ロットやDye Lot番号（例: L5、Lot 3）\n'
            '・太さ: 糸の太さ区分（例: 合太、中細、極太、DK、Worsted）\n'
            '・素材: 繊維の種類と割合（例: ウール100%、アクリル60%ウール40%）\n'
            '・重量: グラム数（数値のみ、例: 40）\n'
            '・糸長: メートル数（数値のみ、例: 110）\n'
            '・推奨針サイズ: 棒針・かぎ針のサイズ（例: 5号〜6号、3.5mm）\n\n'
            '読み取れない・記載のない項目は必ず空文字 "" にしてください。nullは使わないでください。\n'
            '余計な説明は一切不要です。必ず次のJSON形式のみで返してください:\n'
            '{"メーカー": "", "商品名": "", "色番号": "", "色名": "", "ロット番号": "", '
            '"太さ": "", "素材": "", "重量": "", "糸長": "", "推奨針サイズ": ""}'
        )

        message = client.messages.create(
            model='claude-sonnet-4-6',
            max_tokens=1024,
            messages=[{
                'role': 'user',
                'content': [
                    {
                        'type': 'image',
                        'source': {
                            'type': 'base64',
                            'media_type': media_type,
                            'data': b64_data
                        }
                    },
                    {'type': 'text', 'text': prompt}
                ]
            }]
        )

        response_text = message.content[0].text.strip()
        print(f'[analyze-label] AI raw response:\n{response_text}\n', flush=True)

        # ```json ... ``` ブロックを優先して抽出、なければ最初の { } を使う
        code_block = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', response_text, re.DOTALL)
        if code_block:
            json_str = code_block.group(1)
        else:
            brace_match = re.search(r'\{.*\}', response_text, re.DOTALL)
            json_str = brace_match.group() if brace_match else response_text

        try:
            extracted = json.loads(json_str)
        except json.JSONDecodeError as e:
            print(f'[analyze-label] JSON parse error: {e}\nRaw: {json_str}', flush=True)
            return jsonify({'error': f'AI応答のJSON解析に失敗しました: {e}'}), 500

        # null → 空文字 に正規化、キー不足を補完
        for key in KEYS:
            extracted[key] = extracted.get(key) or ''

        return jsonify({'success': True, 'data': extracted})

    except Exception as e:
        print(f'[analyze-label] Exception: {e}', flush=True)
        return jsonify({'error': str(e)}), 500


@app.route('/api/inventory', methods=['GET'])
def get_inventory():
    try:
        sheets = get_sheets_service()
        result = sheets.values().get(
            spreadsheetId=SPREADSHEET_ID,
            range=f'{SHEET_NAME}!A:M'
        ).execute()

        values = result.get('values', [])
        if len(values) <= 1:
            return jsonify({'items': []})

        items = []
        for i, row in enumerate(values[1:], start=2):
            padded = row + [''] * (14 - len(row))
            items.append({
                'row': i,
                'datetime': padded[0],
                'maker': padded[1],
                'name': padded[2],
                'colorNumber': padded[3],
                'colorName': padded[4],
                'lotNumber': padded[5],
                'thickness': padded[6],
                'material': padded[7],
                'weight': padded[8],
                'yarnLength': padded[9],
                'needleSize': padded[10],
                'quantity': padded[11],
                'condition': padded[12],
                'memo': padded[13]
            })

        return jsonify({'items': items})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/inventory', methods=['POST'])
def add_inventory():
    try:
        data = request.json
        now = datetime.now().strftime('%Y/%m/%d %H:%M:%S')

        row = [
            now,
            data.get('maker', ''),
            data.get('name', ''),
            data.get('colorNumber', ''),
            data.get('colorName', ''),
            data.get('lotNumber', ''),
            data.get('thickness', ''),
            data.get('material', ''),
            data.get('weight', ''),
            data.get('yarnLength', ''),
            data.get('needleSize', ''),
            data.get('quantity', ''),
            data.get('condition', ''),
            data.get('memo', '')
        ]

        ensure_sheet_and_header()

        sheets = get_sheets_service()
        sheets.values().append(
            spreadsheetId=SPREADSHEET_ID,
            range=f'{SHEET_RANGE}!A:N',
            valueInputOption='USER_ENTERED',
            insertDataOption='INSERT_ROWS',
            body={'values': [row]}
        ).execute()

        return jsonify({'success': True, 'datetime': now})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/inventory/<int:row>', methods=['PUT'])
def update_inventory(row):
    try:
        data = request.json
        row_data = [
            data.get('datetime', ''),
            data.get('maker', ''),
            data.get('name', ''),
            data.get('colorNumber', ''),
            data.get('colorName', ''),
            data.get('lotNumber', ''),
            data.get('thickness', ''),
            data.get('material', ''),
            data.get('weight', ''),
            data.get('yarnLength', ''),
            data.get('needleSize', ''),
            data.get('quantity', ''),
            data.get('condition', ''),
            data.get('memo', '')
        ]

        sheets = get_sheets_service()
        sheets.values().update(
            spreadsheetId=SPREADSHEET_ID,
            range=f'{SHEET_RANGE}!A{row}:N{row}',
            valueInputOption='USER_ENTERED',
            body={'values': [row_data]}
        ).execute()

        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/inventory/<int:row>', methods=['DELETE'])
def delete_inventory(row):
    try:
        sheets = get_sheets_service()
        spreadsheet = sheets.get(spreadsheetId=SPREADSHEET_ID).execute()

        sheet_id = None
        for sheet in spreadsheet['sheets']:
            if sheet['properties']['title'] == SHEET_NAME:
                sheet_id = sheet['properties']['sheetId']
                break

        if sheet_id is None:
            return jsonify({'error': 'シートが見つかりません'}), 404

        sheets.batchUpdate(
            spreadsheetId=SPREADSHEET_ID,
            body={
                'requests': [{
                    'deleteDimension': {
                        'range': {
                            'sheetId': sheet_id,
                            'dimension': 'ROWS',
                            'startIndex': row - 1,
                            'endIndex': row
                        }
                    }
                }]
            }
        ).execute()

        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    app.run(debug=False, port=port)
