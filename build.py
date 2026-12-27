#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""京栄センター 寮付き求人サイトを作るプログラム。

使い方:
  python build.py sanitize raw.json data/jobs.json   # 元の案件一覧 → 公開してよい項目だけのデータ
  python build.py render  data/jobs.json site         # 公開用データ → サイト一式

raw.json は {"values": [[見出し行], [1行目], ...]} か、その行だけの配列。
元の案件一覧（派遣会社名・派遣先名・紹介料・応募条件を含む）は、この置き場所には置かない。
"""
import sys, os, re, json, html, hashlib, datetime, shutil, time, unicodedata, urllib.request, urllib.error

BASE = os.environ.get("SITE_BASE", "https://kyoeicenter.co.jp/")
OUBO = "https://kyoei-ryo.netlify.app/oubo/"
# 求人ページの応募フォームの送り先（個人Gmailの「かんたん履歴書_受信」スクリプト。kind=job_apply で拠点のエルメ対応ルームへ通知）
APPLY_ENDPOINT = "https://script.google.com/macros/s/AKfycbypoU3nNWAFM5oebsGliZ8PZ4e-5JcDgizXRandcOTUgrFRD96t9GWawCmLU9zvkjE9/exec"
BASE_OF_PREF = {}
for _b, _ps in (("tokyo", "北海道 青森県 岩手県 宮城県 秋田県 山形県 福島県 茨城県 栃木県 群馬県 埼玉県 千葉県 東京都 神奈川県 新潟県 山梨県"),
                ("nagoya", "富山県 石川県 福井県 長野県 岐阜県 静岡県 愛知県 三重県"),
                ("osaka", "滋賀県 京都府 大阪府 兵庫県 奈良県 和歌山県 鳥取県 島根県 岡山県 広島県 山口県 徳島県 香川県 愛媛県 高知県"),
                ("fukuoka", "福岡県 佐賀県 長崎県 熊本県 大分県 宮崎県 鹿児島県 沖縄県")):
    for _p in _ps.split():
        BASE_OF_PREF[_p] = _b


def apply_form(j, t, url):
    """求人ページの中で完結する応募フォーム（Googleしごと検索のルール：その求人への応募がページ内でできること）"""
    return (
        '<div class="card oubo" id="oubo"><h2>この求人に応募する</h2>'
        '<p class="note">かんたん1分・履歴書なし。送信後、担当者からお電話かLINEでご連絡します（紹介は無料）。</p>'
        '<form class="ofm" data-endpoint="%s" data-job="%s" data-title="%s" data-pref="%s" data-city="%s" data-base="%s" data-url="%s">'
        '<label>お名前<b>必須</b><input name="name" required maxlength="40" autocomplete="name" placeholder="例）山田 太郎"></label>'
        '<label>電話番号<b>必須</b><input name="phone" required type="tel" inputmode="tel" maxlength="15" autocomplete="tel" placeholder="例）09012345678"></label>'
        '<details class="opt"><summary>年齢・働き始める時期など（任意）</summary>'
        '<label>年齢<input name="age" type="number" inputmode="numeric" min="15" max="80" placeholder="例）30"></label>'
        '<label>働き始められる時期<select name="start"><option value="">選んでください</option><option>すぐにでも</option>'
        '<option>1週間以内</option><option>2週間以内</option><option>1か月以内</option><option>未定・相談したい</option></select></label>'
        '<label>ひとこと（任意）<textarea name="note" maxlength="200" rows="2" placeholder="例）寮に今日から入りたい、夜勤OK など"></textarea></label>'
        '</details>'
        '<input name="hp" class="hp" tabindex="-1" autocomplete="off" aria-hidden="true">'
        '<button type="submit">この求人に応募する</button>'
        '<p class="note">入力いただいた情報は、京栄センターからお仕事のご紹介・ご連絡をするためだけに使います。</p>'
        '<p class="omsg" hidden></p></form>'
        '<p class="note">LINEで先に相談したい方は <a href="%s">こちら</a></p></div>'
    ) % (e(APPLY_ENDPOINT), e(j["id"]), e(t), e(j["pref"]), e(j["city"]), BASE_OF_PREF.get(j["pref"], "default"), e(url), e(OUBO))
LP = "https://kyoei-ryo.netlify.app/"
JST = datetime.timezone(datetime.timedelta(hours=9))
TODAY = datetime.datetime.now(JST).date()

COLS = ["agency", "name", "no", "pref", "addr", "job", "shift", "hourly", "monthly", "dorm", "dormfee",
        "age", "sex", "foreign", "tattoo", "couple", "holiday", "hours", "schedule", "bonus", "cond",
        "headcount", "fee", "feenote", "access"]

PREFS = ["北海道", "青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県", "茨城県", "栃木県", "群馬県", "埼玉県",
         "千葉県", "東京都", "神奈川県", "新潟県", "富山県", "石川県", "福井県", "山梨県", "長野県", "岐阜県", "静岡県",
         "愛知県", "三重県", "滋賀県", "京都府", "大阪府", "兵庫県", "奈良県", "和歌山県", "鳥取県", "島根県", "岡山県",
         "広島県", "山口県", "徳島県", "香川県", "愛媛県", "高知県", "福岡県", "佐賀県", "長崎県", "熊本県", "大分県",
         "宮崎県", "鹿児島県", "沖縄県"]
SEIREI = {"札幌市", "仙台市", "さいたま市", "千葉市", "横浜市", "川崎市", "相模原市", "新潟市", "静岡市", "浜松市",
          "名古屋市", "京都市", "大阪市", "堺市", "神戸市", "岡山市", "広島市", "北九州市", "福岡市", "熊本市"}

# 載せない行（年齢・性別・国籍・健康・体格・社内向けの情報）
SENSITIVE = re.compile(
    r"歳|才(?![能覚])|年齢|年代|若手|若年|男性|女性|男女|女子|男子|主婦|主夫|外国|国籍|日本人|日本語|ネイティブ|タトゥー|"
    r"刺青|入れ墨|入墨|ＴＴ|TT[:：]|紹介料|マージン|手数料|ランク|営業所[:：]|お仕事No|マスタ|持病|既往|病歴|色弱|色覚|"
    r"アレルギ|てんかん|ヘルニア|腰痛|精神|喘息|ぜんそく|妊娠|身長|体重|ウエスト|ｳｴｽﾄ|BMI|視力|利き手|左利き|右利き|"
    r"制服[:：]|作業服上限|[0-9０-９]L(迄|まで)|派遣会社|派遣元|面接NG|NG[:：]|不可[:：]|担当[:：]|締切|〆切|"
    r"募集人数|充足|ステータス")
AGENCIES = ["フジアルテ", "平山", "ワールドインテック", "ワールド", "BREXA", "ブレクサ", "高木工業", "日本ケイテム", "ケイテム",
            "UTエイム", "ＵＴエイム", "NMS", "ＮＭＳ", "日本マニュファクチャリングサービス", "ウイルテック", "エヌエステック",
            "エヌエス", "ニッコー", "日研トータルソーシング", "日研", "ビート", "東洋ワーク", "DPT", "ジョブスル", "ライデル",
            "アウトソーシング", "テクノスマイル", "トーコー", "綜合キャリアオプション", "ランスタッド", "スタッフサービス"]
MAKERS = ["ロッテ", "トヨタ", "TOYOTA", "レクサス", "日産", "NISSAN", "ホンダ", "HONDA", "本田技研", "マツダ", "MAZDA", "スバル", "SUBARU",
          "スズキ", "SUZUKI", "ダイハツ", "三菱", "いすゞ", "いすず", "日野自動車", "UDトラックス", "ヤマハ", "カワサキ", "川崎重工",
          "デンソー", "DENSO", "アイシン", "AISIN", "豊田自動織機", "豊田合成", "トヨタ紡織", "ジェイテクト", "小糸製作所", "矢崎",
          "住友電装", "住友", "日立", "東芝", "パナソニック", "Panasonic", "ソニー", "SONY", "シャープ", "キヤノン", "Canon", "ニコン",
          "リコー", "エプソン", "富士フイルム", "富士通", "NEC", "村田製作所", "ムラタ", "京セラ", "TDK", "ローム", "キオクシア",
          "ルネサス", "東京エレクトロン", "SCREEN", "ディスコ", "信越", "SUMCO", "クボタ", "ヤンマー", "井関", "コマツ", "小松製作所",
          "ファナック", "安川電機", "オムロン", "キーエンス", "ダイキン", "ブリヂストン", "ブリジストン", "横浜ゴム", "住友ゴム",
          "TOYO TIRE", "旭化成", "東レ", "帝人", "花王", "資生堂", "ライオン", "ユニ・チャーム", "ユニチャーム", "日清", "明治",
          "森永", "山崎製パン", "ヤマザキ", "味の素", "キユーピー", "サントリー", "アサヒ", "キリン", "コカ・コーラ", "伊藤ハム",
          "日本ハム", "プリマハム", "LIXIL", "リクシル", "YKK", "TOTO", "IHI", "JFE", "日本製鉄", "神戸製鋼", "コベルコ", "テスラ",
          "Apple", "アップル", "アマゾン", "Amazon", "ヤマト運輸", "佐川", "日本通運", "DNP", "大日本印刷", "凸版", "TOPPAN",
          "ジヤトコ", "JATCO", "アドヴィックス", "マレリ", "カルソニック", "ボッシュ", "BOSCH", "ミネベア", "日本電産", "ニデック",
          "マキタ", "SMC", "THK", "NTN", "NSK", "日本精工", "テルモ", "オリンパス", "HOYA", "AGC", "旭硝子", "日本ガイシ",
          "日本特殊陶業", "イビデン", "太陽誘電", "アルプスアルパイン", "アルプス", "JSR", "レゾナック", "昭和電工", "プライムアース",
          "プライムプラネット", "パナソニックエナジー", "GSユアサ", "エンビジョン", "AESC"]
CARS = re.compile(r"プリウス|アルファード|ヴェルファイア|カローラ|クラウン|ヤリス|ハリアー|ランドクルーザー|ランクル|ノア|ヴォクシー|"
                  r"アクア|シエンタ|ハイエース|ＲＡＶ４|RAV4|セレナ|ノート|エクストレイル|スカイライン|リーフ|フィット|フリード|"
                  r"ステップワゴン|ヴェゼル|N-BOX|シビック|CX-[0-9]|ロードスター|フォレスター|インプレッサ|レヴォーグ|ジムニー|"
                  r"スイフト|ハスラー|タント|ムーヴ|デリカ|アウトランダー|エルフ|フォワード|レンジャー|プロフィア")
# 派遣会社から「求人媒体に載せないで」と指定されている案件は、どの欄に書かれていても載せない
NOPOST = re.compile(r"掲載.{0,6}(NG|ＮＧ|厳禁|不可|禁止|[×✕])|媒体.{0,10}(NG|ＮＧ|厳禁|不可|禁止|[×✕])")
GENERIC = {"スチール", "工場", "事業所", "製作所", "センター", "物流", "食品", "工業", "産業", "電機", "電子", "化学", "精機", "製造", "本社",
           "第一", "第二", "第三", "支店", "営業所", "倉庫", "日本", "東京", "大阪", "名古屋", "九州", "関西", "関東", "東北", "中部",
           "西日本", "東日本", "テクノ", "サービス", "ロジ", "ロジスティクス", "物流センター", "配送センター", "テック", "技研",
           "自動車", "部品", "金属", "樹脂", "化成", "精密", "機械", "製薬", "薬品", "運輸", "梱包", "株式会社", "グループ", "案件",
           "新規", "増員", "急募", "寮付き", "日勤", "夜勤", "交替", "交代", "検査", "組立", "加工", "塗装", "溶接", "機械オペ"}
SUFFIX = re.compile(r"(株式会社|有限会社|合同会社|\(株\)|（株）|㈱|\(有\)|（有）|㈲)")
TAIL = re.compile(r"(第?[0-9０-９一二三四五六七八九十]*(工場|事業所|事業場|センター|支店|営業所|本社|製造所|プラント|物流センター|"
                  r"DC|ＤＣ|倉庫|工区|棟|地区|サイト|ファクトリー))+$")

CATS = [
    (r"半導体|ウエハ|ウェハ|ウエーハ", "半導体関連の製造スタッフ"),
    (r"保全|メンテナンス|保守|技術職|エンジニア", "設備保全・技術スタッフ"),
    (r"フォークリフト|リフト作業|リフトオペ", "フォークリフト作業スタッフ"),
    (r"(自動車|車体|車両|クルマ|エンジン|トラック|バス).{0,25}(組立|組み立て|組付|組み付|取付|取り付)|"
     r"(組立|組み立て|組付|組み付).{0,25}(自動車|車体|車両|エンジン)", "自動車の組立スタッフ"),
    (r"自動車部品|車の部品|カーパーツ|車載|自動車用|自動車関連", "自動車部品の製造スタッフ"),
    (r"溶接", "溶接スタッフ"),
    (r"塗装", "塗装スタッフ"),
    (r"食品(?!包装|容器|トレー|用|パッケージ)|弁当|パン(?!フ|チ)|菓子|飲料|惣菜|冷凍食品|食肉|調味料|乳製品|チョコ", "食品の製造スタッフ"),
    (r"医薬|薬品|化粧品|医療機器|医療用", "医薬品・化粧品の製造スタッフ"),
    (r"機械オペ|マシンオペ|オペレーター|オペレータ|機械操作|マシン操作|機械OP|マシンOP|NC旋盤|マシニング", "機械オペレーター"),
    (r"電子部品|基板|コンデンサ|電池|バッテリー|液晶|コネクタ", "電子部品の製造スタッフ"),
    (r"組立|組み立て|組付|組み付", "組立スタッフ"),
    (r"加工|プレス|研磨|切削|成形|成型|鋳造|鍛造|メッキ|めっき", "部品の加工スタッフ"),
    (r"ピッキング|仕分|倉庫|入出庫|入庫|出庫", "倉庫内の軽作業スタッフ"),
    (r"検査|検品|目視", "検査スタッフ"),
]


def nfkc(s):
    """全角英数や半角カナをそろえる。丸数字（①など）は時刻とくっつくと読み違えるので残す。"""
    return "".join(c if "\u2460" <= c <= "\u2473" else unicodedata.normalize("NFKC", c) for c in str(s or ""))


def norm(s):
    return re.sub(r"[ \t\u3000]+", " ", nfkc(s).replace("\r", "")).strip()


def to_int(s):
    s = str(s or "").translate(str.maketrans("０１２３４５６７８９，", "0123456789,"))
    m = re.search(r"\d[\d,]*", s)
    if not m:
        return None
    try:
        v = int(m.group(0).replace(",", ""))
    except ValueError:
        return None
    if "万" in s and v < 1000:
        v *= 10000
    return v


_PREF_RX = "|".join(["北海道", "東京都", "京都府", "大阪府"] + [x for x in [
    "青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県", "茨城県", "栃木県", "群馬県", "埼玉県", "千葉県", "神奈川県", "新潟県", "富山県",
    "石川県", "福井県", "山梨県", "長野県", "岐阜県", "静岡県", "愛知県", "三重県", "滋賀県", "兵庫県", "奈良県", "和歌山県", "鳥取県", "島根県",
    "岡山県", "広島県", "山口県", "徳島県", "香川県", "愛媛県", "高知県", "福岡県", "佐賀県", "長崎県", "熊本県", "大分県", "宮崎県", "鹿児島県", "沖縄県"]])


def clean_addr(addr):
    """住所欄のゆれを直す（①や〒の前置き、旧字・部首文字、都道府県名の二重書き、「神」の抜け）"""
    out = []
    for line in nfkc(addr or "").split("\n"):
        l = line.replace("⻑", "長").replace("縣", "県").strip()
        l = re.sub(r"^[\s\W①-⑳]+", "", l)
        l = re.sub(r"^〒?\s*\d{3}-?\d{4}\s*", "", l)
        l = re.sub(r"^奈川県", "神奈川県", l)
        l = re.sub(r"^(%s)(\s*\1)+" % _PREF_RX, r"\1", l)
        m = re.search(_PREF_RX, l)
        if m and m.start() > 0 and m.start() <= 15:  # 「本社工場:栃木県…」「富士工場/静岡県…」の前置きを外す
            l = l[m.start():]
        l = re.sub(r"\([ァ-ヶー]+\)", "", l)  # 読みがな（オオイタケン）
        l = re.sub(r"^北海道札幌(?!市)", "北海道札幌市", l)
        l = re.sub(r"^((?:%s).{1,4})群(.{1,5}[町村])" % _PREF_RX, r"\1郡\2", l)  # 山武群→山武郡
        l = re.sub(r"^((?:%s).{1,4})氏$" % _PREF_RX, r"\1市", l)  # 敦賀氏→敦賀市
        out.append(l)
    # 1行目が「大泉工場】」のような見出しだけなら、都道府県で始まる行を先頭にする
    if out and not re.match(_PREF_RX, out[0]):
        k = next((i for i, x in enumerate(out) if re.match(_PREF_RX, x)), None)
        if k is not None and len(out[0]) <= 15:
            out = out[k:] + out[:k]
    return "\n".join(out)


MANAGED = re.compile(r"管理する|管理事務所|面接会場|面接地|登録会場")
WORKAT = re.compile(r"(研修地|研修先|勤務地|就業先|就業場所|配属先)[】\]:：\s/]*((%s)[^\n/]{2,30})")



def city_of(pref, addr):
    a = re.sub(r"\s+", "", nfkc(addr))
    a = re.sub(r"^[^\w]+", "", a)
    a = re.sub(r"^(〒?\d{3}-?\d{4})", "", a)
    for p in PREFS:
        if a.startswith(p):
            a = a[len(p):]
            break
    if not a:
        return None
    m = re.match(r"(大和郡山市|郡山市|郡上市|蒲郡市|小郡市)", a)
    if not m and "郡" in a[:6] and not re.search(r"[市区]", a[:a.index("郡")]):
        m = re.match(r"(?:[^郡]{1,5}郡)*?([^郡市]{1,5}郡[^郡]{1,6}?[町村])", a)
        if m:
            return m.group(1)
        m = re.match(r"([^郡]{1,5}郡)", a)  # 町村名が書かれていないときは郡までで止める
        if m:
            return m.group(1)
    if not m and pref == "東京都":
        m = re.match(r"(.{1,3}区)", a)
        if m:
            return m.group(1)
    if not m:
        m = re.match(r"(.{1,7}?市)", a)
        if m and a[m.end():m.end() + 1] == "市":
            m = re.match(re.escape(m.group(1)) + "市", a)
    if m:
        c = m.group(0)
        if c in SEIREI:
            k = re.match(r"(.{1,3}?区)", a[len(c):])
            if k:
                c += k.group(1)
        return c
    m = re.match(r"(.{1,6}?[町村])", a)
    return m.group(1) if m else None


def name_tokens(name):
    """案件名の欄から派遣先の社名を取り出す（【派遣】や※以降のメモは社名ではないので捨てる）。"""
    s = nfkc(name).strip()
    s = re.sub(r"【[^】]*】|\[[^\]]*\]", " ", s).strip()
    s = SUFFIX.sub(" ", s).replace("(株)", " ").replace("(有)", " ").strip()
    s = re.split(r"[※(/<@\n]", s)[0]
    parts = [p for p in re.split(r"[\s_]+", s) if p]
    out = set()
    if not parts:
        return out
    p = parts[0]
    core = TAIL.sub("", p)
    for t in (p, core):
        if len(t) >= 3 and t not in GENERIC and not re.fullmatch(r"[0-9A-Za-z]{1,3}", t):
            out.add(t)
    return out


def build_scrubber(rows):
    glob_tokens = set()
    for r in rows:
        for t in name_tokens(r["name"]):
            if len(t) >= 4:
                glob_tokens.add(t)
    words = sorted(set(AGENCIES) | set(MAKERS) | glob_tokens, key=len, reverse=True)
    place = "|".join(sorted(PREFS, key=len, reverse=True))
    def pat(w):
        if re.fullmatch(r"[ -~]+", w):  # 英字だけの社名は、単語の途中では反応させない
            return r"(?<![A-Za-z])" + re.escape(w) + r"(?![A-Za-z])"
        return re.escape(w)
    rx = re.compile("(" + "|".join(pat(w) for w in words) + r")(?![市区町村郡県駅])", re.I)
    return rx, place


DATED = re.compile(r"\d{1,2}/\d{1,2}|\d{1,2}月|入社スケジュール|入社日|赴任|開始日|期間限定|キャンペーン")
EMPTY = re.compile(r"^[\W_]*(要確認|不明|未定|なし|無し|確認中)?[\W_]*$|^(通勤|最寄り?駅?)[::]\s*(要確認|不明|未定|-)?$")


def clean_text(text, own_tokens, rx):
    """1行ずつ見て、載せない行（条件・日付・社名が入った行）を落とす。"""
    out = []
    for line in str(text or "").replace("\r", "").split("\n"):
        line = norm(line)
        if not line or EMPTY.search(line):
            continue
        if SENSITIVE.search(line) or CARS.search(line) or DATED.search(line):
            continue
        if rx.search(line) or any(t in line for t in own_tokens) or SUFFIX.search(line) or "グループ" in line:
            continue
        line = re.sub(r"https?://\S+|\b0\d{1,4}-\d{1,4}-\d{3,4}\b", "", line).strip()
        if line:
            out.append(line)
    return "\n".join(out)


HYPE = re.compile(r"円|万|特典|手取り|収入|稼|寮|入社|歓迎|応募|未経験|安心|研修|オススメ|おすすめ|魅力|活躍|キャリア|成長|還元|転職|お金|"
                  r"支給|メニュー|食堂|ワンコイン|課金|貯金|月給|時給|賞与|連休|休み|家族|スーパー|コンビニ|当社|弊社|スタッフ|先輩|正社員|面接|選考|"
                  r"あなた|朗報|プライベート|推し|コスパ|ご紹介|悩|趣味|直接雇用|上場|将来|家庭|ピッタリ|ぴったり|長期|心配|大手|貢献|"
                  r"ステップアップ|方に|方も|方$|な方|必用|必要な要素|詳しい仕事内容|◢|◤|■工場ワーク|人間関係")
TASK = re.compile(r"作業|組立|組み立て|組付|組み付|取り付|取付|検査|検品|加工|セット|機械|運搬|梱包|製造|溶接|塗装|操作|オペ|ピッキング|仕分|"
                  r"洗浄|研磨|成形|プレス|投入|チェック|入力|測定|保全|点検|箱詰|包装|運転|搬送|切断|組み込|はんだ|半田")
_PAGE_CACHE = {}


def fetch_page(url):
    if url in _PAGE_CACHE:
        return _PAGE_CACHE[url]
    text = ""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; kyoei-jobs-builder)"})
        with urllib.request.urlopen(req, timeout=20) as r:
            text = r.read(600000).decode("utf-8", "replace")
        time.sleep(0.5)
    except Exception:
        text = ""
    _PAGE_CACHE[url] = text
    return text


def job_from_page(html_text, codes, toks, rx):
    """派遣会社の求人ページから「仕事内容」の欄を取り出し、作業内容を説明している行だけ残す。
    ページにお仕事Noが書かれていないとき（別の求人のページだったとき）は使わない。"""
    if not html_text:
        return ""
    plain = nfkc(re.sub(r"<[^>]+>", " ", html_text)).lower()
    if not any(c and nfkc(c).lower() in plain for c in codes):
        return ""
    m = re.search(r"<th[^>]*>\s*お?仕事内容\s*</th>\s*<td[^>]*>(.*?)</td>", html_text, re.S)
    if not m:
        return ""
    body = re.sub(r"<br\s*/?>|</p>|</h\d>|</li>|</div>", "\n", m.group(1))
    body = html.unescape(re.sub(r"<[^>]+>", "", body))
    out = []
    for line in body.split("\n"):
        line = norm(line)
        if not line:
            continue
        if re.fullmatch(r"[〜~・\-－ー=＝\s]{4,}", line):
            if out:
                break  # 区切り線より下は宣伝文が多いので見ない
            continue
        line = re.sub(r"[!♪☆★◎♥]+", "", line)
        line = re.sub(r"(\.{3}|…)?▼", "：", line).strip()
        if line in ("仕事概要", "お仕事内容", "仕事内容", "業務内容"):
            continue
        if len(line) < 3 or len(line) > 80 or HYPE.search(line) or re.match(r"^[【＜<\[]", line) or line.endswith("?"):
            continue
        line = clean_text(line, toks, rx)
        if line:
            out.append(line)
        if len(out) >= 12:
            break
    text = "\n".join(out)
    return text if len(text) >= 25 and TASK.search(text) else ""  # 作業の説明が1つも無い文章は使わない


def category(job):
    for pat, label in CATS:
        if re.search(pat, job):
            return label
    return "製造スタッフ"


def site_key(name, pref):
    t = nfkc(name)
    t = re.sub(r"【[^】]*】|\[[^\]]*\]|（[^）]*）|\([^)]*\)", "", t)
    t = re.sub(r"(日勤|夜勤|2交替|二交替|3交替|三交替|4組2交替|交替|常昼|★.*|☆.*)", "", t)
    # 現場名そのものはリポジトリに置かないので、番号（ハッシュ）にして照らし合わせる
    return hashlib.sha1((re.sub(r"\s+", " ", t).strip() + "|" + pref).encode()).hexdigest()[:16]


def load_sites():
    """現場ごとに調べた勤務地（市区町村・番地）と主な製品。案件一覧の住所欄で市区町村が読めない求人の補いに使う。"""
    try:
        return json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "sites.json"), encoding="utf-8"))
    except Exception:
        return {}


def sanitize(values, urls=None):
    sites = load_sites()
    used = [0, 0]
    urls = urls or {}
    fetched = [0, 0]
    head = [str(x) for x in values[0]]
    if head and head[0] == "派遣会社":
        values = values[1:]
    rows = []
    for v in values:
        v = (list(v) + [""] * len(COLS))[:len(COLS)]
        rows.append(dict(zip(COLS, [str(x).strip() for x in v])))
    rx, _ = build_scrubber(rows)
    out, seen, skip = [], set(), {}

    def drop(why):
        skip[why] = skip.get(why, 0) + 1

    for r in rows:
        if NOPOST.search("\n".join(r.values())):
            drop("媒体掲載NGの指定あり"); continue
        if re.fullmatch(r"0+", r["headcount"] or ""):
            drop("募集人数0"); continue
        site = sites.get(site_key(r["name"], r["pref"]), {})
        r["addr"] = clean_addr(r["addr"])
        if MANAGED.search(r["addr"]) and site.get("city"):  # 調べた工場の所在地があればそれを使う
            r["addr"] = r["pref"] + site["city"] + site.get("street", "")
            used[0] += 1
        if MANAGED.search(r["addr"]):  # 派遣会社の管理事務所の住所しか書かれていないときは、本文の研修地・勤務地を使う
            w = WORKAT.search(nfkc(r["access"] + "\n" + r["job"]).replace("⻑", "長"))
            if not w:
                drop("勤務地が事務所の住所"); continue
            r["addr"] = clean_addr(w.group(2))
        head = re.sub(r"^[^\w]+", "", nfkc(r["addr"]).strip())
        for p in PREFS:  # 勤務地の欄に書かれた都道府県を優先する
            if head.startswith(p):
                r["pref"] = p
                break
        if r["pref"] not in PREFS:
            drop("都道府県なし"); continue
        city = city_of(r["pref"], r["addr"])
        if not city and site.get("city"):
            city = site["city"]  # 住所欄が空・読めないときは、調べた工場の所在地を使う
            r["addr"] = r["pref"] + city + site.get("street", "")
            used[0] += 1
        if not city:
            drop("市区町村が不明"); continue
        # 番地まで（2026-12-15 若松さんOK：派遣先が分かってもよい）。都道府県・市区町村を除いた1行目だけ使う
        street = nfkc(r["addr"]).strip().split("\n")[0]
        street = re.sub(r"^[^\w]+", "", street)
        for x in (r["pref"], city):
            if street.startswith(x):
                street = street[len(x):]
        street = re.sub(r"[（(].*?[）)]", "", street).strip(" 　,、")
        if not re.search(r"\d", street) or len(street) > 60:
            street = ""
        # 派遣会社の事務所・面接会場の住所（ビルの○階など）は勤務地ではないので出さない
        if re.search(r"ビル|[0-9]+\s*[FＦ]\b|[0-9]+階|オフィス|本社|支店|営業所|事務所|研修|面接", nfkc(r["addr"])):
            street = ""
        hourly, monthly = to_int(r["hourly"]), to_int(r["monthly"])
        if hourly is not None and not (900 <= hourly <= 5000):
            hourly = None
        if monthly is not None and not (150000 <= monthly <= 900000):
            monthly = None
        if not hourly and not monthly:
            drop("給与なし"); continue
        toks = name_tokens(r["name"])
        nodorm = r["dorm"] == "無し"
        job = clean_text(r["job"], toks, rx)
        job = re.sub(r"(…|\.\.\.)+$", "", job).strip()  # 途中で切れた文末の「…」は外す
        if len(job) < 8 and fetched[0] < 400:
            codes = [c.strip() for c in re.split(r"[/／\n、,]", r["no"]) if c.strip()]
            for c in codes:
                u = urls.get(r["agency"] + "|" + c)
                if u:
                    fetched[0] += 1
                    got = job_from_page(fetch_page(u), [c], toks, rx)
                    if got:
                        job = got
                        fetched[1] += 1
                        break
        short = len(job) < 8
        env = []
        for line in r["cond"].split("\n"):
            if not line.startswith("補足:"):
                continue
            t = clean_text(line[3:], toks, rx)
            t = re.sub(r"^[・\s]+", "", t)
            t = re.sub(r"であることを了承いただける方$", "です", t)
            t = re.sub(r"があることを了承いただける方$", "があります", t)
            t = re.sub(r"^作業環境[:：]\s*", "作業環境：", t)
            if not t or t in env or len(t) > 40 or re.search(r"了承|不可|NG|方が|の方|休日|勤|▼|サイクル", t):
                continue
            if t.startswith("作業環境：") and not re.search(r"クリーンルーム|空調|冷暖房|クーラー|衛生服|防塵|無塵|暑|寒|綺麗|きれい", t):
                continue
            env.append(t)
        shift = norm(r["shift"])
        if shift in ("不明", "複数あり", ""):
            shift = ""
        cat = category(job)
        if short:  # 仕事内容がほぼ空のときは、職種名から最低限の説明を付ける
            job = (job + "\n" if job else "") + ("" if nodorm else "寮付きの") + "%sのお仕事です。くわしい内容は担当者からご案内します。" % cat.replace("スタッフ", "")
        if env:
            job = job + "\n【職場の補足】\n" + "\n".join(env[:4])
        prod = site.get("product", "")
        if prod:
            used[1] += 1
        key = (r["pref"], city, cat, shift, hourly, monthly, job[:60])
        if key in seen:
            drop("重複"); continue
        seen.add(key)
        dormfee = clean_text(r["dormfee"], toks, rx)
        dormfee = "\n".join(l for l in dormfee.split("\n") if not re.search(r"[✕×✖]|寮なし|対応無|^[-－ー]+$", l))
        bonus = clean_text(r["bonus"], toks, rx)
        tags = []
        if re.search(r"寮費無料[:：]?\s*[〇○◯◎]|寮費[:：]\s*無料|^寮費無料$", r["dormfee"], re.M) and \
                not re.search(r"寮費無料[:：]?\s*[✕×△▲]", r["dormfee"]):
            if not nodorm:
                tags.append("寮費無料")
        if re.search(r"祝", bonus) and re.search(r"\d", bonus) and not re.search(r"[✕×✖]|なし|無し", bonus):
            tags.append("入社祝い金あり")
        else:
            bonus = ""
        # 雇用形態（案件一覧の応募条件の欄に「雇用：…」と書かれているものだけ）
        emp, etype = "", ""
        m = re.search(r"雇用[:：]\s*([^\n]+)", r["cond"])
        if m:
            v = nfkc(m.group(1))
            if re.search(r"正社員|無期", v):
                emp, etype = "無期雇用（期間の定めなし）", "FULL_TIME"
            elif re.search(r"有期|契約|期間", v):
                emp, etype = "有期雇用", "TEMPORARY"
        if not etype:  # 応募条件に書かれていないときは、案件名の【製造社員】【派遣】などから判断する
            nm = nfkc(r["name"])
            if re.search(r"製造社員|正社員|無期雇用|【社員】", nm):
                emp, etype = "正社員（無期雇用）", "FULL_TIME"
            elif re.search(r"派遣|紹介予定", nm):
                emp, etype = "派遣社員", "TEMPORARY"
            elif re.search(r"契約社員|期間社員|期間従業員|期間工", nm):
                emp, etype = "契約社員（有期雇用）", "TEMPORARY"
        if "未経験OK" in r["cond"]:
            tags.append("未経験OK")
        if re.search(r"(通勤|車バイク)[:：][^\n]*(車|マイカー)|車通勤", nfkc(r["access"])) and \
                not re.search(r"車[^\n]{0,4}(不可|NG|×|✕)", nfkc(r["access"])):
            tags.append("車通勤OK")
        jid = hashlib.sha1("|".join([r["agency"], r["no"], r["name"], r["shift"], city]).encode()).hexdigest()[:10]
        out.append({
            "id": jid, "pref": r["pref"], "city": city, "street": street, "cat": cat, "shift": shift,
            "hourly": hourly, "monthly": monthly, "job": job, "tags": tags,
            "dorm": "" if nodorm else dormfee, "bonus": bonus,
            "hours": clean_text(r["hours"], toks, rx), "holiday": clean_text(r["holiday"], toks, rx),
            "access": clean_text(r["access"], toks, rx), "emp": emp, "etype": etype, "nodorm": nodorm, "prod": prod,
        })
    ids = {}
    for j in out:  # 同じ番号が出たら枝番を付ける
        n = ids.get(j["id"], 0); ids[j["id"]] = n + 1
        if n:
            j["id"] = j["id"][:8] + "%02d" % n
    print("調べた勤務地で補った求人: %d件／主な製品を載せた求人: %d件" % (used[0], used[1]))
    if fetched[0]:
        print("派遣会社の求人ページから仕事内容を補った求人: %d件（見に行った %d件）" % (fetched[1], fetched[0]))
    return out, skip


def apply_overrides(jobs, ov):
    """①シートの修正用の列（掲載しない／タイトル修正／仕事内容修正／寮・特典修正）を反映する。"""
    n = 0
    for j in jobs:
        o = ov.get(j["id"])
        j["hide"] = False
        if not o:
            continue
        n += 1
        if str(o.get("hide", "")).strip():
            j["hide"] = True
        if str(o.get("title", "")).strip():
            j["cat"] = norm(o["title"])
        if str(o.get("job", "")).strip():
            j["job"] = "\n".join(norm(x) for x in str(o["job"]).split("\n") if norm(x))
        if str(o.get("dorm", "")).strip():
            j["dorm"] = "\n".join(norm(x) for x in str(o["dorm"]).split("\n") if norm(x))
            j["bonus"] = ""
    return n


def push_sheet(jobs, url):
    """サイトに出している内容を①シートへ書き出す（失敗してもサイトの公開は止めない）。"""
    rows = []
    # 仕事内容が定型文だけの求人（書き足してほしいもの）を、シートのいちばん上に集める
    for j in sorted(jobs, key=lambda j: (0 if "くわしい内容は担当者からご案内します" in j["job"] else 1,
                                         PREFS.index(j["pref"]), j["city"], j["cat"])):
        rows.append([j["id"], BASE + "job/%s.html" % j["id"], j["pref"], j["city"], j["cat"], j["shift"],
                     j["hourly"] or "", j["monthly"] or "", j.get("emp", ""), "・".join(j["tags"]),
                     j["job"], j["dorm"], j["bonus"], j["hours"], j["holiday"], j["access"]])
    base, _, q = url.partition("?")
    key = q.split("k=", 1)[1] if "k=" in q else ""
    body = json.dumps({"k": key, "rows": rows}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(base, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        text = r.read().decode("utf-8", "replace")
    if text.startswith("{") and '"ok"' in text:
        print("①シートに %d件を書き出しました。" % len(rows))
    else:
        print("①シートへの書き出しはできませんでした（読み取り窓口が古い版のままの可能性）。")


# ---------- ここからページ作り ----------
CSS = """:root{--ink:#1b2730;--sub:#5f6e78;--line:#e4e9ed;--bg:#f4f7f8;--main:#0d7490;--main2:#14a3c7;--accent:#ff7a1a;--soft:#e6f4f8;--line-g:#06c755;--cream:#fff6ec}
*{box-sizing:border-box}html{scroll-behavior:smooth;overflow-x:hidden}body{overflow-x:hidden}body{margin:0;font-family:"Zen Kaku Gothic New","Hiragino Sans","Noto Sans JP",Meiryo,sans-serif;color:var(--ink);background:var(--bg);line-height:1.75;-webkit-font-smoothing:antialiased}
img{max-width:100%;display:block}a{color:var(--main)}
header{position:sticky;top:0;z-index:20;background:rgba(255,255,255,.96);backdrop-filter:blur(8px);border-bottom:1px solid var(--line);display:flex;align-items:center;justify-content:space-between;gap:10px;padding:10px 16px}
header .logo{color:var(--main);text-decoration:none;font-weight:900;font-size:17px;letter-spacing:.02em}header .logo small{display:block;font-size:10px;color:var(--sub);font-weight:700;letter-spacing:0;line-height:1.2}
header nav{display:flex;gap:4px;align-items:center}header nav a{font-size:12.5px;font-weight:800;color:var(--ink);text-decoration:none;padding:6px 8px;border-radius:8px}header nav a:hover{background:var(--soft)}
header nav a.cta{background:var(--line-g);color:#fff;padding:7px 12px}@media(max-width:640px){header nav a:not(.cta){display:none}}
.wrap{max-width:1040px;margin:0 auto;padding:0 16px 16px}.narrow{max-width:760px}
.card{background:#fff;border-radius:18px;padding:22px;margin:16px 0;box-shadow:0 6px 24px rgba(13,60,80,.06)}
.article{max-width:860px;margin:0 auto}.article h1{font-size:26px;line-height:1.45;margin:8px 0 10px}.lead2{color:var(--sub);margin:0 0 14px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:14px 0}.kpis div{background:#fff;border-radius:14px;padding:14px;box-shadow:0 6px 24px rgba(13,60,80,.06)}.kpis small{display:block;color:var(--sub);font-size:12px}.kpis b{display:block;font-size:22px;color:var(--main);margin-top:2px}
.dtable{width:100%;border-collapse:collapse;font-size:14px}.dtable th,.dtable td{border-bottom:1px solid var(--line);padding:9px 6px;text-align:left;font-weight:500;vertical-align:middle}.dtable td.n{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums;font-weight:700}.dtable td.bc{width:30%}.dtable td.s{color:var(--sub);font-size:12px}.bar{display:block;height:10px;background:linear-gradient(90deg,var(--main),var(--main2));border-radius:5px}
@media(max-width:600px){.dtable td.bc{display:none}}
ul.pts{padding-left:1.2em;margin:8px 0}ul.pts li{margin:6px 0}
.calc label{display:block;margin:12px 0 4px;font-weight:700;font-size:14px}.calc input,.calc select{display:block;width:100%;box-sizing:border-box;padding:11px;border:1px solid #cbd5db;border-radius:10px;font-size:16px;margin-top:4px;background:#fff}.calc small{display:block;font-weight:500;color:var(--sub);font-size:12px;margin-top:3px}
.cres .big{background:var(--soft);border-radius:14px;padding:16px;text-align:center;margin-bottom:12px}.cres .big b{display:block;font-size:34px;color:var(--main);margin:4px 0}.cres .big small{color:var(--sub);font-size:13px}
.glist{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px}.glist a{display:block;background:#fff;border:1px solid var(--line);border-radius:14px;padding:14px 16px;color:var(--ink);text-decoration:none}.glist a b{display:block;color:var(--main);margin-bottom:4px}.glist a span{font-size:13px;color:var(--sub)}
.calcl{margin:10px 0 0;font-size:14px}.cite{background:var(--cream)}
h1{font-size:23px;line-height:1.45;margin:6px 0 10px}h2{font-size:19px;margin:0 0 12px;line-height:1.4}
.sec{margin:34px 0 10px}.sec h2{font-size:21px;display:flex;align-items:center;gap:10px}.sec h2:before{content:"";width:6px;height:24px;border-radius:3px;background:linear-gradient(var(--accent),#ffb266)}
.sec p.lead{margin:-4px 0 12px;color:var(--sub);font-size:14px}
/* ヒーロー */
.hero{position:relative;margin:0 calc(50% - 50vw);color:#fff;overflow:hidden;background:radial-gradient(circle at 85% 10%,#2cc3e0 0,transparent 45%),linear-gradient(135deg,#0b5f78,#0d7490 45%,#139dbf)}
.hero .in{position:relative;z-index:1;max-width:1040px;margin:0 auto;padding:30px 20px 26px;display:grid;grid-template-columns:1.15fr .85fr;gap:28px;align-items:center}
.hero .in>*{min-width:0}.hero .pic{position:relative;order:2}.hero .pic img{width:100%;aspect-ratio:4/5;max-height:560px;object-fit:cover;object-position:50% 30%;border-radius:28px;box-shadow:0 18px 50px rgba(0,0,0,.25)}
.hero .pic .fl{position:absolute;left:-14px;bottom:22px;background:#fff;color:var(--ink);border-radius:16px;padding:10px 14px;box-shadow:0 10px 30px rgba(0,0,0,.18);font-weight:900;font-size:13px;line-height:1.35}
.hero .pic .fl b{display:block;color:var(--accent);font-size:22px}.hero .pic .fl2{left:auto;right:-10px;top:22px;bottom:auto}.hero .pic .fl{width:auto;height:auto}
.hero .kicker{display:inline-block;background:var(--accent);color:#fff;font-weight:900;font-size:12.5px;padding:4px 12px;border-radius:999px;margin-bottom:10px}
.hero h1{font-size:clamp(26px,4.6vw,40px);line-height:1.32;margin:0 0 10px}.hero h1 em{font-style:normal;color:#ffd166}.hero h1 span{display:inline-block}
.hero p{margin:0 0 14px;font-size:15px;opacity:.95}
@media(max-width:760px){.hero .in{grid-template-columns:1fr;gap:16px;padding:16px 16px 22px}.hero .pic{order:0}
.hero .pic img{aspect-ratio:auto;height:min(112vw,460px);object-position:50% 28%;border-radius:22px}.hero .pic .fl{display:none}}
.badges{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 16px}.badges span{background:rgba(255,255,255,.16);border:1px solid rgba(255,255,255,.35);border-radius:999px;padding:5px 12px;font-size:13px;font-weight:800}
.hero .search{margin-top:4px}.hero .search .g{grid-template-columns:1fr 1fr}
/* 検索ボックス */
.search{background:#fff;color:var(--ink);border-radius:18px;padding:16px;box-shadow:0 12px 40px rgba(0,0,0,.18);max-width:760px}
.search .t{font-weight:900;font-size:15px;margin-bottom:8px;display:flex;justify-content:space-between;align-items:baseline}.search .t b{color:var(--accent);font-size:22px}
.search .g{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}@media(max-width:640px){.search .g{grid-template-columns:1fr 1fr}}
.search label{font-size:11.5px;font-weight:800;color:var(--sub)}.search select{width:100%;font:inherit;font-size:14px;font-weight:700;padding:10px;border:1.5px solid var(--line);border-radius:10px;background:#fff;color:var(--ink)}
.search button,.btn{display:block;width:100%;border:0;cursor:pointer;font:inherit;font-weight:900;font-size:16px;color:#fff;background:linear-gradient(135deg,var(--accent),#ff9a3d);padding:13px;border-radius:12px;margin-top:10px;box-shadow:0 4px 0 #d95f00;text-align:center;text-decoration:none}
.chips{display:flex;flex-wrap:wrap;gap:8px}.chips a{background:#fff;border:1.5px solid var(--line);border-radius:999px;padding:7px 14px;text-decoration:none;color:var(--ink);font-weight:800;font-size:13.5px}.chips a:hover{border-color:var(--main);color:var(--main)}
.chips a small{color:var(--accent);margin-left:4px}
/* 特集バナー */
.feat{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}@media(max-width:720px){.feat{grid-template-columns:1fr 1fr}}
.feat a{position:relative;display:block;border-radius:16px;overflow:hidden;aspect-ratio:16/10;text-decoration:none;color:#fff;box-shadow:0 6px 18px rgba(0,0,0,.08)}
.feat img{width:100%;height:100%;object-fit:cover;transition:transform .4s}.feat a:hover img{transform:scale(1.05)}
.feat a:after{content:"";position:absolute;inset:0;background:linear-gradient(transparent 35%,rgba(0,0,0,.72))}
.feat span{position:absolute;left:12px;bottom:10px;right:12px;z-index:1;font-weight:900;font-size:17px;line-height:1.3}.feat span small{display:block;font-size:11.5px;font-weight:700;opacity:.9}
.feat i{position:absolute;left:10px;top:10px;z-index:1;font-style:normal;background:var(--accent);font-size:11px;font-weight:900;padding:3px 9px;border-radius:999px}
/* 求人カード */
.jobs{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:14px}
.jc{background:#fff;border-radius:16px;overflow:hidden;box-shadow:0 4px 16px rgba(13,60,80,.07);display:flex;flex-direction:column}
.jc .ph{position:relative;aspect-ratio:16/8;background:var(--soft)}.jc .ph img{width:100%;height:100%;object-fit:cover}
.jc .ph b{position:absolute;left:10px;top:10px;background:rgba(255,255,255,.95);color:var(--main);font-size:11.5px;font-weight:900;padding:3px 9px;border-radius:999px}
.jc .bd{padding:12px 14px 14px;display:flex;flex-direction:column;gap:4px;flex:1}
.jc .tt{font-weight:900;font-size:15.5px;line-height:1.45;color:var(--ink);text-decoration:none}
.jc .pay{font-weight:900;color:var(--accent);font-size:19px}.jc .pay small{font-size:12px;color:var(--sub);margin-right:4px}
.jc .meta{font-size:13px;color:var(--sub);font-weight:700}.jc .tags{display:flex;flex-wrap:wrap;gap:5px;margin:2px 0}
.tag{background:var(--soft);color:var(--main);font-weight:800;font-size:11.5px;padding:3px 9px;border-radius:999px}.tag.o{background:var(--cream);color:#d65f00}
.jc .btns{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:auto;padding-top:8px}
.jc .btns a{text-align:center;font-weight:900;font-size:14px;padding:9px;border-radius:10px;text-decoration:none}
.jc .btns .d{border:1.5px solid var(--main);color:var(--main)}.jc .btns .a{background:var(--line-g);color:#fff}
.more{display:block;text-align:center;font-weight:900;margin:14px auto 0;max-width:360px;border:2px solid var(--main);border-radius:999px;padding:10px;text-decoration:none}
/* ランキング */
.rank{counter-reset:r;display:grid;gap:10px}.rank a{counter-increment:r;display:flex;gap:12px;align-items:center;background:#fff;border-radius:14px;padding:10px;text-decoration:none;color:var(--ink);box-shadow:0 3px 12px rgba(13,60,80,.06)}
.rank a:before{content:counter(r);flex:none;width:34px;height:34px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-weight:900;color:#fff;background:#9fb2bd}
.rank a:nth-child(1):before{background:linear-gradient(135deg,#f7c600,#e79c00)}.rank a:nth-child(2):before{background:linear-gradient(135deg,#c9d3da,#97a7b2)}.rank a:nth-child(3):before{background:linear-gradient(135deg,#e2a26b,#b8702f)}
.rank img{width:84px;height:60px;object-fit:cover;border-radius:10px;flex:none}.rank .x{min-width:0}.rank .x b{display:block;font-size:14px;line-height:1.4}.rank .x span{color:var(--accent);font-weight:900}
/* タイル */
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px}
.tiles a{display:block;background:#fff;border:1.5px solid var(--line);border-radius:12px;padding:10px 12px;text-decoration:none;color:var(--ink);font-weight:800;font-size:14px}.tiles a:hover{border-color:var(--main)}
.tiles a small{display:block;color:var(--sub);font-weight:700;font-size:12px}.region{margin:10px 0}.region b{display:block;font-size:13px;color:var(--sub);margin-bottom:4px}
.tiles.sm{grid-template-columns:repeat(auto-fill,minmax(96px,1fr))}.tiles.sm a{padding:8px 10px}
.cats{display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:10px}.cats a{display:flex;align-items:center;gap:10px;background:#fff;border-radius:14px;padding:8px;text-decoration:none;color:var(--ink);font-weight:800;font-size:13.5px;line-height:1.35;box-shadow:0 3px 10px rgba(13,60,80,.05)}
.cats img{width:54px;height:54px;border-radius:10px;object-fit:cover;flex:none}.cats small{display:block;color:var(--sub);font-size:11.5px}
/* 選ばれる理由 */
.why{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}@media(max-width:720px){.why{grid-template-columns:1fr}}
.why div{background:#fff;border-radius:16px;overflow:hidden;box-shadow:0 4px 16px rgba(13,60,80,.06)}.why img{width:100%;aspect-ratio:16/9;object-fit:cover}
.why b{display:block;padding:12px 16px 0;font-size:16px}.why b em{font-style:normal;color:var(--accent);font-size:13px;display:block}.why p{margin:4px 16px 16px;font-size:14px;color:var(--sub)}
.steps{counter-reset:s;list-style:none;padding:0;margin:0;display:grid;grid-template-columns:repeat(4,1fr);gap:10px}@media(max-width:720px){.steps{grid-template-columns:1fr}}
.steps li{counter-increment:s;background:var(--soft);border-radius:14px;padding:14px;position:relative}.steps li:before{content:"STEP " counter(s);display:block;color:var(--accent);font-weight:900;font-size:12px}
.steps b{display:block;font-size:15px}.steps span{font-size:13.5px;color:var(--sub)}
details{border-bottom:1px solid var(--line);padding:12px 0}summary{font-weight:800;cursor:pointer;list-style:none;display:flex;gap:8px}summary:before{content:"Q";color:var(--main);font-weight:900}
details p{margin:8px 0 0 22px;font-size:14.5px;color:var(--sub)}
.co dl{grid-template-columns:6em 1fr}dl{display:grid;grid-template-columns:7em 1fr;gap:8px 12px;margin:0}dt{font-weight:800;color:var(--sub);font-size:14px}dd{margin:0;white-space:pre-wrap;font-size:14px}
.sup{margin:0;padding-left:1.2em;font-size:14.5px}.sup li{margin:2px 0}.sup2{display:grid;grid-template-columns:1fr 1fr;gap:8px;padding:0;list-style:none;margin:0}.sup2 li{background:var(--soft);border-radius:12px;padding:10px;font-size:13.5px;font-weight:700}
.apply{display:block;text-align:center;background:linear-gradient(135deg,#19d36a,#06b04b);color:#fff;font-weight:900;font-size:17px;padding:15px;border-radius:14px;text-decoration:none;box-shadow:0 5px 0 #048a3a;margin:16px 0 6px}
.tel{display:block;text-align:center;background:var(--soft);border:1.5px solid var(--line);color:var(--main);font-weight:900;font-size:18px;border-radius:14px;padding:11px;text-decoration:none;margin-top:10px}.tel small{display:block;font-weight:700;color:var(--sub);font-size:11px}
.oubo .ofm{display:grid;gap:12px}.oubo label{display:grid;gap:4px;font-weight:700;font-size:14px}.oubo label b{justify-self:start;display:inline-block;margin-left:6px;background:#e5484d;color:#fff;font-size:11px;padding:1px 6px;border-radius:4px;vertical-align:middle}.oubo input,.oubo select,.oubo textarea{font:inherit;font-weight:400;padding:12px;border:1px solid #c9d3dd;border-radius:10px;width:100%;box-sizing:border-box;background:#fff}.oubo details.opt{border:1px dashed #c9d3dd;border-radius:10px;padding:10px 12px}.oubo details.opt summary{cursor:pointer;font-weight:700;font-size:14px;color:#456}.oubo details.opt label{margin-top:10px}.oubo .hp{position:absolute;left:-9999px;width:1px;height:1px}.oubo button{font:inherit;font-weight:800;font-size:17px;padding:15px;border:0;border-radius:999px;background:#06c755;color:#fff;cursor:pointer}.oubo button:disabled{opacity:.6}.oubo .omsg{font-weight:700;padding:12px;border-radius:10px;background:#eaf7ee;color:#106b2f}.oubo .omsg.ng{background:#fdecec;color:#a11}
.cta2{display:grid;grid-template-columns:1fr 1fr;gap:10px}@media(max-width:640px){.cta2{grid-template-columns:1fr}}
.bigcta{background:linear-gradient(135deg,#0d7490,#14a3c7);color:#fff;border-radius:20px;padding:26px 20px;text-align:center;margin:30px 0}.bigcta h2{color:#fff;font-size:22px;margin:0 0 6px}.bigcta p{margin:0 0 10px;opacity:.95}
.bigcta .apply{max-width:420px;margin:12px auto 0}.bigcta .tel{max-width:420px;margin:10px auto 0;background:#fff}
.adata dl{display:grid;grid-template-columns:auto 1fr;gap:6px 14px;margin:8px 0}.adata dt{font-weight:800;color:var(--sub);font-size:13px}.adata dd{margin:0;font-size:14px}.adata h2,.card h2{font-size:18px;margin:0 0 6px}
.note{font-size:12px;color:var(--sub)}footer{font-size:12px;color:var(--sub);text-align:center;padding:24px 16px 96px;border-top:1px solid var(--line);margin-top:20px;background:#fff}
.crumbs{font-size:12px;color:var(--sub);margin:10px 0}.crumbs a{color:var(--sub)}
.dock{position:fixed;left:0;right:0;bottom:0;z-index:30;background:rgba(255,255,255,.97);padding:8px 12px calc(8px + env(safe-area-inset-bottom));box-shadow:0 -4px 16px rgba(0,0,0,.08);display:grid;grid-template-columns:1fr auto;gap:8px}
.dock .apply{margin:0;font-size:15px;padding:12px;box-shadow:0 3px 0 #048a3a}.dock .tl{display:flex;align-items:center;justify-content:center;border:2px solid var(--main);border-radius:14px;padding:0 14px;font-weight:900;color:var(--main);text-decoration:none;font-size:14px}
@media(min-width:900px){.dock{left:auto;right:20px;bottom:20px;border-radius:18px;width:380px}}
/* 求人ページ */
.jhero{position:relative;border-radius:20px;overflow:hidden;margin:6px 0 0;aspect-ratio:16/7;background:var(--soft)}.jhero img{width:100%;height:100%;object-fit:cover}
.jhero:after{content:"";position:absolute;inset:0;background:linear-gradient(transparent 40%,rgba(0,0,0,.55))}.jhero span{position:absolute;left:14px;bottom:12px;z-index:1;color:#fff;font-weight:900;font-size:13px;background:rgba(0,0,0,.35);padding:4px 10px;border-radius:999px}
.loc{color:var(--sub);font-weight:700;font-size:14px}.tags{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0}
.paybox{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:12px 0}.paybox div{background:var(--cream);border-radius:14px;padding:12px;text-align:center}
.paybox b{display:block;font-size:26px;color:var(--accent);line-height:1.2}.paybox small{color:var(--sub);font-weight:800}
.body{white-space:pre-wrap;font-size:14.5px}
.lhead{position:relative;border-radius:20px;overflow:hidden;color:#fff;margin:6px 0 16px;background:#0b4b5e}.lhead img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;opacity:.5}
.lhead .in{position:relative;padding:26px 20px}.lhead h1{margin:0 0 6px;font-size:24px}.lhead p{margin:0;font-size:14px;opacity:.95;max-width:640px}
.lhead b{display:inline-block;margin-top:10px;background:var(--accent);padding:3px 12px;border-radius:999px;font-size:13px}
/* トップのメインビジュアル（写真いっぱい＋手書きのひとこと） */
body.home header{position:absolute;left:0;right:0;top:0;background:transparent;border:0;backdrop-filter:none;padding:16px 20px}
body.home header .logo{color:#fff;font-size:24px;text-shadow:0 2px 10px rgba(0,0,0,.35)}body.home header .logo small{color:#fff;opacity:.95}
body.home header nav a{color:#fff;text-shadow:0 1px 6px rgba(0,0,0,.4)}body.home header nav a:hover{background:rgba(255,255,255,.15)}
body.home header nav a.cta{background:#e5302a;text-shadow:none}
.mnav{display:none;position:relative}.mnav summary{list-style:none;width:54px;height:54px;border-radius:50%;background:#fff;box-shadow:0 6px 18px rgba(0,0,0,.18);display:flex;align-items:center;justify-content:center;cursor:pointer}
.mnav summary::-webkit-details-marker{display:none}.mnav summary:before{display:none}.mnav summary i,.mnav summary i:before{display:block;width:20px;height:2px;background:#e5302a;position:relative}
.mnav summary i:before{content:"";position:absolute;top:-7px}.mnav[open] summary i{background:transparent}.mnav[open] summary i:before{top:0;transform:rotate(45deg)}
.mnav[open] summary i:after{content:"";display:block;width:20px;height:2px;background:#e5302a;transform:rotate(-45deg);position:absolute;top:0}
.mnav div{position:absolute;right:0;top:62px;background:#fff;border-radius:16px;box-shadow:0 12px 40px rgba(0,0,0,.2);padding:8px;min-width:200px;z-index:50}
.mnav div a{display:block;padding:11px 14px;color:var(--ink);font-weight:800;text-decoration:none;border-radius:10px;font-size:15px}.mnav div a:hover{background:var(--soft)}
@media(max-width:640px){.mnav{display:block}header nav{display:none}header{padding:10px 14px}}
.mv{position:relative;margin:0 calc(50% - 50vw);height:100svh;min-height:600px;max-height:980px;overflow:hidden;background:linear-gradient(#2f7fc4,#8cc8ef 70%,#cfe8f7)}
.mv img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:50% 60%}
.mv .hand{position:absolute;left:max(20px,calc(50% - 480px));top:22%;margin:0;font-family:"Zen Kurenaido",cursive;font-weight:400;color:#141414;font-size:clamp(40px,11vw,104px);line-height:1.12;letter-spacing:.02em;text-shadow:0 0 18px rgba(255,255,255,.55);transform:rotate(-4deg)}
.mv .hand span{display:block;white-space:nowrap}.mv .hand .l2{padding-left:1.2em}
body.home .dock{transform:translateY(130%);transition:transform .3s}body.home.scrolled .dock{transform:none}
@media(min-width:761px){.mv img{object-position:60% 50%}.mv .hand{top:26%}}
.mv .scroll{position:absolute;left:50%;bottom:22px;transform:translateX(-50%);color:#fff;font-size:15px;letter-spacing:.35em;text-align:center;text-shadow:0 1px 6px rgba(0,0,0,.4)}
.mv .scroll i{display:block;width:30px;height:50px;border:2.5px solid #fff;border-radius:16px;margin:0 auto 8px;position:relative}
.mv .scroll i:after{content:"";position:absolute;left:50%;top:10px;width:6px;height:6px;margin-left:-3px;border-radius:50%;background:#fff;animation:sc 1.8s infinite}
@keyframes sc{0%{opacity:0;transform:translateY(0)}40%{opacity:1}100%{opacity:0;transform:translateY(14px)}}
.ctabar{display:grid;grid-template-columns:1fr 1fr;margin:0 calc(50% - 50vw)}.ctabar a{display:flex;align-items:center;justify-content:center;padding:22px 8px;font-weight:900;font-size:clamp(15px,3.6vw,19px);text-decoration:none}
.ctabar .r{background:#e5302a;color:#fff}.ctabar .w{background:#fff;color:#e5302a;border:2px solid #e5302a}
.stats{margin:40px -16px 10px;background:#f1f0ee;padding:34px 16px}.stbox{max-width:640px;margin:0 auto;background:#fff;border-radius:22px;padding:26px 22px 28px;position:relative;text-align:center}
.stlab{position:absolute;left:22px;top:18px;margin:0;color:#e60023;font:600 30px/1 Oswald,sans-serif;text-align:left}.stlab small{display:block;font-size:12px;letter-spacing:.04em}
.sth{font-size:clamp(19px,5.4vw,27px);font-weight:900;margin:4px 0 22px;padding-left:46px;line-height:1.35}.sth:before{display:none}.sp{display:none}
.stgrid{display:grid;grid-template-columns:1fr 1fr;gap:14px}.stats .pill{background:#f1f0ee;border-radius:999px;font-weight:700;font-size:14px;padding:7px 0;margin:0}
.stats .num{white-space:nowrap;color:#e60023;font:600 clamp(32px,9.4vw,64px)/1.1 Oswald,sans-serif;margin:16px 0 4px;letter-spacing:-.01em}.stats .num i{font:900 .42em "Zen Kaku Gothic New",sans-serif;font-style:normal;margin-left:2px}
.stats .asof{font-size:11px;color:var(--sub);margin:0 0 18px}
.stats .big{margin:8px 0 6px;font-weight:900;display:flex;align-items:baseline;justify-content:center;flex-wrap:wrap}.stats .big span{font-size:clamp(17px,4.6vw,24px)}.stats .big b{color:#e60023;font-size:clamp(22px,6vw,32px)}
.stats .big strong{color:#e60023;font:600 clamp(70px,20vw,110px)/1 Oswald,sans-serif;margin:0 2px}
.stats .slash{font-weight:900;font-size:clamp(14px,4vw,18px);margin:6px 0 0}.stats .slash:before{content:"＼ "}.stats .slash:after{content:" ／"}
@media(max-width:420px){.sp{display:inline}.sth{padding-left:52px;text-align:left}}
.intro{max-width:760px;margin:26px auto 0;text-align:center}.intro .kicker{display:inline-block;background:var(--accent);color:#fff;font-weight:900;font-size:13px;padding:4px 14px;border-radius:999px}
.intro h1{font-size:clamp(22px,5vw,32px);margin:10px 0}.intro h1 em{font-style:normal;color:#e5302a}.intro p{color:var(--sub);margin:0 0 12px}
.intro .badges{justify-content:center}.intro .badges span{background:var(--soft);border-color:var(--line);color:var(--main)}.intro .search{margin:0 auto;text-align:left}
.res{font-weight:900;margin:8px 0}.res b{color:var(--accent);font-size:20px}
.lpb{position:relative;display:block;border-radius:20px;overflow:hidden;color:#fff;text-decoration:none;margin:28px 0;min-height:220px;background:#7a3b5c}
.lpb img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:right 30%}
.lpb:after{content:"";position:absolute;inset:0;background:linear-gradient(90deg,rgba(214,76,120,.92) 0%,rgba(255,138,92,.75) 50%,rgba(255,138,92,0) 85%)}
.lpb div{position:relative;z-index:1;padding:26px 22px;max-width:520px}.lpb i{font-style:normal;font-size:12.5px;font-weight:900;background:#fff;color:#d64c78;padding:3px 10px;border-radius:999px}
.lpb b{display:block;font-size:clamp(22px,4.6vw,32px);line-height:1.35;margin:10px 0 8px}.lpb span{font-weight:800;font-size:14px;border-bottom:2px solid #fff}
.stories{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(220px,260px);gap:12px;overflow-x:auto;padding:4px 2px 12px;scroll-snap-type:x mandatory}
.stories a{scroll-snap-align:start;position:relative;display:block;border-radius:16px;overflow:hidden;aspect-ratio:3/4;color:#fff;text-decoration:none;box-shadow:0 6px 18px rgba(0,0,0,.1)}
.stories img{width:100%;height:100%;object-fit:cover}.stories a:after{content:"";position:absolute;inset:0;background:linear-gradient(transparent 30%,rgba(0,0,0,.78))}
.stories span{position:absolute;left:14px;right:14px;bottom:14px;z-index:1;font-weight:900;font-size:17px;line-height:1.45}.stories small{display:block;font-size:11.5px;font-weight:800;opacity:.9;margin-bottom:4px}
.stories em{position:absolute;left:12px;top:12px;z-index:1;font-style:normal;font-size:11px;font-weight:900;background:rgba(255,255,255,.92);color:#d64c78;padding:3px 9px;border-radius:999px}
"""
# 職種の説明。求人ごとの事実ではなく、その職種で一般的な内容だけを書く
CAT_INFO = {
    "半導体関連の製造スタッフ": "半導体やその材料・製造装置にかかわるお仕事です。装置への材料のセット、ボタンやタッチパネルでの操作、できあがった製品の検査などが中心です。ほこりを嫌う製品が多いため、専用の作業着を着てクリーンルームで作業する職場が多くあります。",
    "設備保全・技術スタッフ": "工場の機械や設備が止まらないように、点検・調整・修理をするお仕事です。決まった手順での日常点検、不具合が出たときの原因さがしと部品交換、記録の作成などを行います。機械いじりが好きな方や、手に職をつけたい方に向いています。",
    "フォークリフト作業スタッフ": "フォークリフトで材料や製品を運ぶお仕事です。トラックへの積み込み・荷下ろし、倉庫内や製造ラインへの運搬、置き場の整理などを行います。免許を持っている方はその経験を活かせます。",
    "自動車の組立スタッフ": "自動車やその主要な部品を組み立てるお仕事です。ラインを流れてくる車体や部品に、電動工具を使って決まった部品を取り付けていきます。手順が決まっているので覚えやすく、体を動かす仕事が好きな方に向いています。",
    "自動車部品の製造スタッフ": "自動車に使われる部品をつくるお仕事です。機械への材料のセットと取り出し、部品の組み付け、できあがった部品の検査や箱詰めなどを行います。同じ作業をくり返す工程が多く、コツをつかめば自分のペースで進められます。",
    "溶接スタッフ": "金属の部品どうしを熱でつなぎ合わせるお仕事です。部品を治具にセットして溶接機で接合し、仕上がりを確認します。ロボット溶接の操作が中心の職場もあります。技術が身につく仕事です。",
    "塗装スタッフ": "製品や部品に色や保護の膜をつけるお仕事です。塗装前の下準備（マスキングや汚れ落とし）、塗装ブースでの吹き付けや設備の操作、仕上がりの確認などを行います。",
    "食品の製造スタッフ": "食品をつくる工場でのお仕事です。材料の計量や投入、機械の操作、盛り付け、包装、箱詰めなどを行います。衛生管理のため、専用の作業着・帽子・マスクを身につけて作業します。",
    "医薬品・化粧品の製造スタッフ": "薬や化粧品をつくる工場でのお仕事です。原料の計量や投入、充てん・包装の機械の操作、できあがった製品の検査などを行います。清潔さが大切な製品のため、専用の作業着を着て、決められた手順どおりに進めます。",
    "機械オペレーター": "機械を操作して製品をつくるお仕事です。材料のセット、スタートボタンやタッチパネルでの操作、できあがった製品の取り出しと確認を行います。機械の動きを見守りながら、決まった手順で進めていきます。",
    "電子部品の製造スタッフ": "スマートフォンや家電、自動車などに使われる電子部品をつくるお仕事です。小さな部品の組み付け、機械の操作、顕微鏡やモニターを使った検査などを行います。細かい作業が得意な方に向いています。",
    "組立スタッフ": "部品を組み合わせて製品を仕上げるお仕事です。手順書にそって、ドライバーなどの工具で部品を取り付けていきます。ものづくりの実感を得やすい仕事です。",
    "部品の加工スタッフ": "金属や樹脂の材料を、削る・曲げる・型で抜くなどして部品の形にするお仕事です。機械への材料のセット、加工の開始、できあがった部品の取り出しと寸法の確認などを行います。",
    "倉庫内の軽作業スタッフ": "倉庫や物流センターでのお仕事です。伝票や端末の指示にそって商品を集めるピッキング、仕分け、検品、梱包などを行います。歩いて商品を集めたり、立って作業したりする時間が長めです。",
    "検査スタッフ": "できあがった製品に、キズや汚れ、寸法のずれがないかを確認するお仕事です。目で見て確かめる検査や、測定器・検査機を使った確認を行います。コツコツと集中して取り組める方に向いています。",
    "製造スタッフ": "工場で製品をつくるお仕事です。材料の準備、機械の操作、組み立て、検査、梱包などの工程のいずれかを担当します。入社後に担当の工程と手順を教わってから作業に入ります。",
}
SHIFT_INFO = [
    (r"3交替", "勤務は3交替です。朝・昼・夜の3つの時間帯を、決まった周期で入れ替わりながら働きます。深夜の時間帯は割増賃金がつきます。"),
    (r"2交替|交替", "勤務は交替制です。日勤と夜勤を、決まった周期で入れ替わりながら働きます。深夜の時間帯は割増賃金がつきます。"),
    (r"夜勤", "勤務は夜勤です。夜の時間帯に固定で働くので、生活のリズムを一定にしやすく、深夜の時間帯は割増賃金がつきます。"),
    (r"日勤|昼専", "勤務は日勤です。朝から夕方までの時間帯で働くので、生活のリズムを整えやすい働き方です。"),
]


def about_text(j):
    """求人ページに足す「職種の説明」。求人ごとの欄（勤務地・勤務形態・給与・寮）と、職種の一般的な説明から組み立てる。"""
    out = []
    lead = "%s%sでの%sのお仕事です。" % (j["pref"], j["city"], j["cat"].replace("スタッフ", ""))
    if j.get("prod"):
        lead += "勤務先の主な製品・取扱品は%sです。" % j["prod"]
    pay = []
    if j["hourly"]:
        pay.append("時給%s" % yen(j["hourly"]))
    if j["monthly"]:
        pay.append("月収例%s" % man(j["monthly"]))
    if pay:
        lead += "%sです。" % "、".join(pay)
    if "寮費無料" in j["tags"]:
        lead += "寮費無料の寮に入って働けます。"
    out.append(lead)
    info = CAT_INFO.get(j["cat"])
    if info:
        out.append(info)
    for pat, text in SHIFT_INFO:
        if j["shift"] and re.search(pat, j["shift"]):
            out.append(text)
            break
    return out


# 求人ページに載せる京栄センターのサポート（言い切ってよい内容だけ）
SUPPORT = ["就業にかかる費用は京栄センターが負担します", "携帯代は会社負担", "履歴書なしで応募できます",
           "最短で当日・翌日に入寮できます", "寮は個室・家具家電付き", "敷金礼金・引っ越し代は0円",
           "日払い・前払いができるお仕事もあります"]
FOOT = ("<footer>株式会社京栄センター（有料職業紹介事業 許可番号 23-ユ-301956）<br>"
        "ご紹介は無料です。求職者の方から手数料をいただくことはありません。<br>"
        "掲載内容は毎日更新しています。募集が終了した求人は掲載を終了します。<br><a href=\"" + BASE + "guide.html\">お役立ち・データ</a>　<a href=\"" + BASE + "data.html\">寮付き工場求人データレポート</a>　<a href=\"" + BASE + "tool-tedori.html\">手取り計算</a></footer>")
e = html.escape

# 写真はUnsplash（無料で商用利用できるライセンス）から直接読み込む
def img(pid, w=800, h=None):
    if pid.startswith("http"):  # 京栄LPの画像（日本人のキャラクター）はそのまま使う
        return pid
    return "https://images.unsplash.com/photo-%s?auto=format&fit=crop&w=%d%s&q=70" % (pid, w, "&h=%d" % h if h else "")


CAT_IMG = {  # 職種ごとの写真。人が写っていない写真（機械・製品・倉庫）だけを使う
    "半導体関連の製造スタッフ": ["1675602488512-bdd631490fcb", "1535136104956-115a2cd67fc4"],
    "設備保全・技術スタッフ": ["1717386255773-a456c611dc4e", "1716191300020-b52dec5b70a8"],
    "フォークリフト作業スタッフ": ["1714627798569-b3e36d409c4b", "1697163253622-91902b24a271", "1716191299984-a54043cac633"],
    "自動車の組立スタッフ": ["1777642328916-d96fc156f32b", "1567789884554-0b844b597180"],
    "自動車部品の製造スタッフ": ["1696494561079-ddabcbb308e8", "1648764172261-c111d98c8e30"],
    "溶接スタッフ": ["1764114235891-66ff86abaf87", "1713371398484-cc4e4f6a262a"],
    "塗装スタッフ": ["1647427060118-4911c9821b82"],
    "食品の製造スタッフ": ["1779517935077-ea91ddfaf8e6", "1774887810190-5de1cc9cb06e"],
    "医薬品・化粧品の製造スタッフ": ["1774887810190-5de1cc9cb06e", "1771678039697-be711cc352e0"],
    "機械オペレーター": ["1717386255773-a456c611dc4e", "1787039467622-ddec5c24320c", "1740209475472-aa7d280f7452"],
    "電子部品の製造スタッフ": ["1518770660439-4636190af475", "1517420704952-d9f39e95b43e", "1577962144759-8dec6b55c952"],
    "組立スタッフ": ["1716191300020-b52dec5b70a8", "1651525670099-f828fb5478a5"],
    "部品の加工スタッフ": ["1740209475472-aa7d280f7452", "1713371398485-7bde1bde9def", "1666618090858-fbcee636bd3e"],
    "倉庫内の軽作業スタッフ": ["1689942010216-dc412bb1e7a9", "1740733448722-82e16d3468bb"],
    "検査スタッフ": ["1758873263563-5ba4aa330799", "1769147339214-076740872485"],
    "製造スタッフ": ["1651525670099-f828fb5478a5", "1717386255773-1e3037c81788"],
}
LPI = "https://kyoei-ryo.netlify.app/"
CHARA = {k: LPI + v for k, v in {"misaki": "misaki/img/mi_ref.jpg", "ren": "ren/img/ren_ref.jpg", "couple": "couple/img/c_ref.jpg",
                                  "forty": "forty/img/m_ref.jpg", "save": "save/img/s_ref.jpg", "jikka": "jikka/img/j_ref.jpg",
                                  "norikae": "norikae/img/n_ref.jpg", "chiho": "chiho/img/g_ref.jpg", "fifty": "fifty/img/f_ref.jpg",
                                  "manryo": "manryo/img/k_ref.jpg", "keitai": "keitai/img/t_ref.jpg"}.items()}
# 数字で見る京栄センター（外に出す実績の数字は「2020年からの入社実績24,000名以上」「今年の紹介実績」。「業界最大」は根拠がないので使わない。成約率は出さない。数え方は紹介＝FMT、入社＝成約）
# 今年の入社数はKPIシート「メディア別KPI(全営業所)」通年合計の入社数
STATS = {"hired_total": "24,000", "hired_year": 3231, "intro_year": 6375, "asof": "2026年1月〜12月10日"}

def stats_html():
    return ('<section class="stats"><div class="stbox">'
            '<h2 class="sth">数字で見る<br class="sp">京栄センター</h2>'
            '<div class="stgrid"><div><p class="pill">入社実績</p><p class="num">{}<i>名以上</i></p><p class="asof">(2020年から)</p></div>'
            '<div><p class="pill">今年の入社</p><p class="num">{:,}<i>名</i></p><p class="asof">({})</p></div></div>'
            '<p class="pill">今年の紹介実績</p><p class="big"><span>派遣会社へご紹介</span><strong>{:,}</strong><b>名</b></p>'
            '<p class="asof" style="margin-top:-2px">({})</p>'
            '<p class="slash">入社までしっかりサポート!!</p></div></section>').format(
            STATS["hired_total"], STATS["hired_year"], STATS["asof"], STATS["intro_year"], STATS["asof"])

HERO_IMG = "1791011708723-0a044276ec5a"   # 予備（ぱくたその写真が取れなかったとき）
# トップの写真：Geminiで作ったオリジナルのAI画像（実在の人物ではない・青空を見上げる女性）。static/mv.jpg


def fetch_hero(out):
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "mv.jpg")
    return "mv.jpg" if os.path.exists(here) else img(HERO_IMG, 720, 900)
GIRL_IMGS = [CHARA["misaki"], CHARA["jikka"], CHARA["couple"], CHARA["save"], CHARA["keitai"], CHARA["ren"]]
# 京栄センターのLP（寮付き求人の案内と、ストーリー）。写真は各ストーリーの登場人物
STORIES = [("misaki/", "ひとりで、抱えなくてよかった。", "20代女性"), ("ren/", "ひとこと、送ってみた。", "20代男性"),
           ("save/", "1年で、100万円貯めたい。", "貯金したい"), ("couple/", "ふたりで、行ってもいいですか。", "カップル・夫婦"),
           ("jikka/", "この家を、出たい。", "19歳・実家を出たい"), ("chiho/", "町を、出てみようと思った。", "地方から"),
           ("keitai/", "携帯が止まっていても。", "携帯が止まった"), ("manryo/", "寮を出なきゃいけない。", "満了で住まいがない"),
           ("norikae/", "前借りを、返すために働いていた。", "前借りの乗り換え"), ("forty/", "まだ、やり直せるのかな。", "40代"),
           ("fifty/", "52歳、もう一度。", "50代")]


def lp_url(path="", where="banner"):
    return LP + path + "?utm_source=jobsite&utm_medium=%s&utm_campaign=%s" % (where, (path.strip("/") or "top"))


def lp_banner(prefix=""):
    """LPへの大きなバナー（写真＋ひとこと）"""
    return ('<a class="lpb" href="%s"><img src="%s" alt="" loading="lazy" width="900" height="420"><div>'
            '<i>京栄センターの寮付きのお仕事</i><b>身ひとつで、<br>新しい暮らしを始めよう。</b>'
            '<span>寮・サポート・働き始めるまでの流れを1ページで →</span></div></a>') % (e(lp_url("", "banner_" + ("job" if prefix else "top"))), e(CHARA["couple"]))
ROOM_IMG = "1702014859878-5d4743176d28"
MONEY_IMG = "1607863680198-23d4b2565df0"
TEAM_IMG = CHARA["ren"]


def cat_pid(cat, key=""):
    pool = CAT_IMG.get(cat, CAT_IMG["製造スタッフ"])
    return pool[sum(map(ord, key)) % len(pool)] if key else pool[0]


def cat_img(cat, w=640, h=None, key=""):
    return img(cat_pid(cat, key), w, h)


TEL = "0120-938-046"
TEL_HOURS = "平日 9:30〜17:00"
OFFICES = "本社（名古屋）・大阪・福岡・新宿・宇都宮・浜松・広島"
HQ = "愛知県名古屋市中村区名駅4丁目14-8"
FLOW = [("かんたん相談フォーム", "6つの質問に答えるだけ。履歴書はいりません。"),
        ("担当者からご連絡", "LINEまたはお電話で、希望の条件をうかがいます。"),
        ("お仕事を決める", "条件に合うお仕事をご案内。紹介先の会社名もここでお伝えします。"),
        ("入寮・お仕事スタート", "最短で当日・翌日に入寮できます。赴任の交通費も京栄センターが負担します。")]
FAQ = [("お金はかかりますか？", "ご紹介は無料です。就業にかかる費用は京栄センターが負担します。求職者の方から手数料をいただくことはありません。"),
       ("履歴書は必要ですか？", "履歴書なしで応募できます。かんたん相談フォームの6つの質問に答えるだけで大丈夫です。"),
       ("いつから寮に入れますか？", "最短で当日・翌日に入寮できます。くわしい日程は担当者と相談して決めます。"),
       ("寮はどんな部屋ですか？", "寮は個室で、家具・家電付きです。敷金・礼金・引っ越し代は0円です。家賃や広さは求人ごとにちがうので、各求人の「寮」の欄をご確認ください。"),
       ("携帯が止まっていても応募できますか？", "応募できます。携帯代は会社負担で、止まっている方の手続きもサポートします。"),
       ("手持ちのお金が少なくても大丈夫ですか？", "日払い・前払いができるお仕事もあります。赴任の交通費や荷物の送料も京栄センターが負担します。"),
       ("紹介先の会社名はわかりますか？", "ご相談のあとに、担当者からお伝えします。")]
REGIONS = [("北海道・東北", PREFS[0:7]), ("関東", PREFS[7:14]), ("甲信越・北陸", PREFS[14:20]),
           ("東海", PREFS[20:24]), ("近畿", PREFS[24:30]), ("中国・四国", PREFS[30:39]), ("九州・沖縄", PREFS[39:47])]


def _hol(j):
    return bool(re.search(r"土日(祝)?休|完全週休2日", j.get("holiday") or ""))


# こだわり条件の一覧ページ（ファイル名, 見出し, 一言, 条件）。データで判定できるものだけ
FEATURES = [
    ("t-ryohi.html", "寮費無料", "寮費0円で、そのぶんしっかり貯められる", lambda j: "寮費無料" in j["tags"]),
    ("t-iwai.html", "入社祝い金あり", "入社後に祝い金がもらえる", lambda j: "入社祝い金あり" in j["tags"]),
    ("t-mikeiken.html", "未経験OK", "工場が初めてでも始めやすい", lambda j: "未経験OK" in j["tags"]),
    ("t-car.html", "車通勤OK", "マイカーで通える", lambda j: "車通勤OK" in j["tags"]),
    ("t-donichi.html", "土日休み", "土日がお休みのお仕事", _hol),
    ("t-seishain.html", "正社員・無期雇用", "期間の定めなく長く働ける", lambda j: j.get("etype") == "FULL_TIME"),
    ("t-nikkin.html", "日勤のみ", "夜勤なし・生活リズムを整えやすい", lambda j: (j["shift"] or "") in ("日勤", "昼専")),
    ("t-yakin.html", "夜勤専属", "夜勤手当でしっかり稼ぐ", lambda j: (j["shift"] or "") == "夜勤"),
    ("t-2kotai.html", "2交替", "日勤と夜勤を交互に", lambda j: (j["shift"] or "").startswith("2交替")),
    ("t-3kotai.html", "3交替", "深夜手当で高収入をねらう", lambda j: (j["shift"] or "").startswith("3交替")),
]
PAYS = [
    ("k-m40.html", "月収40万円以上", lambda j: (j["monthly"] or 0) >= 400000),
    ("k-m35.html", "月収35万円以上", lambda j: (j["monthly"] or 0) >= 350000),
    ("k-m30.html", "月収30万円以上", lambda j: (j["monthly"] or 0) >= 300000),
    ("k-h2000.html", "時給2,000円以上", lambda j: (j["hourly"] or 0) >= 2000),
    ("k-h1800.html", "時給1,800円以上", lambda j: (j["hourly"] or 0) >= 1800),
    ("k-h1500.html", "時給1,500円以上", lambda j: (j["hourly"] or 0) >= 1500),
]
FEAT_BANNERS = [  # (ファイル名, 見出し, 小見出し, 写真, ラベル)
    ("t-ryohi.html", "寮費無料", "家賃0円で貯金が進む", MONEY_IMG, "人気No.1"),
    ("k-m35.html", "月収35万円以上", "しっかり稼ぎたい方へ", "1777642328916-d96fc156f32b", "高収入"),
    ("t-mikeiken.html", "未経験OK", "工場デビューを応援", CHARA["ren"], "はじめての方"),
    ("t-nikkin.html", "日勤のみ", "夜勤なしで生活リズム◎", "1783990350684-71c38af04a8a", "ムリなく"),
    ("t-seishain.html", "正社員・無期雇用", "長く安定して働く", CHARA["forty"], "安定"),
    ("t-iwai.html", "入社祝い金あり", "入社後にうれしい特典", "1768839721719-c5ed97c1fd58", "特典"),
]
CAT_ORDER = list(CAT_INFO.keys())


def cat_file(cat):
    return "c%02d.html" % (CAT_ORDER.index(cat) + 1) if cat in CAT_ORDER else ""


def crumbs(items, prefix=""):
    """パンくず（画面表示とGoogle向けデータ）。items: [(名前, ページ名 or None)]"""
    html_ = '<nav class="crumbs"><a href="%s./">トップ</a>' % prefix
    ld = {"@context": "https://schema.org", "@type": "BreadcrumbList",
          "itemListElement": [{"@type": "ListItem", "position": 1, "name": "トップ", "item": BASE}]}
    for i, (name, href) in enumerate(items, 2):
        html_ += " › " + ('<a href="%s%s">%s</a>' % (prefix, href, e(name)) if href else e(name))
        el = {"@type": "ListItem", "position": i, "name": name}
        if href:
            el["item"] = BASE + href
        ld["itemListElement"].append(el)
    return html_ + "</nav>", ld


def yen(n):
    return "{:,}円".format(n)


def man(n):
    return "%d万円" % round(n / 10000)


# 求人タイトルを具体的にするための作業名（仕事内容に出てくる順ではなく、この並びの先にあるものを優先）
TASKS = [
    (r"NC旋盤", "NC旋盤"), (r"マシニング", "マシニング"), (r"プレス", "プレス作業"), (r"溶接", "溶接"), (r"塗装", "塗装"),
    (r"射出成形|成形機|成型機", "成形機の操作"), (r"研磨", "研磨"), (r"切削", "切削加工"), (r"鋳造", "鋳造"), (r"メッキ|めっき", "メッキ"),
    (r"フォークリフト", "フォークリフト"), (r"盛り付け|盛付", "盛り付け"), (r"検査|検品|目視", "検査"), (r"梱包|包装", "梱包"), (r"ピッキング", "ピッキング"),
    (r"仕分", "仕分け"), (r"組立|組み立て|組付|組み付", "組立"), (r"ライン", "ライン作業"), (r"運搬|搬送", "運搬"),
    (r"機械オペ|マシンオペ|オペレーター|機械操作", "機械操作"), (r"清掃|洗浄", "洗浄"),
]


# 職種ごとに、タイトルにつけてよい作業（ここにない組み合わせは出さない。例：塗装スタッフ（プレス作業）を防ぐ）
_KAKO = {"NC旋盤", "マシニング", "プレス作業", "成形機の操作", "研磨", "切削加工", "鋳造", "メッキ"}
TASK_OK = {
    "フォークリフト作業スタッフ": {"ピッキング", "仕分け", "運搬", "梱包", "検査"},
    "倉庫内の軽作業スタッフ": {"ピッキング", "仕分け", "梱包", "検査", "フォークリフト", "運搬"},
    "塗装スタッフ": {"検査", "研磨", "洗浄", "ライン作業", "機械操作"},
    "溶接スタッフ": {"検査", "研磨", "組立", "機械操作"},
    "食品の製造スタッフ": {"盛り付け", "検査", "梱包", "仕分け", "ライン作業", "機械操作", "洗浄", "ピッキング"},
    "検査スタッフ": {"梱包", "仕分け", "機械操作", "ライン作業"},
    "機械オペレーター": _KAKO | {"検査"},
    "部品の加工スタッフ": _KAKO | {"検査", "機械操作", "溶接", "塗装"},
    "組立スタッフ": {"検査", "ライン作業", "運搬", "梱包", "機械操作"},
    "自動車の組立スタッフ": {"検査", "ライン作業", "運搬", "機械操作"},
    "設備保全・技術スタッフ": set(),
    "医薬品・化粧品の製造スタッフ": {"検査", "梱包", "機械操作", "ライン作業", "洗浄", "ピッキング"},
}
TASK_NG_DEFAULT = {"フォークリフト", "盛り付け"}  # 上にない職種（製造・半導体・自動車部品・電子部品など）でつけない作業


def task_of(j):
    # 仕事内容の中で一番先に出てくる作業を使う（主な仕事ほど先に書かれているため）
    text = nfkc(j.get("job", ""))[:300]
    ok = TASK_OK.get(j["cat"])
    best = None
    for rx, name in TASKS:
        if name in j["cat"] or re.search(rx, j["cat"]):
            continue
        if (ok is not None and name not in ok) or (ok is None and name in TASK_NG_DEFAULT):
            continue
        m = re.search(rx, text)
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), name)
    return best[1] if best else ""


def jobtitle_of(j):
    """Google向けの職種名（仕事の名前だけ。寮・給与などの条件は入れない）"""
    tk = task_of(j)
    return j["cat"] + ("（%s）" % tk if tk else "")


def title_of(j):
    bits = ([] if j.get("nodorm") else ["寮付き"]) + ([j["shift"]] if j["shift"] and j["shift"] != "その他" else [])
    tk = task_of(j)
    bits = ([tk] if tk else []) + bits
    return j["cat"] + ("（%s）" % "・".join(bits) if bits else "")


def pay_line(j):
    p = []
    if j["hourly"]:
        p.append("時給" + yen(j["hourly"]))
    if j["monthly"]:
        p.append("月収例" + man(j["monthly"]))
    return "／".join(p)


# GA4（寮付きLPと同じプロパティ）。一斉送信などで付けた ?src=… をその訪問中は覚えておき、
# 応募窓口・LPへのリンクにも付けて渡す（どこから来た人が応募したか数えるため）
GA_ID = "G-STSEM9XD8D"
GA_HEAD = ('<script async src="https://www.googletagmanager.com/gtag/js?id=' + GA_ID + '"></script>'
           # 入口の印（src）。メールなどの ?src= が無いとき、Googleの求人枠から来た人は gjob、Google検索は g、Yahoo!・Bingは s を付ける（2026-12-28）
           '<script>(function(){var S="";try{var P=new URLSearchParams(location.search),q=P.get("src");'
           'if(!q&&!sessionStorage.getItem("kyoei_src")){var us=P.get("utm_source")||"",rf=document.referrer||"";'
           'if(/google_jobs/.test(us))q="gjob";else if(/^https?:\\/\\/([^\\/]+\\.)?google\\./.test(rf))q="g";'
           'else if(/^https?:\\/\\/([^\\/]+\\.)?(yahoo|bing)\\./.test(rf))q="s"}'
           'if(q){S=q.replace(/[^\\w-]/g,"").slice(0,20);sessionStorage.setItem("kyoei_src",S)}else{S=sessionStorage.getItem("kyoei_src")||""}}catch(x){}'
           'window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments)}window.gtag=gtag;gtag("js",new Date());'
           'gtag("config","' + GA_ID + '",S?{src:S,site:"job"}:{site:"job"});window.KYOEI_SRC=S;'
           'if(S)document.addEventListener("DOMContentLoaded",function(){document.querySelectorAll(\'a[href*="kyoei-ryo.netlify.app"]\').forEach(function(a){'
           'try{var u=new URL(a.href);if(!u.searchParams.get("src")){u.searchParams.set("src",S);a.href=u.toString()}}catch(x){}})})})()</script>')


def page(title, desc, canon, body, ld=None, head_link="./", site="京栄センター 寮付きのお仕事", dock=True, extra_head="", body_class=""):
    ldtag = ""
    for one in (ld if isinstance(ld, list) else [ld] if ld else []):
        ldtag += '<script type="application/ld+json">%s</script>' % json.dumps(one, ensure_ascii=False).replace("</", "<\\/")
    dk = ('<div class="dock"><a class="apply" href="%s">LINEで無料相談</a><a class="tl" href="tel:%s">電話する</a></div>'
          % (e(OUBO + "?from=dock"), TEL.replace("-", ""))) if dock else ""
    return (('<!doctype html><html lang="ja"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            "<title>%s</title><meta name=\"description\" content=\"%s\"><link rel=\"canonical\" href=\"%s\">%s"
            '<meta property="og:title" content="%s"><meta property="og:description" content="%s"><meta property="og:type" content="website">'
            '<meta property="og:image" content="%s"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta name="twitter:card" content="summary_large_image"><meta name="theme-color" content="#0d7490">'
            '<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
            '<link href="https://fonts.googleapis.com/css2?family=Zen+Kaku+Gothic+New:wght@500;700;900&family=Zen+Kurenaido&family=Oswald:wght@600&display=swap" rel="stylesheet">'
            '<link rel="preconnect" href="https://images.unsplash.com">'
            '<link rel="stylesheet" href="%sstyle.css">%s' + GA_HEAD + '</head><body class="__BODYCLASS__">'
            '<header><a class="logo" href="%s">京栄センター<small>%s</small></a><nav>'
            '<a href="%ssearch.html">求人をさがす</a><a href="%s#feat">特集</a><a href="%s#flow">応募の流れ</a><a href="%s#faq">よくある質問</a><a href="%s">京栄センターとは</a>'
            '<a class="cta" href="%s">無料相談</a></nav>'
            '<details class="mnav"><summary aria-label="メニュー"><i></i></summary><div><a href="__HL__search.html">求人をさがす</a><a href="__HL__#feat">特集</a>'
            '<a href="__HL__guide.html">お役立ち・データ</a><a href="__HL__#area">勤務地から探す</a><a href="__HL__#flow">応募の流れ</a><a href="__HL__#faq">よくある質問</a><a href="__LP__">京栄センターとは</a></div></details></header>'
            '<main class="wrap">%s</main>%s%s</body></html>'
            ) % (e(title), e(desc), e(canon), ldtag, e(title), e(desc), e(BASE + "ogp.jpg"), head_link, extra_head,
                 head_link, e(site.replace("京栄センター ", "")), head_link, head_link, head_link, head_link, e(lp_url("", "header")), e(OUBO + "?from=header"),
                 body, FOOT, dk)).replace("__BODYCLASS__", body_class).replace("__HL__", head_link).replace("__LP__", e(lp_url("", "menu"))).replace('style.css">', 'style.css?v=%s">' % hashlib.md5(CSS.encode()).hexdigest()[:8], 1)


def item(j, prefix=""):
    tags = "".join('<span class="tag%s">%s</span>' % (" o" if t in ("寮費無料", "入社祝い金あり") else "", e(t)) for t in j["tags"])
    if j.get("emp"):
        tags += '<span class="tag">%s</span>' % e(j["emp"].split("（")[0])
    pay = ""
    if j["hourly"]:
        pay = "<small>時給</small>%s" % yen(j["hourly"])
    elif j["monthly"]:
        pay = "<small>月収例</small>%s" % man(j["monthly"])
    sub = ("月収例%s" % man(j["monthly"])) if j["hourly"] and j["monthly"] else ""
    href = "%sjob/%s.html" % (prefix, j["id"])
    return ('<div class="jc"><a class="ph" href="%s"><img src="%s" alt="%sのイメージ" loading="lazy" width="640" height="320">%s</a>'
            '<div class="bd"><a class="tt" href="%s">%s</a><div class="pay">%s</div>'
            '<div class="meta">%s%s%s%s</div><div class="tags">%s</div>'
            '<div class="btns"><a class="d" href="%s">詳しく見る</a><a class="a" href="%s">応募する</a></div></div></div>'
            ) % (href, e(cat_img(j["cat"], 640, 320, j["id"])), e(j["cat"]), "" if j.get("nodorm") else "<b>寮付き</b>",
                 href, e(title_of(j)), pay, e(j["pref"]), e(j["city"]), "・" + e(j["shift"]) if j["shift"] else "",
                 "　" + sub if sub else "", tags, href, e(OUBO + "?from=job_" + j["id"]))


# ───────── Googleしごと検索向けに、求人データの欠けを埋める（2026-12-28 若松さんOK）─────────
# ・フルタイム：勤務時間の欄に7時間以上の勤務が書かれている求人だけ（書かれていなければ付けない）
# ・郵便番号：番地まで分かっている勤務地だけ。町名が郵便番号の表と1つに決まるときだけ付ける
# ・求人ID：ページのIDをそのまま入れる
_HOURS_RX = re.compile(r"(?<!\d)(\d{1,2})(?::|時)(\d{2})?分?[~〜～\-－ー―–]+翌?(\d{1,2})(?::|時)(\d{2})?")


def fulltime_of(j):
    h = re.sub(r"[\u2460-\u2473\u24ea\u2776-\u277f]", " ", j.get("hours") or "")
    h = re.sub(r"\s+", "", unicodedata.normalize("NFKC", h))
    for m in _HOURS_RX.finditer(h):
        a, b = int(m.group(1)), int(m.group(3))
        if a > 29 or b > 29:
            continue
        d = ((b * 60 + int(m.group(4) or 0)) - (a * 60 + int(m.group(2) or 0))) % 1440
        if 420 <= d <= 810:
            return True
    return False


def etypes_of(j):
    """Googleへ出す雇用形態。正社員・無期＝FULL_TIME／派遣・有期＝TEMPORARY（勤務時間がフルタイムなら両方）／書かれていない求人は勤務時間からフルタイムだけ。"""
    et = j.get("etype") or ""
    if et == "FULL_TIME":
        return ["FULL_TIME"]
    ft = fulltime_of(j)
    if et:
        return (["FULL_TIME"] if ft else []) + [et]
    return ["FULL_TIME"] if ft else []


_ZIP = {"ready": False, "by": {}}


def _zip_norm(s):
    s = re.sub(r"\s+", "", unicodedata.normalize("NFKC", s or ""))
    return s.replace("ヶ", "ケ").replace("大字", "")


def _zip_load():
    _ZIP["ready"] = True
    try:
        import importlib.util, sqlite3
        spec = importlib.util.find_spec("posuto")
        if not spec or not spec.origin:
            print("郵便番号の表（posuto）が入っていないので、郵便番号は付けません。")
            return
        con = sqlite3.connect(os.path.join(os.path.dirname(spec.origin), "postaldata.db"))
        tmp = {}
        for code, pref, city, nb in con.execute("select code, prefecture, city, neighborhood from postal_data"):
            nb = _zip_norm((nb or "").split("（")[0].split("(")[0])
            if not nb or not re.match(r"^\d{7}$", code or ""):
                continue
            tmp.setdefault((pref, city), {}).setdefault(nb, set()).add(code)
        con.close()
        by = {}
        for (pref, city), d in tmp.items():
            # 同じ町名に郵便番号が2つ以上あるところ（番地で分かれる町）は、決められないので使わない
            by.setdefault(pref, {})[city] = [(nb, list(cs)[0]) for nb, cs in d.items() if len(cs) == 1]
        _ZIP["by"] = by
    except Exception as ex:
        print("郵便番号の表を読めませんでした:", type(ex).__name__, str(ex)[:100])


def postal_of(j):
    """番地まで分かっている勤務地の郵便番号（7けた）。決められないときは空。"""
    if not j.get("street"):
        return ""
    if not _ZIP["ready"]:
        _zip_load()
    cities = _ZIP["by"].get(j["pref"]) or {}
    city = j["city"]
    full = _zip_norm(city + j["street"])
    best = (0, "")
    for c, rows in cities.items():
        if c == city or c.startswith(city):
            head = _zip_norm(c)
        elif c.endswith(city):
            head = _zip_norm(city)
        else:
            continue
        for nb, code in rows:
            tg = head + nb
            if len(tg) > best[0] and full.startswith(tg):
                rest = full[len(tg):]
                if rest == "" or re.match(r"[0-9一二三四五六七八九十〇字丁番\-－]", rest):
                    best = (len(tg), code)
    return best[1]


JOB_SIG = {}  # 求人ID → Googleへ出している求人データの指紋（内容が変わった求人を知らせ直すため）


def job_page(j, posted, related=()):
    t = title_of(j)
    pc = "p%02d.html" % (PREFS.index(j["pref"]) + 1)
    url = BASE + "job/%s.html" % j["id"]
    apply_url = OUBO + "?from=job_" + j["id"]
    points = ([] if j.get("nodorm") else ["寮付き"]) + list(j["tags"])
    desc_parts = (["<p>【ポイント】%s</p>" % e("・".join(points))] if points else []) + ["<p>%s</p>" % e(j["job"]).replace("\n", "<br>")]
    if j.get("prod"):
        desc_parts.append("<p>【主な製品・取扱品】<br>%s</p>" % e(j["prod"]))
    about = about_text(j)
    desc_parts.append("<p>【この職種について】<br>%s</p>" % "<br>".join(e(x) for x in about))
    for label, k in (("寮", "dorm"), ("特典", "bonus"), ("勤務時間", "hours"), ("休日", "holiday")):
        if j[k]:
            desc_parts.append("<p>【%s】<br>%s</p>" % (label, e(j[k]).replace("\n", "<br>")))
    support = [x for x in SUPPORT if not (j.get("nodorm") and re.search(r"寮|敷金", x))]
    desc_parts.append("<p>【サポート】<br>%s</p>" % "<br>".join("・" + e(x) for x in support))
    # Googleのルール: タイトルは職務名だけ／雇用主の名前を伏せる紹介会社は confidential／給与は雇用主（派遣会社）が出した時給だけ入れる
    ld = {"@context": "https://schema.org/", "@type": "JobPosting", "title": jobtitle_of(j),
          "description": "".join(desc_parts), "datePosted": posted,
          "validThrough": (TODAY + datetime.timedelta(days=30)).isoformat() + "T23:59:59+09:00",
          "hiringOrganization": {"@type": "Organization", "name": "confidential"},
          "jobLocation": {"@type": "Place", "address": {"@type": "PostalAddress", "addressLocality": j["city"],
                                                        "addressRegion": j["pref"], "addressCountry": "JP"}},
          "directApply": True}
    if j.get("street"):
        ld["jobLocation"]["address"]["streetAddress"] = j["street"]
    if j["hourly"]:  # 派遣会社（雇用主）が出している時給。月収例は推定なので入れない（2026-12-15 若松さんOK）
        ld["baseSalary"] = {"@type": "MonetaryAmount", "currency": "JPY",
                            "value": {"@type": "QuantitativeValue", "value": j["hourly"], "unitText": "HOUR"}}
    ets = etypes_of(j)
    if ets:
        ld["employmentType"] = ets[0] if len(ets) == 1 else ets
    zipc = postal_of(j)
    if zipc:
        ld["jobLocation"]["address"]["postalCode"] = zipc[:3] + "-" + zipc[3:]
    ld["identifier"] = {"@type": "PropertyValue", "name": "京栄センター", "value": j["id"]}
    JOB_SIG[j["id"]] = hashlib.sha1(json.dumps({k: v for k, v in ld.items() if k != "validThrough"},
                                               ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]
    pay = ""
    if j["hourly"]:
        pay += "<div><small>時給</small><b>%s</b></div>" % yen(j["hourly"])
    if j["monthly"]:
        pay += "<div><small>月収例</small><b>%s</b></div>" % man(j["monthly"])
    tags = "".join('<span class="tag%s">%s</span>' % (" o" if x in ("寮費無料", "入社祝い金あり") else "", e(x)) for x in j["tags"])
    calc = ""
    if j["hourly"] and not j.get("nodorm"):
        fee = dorm_fee(j)
        calc = '<p class="calcl"><a href="../tool-tedori.html?h=%d%s">この求人の手取りを計算する（寮費・光熱費を引いた金額）</a></p>' % (
            j["hourly"], "&fee=%d" % fee if fee is not None else "")
    if not j.get("nodorm"):
        tags = '<span class="tag o">寮付き</span>' + tags
    dl = "<dt>勤務地</dt><dd>%s%s%s%s%s</dd>" % ("〒%s-%s " % (zipc[:3], zipc[3:]) if zipc else "", e(j["pref"]), e(j["city"]), e(j.get("street", "")),
                                          "\n最寄り・通勤：" + e(j["access"]).replace("\n", "／") if j["access"] else "")
    if j.get("prod"):
        dl += "<dt>主な製品</dt><dd>%s</dd>" % e(j["prod"])
    for label, k in (("雇用形態", "emp"), ("勤務形態", "shift"), ("勤務時間", "hours"), ("休日", "holiday"),
                     ("寮", "dorm"), ("特典", "bonus")):
        if j.get(k):
            dl += "<dt>%s</dt><dd>%s</dd>" % (label, e(j[k]))
        if k == "emp" and "FULL_TIME" in ets and j.get("etype") != "FULL_TIME":
            dl += "<dt>働き方</dt><dd>フルタイム</dd>"  # 勤務時間の欄から。Googleへ出す内容とページの表示をそろえる
    cf = cat_file(j["cat"])
    cg = city_group(j["city"])
    cty = CITY_FILE.get((j["pref"], cg))
    cr_html, cr_ld = crumbs([(j["pref"], pc)] + ([(city_label(cg), cty)] if cty else [(j["cat"], cf)] if cf else []) + [(t, None)], "../")
    rel = ""
    if related:
        rel = '<section class="sec"><h2>%sの似ているお仕事</h2><div class="jobs">%s</div>%s</section>' % (
            e(j["pref"]), "".join(item(r, "../") for r in related),
            '<a class="more" href="../%s">%sの求人をもっと見る</a>' % (cf, e(j["cat"])) if cf else "")
    body = cr_html + (
        '<div class="narrow" style="margin:0 auto"><div class="jhero"><img src="%s" alt="%sのイメージ" width="1040" height="455"><span>写真はイメージです</span></div>'
        '<div class="card"><div class="loc">%s%s</div><h1>%s</h1><div class="tags">%s</div><div class="paybox">%s</div>%s'
        '<div class="cta2"><a class="apply" href="#oubo" data-x="%s">この求人に応募する</a><a class="tel" href="tel:%s">%s<small>%s（通話無料）</small></a></div>'
        '<p class="note">履歴書なし・お名前と電話番号だけで応募できます。担当者がお電話かLINEでご案内します。</p></div>'
        '%s'
        '<div class="card"><h2>お仕事の内容</h2><div class="body">%s</div></div>'
        '<div class="card"><h2>この職種について</h2>%s<p class="note">職種の一般的な説明です。くわしい内容は担当者からご案内します。</p></div>'
        '<div class="card"><h2>募集要項</h2><dl>%s</dl></div>'
        '<div class="card"><h2>京栄センターのサポート</h2><ul class="sup2">%s</ul></div>'
        '<div class="card"><h2>京栄センターについて</h2><p>%s赴任の交通費、荷物の送料、'
        '携帯が止まっている方の手続きなど、働き始めるまでをまとめてサポートします。紹介先の会社名は、ご相談のあとに担当者からお伝えします。</p>'
        '<p><a href="../%s">%sのほかの%sを見る</a></p></div>'
        '<div class="bigcta"><h2>この求人が気になったら</h2><p>応募はかんたん1分。ご紹介は無料です。</p><a class="apply" href="#oubo" data-x="%s">この求人に応募する</a></div>' + lp_banner("../") + '</div>'
        '<script src="../oubo.js" defer></script>'
        '%s'
    ) % (e(cat_img(j["cat"], 1040, 455, j["id"])), e(j["cat"]), e(j["pref"]), e(j["city"]), e(t), tags, pay, calc, e(apply_url),
         TEL.replace("-", ""), TEL, TEL_HOURS, apply_form(j, t, url), e(j["job"]),
         "".join("<p>%s</p>" % e(x) for x in about), dl,
         "".join("<li>✔ %s</li>" % e(x) for x in support),
         "工場・製造のお仕事をご紹介している職業紹介会社です。" if j.get("nodorm") else "寮付きのお仕事専門の職業紹介会社です。",
         pc, e(j["pref"]), "求人" if j.get("nodorm") else "寮付き求人", e(apply_url), rel)
    nd = j.get("nodorm")
    title = "%s｜%s%s｜%s%s｜京栄センター" % (t, j["pref"], j["city"], pay_line(j).split("／")[0], "" if nd else " 寮付き")
    desc = "%s%sの%s。%s。%sご紹介は無料です。" % (j["pref"], j["city"], t, pay_line(j).replace("／", "、"), "" if nd else "寮付き。")
    return page(title, desc, url, body, [ld, cr_ld], "../", "京栄センター お仕事紹介" if nd else "京栄センター 寮付きのお仕事")


PC_N = [0]
CITY_FILE = {}  # (都道府県, 市区町村のまとまり) → 市区町村ページのファイル名


def city_group(city):
    """政令市は区をまとめて市にする（「浜松市 工場 求人」で探されるため）"""
    for c in SEIREI:
        if city.startswith(c):
            return c
    return city


def city_label(city):
    """郡名は外して町村名だけにする（例：中巨摩郡昭和町 → 昭和町）"""
    return re.sub(r"^.+郡", "", city) if "郡" in city and not city.endswith("郡") else city


def city_file(pref, city):
    return "m%02d-%s.html" % (PREFS.index(pref) + 1, hashlib.sha1((pref + city).encode()).hexdigest()[:6])


def area_data(name, items_, pref=None):
    """その地域だけの数字（平均時給・寮費無料の件数・多い職種など）"""
    n = len(items_)
    hs = sorted(j["hourly"] for j in items_ if j.get("hourly"))
    free = sum(1 for j in items_ if "寮費無料" in j["tags"])
    dorm = sum(1 for j in items_ if not j.get("nodorm"))
    mik = sum(1 for j in items_ if "未経験OK" in j["tags"])
    nik = sum(1 for j in items_ if (j["shift"] or "") in ("日勤", "昼専"))
    cats = {}
    for j in items_:
        cats[j["cat"]] = cats.get(j["cat"], 0) + 1
    top = sorted(cats.items(), key=lambda x: -x[1])[:4]
    rows = "<dt>掲載中の求人</dt><dd>%d件（寮付き %d件）</dd>" % (n, dorm)
    if hs:
        avg = round(sum(hs) / len(hs) / 10) * 10
        rows += "<dt>平均時給</dt><dd>%s（%s〜%s）</dd>" % (yen(avg), yen(hs[0]), yen(hs[-1]))
    for lb, k in (("寮費無料", free), ("未経験OK", mik), ("日勤のみ", nik)):
        if k:
            rows += "<dt>%s</dt><dd>%d件</dd>" % (lb, k)
    if pref:  # 職種×都道府県のページでは、職種の代わりに市区町村の内訳を出す
        cs = {}
        for j in items_:
            g = city_group(j["city"])
            cs[g] = cs.get(g, 0) + 1
        tc = sorted(cs.items(), key=lambda x: -x[1])[:4]
        rows += "<dt>多い市区町村</dt><dd>%s</dd>" % "、".join(
            ('<a href="%s">%s</a>' % (CITY_FILE[(pref, g)], e(city_label(g))) if (pref, g) in CITY_FILE else e(city_label(g))) + "（%d件）" % k for g, k in tc)
        lead = "%sのお仕事は%d件。%sなどで募集していて、" % (name, n, "・".join(city_label(g) for g, _ in tc[:2]))
    else:
        rows += "<dt>多い職種</dt><dd>%s</dd>" % "、".join(
            ('<a href="%s">%s</a>' % (cat_file(c), e(c.replace("スタッフ", ""))) if cat_file(c) else e(c)) + "（%d件）" % k for c, k in top)
        lead = "%sで募集中の工場・製造のお仕事は%d件。" % (name, n)
        if top:
            lead += "%sのお仕事がいちばん多く、" % top[0][0].replace("スタッフ", "")
    if hs:
        lead += "時給は平均%sです。" % yen(avg)
    if free:
        lead += "寮費無料のお仕事が%d件あります。" % free
    return ('<div class="card adata"><h2>%sの求人データ</h2><p>%s</p><dl>%s</dl><p class="note">%s時点。掲載中の求人から集計しています。</p></div>'
            % (e(name), e(lead), rows, TODAY.strftime("%Y年%-m月%-d日")))



# ---------- データレポート・ツール・ガイド（サイトを肉厚にするページ） ----------
def _num(s):
    return int(s.replace(",", ""))


def dorm_fee(j):
    """寮費（月額・自己負担）の目安。読み取れないときは None。寮費無料は0"""
    if j.get("nodorm"):
        return None
    if "寮費無料" in j["tags"]:
        return 0
    t = unicodedata.normalize("NFKC", j.get("dorm") or "")
    for line in t.split("\n"):
        m = re.match(r"\s*[¥]?([\d,]{4,6})\s*円", line)
        if m and 5000 <= _num(m.group(1)) <= 100000:
            return _num(m.group(1))
        m = re.search(r"実費\s*(\d(?:\.\d)?)\s*万", line)
        if m:
            return int(float(m.group(1)) * 10000)
        if re.search(r"補助|光熱|水道|電気|駐車|管理費|備品|リース|布団|保証|敷金|入寮月|初月", line) and not re.match(r"(寮費|家賃)", line):
            continue
        m = re.search(r"日額\s*[¥]?([\d,]{3,6})", line)
        if m and 300 <= _num(m.group(1)) <= 3000:
            return _num(m.group(1)) * 30
        m = re.search(r"([\d,]{4,6})\s*円?\s*[~〜～\-]\s*([\d,]{4,6})", line)
        if m:
            a, b = _num(m.group(1)), _num(m.group(2))
            if 5000 <= a <= 100000 and a <= b <= 120000:
                return (a + b) // 2
        m = re.search(r"(?:寮費|家賃)[^\d]{0,8}([\d,]{4,6})", line)
        if m and 5000 <= _num(m.group(1)) <= 100000:
            return _num(m.group(1))
    return None


def util_fee(j):
    t = unicodedata.normalize("NFKC", j.get("dorm") or "")
    for line in t.split("\n"):
        if "光熱" in line:
            m = re.search(r"([\d,]{4,6})\s*円", line)
            if m and 3000 <= _num(m.group(1)) <= 40000:
                return _num(m.group(1))
    return None


def _med(xs):
    xs = sorted(xs)
    if not xs:
        return 0
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) // 2


def _avg(xs):
    return round(sum(xs) / len(xs) / 10) * 10 if xs else 0


def _shift_group(s):
    s = s or ""
    if s in ("日勤", "昼専"):
        return "日勤のみ"
    if s == "夜勤":
        return "夜勤専属"
    if s.startswith("3交替"):
        return "3交替"
    if s.startswith("2交替") or s.startswith("交替"):
        return "2交替・交替制"
    return None


SHIFT_ORDER = ["日勤のみ", "2交替・交替制", "3交替", "夜勤専属"]


def _bars(rows, unit_fmt, maxv=None):
    """rows: [(ラベル(HTML), 値, 補足)] → 横棒つきの表"""
    maxv = maxv or max((v for _, v, _ in rows), default=1) or 1
    return ('<table class="dtable"><tbody>%s</tbody></table>' % "".join(
        '<tr><th>%s</th><td class="n">%s</td><td class="bc"><i class="bar" style="width:%d%%"></i></td><td class="s">%s</td></tr>'
        % (lb, unit_fmt(v), max(2, int(v * 100 / maxv)), sub) for lb, v, sub in rows))


def _guide_page(fname, h1, lead, body, title, desc, crumb, urls, out, ld=None):
    cr_html, cr_ld = crumbs([("お役立ち・データ", "guide.html"), (crumb, None)] if fname != "guide.html" else [(crumb, None)])
    html = cr_html + ('<div class="article"><h1>%s</h1><p class="lead2">%s</p>%s'
                      '<div class="bigcta"><h2>わからないことは、そのまま聞いてください</h2><p>寮のこと、お金のこと、仕事のこと。LINEでも電話でも大丈夫です。履歴書はいりません。</p>'
                      '<a class="apply" href="%s">LINEで無料相談する</a><a class="tel" href="tel:%s">%s<small>%s（通話無料）</small></a></div>%s'
                      '<p><a href="guide.html">お役立ち・データの一覧へ</a>　<a href="./">トップへもどる</a></p></div>') % (
        e(h1), lead, body, e(OUBO + "?from=" + fname[:-5]), TEL.replace("-", ""), TEL, TEL_HOURS, lp_banner())
    lds = [cr_ld] + ([ld] if isinstance(ld, dict) else (ld or []))
    with open(os.path.join(out, fname), "w", encoding="utf-8") as f:
        f.write(page(title, desc, BASE + fname, html, lds))
    urls.append(BASE + fname)


GUIDES = [  # (ファイル名, 見出し, 説明)
    ("data.html", "寮付き工場求人データレポート", "都道府県別・職種別の平均時給、寮費の相場などを毎日集計"),
    ("tool-tedori.html", "寮付き求人の手取り計算", "時給・残業・夜勤・寮費から、手元に残るお金を計算"),
    ("tool-shoki.html", "入寮から初めての給料日までのお金", "給料日までに必要な生活費を計算"),
    ("guide-ryohi.html", "寮費・光熱費の相場", "寮付き求人の寮費はいくら？無料はどれくらい？"),
    ("guide-kotai.html", "日勤・交替勤務・夜勤の給料のちがい", "勤務形態ごとの時給・月収をデータで比較"),
]


def extra_pages(jobs, by, out, urls):
    asof = TODAY.strftime("%Y年%-m月%-d日")
    month = TODAY.strftime("%Y年%-m月")
    n_all = len(jobs)
    hs_all = [j["hourly"] for j in jobs if j.get("hourly")]
    ms_all = [j["monthly"] for j in jobs if j.get("monthly")]
    dorm_jobs = [j for j in jobs if not j.get("nodorm")]
    fees = [(j, dorm_fee(j)) for j in dorm_jobs]
    known = [f for _, f in fees if f is not None]
    paid = [f for f in known if f > 0]
    free_n = sum(1 for f in known if f == 0)
    utils = [u for u in (util_fee(j) for j in dorm_jobs) if u]
    single = sum(1 for j in dorm_jobs if re.search(r"個室|1K|1R|1DK|ワンルーム|レオパレス", unicodedata.normalize("NFKC", j.get("dorm") or "")))
    iwai = sum(1 for j in jobs if "入社祝い金あり" in j["tags"])
    car = sum(1 for j in jobs if "車通勤OK" in j["tags"])
    note = '<p class="note">%s時点。京栄センターに掲載中の工場求人%s件（うち寮付き%s件）を集計しました（重複・募集終了は除く）。毎日更新しています。</p>' % (asof, "{:,}".format(n_all), "{:,}".format(len(dorm_jobs)))
    cite = ('<div class="card cite"><h2>このデータの引用について</h2><p>記事やSNSなどで自由に引用していただけます。'
            '引用するときは「出典：京栄センター調べ」と、このページへのリンク（%sdata.html）を載せてください。</p></div>' % BASE)

    # 都道府県（10件以上）
    pref_rows = []
    for p in PREFS:
        v = by.get(p, [])
        hs = [j["hourly"] for j in v if j.get("hourly")]
        if len(hs) >= 10:
            fr = sum(1 for j in v if "寮費無料" in j["tags"])
            pref_rows.append((p, _avg(hs), len(v), fr))
    pref_rows.sort(key=lambda x: -x[1])
    # 職種
    cat_rows = []
    for c in CAT_ORDER:
        v = [j for j in jobs if j["cat"] == c]
        hs = [j["hourly"] for j in v if j.get("hourly")]
        if len(hs) >= 10:
            cat_rows.append((c, _avg(hs), len(v)))
    cat_rows.sort(key=lambda x: -x[1])
    # 勤務形態
    sh = {}
    for j in jobs:
        g = _shift_group(j["shift"])
        if g:
            sh.setdefault(g, []).append(j)
    sh_rows = [(g, _avg([j["hourly"] for j in sh[g] if j.get("hourly")]), _avg([j["monthly"] for j in sh[g] if j.get("monthly")]), len(sh[g]))
               for g in SHIFT_ORDER if g in sh]
    # 時給の分布
    bins = [("1,200円未満", 0, 1200), ("1,200〜1,399円", 1200, 1400), ("1,400〜1,599円", 1400, 1600), ("1,600〜1,799円", 1600, 1800),
            ("1,800〜1,999円", 1800, 2000), ("2,000円以上", 2000, 10 ** 6)]
    hbin = [(lb, sum(1 for h in hs_all if a <= h < b)) for lb, a, b in bins]
    fbins = [("無料", 0, 1), ("2万円以下", 1, 20001), ("2万〜3万円", 20001, 30001), ("3万〜4万円", 30001, 40001), ("4万〜5万円", 40001, 50001), ("5万円をこえる", 50001, 10 ** 7)]
    fbin = [(lb, sum(1 for f in known if a <= f < b)) for lb, a, b in fbins]

    def pct(a, b):
        return "%d%%" % round(a * 100 / b) if b else "-"

    pref_link = lambda p: '<a href="p%02d.html">%s</a>' % (PREFS.index(p) + 1, e(p))
    catl = lambda c: ('<a href="%s">%s</a>' % (cat_file(c), e(c)) if cat_file(c) else e(c))
    top3 = "、".join("%s（%s）" % (p, yen(h)) for p, h, _, _ in pref_rows[:3])
    best_cat = cat_rows[0] if cat_rows else None
    sd = dict((g, (h, m)) for g, h, m, _ in sh_rows)
    summary = [
        "掲載中の工場求人の平均時給は<b>%s</b>（中央値%s）です。" % (yen(_avg(hs_all)), yen(_med(hs_all))),
        "平均時給が高い都道府県は %s です。" % e(top3) if pref_rows else "",
        ("職種別では「%s」が平均%sでいちばん高くなっています。" % (e(best_cat[0]), yen(best_cat[1]))) if best_cat else "",
        ("日勤のみのお仕事（平均%s）にくらべ、3交替のお仕事は平均%sで、時給で%s高くなっています。" % (
            yen(sd["日勤のみ"][0]), yen(sd["3交替"][0]), yen(sd["3交替"][0] - sd["日勤のみ"][0]))) if "日勤のみ" in sd and "3交替" in sd else "",
        "寮費がわかる求人のうち<b>%s</b>が寮費無料。寮費がかかる場合の中央値は月%sです。" % (pct(free_n, len(known)), yen(_med(paid))) if known else "",
    ]
    kpis = ('<div class="kpis"><div><small>掲載中の工場求人</small><b>%s件</b></div><div><small>平均時給</small><b>%s</b></div>'
            '<div><small>平均月収例</small><b>%s</b></div><div><small>寮費無料（寮費がわかる求人中）</small><b>%s</b></div>'
            '<div><small>入社祝い金あり</small><b>%s</b></div><div><small>車通勤OK</small><b>%s</b></div></div>') % (
        "{:,}".format(n_all), yen(_avg(hs_all)), man(_avg(ms_all)), pct(free_n, len(known)), pct(iwai, n_all), pct(car, n_all))
    body = (kpis + '<div class="card"><h2>%sのポイント</h2><ul class="pts">%s</ul></div>' % (month, "".join("<li>%s</li>" % s for s in summary if s))
            + '<div class="card"><h2>都道府県別の平均時給ランキング</h2><p>求人が10件以上ある都道府県だけを並べています。</p>%s</div>' % _bars(
                [("%d. %s" % (i, pref_link(p)), h, "%d件・寮費無料%d件" % (n, fr)) for i, (p, h, n, fr) in enumerate(pref_rows, 1)], yen,
                maxv=pref_rows[0][1] if pref_rows else None)
            + '<div class="card"><h2>職種別の平均時給</h2>%s</div>' % _bars([(catl(c), h, "%d件" % n) for c, h, n in cat_rows], yen)
            + '<div class="card"><h2>勤務形態別の平均時給・月収例</h2>%s<p class="note">時給は基本の時給で、深夜の割増は入っていません。夜勤・交替勤務の月収例は割増を含みます。</p><p><a href="guide-kotai.html">勤務形態ごとのちがいをくわしく見る</a></p></div>' % _bars(
                [(e(g), h, "月収例 %s・%d件" % (man(m), n)) for g, h, m, n in sh_rows], yen)
            + '<div class="card"><h2>時給の分布</h2>%s</div>' % _bars([(e(lb), n, pct(n, len(hs_all))) for lb, n in hbin], lambda v: "%s件" % "{:,}".format(v))
            + '<div class="card"><h2>寮費（月額・自己負担）の分布</h2><p>寮の説明から寮費が読み取れた%s件を集計しています。</p>%s<p><a href="guide-ryohi.html">寮費・光熱費の相場をくわしく見る</a></p></div>' % (
                "{:,}".format(len(known)), _bars([(e(lb), n, pct(n, len(known))) for lb, n in fbin], lambda v: "%s件" % "{:,}".format(v)))
            + '<div class="card"><h2>集計の方法</h2><ul class="pts"><li>対象は京栄センターのサイトに掲載中の求人です（同じ求人の重複や募集人数0の求人は除いています）。</li>'
              '<li>平均時給は、時給が書かれている求人の単純平均を10円単位で丸めています。</li><li>月収例は求人に書かれている例の平均で、残業や深夜の割増を含むことがあります。</li>'
              '<li>寮費は求人ごとの書き方がちがうため、金額が読み取れたものだけを集計しています。幅がある場合は真ん中の金額にしています。</li></ul></div>'
            + note + cite)
    ds_ld = {"@context": "https://schema.org", "@type": "Dataset", "name": "寮付き工場求人データレポート（%s）" % month,
             "description": "京栄センターに掲載中の寮付き・工場求人%d件の平均時給、都道府県別・職種別・勤務形態別の時給、寮費の分布。毎日更新。" % n_all,
             "url": BASE + "data.html", "creator": {"@type": "Organization", "name": "株式会社京栄センター"},
             "dateModified": TODAY.isoformat(), "spatialCoverage": "日本", "license": BASE + "data.html",
             "isAccessibleForFree": True}
    _guide_page("data.html", "寮付き工場求人データレポート（%s版）" % month,
                "全国の工場求人%s件（うち寮付き%s件）から、平均時給・都道府県別ランキング・職種別の時給・寮費の相場をまとめました。" % ("{:,}".format(n_all), "{:,}".format(len(dorm_jobs))),
                body, "寮付き工場求人データレポート%s｜平均時給%s・都道府県別ランキング｜京栄センター" % (month, yen(_avg(hs_all))),
                "寮付き工場求人%s件を集計。平均時給%s、時給が高い都道府県は%s。職種別・勤務形態別の時給、寮費の相場も掲載。毎日更新。" % (
                    "{:,}".format(n_all), yen(_avg(hs_all)), top3), "データレポート", urls, out, ds_ld)

    # ---- 寮費・光熱費の相場 ----
    pf = []
    for p in PREFS:
        v = [f for j, f in fees if j["pref"] == p and f is not None]
        if len(v) >= 10:
            pf.append((p, sum(1 for f in v if f == 0), len(v), _med([f for f in v if f > 0])))
    pf.sort(key=lambda x: -x[1] / x[2])
    body = ('<div class="kpis"><div><small>寮費無料の割合</small><b>%s</b></div><div><small>寮費の中央値（有料のとき）</small><b>%s</b></div>'
            '<div><small>光熱費の中央値</small><b>%s</b></div><div><small>個室・1Kとわかる寮</small><b>%s件</b></div></div>') % (
        pct(free_n, len(known)), yen(_med(paid)), yen(_med(utils)) if utils else "-", "{:,}".format(single))
    body += ('<div class="card"><h2>寮費はいくら？</h2><p>寮費がわかる求人%s件のうち、寮費無料は%s件（%s）。寮費がかかる求人では、月%s前後がいちばん多く、中央値は%sでした。'
             '寮費は給料から天引きされるのが一般的なので、求人を比べるときは「時給」だけでなく「寮費を引いたあとにいくら残るか」で比べるのがおすすめです。</p>%s'
             '<p><a href="tool-tedori.html">寮費を引いた手取りを計算する</a>　<a href="t-ryohi.html">寮費無料のお仕事を見る</a></p></div>') % (
        "{:,}".format(len(known)), "{:,}".format(free_n), pct(free_n, len(known)),
        max(fbin[1:], key=lambda x: x[1])[0] if paid else "-", yen(_med(paid)),
        _bars([(e(lb), n, pct(n, len(known))) for lb, n in fbin], lambda v: "%s件" % "{:,}".format(v)))
    body += ('<div class="card"><h2>都道府県別・寮費無料の割合</h2><p>寮費がわかる求人が10件以上ある都道府県です。</p>%s</div>') % _bars(
        [(pref_link(p), round(fr * 100 / n), "%d件中%d件・有料の中央値%s" % (n, fr, yen(md) if md else "-")) for p, fr, n, md in pf],
        lambda v: "%d%%" % v, maxv=100)
    body += ('<div class="card"><h2>光熱費はどれくらい？</h2><p>寮の光熱費（電気・ガス・水道）は、①毎月決まった金額を天引き、②使った分を払う、の2つのパターンがあります。'
             '金額が書かれている求人%s件では、月%s前後（中央値）でした。寮費無料の求人でも光熱費は自分で払うことが多いので、先に聞いておくと安心です。</p></div>') % (
        "{:,}".format(len(utils)), yen(_med(utils)) if utils else "-")
    body += ('<div class="card"><h2>寮の種類</h2><ul class="pts"><li><b>個室寮（1K・1Rなど）</b>：アパートの1部屋を寮として使うタイプ。家具・家電が付いていることが多く、プライベートが守られます。</li>'
             '<li><b>ワンルームマンション・レオパレスタイプ</b>：ベッド・冷蔵庫・洗濯機などが備え付けで、すぐに生活を始められます。</li>'
             '<li><b>相部屋・ルームシェア</b>：キッチンやお風呂を共用するタイプ。寮費が安めのことがあります。</li></ul>'
             '<p>掲載中の寮付き求人のうち、説明に「個室」「1K」などと書かれているものは%s件ありました。</p></div>') % "{:,}".format(single)
    body += ('<div class="card"><h2>入寮前にチェックしたいこと</h2><ul class="pts"><li>寮費は月いくらか、日割りか（入寮月・退寮月の計算）</li><li>光熱費は定額か、使った分か</li>'
             '<li>布団・家具・家電のレンタル代がかかるか</li><li>駐車場代（車を持っていく場合）</li><li>寮費無料に条件（出勤率など）があるか</li></ul></div>') + note
    _guide_page("guide-ryohi.html", "寮付き求人の寮費・光熱費の相場（%s）" % month,
                "寮付きのお仕事の寮費はいくらくらい？寮費無料はどれくらいある？掲載中の求人データから相場をまとめました。", body,
                "寮費の相場は？寮付き求人%s件のデータ｜寮費無料%s・光熱費も｜京栄センター" % ("{:,}".format(len(known)), pct(free_n, len(known))),
                "寮付き工場求人の寮費の相場を掲載中の求人から集計。寮費無料は%s、有料の中央値は月%s。都道府県別の寮費無料の割合、光熱費、寮の種類も解説。" % (
                    pct(free_n, len(known)), yen(_med(paid))), "寮費・光熱費の相場", urls, out)

    # ---- 勤務形態のちがい ----
    expl = {"日勤のみ": "朝から夕方までの固定。生活リズムを整えやすく、はじめての方にも人気です。",
            "2交替・交替制": "日勤と夜勤を1週間などの周期で入れ替わります。夜勤の週は深夜割増がつくぶん、月収が上がります。",
            "3交替": "朝・昼・夜の3つの時間帯を入れ替わります。24時間動く工場に多く、深夜割増や交替手当で月収が高くなりやすい働き方です。",
            "夜勤専属": "夜の時間帯に固定。深夜割増が毎日つき、生活リズムも一定にできます。"}
    links = {"日勤のみ": "t-nikkin.html", "2交替・交替制": "t-2kotai.html", "3交替": "t-3kotai.html", "夜勤専属": "t-yakin.html"}
    cards = "".join('<div class="card"><h2>%s</h2><p>%s</p><dl><dt>平均時給</dt><dd>%s</dd><dt>平均月収例</dt><dd>%s</dd><dt>掲載中</dt><dd>%s件</dd></dl>'
                    '<p><a href="%s">%sのお仕事を見る</a></p></div>' % (e(g), e(expl[g]), yen(h), man(m), "{:,}".format(n), links[g], e(g))
                    for g, h, m, n in sh_rows)
    hn = sd.get("日勤のみ", (0, 0))[0]
    ex_h = hn or _avg(hs_all)
    body = ('<div class="card"><h2>勤務形態ごとの平均時給・月収例</h2>%s<p class="note">時給は基本の時給で、深夜の割増（25%%以上）は入っていません。月収例は求人に書かれている例の平均で、割増を含みます。</p></div>' % _bars(
        [(e(g), h, "月収例 %s・%d件" % (man(m), n)) for g, h, m, n in sh_rows], yen)
        + '<div class="card"><h2>夜勤があると、なぜ給料が上がる？</h2><p>法律で、夜10時から朝5時までの「深夜」に働いた時間は、時給が25%%以上上乗せされます。'
          'たとえば時給%sの場合、深夜の時間は%s以上になります。1日7時間の深夜勤務を月10日すると、それだけで約%s多くなる計算です。'
          'さらに交替手当や夜勤手当がつく職場もあります。</p><p><a href="tool-tedori.html">夜勤の時間を入れて手取りを計算する</a></p></div>' % (
              yen(ex_h), yen(int(ex_h * 1.25)), yen(int(ex_h * 0.25) * 70))
        + cards
        + '<div class="card"><h2>どれを選べばいい？</h2><ul class="pts"><li><b>しっかり貯めたい</b>：3交替・夜勤専属は月収が高め。寮費無料と組み合わせると、貯金のペースが上がります。</li>'
          '<li><b>生活リズムを大事にしたい</b>：日勤のみ。はじめての工場のお仕事にも向いています。</li>'
          '<li><b>まずは慣れてから稼ぎたい</b>：2交替は日勤の週もあるので、夜勤に少しずつ慣れられます。</li></ul></div>' + note)
    _guide_page("guide-kotai.html", "日勤・2交替・3交替・夜勤の給料のちがい（%s）" % month,
                "工場のお仕事は勤務形態で給料が大きく変わります。掲載中の求人データから、勤務形態ごとの平均時給と月収例を比べました。", body,
                "日勤と交替勤務・夜勤の給料のちがい｜工場求人データで比較｜京栄センター",
                "工場の日勤・2交替・3交替・夜勤専属の平均時給と月収例を、掲載中の寮付き求人%s件から比較。深夜割増のしくみと選び方も解説。" % "{:,}".format(n_all),
                "勤務形態の給料のちがい", urls, out)

    # ---- 手取り計算 ----
    d_h = _med(hs_all) or 1500
    d_fee = _med(paid) or 40000
    d_ut = _med(utils) or 15000
    calc = ('<div class="card calc"><h2>条件を入れてください</h2><form id="tc" onsubmit="return false">'
            '<label>時給（円）<input type="number" name="h" value="%d" min="900" max="5000" step="10" inputmode="numeric"></label>'
            '<label>1日の勤務時間（休憩をのぞく）<input type="number" name="hr" value="8" min="1" max="12" step="0.5"></label>'
            '<label>月の出勤日数<input type="number" name="d" value="20" min="1" max="31"></label>'
            '<label>月の残業時間<input type="number" name="ot" value="20" min="0" max="100"></label>'
            '<label>月の深夜時間（22時〜5時に働く時間）<input type="number" name="nt" value="0" min="0" max="250"><small>夜勤のときは「1回の深夜時間×回数」。例：7時間×10回＝70</small></label>'
            '<label>寮費（月）<input type="number" name="fee" value="%d" min="0" max="150000" step="1000"><small>寮費無料なら0</small></label>'
            '<label>光熱費など（月）<input type="number" name="ut" value="%d" min="0" max="50000" step="1000"></label>'
            '<label>年齢<select name="age"><option value="0">40歳未満</option><option value="1">40〜64歳</option></select></label>'
            '<label>住民税<select name="rt"><option value="0">かからない（前の年の収入が少ないなど）</option><option value="1">かかる</option></select></label>'
            '</form></div>'
            '<div class="card cres" id="tr" aria-live="polite"></div>'
            '<div class="card"><h2>計算のしかた</h2><ul class="pts"><li>残業は25%%、深夜（22時〜5時）は25%%の割増で計算しています。</li>'
            '<li>社会保険料（健康保険・厚生年金・雇用保険）は総支給の約%s（40歳以上は介護保険を足して約%s）で計算しています。</li>'
            '<li>所得税は月の給与から社会保険料を引いた額をもとにした概算です。住民税は「かかる」を選んだときだけ、目安として課税対象の約10%%を引いています。</li>'
            '<li>交通費・各種手当・祝い金は入っていません。実際の金額は勤務先の規定によって変わります。</li></ul></div>') % (d_h, d_fee, d_ut, "14.8%", "15.6%")
    js = r"""<script>(function(){var f=document.getElementById("tc"),R=document.getElementById("tr");
var q=new URLSearchParams(location.search);["h","hr","d","ot","nt","fee","ut"].forEach(function(k){if(q.get(k))f.elements[k].value=q.get(k)});
function y(n){return Math.round(n).toLocaleString()+"円"}
function tax(x){var t=x-88000;if(t<=0)return 0;var r=t<=162500?0.05105:t<=275000?0.1021:t<=579167?0.2042:0.23483,d=t<=162500?0:t<=275000?8296:t<=579167?36374:54646;return Math.max(0,t*r-d)}
function run(){var v=function(k){return parseFloat(f.elements[k].value)||0},h=v("h"),hr=v("hr"),d=v("d"),ot=v("ot"),nt=v("nt"),fee=v("fee"),ut=v("ut");
var base=h*hr*d,otp=h*1.25*ot,np=h*0.25*nt,gross=base+otp+np,si=gross*(f.elements.age.value==="1"?0.156:0.148),it=tax(gross-si),rt=f.elements.rt.value==="1"?Math.max(0,(gross-si-88000)*0.1):0,net=gross-si-it-rt,left=net-fee-ut;
R.innerHTML='<h2>計算結果（月の目安）</h2><div class="big"><small>寮費・光熱費を引いて手元に残るお金</small><b>'+y(left)+'</b><small>年間で約'+Math.round(left*12/10000).toLocaleString()+'万円</small></div>'+
'<table class="dtable"><tr><th>基本給（時給×時間×日数）</th><td class="n">'+y(base)+'</td></tr><tr><th>残業代</th><td class="n">'+y(otp)+'</td></tr><tr><th>深夜の割増</th><td class="n">'+y(np)+'</td></tr><tr><th><b>総支給</b></th><td class="n"><b>'+y(gross)+'</b></td></tr>'+
'<tr><th>社会保険料</th><td class="n">−'+y(si)+'</td></tr><tr><th>所得税</th><td class="n">−'+y(it)+'</td></tr><tr><th>住民税</th><td class="n">−'+y(rt)+'</td></tr><tr><th><b>手取り</b></th><td class="n"><b>'+y(net)+'</b></td></tr>'+
'<tr><th>寮費</th><td class="n">−'+y(fee)+'</td></tr><tr><th>光熱費など</th><td class="n">−'+y(ut)+'</td></tr></table>'+
'<p><a href="search.html">この条件に近いお仕事をさがす</a>　<a href="t-ryohi.html">寮費無料のお仕事を見る</a></p>'}
f.addEventListener("input",run);f.addEventListener("change",run);run()})()</script>"""
    faq = [("寮費は給料から引かれますか？", "多くの求人では寮費や光熱費は給料から天引きされます。手取りから寮費を引いた金額が、実際に自由に使えるお金の目安です。"),
           ("夜勤があると手取りはどれくらい増えますか？", "深夜（22時〜5時）の時間は時給が25%%以上上乗せされます。時給%sで深夜を月70時間働くと、割増だけで約%s増えます。" % (yen(d_h), yen(int(d_h * 0.25) * 70))),
           ("住民税はかかりますか？", "住民税は前の年の収入をもとに決まります。前の年の収入が少なかった場合は、働き始めた年はかからないこともあります。")]
    faq_ld = {"@context": "https://schema.org", "@type": "FAQPage",
              "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}
    body = calc + '<div class="card"><h2>よくある質問</h2>%s</div>' % "".join("<details><summary>%s</summary><p>%s</p></details>" % (e(q), e(a)) for q, a in faq) + js
    _guide_page("tool-tedori.html", "寮付き求人の手取り計算",
                "時給・残業・夜勤の時間と寮費を入れるだけで、社会保険料や税金、寮費を引いたあとに手元に残るお金の目安がわかります。"
                "初期値は掲載中の求人の中央値（時給%s・寮費%s）です。" % (yen(d_h), yen(d_fee)), body,
                "寮付き求人の手取り計算｜時給・夜勤・寮費から手元に残るお金がわかる｜京栄センター",
                "時給・勤務時間・残業・深夜時間・寮費を入れるだけで、寮付きのお仕事で手元に残るお金を計算。社会保険料・所得税・寮費・光熱費を引いた月の目安がわかります。",
                "手取り計算", urls, out, faq_ld)

    # ---- 入寮から初給料までのお金 ----
    calc = ('<div class="card calc"><h2>条件を入れてください</h2><form id="sc" onsubmit="return false">'
            '<label>入寮する日<input type="date" name="in"></label>'
            '<label>給料の締め日<select name="sh"><option value="31">月末</option><option value="15">15日</option><option value="20">20日</option><option value="10">10日</option><option value="25">25日</option></select></label>'
            '<label>給料の支払日<select name="pm"><option value="1">翌月</option><option value="0">当月</option></select><input type="number" name="pd" value="25" min="1" max="31"><small>例：翌月25日払い</small></label>'
            '<label>1日の食費<input type="number" name="food" value="1200" min="0" max="5000" step="100"></label>'
            '<label>はじめにそろえる日用品・作業用品<input type="number" name="first" value="10000" min="0" max="100000" step="1000"><small>シャンプー・タオル・食器・作業靴など</small></label>'
            '<label>その他（携帯代・たばこ・交通費など）<input type="number" name="etc" value="5000" min="0" max="100000" step="1000"></label>'
            '</form></div><div class="card cres" id="sr" aria-live="polite"></div>'
            '<div class="card"><h2>手持ちが足りないときは</h2><ul class="pts"><li><b>日払い・前払い</b>：働いた分の一部を給料日前に受け取れる制度がある職場があります。</li>'
            '<li><b>赴任の交通費・荷物の送料</b>：京栄センターでは会社負担です。</li><li><b>携帯が止まっている</b>：手続きのサポートもしています。</li></ul>'
            '<p>お金のことも含めて、まずはご相談ください。</p></div>')
    js = r"""<script>(function(){var f=document.getElementById("sc"),R=document.getElementById("sr"),t=new Date();t.setDate(t.getDate()+7);
f.elements["in"].value=t.toISOString().slice(0,10);
function y(n){return Math.round(n).toLocaleString()+"円"}
function last(yy,mm){return new Date(yy,mm+1,0).getDate()}
function run(){var s=f.elements["in"].value;if(!s)return;var a=new Date(s+"T00:00:00"),sh=+f.elements.sh.value,pm=+f.elements.pm.value,pd=+f.elements.pd.value||25,food=+f.elements.food.value||0,first=+f.elements.first.value||0,etc=+f.elements.etc.value||0;
var cy=a.getFullYear(),cm=a.getMonth(),cd=Math.min(sh,last(cy,cm));if(a.getDate()>cd){cm++;if(cm>11){cm=0;cy++}cd=Math.min(sh,last(cy,cm))}
var py=cy,pmn=cm+pm;if(pmn>11){pmn-=12;py++}var pay=new Date(py,pmn,Math.min(pd,last(py,pmn)));if(pay<=new Date(cy,cm,cd))pay=new Date(py,pmn+1,Math.min(pd,last(py,pmn+1)));
var days=Math.round((pay-a)/864e5),cut=new Date(cy,cm,cd),wd=Math.max(0,Math.round((cut-a)/864e5)+1),total=days*food+first+etc*Math.ceil(days/30);
var nx=new Date(pay.getFullYear(),pay.getMonth()+1,Math.min(pd,last(pay.getFullYear(),pay.getMonth()+1)));var fmt=function(d){return (d.getMonth()+1)+"月"+d.getDate()+"日"};
R.innerHTML='<h2>計算結果</h2><div class="big"><small>はじめての給料日までに必要なお金の目安</small><b>'+y(total)+'</b><small>初めての給料日は <b>'+fmt(pay)+'</b>（入寮から'+days+'日後）</small></div>'+
'<table class="dtable"><tr><th>食費（'+days+'日分）</th><td class="n">'+y(days*food)+'</td></tr><tr><th>日用品・作業用品</th><td class="n">'+y(first)+'</td></tr><tr><th>その他</th><td class="n">'+y(etc*Math.ceil(days/30))+'</td></tr></table>'+
'<p class="note">はじめての給料は、入寮日から'+fmt(cut)+'（締め日）までの約'+wd+'日分です。満額の給料は、その次の給料日（'+fmt(nx)+'）からになります。</p>'+(wd<15?'<p class="note"><b>最初の給料は'+wd+'日分と少なめです。</b>次の給料日（'+fmt(nx)+'）までの生活費もあわせて準備するか、日払い・前払いができるお仕事を選ぶと安心です。</p>':'')}
f.addEventListener("input",run);f.addEventListener("change",run);run()})()</script>"""
    _guide_page("tool-shoki.html", "入寮から初めての給料日までのお金を計算",
                "寮付きのお仕事は、入寮してから最初の給料日までの生活費が必要です。入寮日と給料の締め日・支払日を入れると、必要なお金の目安と初めての給料日がわかります。",
                calc + js, "入寮から初給料までにいくら必要？生活費の計算｜寮付き求人｜京栄センター",
                "寮付きのお仕事で、入寮から初めての給料日までに必要な生活費を計算。締め日・支払日から初給料の日もわかります。日払い・前払いの相談も。",
                "初給料までのお金", urls, out)

    # ---- お役立ち一覧 ----
    body = '<div class="glist">%s</div>' % "".join('<a href="%s"><b>%s</b><span>%s</span></a>' % (fn, e(t), e(s)) for fn, t, s in GUIDES)
    _guide_page("guide.html", "お役立ち・データ", "寮付きのお仕事を選ぶときに役立つ、求人データと計算ツールです。", body,
                "寮付きのお仕事のお役立ち・データ｜京栄センター", "寮付き工場求人のデータレポート、手取り計算、寮費の相場など、お仕事選びに役立つページの一覧です。",
                "お役立ち・データ", urls, out)


def guides_section(prefix=""):
    return ('<section class="sec" id="guide"><h2>お役立ち・データ</h2><div class="glist">%s</div></section>'
            % "".join('<a href="%s%s"><b>%s</b><span>%s</span></a>' % (prefix, fn, e(t), e(s)) for fn, t, s in GUIDES))



def pref_guide(p, items_, nat_avg, job_href):
    """都道府県ページ用：その県だけの数字で書いた解説・時給上位・よくある質問"""
    hs = [j["hourly"] for j in items_ if j.get("hourly")]
    avg = _avg(hs)
    sh = {}
    for j in items_:
        g = _shift_group(j["shift"])
        if g:
            sh.setdefault(g, []).append(j)
    fees = [f for f in (dorm_fee(j) for j in items_) if f is not None]
    paid = [f for f in fees if f > 0]
    free = sum(1 for f in fees if f == 0)
    single = sum(1 for j in items_ if not j.get("nodorm") and re.search(r"個室|1K|1R|1DK|ワンルーム|レオパレス", unicodedata.normalize("NFKC", j.get("dorm") or "")))
    mik = [j for j in items_ if "未経験OK" in j["tags"]]
    nik = sh.get("日勤のみ", [])
    paras = []
    if hs and nat_avg:
        d = avg - nat_avg
        paras.append("%sの工場・製造の求人の平均時給は%sで、全国平均（%s）より%s。" % (
            p, yen(avg), yen(nat_avg), ("%s高くなっています" % yen(d)) if d > 0 else ("%s低めです" % yen(-d)) if d < 0 else "同じくらいです"))
    if sh:
        parts = ["%s%d件" % (g, len(sh[g])) for g in SHIFT_ORDER if g in sh]
        paras.append("勤務形態は%sです。" % "、".join(parts))
        if "日勤のみ" in sh and ("2交替・交替制" in sh or "3交替" in sh):
            g2 = "3交替" if "3交替" in sh and len(sh["3交替"]) >= 3 else "2交替・交替制"
            a1, a2 = _avg([j["hourly"] for j in sh["日勤のみ"] if j.get("hourly")]), _avg([j["hourly"] for j in sh[g2] if j.get("hourly")])
            if a1 and a2:
                paras.append("時給の平均は日勤のみが%s、%sが%sでした（深夜の割増は含みません）。" % (yen(a1), g2, yen(a2)))
    if fees:
        t = "寮費がわかる求人%d件のうち、寮費無料は%d件" % (len(fees), free)
        if paid:
            t += "。寮費がかかる求人の中央値は月%s" % yen(_med(paid))
        paras.append(t + "です。")
    if single:
        paras.append("寮の説明に「個室」「1K」などとある求人は%d件あります。" % single)
    top = sorted([j for j in items_ if j.get("hourly")], key=lambda j: -j["hourly"])[:5]
    toph = "".join('<li><a href="%s">%s</a>（%s%s・時給%s）</li>' % (job_href(j), e(title_of(j)), e(j["pref"]), e(j["city"]), yen(j["hourly"])) for j in top)
    faq = []
    if top:
        faq.append(("%sの工場求人で時給が高いのは？" % p, "いま掲載中でいちばん時給が高いのは%s%sの%sで、時給%sです。時給が1,500円以上の求人は%d件あります。" % (
            top[0]["pref"], top[0]["city"], title_of(top[0]), yen(top[0]["hourly"]), sum(1 for h in hs if h >= 1500))))
    faq.append(("%sで寮費無料の工場求人はありますか？" % p, ("あります。寮費無料の求人は%d件です。" % free) if free else "いまは寮費無料の求人はありませんが、寮付きの求人は%d件あります。" % sum(1 for j in items_ if not j.get("nodorm"))))
    ans = "、".join(x for x in (("「未経験OK」と書かれた求人は%d件" % len(mik)) if mik else "", ("日勤のみの求人は%d件" % len(nik)) if nik else "") if x)
    faq.append(("%sで未経験OK・日勤のみの求人は？" % p, (ans + "あります。" if ans else "いまは少なめです。") +
                "工場のお仕事の多くは、はじめての方でも研修を受けてから始められます。条件に合うお仕事は担当者が一緒に探します。"))
    ld = {"@context": "https://schema.org", "@type": "FAQPage",
          "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}
    html = ('<div class="card"><h2>%sで工場のお仕事を探す前に</h2>%s%s<p><a href="data.html">全国のデータレポートを見る</a>　<a href="tool-tedori.html">手取りを計算する</a></p></div>'
            '<div class="card"><h2>よくある質問（%s）</h2>%s</div>') % (
        e(p), "".join("<p>%s</p>" % e(x) for x in paras),
        ('<h3>時給が高いお仕事</h3><ol class="pts">%s</ol>' % toph) if toph else "",
        e(p), "".join("<details><summary>%s</summary><p>%s</p></details>" % (e(q), e(a)) for q, a in faq))
    return html, ld


def render(jobs, out):
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(os.path.join(out, "job"))
    posted = {}
    try:  # 前回までの掲載開始日を引き継ぐ
        with urllib.request.urlopen(BASE + "posted.json", timeout=20) as r:
            posted = json.loads(r.read().decode("utf-8"))
    except Exception:
        posted = {}
    newposted = {}
    jobs = [j for j in jobs if not j.get("hide")]
    jobs.sort(key=lambda j: -(j["monthly"] or (j["hourly"] or 0) * 168))
    by = {}
    for j in jobs:
        by.setdefault(j["pref"], []).append(j)
    bycity = {}
    for j in jobs:
        bycity.setdefault((j["pref"], city_group(j["city"])), []).append(j)
    CITY_FILE.clear()
    bypc = {}
    for j in jobs:
        if j["cat"] in CAT_ORDER:
            bypc.setdefault((j["pref"], j["cat"]), []).append(j)
    PC_FILE = {k: "q%02d-%02d.html" % (PREFS.index(k[0]) + 1, CAT_ORDER.index(k[1]) + 1) for k, v in bypc.items() if len(v) >= 5}
    PC_N[0] = len(PC_FILE)
    for k, v in bycity.items():
        if len(v) >= 3:
            CITY_FILE[k] = city_file(*k)
    for j in jobs:
        d = posted.get(j["id"]) or TODAY.isoformat()
        newposted[j["id"]] = d
        related = [r for r in by[j["pref"]] if r["cat"] == j["cat"] and r["id"] != j["id"]][:4]
        if len(related) < 4:
            related += [r for r in by[j["pref"]] if r["id"] != j["id"] and r not in related][:4 - len(related)]
        with open(os.path.join(out, "job", j["id"] + ".html"), "w", encoding="utf-8") as f:
            f.write(job_page(j, d, related))
    urls = [BASE]

    def list_page(fname, h1, lead, items_, crumb_name, title, desc, photo=None, extra="", after="", ld2=None):
        cr_html, cr_ld = crumbs(crumb_name if isinstance(crumb_name, list) else [(crumb_name, None)])
        nd_n = sum(1 for j in items_ if not j.get("nodorm"))
        if not photo:
            top = max(set(j["cat"] for j in items_), key=lambda c: sum(1 for j in items_ if j["cat"] == c))
            photo = cat_pid(top)
        body = cr_html + ('<div class="lhead"><img src="%s" alt="" width="1040" height="300"><div class="in"><h1>%s</h1><p>%s</p><b>%d件（うち寮付き%d件）</b></div></div>%s'
                          '<p class="note">給与の高い順に並んでいます。条件をしぼりたいときは<a href="search.html">求人をさがす</a>から。</p>'
                          '<div class="jobs">%s</div>%s'
                          '<div class="bigcta"><h2>気になるお仕事が見つかったら</h2><p>履歴書なし・6つの質問に答えるだけ。担当者がLINEまたはお電話でご案内します。ご紹介は無料です。</p>'
                          '<a class="apply" href="%s">LINEで無料相談する</a><a class="tel" href="tel:%s">%s<small>%s（通話無料）</small></a></div>'
                          '%s<p><a href="./">トップへもどる</a>　<a href="./#kodawari">ほかの条件で探す</a></p>') % (
            e(img(photo, 1040, 300)), e(h1), e(lead), len(items_), nd_n, extra, "".join(item(j) for j in items_), after,
            e(OUBO + "?from=" + fname[:-5]), TEL.replace("-", ""), TEL, TEL_HOURS, lp_banner())
        with open(os.path.join(out, fname), "w", encoding="utf-8") as f:
            f.write(page(title, desc, BASE + fname, body, [cr_ld] + ([ld2] if ld2 else [])))
        urls.append(BASE + fname)

    def city_tiles(p, skip=None):
        cs = sorted([(c, v) for (pp, c), v in bycity.items() if pp == p and (pp, c) in CITY_FILE and c != skip], key=lambda x: -len(x[1]))
        return "".join('<a href="%s">%s<small>%d件</small></a>' % (CITY_FILE[(p, c)], e(city_label(c)), len(v)) for c, v in cs)

    nat_avg = _avg([j["hourly"] for j in jobs if j.get("hourly")])
    for p in PREFS:
        if p not in by:
            continue
        pc = "p%02d.html" % (PREFS.index(p) + 1)
        n = len(by[p])
        free = sum(1 for j in by[p] if "寮費無料" in j["tags"])
        tiles = city_tiles(p)
        ctiles = "".join('<a href="%s">%s<small>%d件</small></a>' % (PC_FILE[(p, c)], e(c.replace("スタッフ", "")), len(bypc[(p, c)]))
                         for c in sorted(CAT_ORDER, key=lambda c: -len(bypc.get((p, c), []))) if (p, c) in PC_FILE)
        extra = area_data(p, by[p]) + ('<div class="card"><h2>%sの市区町村から探す</h2><div class="tiles sm">%s</div></div>' % (e(p), tiles) if tiles else "") + \
            ('<div class="card"><h2>%sの職種から探す</h2><div class="tiles sm">%s</div></div>' % (e(p), ctiles) if ctiles else "")
        pg_html, pg_ld = pref_guide(p, by[p], nat_avg, lambda j: "job/%s.html" % j["id"])
        ps = p[:-1] if p[-1] in "県府" else p
        list_page(pc, "%sの工場・製造業の求人（寮付き）" % p, "%sで募集中の工場・製造のお仕事です。寮付き・住み込みのお仕事を中心に掲載しています。" % p, by[p], p,
                  "%sの工場・製造業の求人%d件｜寮付き%s｜京栄センター" % (p, n, "・寮費無料%d件" % free if free else ""),
                  "%sの工場・製造の求人%d件（寮付き・住み込み中心）。%s%s 工場求人を時給・職種・市区町村で探せます。ご紹介は無料です。" % (
                      p, n, "寮費無料のお仕事%d件。" % free if free else "", ps), extra=extra, after=pg_html, ld2=pg_ld)
    for (p, c), fname in CITY_FILE.items():
        v = bycity[(p, c)]
        pc = "p%02d.html" % (PREFS.index(p) + 1)
        lb = city_label(c)
        hs = [j["hourly"] for j in v if j.get("hourly")]
        others = city_tiles(p, c)
        after = ('<div class="card"><h2>%sのほかの市区町村</h2><div class="tiles sm">%s</div><p><a href="%s">%sの求人をすべて見る（%d件）</a></p></div>'
                                    % (e(p), others, pc, e(p), len(by[p])) if others else "")
        list_page(fname, "%s（%s）の工場・製造の求人（寮付き）" % (lb, p), "%s%sで募集中の寮付き・住み込みの工場、倉庫のお仕事です。" % (p, lb), v,
                  [(p, pc), (lb, None)],
                  "%s（%s）の工場・製造の求人｜%d件%s｜寮付き｜京栄センター" % (lb, p, len(v), "・時給%sまで" % yen(max(hs)) if hs else ""),
                  "%s%sの寮付き・住み込みの工場求人%d件。%sご紹介は無料、履歴書なしで相談できます。" % (
                      p, lb, len(v), "時給%s〜%s。" % (yen(min(hs)), yen(max(hs))) if hs else ""), extra=area_data(lb, v), after=after)
    for (p, c), fname in PC_FILE.items():
        v = bypc[(p, c)]
        pc = "p%02d.html" % (PREFS.index(p) + 1)
        lb = c.replace("スタッフ", "")
        hs = [j["hourly"] for j in v if j.get("hourly")]
        others = "".join('<a href="%s">%s<small>%d件</small></a>' % (f2, e(c2.replace("スタッフ", "")), len(bypc[(p2, c2)]))
                         for (p2, c2), f2 in PC_FILE.items() if p2 == p and c2 != c)
        after = '<div class="card"><h2>%sのほかの職種</h2><div class="tiles sm">%s</div><p><a href="%s">%sの求人をすべて見る（%d件）</a>　<a href="%s">全国の%sの求人</a></p></div>' % (
            e(p), others, pc, e(p), len(by[p]), cat_file(c), e(lb))
        list_page(fname, "%sの%sの求人（寮付き）" % (p, lb), "%sで募集中の%sのお仕事です。%s" % (p, lb, CAT_INFO.get(c, "")), v,
                  [(p, pc), (lb, None)],
                  "%sの%sの求人｜%d件・寮付き%s｜京栄センター" % (p, lb, len(v), "・時給%sまで" % yen(max(hs)) if hs else ""),
                  "%sの%sの求人%d件。寮付き・住み込みのお仕事を中心に掲載。%sご紹介は無料です。" % (
                      p, lb, len(v), "時給%s〜%s。" % (yen(min(hs)), yen(max(hs))) if hs else ""),
                  photo=cat_pid(c), extra=area_data("%sの%s" % (p, lb), v, p), after=after)
    bycat = {}
    for j in jobs:
        bycat.setdefault(j["cat"], []).append(j)
    cat_links = []
    for cat in CAT_ORDER:
        if cat not in bycat:
            continue
        cf = cat_file(cat)
        pt = "".join('<a href="%s">%s<small>%d件</small></a>' % (PC_FILE[(p, cat)], e(p), len(bypc[(p, cat)])) for p in PREFS if (p, cat) in PC_FILE)
        list_page(cf, "%sのお仕事" % cat.replace("スタッフ", ""), CAT_INFO[cat], bycat[cat], cat,
                  "%sの求人（%d件）寮付きあり｜京栄センター" % (cat, len(bycat[cat])),
                  "%sの求人%d件。寮付きのお仕事を中心に全国から掲載。ご紹介は無料です。" % (cat, len(bycat[cat])), cat_pid(cat),
                  extra=('<div class="card"><h2>都道府県から探す</h2><div class="tiles sm">%s</div></div>' % pt) if pt else "")
        cat_links.append('<a href="%s"><img src="%s" alt="" loading="lazy" width="108" height="108"><span>%s<small>%d件</small></span></a>' % (
            cf, e(cat_img(cat, 108, 108)), e(cat.replace("スタッフ", "")), len(bycat[cat])))
    feat_links = []
    counts = {}
    for fname, label, lead, fn in FEATURES:
        hit = [j for j in jobs if fn(j)]
        if len(hit) < 3:
            continue
        fb = [x for x in FEAT_BANNERS if x[0] == fname]
        list_page(fname, "%sのお仕事" % label, lead + "。", hit, label,
                  "%sの工場求人（%d件）｜京栄センター" % (label, len(hit)),
                  "%sの工場・製造のお仕事%d件。寮付きを中心に全国から掲載。ご紹介は無料です。" % (label, len(hit)), fb[0][3] if fb else None)
        feat_links.append('<a href="%s">%s<small>%d件</small></a>' % (fname, e(label), len(hit)))
        counts[fname] = len(hit)
    pay_links = []
    for fname, label, fn in PAYS:
        hit = [j for j in jobs if fn(j)]
        if len(hit) < 3:
            continue
        list_page(fname, "%sのお仕事" % label, "%sの工場・製造のお仕事です。" % label, hit, label,
                  "%sの工場求人（%d件）｜京栄センター" % (label, len(hit)),
                  "%sの工場・製造のお仕事%d件。寮付きを中心に全国から掲載。ご紹介は無料です。" % (label, len(hit)))
        pay_links.append('<a href="%s">%s<small>%d件</small></a>' % (fname, e(label), len(hit)))
        counts[fname] = len(hit)

    # 検索用の軽い一覧（search.html とトップの検索ボックスが読む）
    fkeys = [f[0][:-5] for f in FEATURES]
    idx = []
    for j in jobs:
        fl = [f[0][:-5] for f in FEATURES if f[3](j)] + [k[0][:-5] for k in PAYS if k[2](j)]
        idx.append([j["id"], PREFS.index(j["pref"]), j["city"], CAT_ORDER.index(j["cat"]) if j["cat"] in CAT_ORDER else len(CAT_ORDER) - 1,
                    j["shift"], j["hourly"] or 0, j["monthly"] or 0, " ".join(fl), 0 if j.get("nodorm") else 1,
                    (j.get("emp") or "").split("（")[0]])
    with open(os.path.join(out, "jobs-index.json"), "w", encoding="utf-8") as f:
        json.dump({"prefs": PREFS, "cats": CAT_ORDER, "imgs": [CAT_IMG.get(c, CAT_IMG["製造スタッフ"]) for c in CAT_ORDER],
                   "oubo": OUBO, "jobs": idx}, f, ensure_ascii=False, separators=(",", ":"))

    pref_opts = "".join('<option value="%d">%s（%d）</option>' % (PREFS.index(p), e(p), len(by[p])) for p in PREFS if p in by)
    cat_opts = "".join('<option value="%d">%s（%d）</option>' % (CAT_ORDER.index(c), e(c.replace("スタッフ", "")), len(bycat[c])) for c in CAT_ORDER if c in bycat)
    feat_opts = "".join('<option value="%s">%s</option>' % (f[0][:-5], e(f[1])) for f in FEATURES if counts.get(f[0]))
    pay_opts = "".join('<option value="%s">%s</option>' % (k[0][:-5], e(k[1])) for k in PAYS if counts.get(k[0]))
    search_box = ('<form class="search" action="%ssearch.html" method="get" id="sbox"><div class="t">お仕事をさがす<span>該当 <b id="scount">%s</b> 件</span></div><div class="g">'
                  '<div><label>勤務地</label><select name="pref"><option value="">すべて</option>%s</select></div>'
                  '<div><label>職種</label><select name="cat"><option value="">すべて</option>%s</select></div>'
                  '<div><label>こだわり</label><select name="f"><option value="">指定なし</option>%s</select></div>'
                  '<div><label>給与</label><select name="pay"><option value="">指定なし</option>%s</select></div>'
                  '</div><button type="submit">この条件でさがす</button></form>')
    sb_script = ('<script>(function(){var f=document.getElementById("sbox");if(!f)return;var D=null;'
                 'function c(){if(!D)return;var v=new FormData(f),p=v.get("pref"),k=v.get("cat"),t=v.get("f"),y=v.get("pay"),n=0;'
                 'D.jobs.forEach(function(j){var fl=" "+j[7]+" ";if(p!==""&&String(j[1])!==p)return;if(k!==""&&String(j[3])!==k)return;'
                 'if(t&&fl.indexOf(" "+t+" ")<0)return;if(y&&fl.indexOf(" "+y+" ")<0)return;n++});'
                 'document.getElementById("scount").textContent=n.toLocaleString()}'
                 'f.addEventListener("change",function(){if(D)c();else fetch(f.action.replace("search.html","jobs-index.json")).then(function(r){return r.json()}).then(function(d){D=d;c()})})})()</script>')

    # トップページ
    hero_src = fetch_hero(out)
    n_all, n_dorm = len(jobs), sum(1 for j in jobs if not j.get("nodorm"))
    n_free = sum(1 for j in jobs if "寮費無料" in j["tags"])
    regions = ""
    for rname, plist in REGIONS:
        links = "".join('<a href="p%02d.html">%s<small>%d件</small></a>' % (PREFS.index(p) + 1, e(p if p == "北海道" else p[:-1]), len(by[p]))
                        for p in plist if p in by)
        if links:
            regions += '<div class="region"><b>%s</b><div class="tiles sm">%s</div></div>' % (e(rname), links)
    top_oubo = e(OUBO + "?from=top")
    faq_html = "".join("<details><summary>%s</summary><p>%s</p></details>" % (e(q), e(a)) for q, a in FAQ)
    feat_html = "".join('<a href="%s"><img src="%s" alt="" loading="lazy" width="480" height="300"><i>%s</i><span>%s<small>%s%s</small></span></a>' % (
        fn, e(img(ph, 480, 300)), e(lab), e(t1), e(t2), "・%d件" % counts[fn] if counts.get(fn) else "")
        for fn, t1, t2, ph, lab in FEAT_BANNERS if counts.get(fn))
    chips = "".join('<a href="%s">%s<small>%d</small></a>' % (fn, e(lb), counts[fn]) for fn, lb, *_ in FEATURES + [(k[0], k[1]) for k in PAYS] if counts.get(fn))
    rank = "".join('<a href="job/%s.html"><img src="%s" alt="" loading="lazy" width="168" height="120"><div class="x"><b>%s</b>%s%s　<span>%s</span></div></a>' % (
        j["id"], e(cat_img(j["cat"], 168, 120, j["id"])), e(title_of(j)), e(j["pref"]), e(j["city"]), e(pay_line(j))) for j in jobs[:5])
    newest, seen_c = [], set()
    for j in sorted(jobs, key=lambda j: (newposted[j["id"]], j["monthly"] or 0), reverse=True):
        if j["cat"] not in seen_c:
            newest.append(j); seen_c.add(j["cat"])
        if len(newest) == 6:
            break
    body = (
        '<section class="mv"><picture><source media="(min-width:761px)" srcset="mv-pc.jpg"><img src="%s" alt="空を見上げる女性（イメージ・AI画像）" width="1080" height="1920" fetchpriority="high"></picture>'
        '<p class="hand"><span>身ひとつで、</span><span class="l2">新しい毎日へ。</span></p>'
        '<div class="scroll"><i></i>Scroll</div></section>'
        '<div class="ctabar"><a class="r" href="__MV_OUBO__">LINEで無料相談</a><a class="w" href="search.html">お仕事をさがす</a></div>'
        '<section class="intro"><span class="kicker">寮費無料のお仕事 %s件</span>'
        '<h1>寮付きで、<em>すぐ働ける。</em><br>工場のお仕事探しは京栄センター</h1>'
        '<p>全国の寮付き・住み込みの工場求人を毎日更新。赴任の交通費も、携帯代も会社負担。ご紹介は無料です。</p>'
        '<div class="badges"><span>掲載 %s件</span><span>寮付き %s件</span></div>%s</section>'
        '<script>addEventListener("scroll",function(){document.body.classList.toggle("scrolled",scrollY>innerHeight*0.8)},{passive:true})</script>'
        '<section class="sec" id="feat"><h2>特集から探す</h2><div class="feat">%s</div></section>'
        '%s<section class="sec"><h2>月収ランキング</h2><p class="lead">いま掲載中のお仕事で、月収例が高い順</p><div class="rank">%s</div>'
        '<a class="more" href="k-m35.html">月収35万円以上のお仕事をもっと見る</a></section>'
        '<section class="sec"><h2>新着のお仕事</h2><div class="jobs">%s</div><a class="more" href="search.html">すべてのお仕事を見る</a></section>'
        '<section class="sec" id="area"><h2>勤務地から探す</h2><div class="card" style="margin-top:0">%s</div></section>'
        '<section class="sec"><h2>職種から探す</h2><div class="cats">%s</div></section>'
        '<section class="sec" id="kodawari"><h2>こだわり条件・給与から探す</h2><div class="tiles">%s%s</div></section>'
        '<section class="sec" id="story"><h2>寮で働く、それぞれのストーリー</h2><p class="lead">京栄センターで新しい生活を始めた人たちのお話（イメージ）。横にスクロールできます</p><div class="stories">%s</div></section>'
        '<section class="sec"><h2>京栄センターでできること</h2><div class="why">'
        '<div><img src="%s" alt="" loading="lazy" width="640" height="360"><b>寮は個室・家具家電付き</b><p>敷金・礼金・引っ越し代は0円。最短で当日・翌日に入寮できるので、身ひとつで新生活を始められます。</p></div>'
        '<div><img src="%s" alt="" loading="lazy" width="640" height="360"><b>働き始めるまでの費用は会社負担</b><p>赴任の交通費や荷物の送料、携帯代まで京栄センターが負担。日払い・前払いができるお仕事もあります。</p></div>'
        '<div><img src="%s" alt="" loading="lazy" width="640" height="360"><b>履歴書なし、相談は1分</b><p>6つの質問に答えるだけで、担当者がLINEまたはお電話でご案内。携帯が止まっている方の手続きもサポートします。</p></div>'
        '</div></section>'
        '__STATS__<section class="sec" id="flow"><h2>相談から入寮までの流れ</h2><ol class="steps">%s</ol></section>'
        '<div class="bigcta"><h2>聞くだけでも大丈夫です</h2><p>「寮ってどんな部屋？」「お金がなくても行ける？」だけでもどうぞ。履歴書はいりません。</p>'
        '<a class="apply" href="%s">LINEで無料相談する</a><a class="tel" href="tel:%s">%s<small>%s（通話無料）</small></a></div>'
        '__GUIDES__<section class="sec" id="faq"><h2>よくある質問</h2><div class="card" style="margin-top:0">%s</div></section>'
        '<section class="sec"><h2>会社紹介</h2><div class="card co" style="margin-top:0"><dl><dt>会社名</dt><dd>株式会社京栄センター</dd><dt>本社</dt><dd>%s</dd>'
        '<dt>拠点</dt><dd>%s</dd><dt>事業内容</dt><dd>製造系の人材サービス（有料職業紹介）</dd>'
        '<dt>許可番号</dt><dd>有料職業紹介事業 23-ユ-301956</dd><dt>電話</dt><dd>%s（%s）</dd></dl></div></section>%s'
    ) % (e(hero_src), "{:,}".format(n_free), "{:,}".format(n_all), "{:,}".format(n_dorm),
         search_box % ("", "{:,}".format(n_all), pref_opts, cat_opts, feat_opts, pay_opts),
         feat_html, lp_banner(), rank, "".join(item(j) for j in newest), regions, "".join(cat_links), "".join(feat_links), "".join(pay_links),
         "".join('<a href="%s"><img src="%s" alt="" loading="lazy" width="520" height="693"><em>%s</em><span>%s</span></a>' % (
             e(lp_url(pth, "story")), e(CHARA[pth.strip("/")]), e(who), e(ttl)) for pth, ttl, who in STORIES),
         e(img(ROOM_IMG, 640, 360)), e(img(MONEY_IMG, 640, 360)), e(CHARA["keitai"]),
         "".join("<li><b>%s</b><span>%s</span></li>" % (e(a), e(b)) for a, b in FLOW), top_oubo, TEL.replace("-", ""), TEL, TEL_HOURS,
         faq_html, e(HQ), e(OFFICES), TEL, TEL_HOURS, sb_script)
    faq_ld = {"@context": "https://schema.org", "@type": "FAQPage",
              "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in FAQ]}
    org_ld = {"@context": "https://schema.org", "@type": "Organization", "name": "株式会社京栄センター",
              "url": "https://kyoeicenter.com/", "telephone": "+81-120-938-046",
              "address": {"@type": "PostalAddress", "streetAddress": "名駅4丁目14-8", "addressLocality": "名古屋市中村区",
                          "addressRegion": "愛知県", "addressCountry": "JP"}}
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as f:
        f.write(page("寮付き・住み込みの工場求人｜京栄センター",
                     "寮付き・住み込みの工場・製造のお仕事を全国から%d件掲載。履歴書なしで相談OK、最短当日・翌日入寮。赴任の交通費や携帯の手続きまでサポート。ご紹介は無料です。" % n_all,
                     BASE, body.replace("__MV_OUBO__", e(OUBO + "?from=mv")).replace("__GUIDES__", guides_section()).replace("__STATS__", stats_html()), [faq_ld, org_ld], body_class="home"))

    # 検索ページ（条件で絞り込み。中身は jobs-index.json をブラウザで絞り込む）
    s_body = ('<div class="lhead"><img src="%s" alt="" width="1040" height="300"><div class="in"><h1>お仕事をさがす</h1>'
              '<p>勤務地・職種・こだわり・給与を選ぶと、すぐに絞り込めます。</p></div></div>%s'
              '<p class="res" id="res">読み込み中…</p><div class="jobs" id="list"></div>'
              '<a class="more" href="#" id="more" style="display:none">もっと見る</a>'
              '<noscript><p>条件から探す：<a href="./#area">勤務地</a>／<a href="./#kodawari">こだわり条件</a></p></noscript>'
              '<div class="bigcta"><h2>希望に合うお仕事が見つからないときは</h2><p>担当者が条件に合うお仕事をお探しします。ご紹介は無料です。</p>'
              '<a class="apply" href="%s">LINEで無料相談する</a></div>') % (
        e(img(HERO_IMG, 1040, 300)), (search_box % ("", "-", pref_opts, cat_opts, feat_opts, pay_opts)).replace('id="sbox"', 'id="sbox2"'),
        e(OUBO + "?from=search"))
    s_script = r"""<script>(function(){var f=document.getElementById("sbox2"),L=document.getElementById("list"),R=document.getElementById("res"),M=document.getElementById("more"),D,hit=[],shown=0;
var q=new URLSearchParams(location.search);["pref","cat","f","pay"].forEach(function(k){if(q.get(k)!==null)f.elements[k].value=q.get(k)});
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
function yen(n){return n.toLocaleString()+"円"}
function card(j){var cat=D.cats[j[3]],pool=D.imgs[j[3]],sm=0,ph;for(var i=0;i<j[0].length;i++)sm+=j[0].charCodeAt(i);ph="https://images.unsplash.com/photo-"+pool[sm%pool.length]+"?auto=format&fit=crop&w=640&h=320&q=70",fl=" "+j[7]+" ",h="job/"+j[0]+".html";
var pay=j[5]?"<small>時給</small>"+yen(j[5]):(j[6]?"<small>月収例</small>"+Math.round(j[6]/1e4)+"万円":"");var sub=j[5]&&j[6]?"　月収例"+Math.round(j[6]/1e4)+"万円":"";
var tg=(fl.indexOf(" t-ryohi ")>=0?'<span class="tag o">寮費無料</span>':"")+(fl.indexOf(" t-iwai ")>=0?'<span class="tag o">入社祝い金あり</span>':"")+(fl.indexOf(" t-mikeiken ")>=0?'<span class="tag">未経験OK</span>':"")+(fl.indexOf(" t-car ")>=0?'<span class="tag">車通勤OK</span>':"")+(j[9]?'<span class="tag">'+esc(j[9])+"</span>":"");
var tt=cat+"（"+(j[8]?"寮付き":"")+(j[8]&&j[4]?"・":"")+esc(j[4])+"）";if(!j[8]&&!j[4])tt=cat;
return '<div class="jc"><a class="ph" href="'+h+'"><img src="'+ph+'" alt="" loading="lazy" width="640" height="320">'+(j[8]?"<b>寮付き</b>":"")+'</a><div class="bd"><a class="tt" href="'+h+'">'+esc(tt)+'</a><div class="pay">'+pay+'</div><div class="meta">'+esc(D.prefs[j[1]]+j[2])+(j[4]?"・"+esc(j[4]):"")+sub+'</div><div class="tags">'+tg+'</div><div class="btns"><a class="d" href="'+h+'">詳しく見る</a><a class="a" href="'+D.oubo+"?from=job_"+j[0]+'">応募する</a></div></div></div>'}
function show(){var end=Math.min(hit.length,shown+30);L.insertAdjacentHTML("beforeend",hit.slice(shown,end).map(card).join(""));shown=end;M.style.display=shown<hit.length?"block":"none"}
function run(push){var p=f.elements.pref.value,k=f.elements.cat.value,t=f.elements.f.value,y=f.elements.pay.value;
hit=D.jobs.filter(function(j){var fl=" "+j[7]+" ";return(p===""||String(j[1])===p)&&(k===""||String(j[3])===k)&&(!t||fl.indexOf(" "+t+" ")>=0)&&(!y||fl.indexOf(" "+y+" ")>=0)});
document.getElementById("scount").textContent=hit.length.toLocaleString();R.innerHTML="条件に合うお仕事 <b>"+hit.length.toLocaleString()+"</b> 件";L.innerHTML="";shown=0;show();
if(push){var u=new URLSearchParams();if(p!=="")u.set("pref",p);if(k!=="")u.set("cat",k);if(t)u.set("f",t);if(y)u.set("pay",y);history.replaceState(null,"","?"+u.toString())}}
f.addEventListener("submit",function(ev){ev.preventDefault();run(true)});f.addEventListener("change",function(){run(true)});M.addEventListener("click",function(ev){ev.preventDefault();show()});
fetch("jobs-index.json").then(function(r){return r.json()}).then(function(d){D=d;run(false)})})()</script>"""
    with open(os.path.join(out, "search.html"), "w", encoding="utf-8") as f:
        f.write(page("寮付きの工場求人をさがす｜京栄センター", "勤務地・職種・こだわり条件・給与から、寮付きの工場・製造のお仕事をさがせます。ご紹介は無料です。",
                     BASE + "search.html", s_body + s_script))
    urls.append(BASE + "search.html")
    with open(os.path.join(out, "404.html"), "w", encoding="utf-8") as f:
        f.write(page("この求人は掲載を終了しました｜京栄センター", "この求人は掲載を終了しました。", BASE + "404.html",
                     '<div class="card"><h1>この求人は掲載を終了しました</h1><p>募集が終わったか、内容が変わった可能性があります。</p>'
                     '<p><a href="%s">ほかの寮付きのお仕事を見る</a></p></div>' % BASE, None, BASE))
    extra_pages(jobs, by, out, urls)
    urls = [(u, TODAY.isoformat()) for u in urls]
    urls += [(BASE + "job/%s.html" % j["id"], newposted[j["id"]]) for j in jobs]
    # サイトマップは1,000件ずつに分けて、sitemap.xml はその目次にする（Googleが読みやすいように）
    # 求人の日付は「掲載を始めた日」。毎日ぜんぶ今日の日付にすると、Googleが日付を信用しなくなるため
    CH = 1000
    parts = [urls[i:i + CH] for i in range(0, len(urls), CH)]
    for n, part in enumerate(parts, 1):
        with open(os.path.join(out, "sitemap-%d.xml" % n), "w", encoding="utf-8") as f:
            f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
            for u, d in part:
                f.write("<url><loc>%s</loc><lastmod>%s</lastmod></url>\n" % (e(u), d))
            f.write("</urlset>\n")
    with open(os.path.join(out, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
        for n, part in enumerate(parts, 1):
            f.write("<sitemap><loc>%ssitemap-%d.xml</loc><lastmod>%s</lastmod></sitemap>\n" % (BASE, n, max(d for _, d in part)))
        f.write("</sitemapindex>\n")
    with open(os.path.join(out, "robots.txt"), "w") as f:
        f.write("User-agent: *\nAllow: /\nSitemap: %ssitemap.xml\n" % BASE)
    with open(os.path.join(out, "style.css"), "w", encoding="utf-8") as f:
        f.write(CSS)
    with open(os.path.join(out, "posted.json"), "w") as f:
        json.dump(newposted, f)
    with open(os.path.join(out, "job_sig.json"), "w") as f:  # 内容が変わった求人をGoogleへ知らせ直すための控え（時給の高い順）
        json.dump({"sig": {j["id"]: JOB_SIG.get(j["id"], "") for j in jobs},
                   "order": [j["id"] for j in sorted(jobs, key=lambda j: -(j["hourly"] or 0))]}, f)
    open(os.path.join(out, ".nojekyll"), "w").close()
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
    if os.path.isdir(here):  # Googleの所有確認ファイルなど、そのまま置くもの
        for name in os.listdir(here):
            shutil.copy(os.path.join(here, name), os.path.join(out, name))
    return len(jobs), len(by)


def main():
    mode = sys.argv[1]
    if mode == "sanitize":
        raw = json.load(open(sys.argv[2], encoding="utf-8"))
        values = raw["values"] if isinstance(raw, dict) else raw
        jobs, skip = sanitize(values, raw.get("urls") if isinstance(raw, dict) else None)
        ov = raw.get("overrides", {}) if isinstance(raw, dict) else {}
        n = apply_overrides(jobs, ov)
        print("シートでの修正: %d件（うち掲載しない %d件）" % (n, sum(1 for j in jobs if j["hide"])))
        os.makedirs(os.path.dirname(os.path.abspath(sys.argv[3])), exist_ok=True)
        json.dump(jobs, open(sys.argv[3], "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        print("載せる求人:", len(jobs), "／ 載せない内訳:", json.dumps(skip, ensure_ascii=False))
    elif mode == "diff":  # 公開中のサイトと比べて、増えた求人・終わった求人のURLを出す
        new = set(json.load(open(os.path.join(sys.argv[2], "posted.json"))))
        try:
            with urllib.request.urlopen(BASE + "posted.json", timeout=20) as r:
                old = set(json.loads(r.read().decode("utf-8")))
        except Exception:
            old = None
        if old is None or len(old) < 300:  # 前回の一覧が読めないときは、通知しない
            d = {"added": [], "removed": []}
        else:
            d = {"added": [BASE + "job/%s.html" % i for i in sorted(new - old)],
                 "removed": [BASE + "job/%s.html" % i for i in sorted(old - new)]}
        d["sample"] = BASE + "job/%s.html" % sorted(new)[0] if new else ""
        # まだGoogleへ知らせていない求人を、1日の上限の空きを使って少しずつ知らせる（全部終わるまで毎日）
        try:
            with urllib.request.urlopen(BASE + "notified.json", timeout=20) as r:
                done = set(json.loads(r.read().decode("utf-8")))
        except Exception:
            done = set()
        room = max(0, 170 - len(d["added"]) - len(d["removed"]))
        if os.environ.get("GITHUB_EVENT_NAME") == "push":  # 1日の上限を超えないよう、まとめて送るのは毎朝の回だけ
            room = 0
        added_ids = set(u.rsplit("/", 1)[1][:-5] for u in d["added"])
        rest = sorted(new - done - added_ids)
        back = rest[:room]
        d["backlog"] = [BASE + "job/%s.html" % i for i in back]
        json.dump(sorted((done & new) | added_ids | set(back)), open(os.path.join(sys.argv[2], "notified.json"), "w"))
        # 求人データの内容が変わった求人も、残りの空きで少しずつ知らせ直す（時給の高い順。2026-12-28）
        try:
            cur = json.load(open(os.path.join(sys.argv[2], "job_sig.json")))
        except Exception:
            cur = {"sig": {}, "order": []}
        sig = cur.get("sig", {})
        nsig, state = {}, "初回"
        for _try in range(3):
            try:
                with urllib.request.urlopen(BASE + "notified_sig.json", timeout=20) as r:
                    nsig, state = json.loads(r.read().decode("utf-8")), "読めた"
                break
            except urllib.error.HTTPError as ex:
                if ex.code == 404:
                    break
                state = "読めない"
            except Exception:
                state = "読めない"
            time.sleep(3)
        if state == "読めない":  # 控えが読めない日は、知らせ直しをやり直さないよう「全部済み」として持ち越す
            nsig = dict(sig)
        skip_ids = added_ids | set(back)
        pending = [i for i in cur.get("order", []) if i in new and i not in skip_ids and sig.get(i) and sig.get(i) != nsig.get(i)]
        ref = pending[:max(0, room - len(back))]
        d["refresh"] = [BASE + "job/%s.html" % i for i in ref]
        newn = {i: nsig[i] for i in new if i in nsig}
        for i in skip_ids | set(ref):
            if sig.get(i):
                newn[i] = sig[i]
        json.dump(newn, open(os.path.join(sys.argv[2], "notified_sig.json"), "w"))
        json.dump(d, open(sys.argv[3], "w"))
        print("増えた求人 %d件 ／ 終わった求人 %d件 ／ まだ知らせていない求人 %d件（今日 %d件送る）" % (len(d["added"]), len(d["removed"]), len(rest), len(back)))
        print("内容を直した求人の知らせ直し: 残り %d件（今日 %d件送る）／控え: %s" % (len(pending), len(ref), state))
    elif mode == "push":
        try:
            push_sheet(json.load(open(sys.argv[2], encoding="utf-8")), os.environ.get("SHEET_URL", ""))
        except Exception as ex:
            print("①シートへの書き出しでエラー:", type(ex).__name__, str(ex)[:120])
    elif mode == "render":
        jobs = json.load(open(sys.argv[2], encoding="utf-8"))
        if len([j for j in jobs if not j.get("hide")]) < 300:
            sys.exit("求人が%d件しかありません。データの取り込みに失敗した可能性があるので、公開を止めます。" % len(jobs))
        n, p = render(jobs, sys.argv[3])
        print("求人ページ %d件、都道府県ページ %d件、市区町村ページ %d件、職種×都道府県ページ %d件を作りました。" % (n, p, len(CITY_FILE), PC_N[0]))


if __name__ == "__main__":
    main()
