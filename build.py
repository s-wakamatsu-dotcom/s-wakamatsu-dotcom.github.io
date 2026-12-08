#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""京栄センター 寮付き求人サイトを作るプログラム。

使い方:
  python build.py sanitize raw.json data/jobs.json   # 元の案件一覧 → 公開してよい項目だけのデータ
  python build.py render  data/jobs.json site         # 公開用データ → サイト一式

raw.json は {"values": [[見出し行], [1行目], ...]} か、その行だけの配列。
元の案件一覧（派遣会社名・派遣先名・紹介料・応募条件を含む）は、この置き場所には置かない。
"""
import sys, os, re, json, html, hashlib, datetime, shutil, time, unicodedata, urllib.request

BASE = os.environ.get("SITE_BASE", "https://s-wakamatsu-dotcom.github.io/")
OUBO = "https://kyoei-ryo.netlify.app/oubo/"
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
    if not m and "郡" in a[:6]:
        m = re.match(r"(.{1,5}郡.{1,6}?[町村])", a)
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


def sanitize(values, urls=None):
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
        head = re.sub(r"^[^\w]+", "", nfkc(r["addr"]).strip())
        for p in PREFS:  # 勤務地の欄に書かれた都道府県を優先する
            if head.startswith(p):
                r["pref"] = p
                break
        if r["pref"] not in PREFS:
            drop("都道府県なし"); continue
        city = city_of(r["pref"], r["addr"])
        if not city:
            drop("市区町村が不明"); continue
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
            "id": jid, "pref": r["pref"], "city": city, "cat": cat, "shift": shift,
            "hourly": hourly, "monthly": monthly, "job": job, "tags": tags,
            "dorm": "" if nodorm else dormfee, "bonus": bonus,
            "hours": clean_text(r["hours"], toks, rx), "holiday": clean_text(r["holiday"], toks, rx),
            "access": clean_text(r["access"], toks, rx), "emp": emp, "etype": etype, "nodorm": nodorm,
        })
    ids = {}
    for j in out:  # 同じ番号が出たら枝番を付ける
        n = ids.get(j["id"], 0); ids[j["id"]] = n + 1
        if n:
            j["id"] = j["id"][:8] + "%02d" % n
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
CSS = """:root{--ink:#1d2a33;--sub:#5b6b76;--line:#e3e8ec;--bg:#f6f8f9;--main:#0f6e8c;--accent:#f3812a;--soft:#e8f3f7}
*{box-sizing:border-box}body{margin:0;font-family:"Hiragino Sans","Noto Sans JP",Meiryo,sans-serif;color:var(--ink);background:var(--bg);line-height:1.75}
a{color:var(--main)}header{background:var(--main);color:#fff;padding:12px 16px}header a{color:#fff;text-decoration:none;font-weight:800}
.wrap{max-width:760px;margin:0 auto;padding:16px}.card{background:#fff;border-radius:16px;padding:20px;margin:14px 0;box-shadow:0 4px 18px rgba(16,42,60,.06)}
h1{font-size:22px;line-height:1.45;margin:6px 0 10px}h2{font-size:16px;margin:0 0 8px;border-left:4px solid var(--accent);padding-left:8px}
.loc{color:var(--sub);font-weight:700;font-size:14px}.tags{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0}
.tag{background:var(--soft);color:var(--main);font-weight:800;font-size:12px;padding:4px 10px;border-radius:999px}
.pay{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:12px 0}.pay div{background:#fff7ef;border-radius:12px;padding:10px;text-align:center}
.pay b{display:block;font-size:22px;color:var(--accent)}.pay small{color:var(--sub);font-weight:700}
dl{display:grid;grid-template-columns:7em 1fr;gap:8px 12px;margin:0}dt{font-weight:800;color:var(--sub);font-size:14px}dd{margin:0;white-space:pre-wrap;font-size:14px}
.body{white-space:pre-wrap;font-size:14.5px}.sup{margin:0;padding-left:1.2em;font-size:14.5px}.sup li{margin:2px 0}
.apply{display:block;text-align:center;background:linear-gradient(135deg,#19d36a,#06b04b);color:#fff;font-weight:900;font-size:18px;padding:16px;border-radius:14px;text-decoration:none;box-shadow:0 5px 0 #048a3a;margin:18px 0 6px}
.note{font-size:12px;color:var(--sub)}footer{font-size:12px;color:var(--sub);text-align:center;padding:24px 16px 90px}
.list a.item{display:block;background:#fff;border-radius:14px;padding:14px 16px;margin:10px 0;text-decoration:none;color:var(--ink);box-shadow:0 3px 12px rgba(16,42,60,.06)}
.list .t{font-weight:800}.list .m{color:var(--accent);font-weight:900}.prefs{display:flex;flex-wrap:wrap;gap:8px}.prefs a{background:#fff;border:1px solid var(--line);border-radius:999px;padding:6px 12px;text-decoration:none;font-weight:700;font-size:14px}
.dock{position:fixed;left:0;right:0;bottom:0;background:rgba(255,255,255,.96);padding:10px 16px;box-shadow:0 -4px 16px rgba(0,0,0,.08)}.dock .apply{margin:0;font-size:16px;padding:12px}
header{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}header nav{display:flex;gap:14px;font-size:13px}header nav a{font-weight:700;opacity:.92}
.hero{background:linear-gradient(135deg,#0f6e8c,#1597b8);color:#fff;border-radius:18px;padding:24px 20px;margin:6px 0 14px}
.hero h1{font-size:24px;margin:0 0 6px}.hero p{margin:0 0 12px;font-size:14.5px;opacity:.95}.hero .apply{margin:12px 0 0}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-top:10px}.stats div{background:rgba(255,255,255,.16);border-radius:12px;padding:8px;text-align:center;font-size:12px}
.stats b{display:block;font-size:20px}.tel{display:block;text-align:center;background:#fff;color:var(--main);font-weight:900;border-radius:14px;padding:12px;text-decoration:none;margin-top:10px}
.tel small{display:block;font-weight:700;color:var(--sub);font-size:11px}
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px}
.tiles a{display:block;background:#fff;border:1px solid var(--line);border-radius:12px;padding:10px 12px;text-decoration:none;color:var(--ink);font-weight:800;font-size:14px}
.tiles a small{display:block;color:var(--sub);font-weight:700;font-size:12px}.region{margin:10px 0}.region b{display:block;font-size:13px;color:var(--sub);margin-bottom:4px}
.steps{counter-reset:s;list-style:none;padding:0;margin:0}.steps li{counter-increment:s;position:relative;padding:0 0 14px 44px}
.steps li:before{content:counter(s);position:absolute;left:0;top:0;width:32px;height:32px;border-radius:50%;background:var(--accent);color:#fff;font-weight:900;display:flex;align-items:center;justify-content:center}
.steps b{display:block}.steps span{font-size:14px;color:var(--sub)}
details{border-bottom:1px solid var(--line);padding:10px 0}summary{font-weight:800;cursor:pointer}details p{margin:8px 0 0;font-size:14.5px}
.crumbs{font-size:12px;color:var(--sub);margin:4px 0 8px}.crumbs a{color:var(--sub)}
.sup2{display:grid;grid-template-columns:1fr 1fr;gap:8px;padding:0;list-style:none;margin:0}.sup2 li{background:var(--soft);border-radius:12px;padding:10px;font-size:13.5px;font-weight:700}
.co dl{grid-template-columns:6em 1fr}.tiles.sm{grid-template-columns:repeat(auto-fill,minmax(96px,1fr))}.tiles.sm a{padding:8px 10px}
.card .tel{background:var(--soft);border:1px solid var(--line)}.more{display:block;text-align:center;font-weight:800;margin:6px 0}
"""
# 職種の説明。求人ごとの事実ではなく、その職種で一般的な内容だけを書く
CAT_INFO = {
    "半導体関連の製造スタッフ": "半導体やその材料・製造装置にかかわるお仕事です。一般的には、装置への材料のセット、ボタンやタッチパネルでの操作、できあがった製品の検査などが中心です。ほこりを嫌う製品が多いため、専用の作業着を着てクリーンルームで作業する職場が多くあります。",
    "設備保全・技術スタッフ": "工場の機械や設備が止まらないように、点検・調整・修理をするお仕事です。一般的には、決まった手順での日常点検、不具合が出たときの原因さがしと部品交換、記録の作成などを行います。機械いじりが好きな方や、手に職をつけたい方に向いています。",
    "フォークリフト作業スタッフ": "フォークリフトで材料や製品を運ぶお仕事です。一般的には、トラックへの積み込み・荷下ろし、倉庫内や製造ラインへの運搬、置き場の整理などを行います。免許を持っている方はその経験を活かせます。",
    "自動車の組立スタッフ": "自動車やその主要な部品を組み立てるお仕事です。一般的には、ラインを流れてくる車体や部品に、電動工具を使って決まった部品を取り付けていきます。手順が決まっているので覚えやすく、体を動かす仕事が好きな方に向いています。",
    "自動車部品の製造スタッフ": "自動車に使われる部品をつくるお仕事です。一般的には、機械への材料のセットと取り出し、部品の組み付け、できあがった部品の検査や箱詰めなどを行います。同じ作業をくり返す工程が多く、コツをつかめば自分のペースで進められます。",
    "溶接スタッフ": "金属の部品どうしを熱でつなぎ合わせるお仕事です。一般的には、部品を治具にセットして溶接機で接合し、仕上がりを確認します。ロボット溶接の操作が中心の職場もあります。技術が身につく仕事です。",
    "塗装スタッフ": "製品や部品に色や保護の膜をつけるお仕事です。一般的には、塗装前の下準備（マスキングや汚れ落とし）、塗装ブースでの吹き付けや設備の操作、仕上がりの確認などを行います。",
    "食品の製造スタッフ": "食品をつくる工場でのお仕事です。一般的には、材料の計量や投入、機械の操作、盛り付け、包装、箱詰めなどを行います。衛生管理のため、専用の作業着・帽子・マスクを身につけて作業します。",
    "医薬品・化粧品の製造スタッフ": "薬や化粧品をつくる工場でのお仕事です。一般的には、原料の計量や投入、充てん・包装の機械の操作、できあがった製品の検査などを行います。清潔さが大切な製品のため、専用の作業着を着て、決められた手順どおりに進めます。",
    "機械オペレーター": "機械を操作して製品をつくるお仕事です。一般的には、材料のセット、スタートボタンやタッチパネルでの操作、できあがった製品の取り出しと確認を行います。機械の動きを見守りながら、決まった手順で進めていきます。",
    "電子部品の製造スタッフ": "スマートフォンや家電、自動車などに使われる電子部品をつくるお仕事です。一般的には、小さな部品の組み付け、機械の操作、顕微鏡やモニターを使った検査などを行います。細かい作業が得意な方に向いています。",
    "組立スタッフ": "部品を組み合わせて製品を仕上げるお仕事です。一般的には、手順書にそって、ドライバーなどの工具で部品を取り付けていきます。ものづくりの実感を得やすい仕事です。",
    "部品の加工スタッフ": "金属や樹脂の材料を、削る・曲げる・型で抜くなどして部品の形にするお仕事です。一般的には、機械への材料のセット、加工の開始、できあがった部品の取り出しと寸法の確認などを行います。",
    "倉庫内の軽作業スタッフ": "倉庫や物流センターでのお仕事です。一般的には、伝票や端末の指示にそって商品を集めるピッキング、仕分け、検品、梱包などを行います。歩いて商品を集めたり、立って作業したりする時間が長めです。",
    "検査スタッフ": "できあがった製品に、キズや汚れ、寸法のずれがないかを確認するお仕事です。一般的には、目で見て確かめる検査や、測定器・検査機を使った確認を行います。コツコツと集中して取り組める方に向いています。",
    "製造スタッフ": "工場で製品をつくるお仕事です。一般的には、材料の準備、機械の操作、組み立て、検査、梱包などの工程のいずれかを担当します。入社後に担当の工程と手順を教わってから作業に入ります。",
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
        "掲載内容は毎日更新しています。募集が終了した求人は掲載を終了します。</footer>")
e = html.escape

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


def title_of(j):
    bits = ([] if j.get("nodorm") else ["寮付き"]) + ([j["shift"]] if j["shift"] else [])
    return j["cat"] + ("（%s）" % "・".join(bits) if bits else "")


def pay_line(j):
    p = []
    if j["hourly"]:
        p.append("時給" + yen(j["hourly"]))
    if j["monthly"]:
        p.append("月収例" + man(j["monthly"]))
    return "／".join(p)


def page(title, desc, canon, body, ld=None, head_link="./", site="京栄センター 寮付きのお仕事"):
    ldtag = ""
    for one in (ld if isinstance(ld, list) else [ld] if ld else []):
        ldtag += '<script type="application/ld+json">%s</script>' % json.dumps(one, ensure_ascii=False).replace("</", "<\\/")
    return ('<!doctype html><html lang="ja"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            "<title>%s</title><meta name=\"description\" content=\"%s\"><link rel=\"canonical\" href=\"%s\">%s"
            '<link rel="stylesheet" href="%sstyle.css"></head><body>'
            '<header><a href="%s">%s</a><nav><a href="%s#area">勤務地</a><a href="%s#kodawari">こだわり</a>'
            '<a href="%s#flow">流れ</a><a href="%s#faq">よくある質問</a></nav></header><main class="wrap">%s</main>%s</body></html>'
            ) % (e(title), e(desc), e(canon), ldtag, head_link, head_link, e(site), head_link, head_link, head_link, head_link, body, FOOT)


def item(j, prefix=""):
    tags = "".join('<span class="tag">%s</span>' % e(t) for t in j["tags"])
    return ('<a class="item" href="%sjob/%s.html"><div class="loc">📍 %s%s%s</div><div class="t">%s</div>'
            '<div class="m">%s</div><div class="tags">%s</div></a>'
            ) % (prefix, j["id"], e(j["pref"]), e(j["city"]), "・" + e(j["shift"]) if j["shift"] else "",
                 e(title_of(j)), e(pay_line(j)), tags)


def job_page(j, posted, related=()):
    t = title_of(j)
    pc = "p%02d.html" % (PREFS.index(j["pref"]) + 1)
    url = BASE + "job/%s.html" % j["id"]
    apply_url = OUBO + "?from=job_" + j["id"]
    desc_parts = ["<p>%s</p>" % e(j["job"]).replace("\n", "<br>")]
    about = about_text(j)
    desc_parts.append("<p>【この職種について】<br>%s</p>" % "<br>".join(e(x) for x in about))
    for label, k in (("寮", "dorm"), ("特典", "bonus"), ("勤務時間", "hours"), ("休日", "holiday")):
        if j[k]:
            desc_parts.append("<p>【%s】<br>%s</p>" % (label, e(j[k]).replace("\n", "<br>")))
    support = [x for x in SUPPORT if not (j.get("nodorm") and re.search(r"寮|敷金", x))]
    desc_parts.append("<p>【サポート】<br>%s</p>" % "<br>".join("・" + e(x) for x in support))
    # Googleのルール: タイトルは職務名だけ／雇用主の名前を伏せる紹介会社は confidential／雇用主以外は給与欄を入れない
    ld = {"@context": "https://schema.org/", "@type": "JobPosting", "title": j["cat"],
          "description": "".join(desc_parts), "datePosted": posted,
          "validThrough": (TODAY + datetime.timedelta(days=30)).isoformat() + "T23:59:59+09:00",
          "hiringOrganization": {"@type": "Organization", "name": "confidential"},
          "jobLocation": {"@type": "Place", "address": {"@type": "PostalAddress", "addressLocality": j["city"],
                                                        "addressRegion": j["pref"], "addressCountry": "JP"}},
          "directApply": False}
    if j.get("etype"):
        ld["employmentType"] = j["etype"]
    pay = ""
    if j["hourly"]:
        pay += "<div><small>時給</small><b>%s</b></div>" % yen(j["hourly"])
    if j["monthly"]:
        pay += "<div><small>月収例</small><b>%s</b></div>" % man(j["monthly"])
    tags = "".join('<span class="tag">%s</span>' % e(x) for x in j["tags"])
    dl = "<dt>勤務地</dt><dd>%s%s%s</dd>" % (e(j["pref"]), e(j["city"]),
                                          "\n最寄り・通勤：" + e(j["access"]).replace("\n", "／") if j["access"] else "")
    for label, k in (("雇用形態", "emp"), ("勤務形態", "shift"), ("勤務時間", "hours"), ("休日", "holiday"),
                     ("寮", "dorm"), ("特典", "bonus")):
        if j.get(k):
            dl += "<dt>%s</dt><dd>%s</dd>" % (label, e(j[k]))
    cf = cat_file(j["cat"])
    cr_html, cr_ld = crumbs([(j["pref"], pc)] + ([(j["cat"], cf)] if cf else []) + [(t, None)], "../")
    rel = ""
    if related:
        rel = '<div class="card"><h2>%sの似ているお仕事</h2><div class="list">%s</div>%s</div>' % (
            e(j["pref"]), "".join(item(r, "../") for r in related),
            '<a class="more" href="../%s">%sの求人をもっと見る</a>' % (cf, e(j["cat"])) if cf else "")
    body = cr_html + (
        '<div class="card"><div class="loc">📍 %s%s</div><h1>%s</h1><div class="tags">%s</div><div class="pay">%s</div>'
        '<a class="apply" href="%s">この求人について相談する（無料）</a>'
        '<p class="note">6つの質問に答えると、担当者がLINEまたはお電話でご案内します。</p></div>'
        '<div class="card"><h2>お仕事の内容</h2><div class="body">%s</div></div>'
        '<div class="card"><h2>この職種について</h2>%s<p class="note">職種の一般的な説明です。くわしい内容は担当者からご案内します。</p></div>'
        '<div class="card"><h2>募集要項</h2><dl>%s</dl></div>'
        '<div class="card"><h2>京栄センターのサポート</h2><ul class="sup">%s</ul></div>'
        '<div class="card"><h2>京栄センターについて</h2><p>%s赴任の交通費、荷物の送料、'
        '携帯が止まっている方の手続きなど、働き始めるまでをまとめてサポートします。紹介先の会社名は、ご相談のあとに担当者からお伝えします。</p>'
        '<p><a href="../%s">%sのほかの%sを見る</a></p></div>'
        '%s<div class="card"><h2>電話でも相談できます</h2><a class="tel" href="tel:%s">📞 %s<small>%s（通話無料）</small></a></div>'
        '<div class="dock"><a class="apply" href="%s">LINE・電話で無料相談</a></div>'
    ) % (e(j["pref"]), e(j["city"]), e(t), tags, pay, e(apply_url), e(j["job"]),
         "".join("<p>%s</p>" % e(x) for x in about), dl,
         "".join("<li>%s</li>" % e(x) for x in support),
         "工場・製造のお仕事をご紹介している職業紹介会社です。" if j.get("nodorm") else "寮付きのお仕事専門の職業紹介会社です。",
         pc, e(j["pref"]), "求人" if j.get("nodorm") else "寮付き求人", rel, TEL.replace("-", ""), TEL, TEL_HOURS, e(apply_url))
    nd = j.get("nodorm")
    title = "%s｜%s%s｜%s%s｜京栄センター" % (t, j["pref"], j["city"], pay_line(j).split("／")[0], "" if nd else " 寮付き")
    desc = "%s%sの%s。%s。%sご紹介は無料です。" % (j["pref"], j["city"], t, pay_line(j).replace("／", "、"), "" if nd else "寮付き。")
    return page(title, desc, url, body, [ld, cr_ld], "../", "京栄センター お仕事紹介" if nd else "京栄センター 寮付きのお仕事")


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
    for j in jobs:
        d = posted.get(j["id"]) or TODAY.isoformat()
        newposted[j["id"]] = d
        related = [r for r in by[j["pref"]] if r["cat"] == j["cat"] and r["id"] != j["id"]][:4]
        if len(related) < 4:
            related += [r for r in by[j["pref"]] if r["id"] != j["id"] and r not in related][:4 - len(related)]
        with open(os.path.join(out, "job", j["id"] + ".html"), "w", encoding="utf-8") as f:
            f.write(job_page(j, d, related))
    urls = [BASE]

    def list_page(fname, h1, lead, items_, crumb_name, title, desc):
        cr_html, cr_ld = crumbs([(crumb_name, None)])
        nd_n = sum(1 for j in items_ if not j.get("nodorm"))
        body = cr_html + ('<h1>%s（%d件）</h1><p>%s うち寮付きは%d件です。給与の高い順に並んでいます。</p>'
                          '<div class="list">%s</div>'
                          '<div class="card"><h2>気になるお仕事が見つかったら</h2><p>履歴書なし・6つの質問に答えるだけで、担当者がLINEまたはお電話でご案内します。ご紹介は無料です。</p>'
                          '<a class="apply" href="%s">無料で相談する</a></div>'
                          '<p><a href="./">トップへもどる</a>　<a href="./#kodawari">ほかの条件で探す</a></p>') % (
            e(h1), len(items_), e(lead), nd_n, "".join(item(j) for j in items_), e(OUBO + "?from=" + fname[:-5]))
        with open(os.path.join(out, fname), "w", encoding="utf-8") as f:
            f.write(page(title, desc, BASE + fname, body, cr_ld))
        urls.append(BASE + fname)

    for p in PREFS:
        if p not in by:
            continue
        pc = "p%02d.html" % (PREFS.index(p) + 1)
        list_page(pc, "%sの工場・製造のお仕事" % p, "%sで募集中の工場・倉庫のお仕事です。" % p, by[p], p,
                  "%sの工場・製造の求人（%d件）｜京栄センター" % (p, len(by[p])),
                  "%sの工場・倉庫のお仕事%d件。寮付きのお仕事を中心に掲載。ご紹介は無料です。" % (p, len(by[p])))
    bycat = {}
    for j in jobs:
        bycat.setdefault(j["cat"], []).append(j)
    cat_links = []
    for cat in CAT_ORDER:
        if cat not in bycat:
            continue
        cf = cat_file(cat)
        list_page(cf, "%sのお仕事" % cat.replace("スタッフ", ""), CAT_INFO[cat], bycat[cat], cat,
                  "%sの求人（%d件）寮付きあり｜京栄センター" % (cat, len(bycat[cat])),
                  "%sの求人%d件。寮付きのお仕事を中心に全国から掲載。ご紹介は無料です。" % (cat, len(bycat[cat])))
        cat_links.append('<a href="%s">%s<small>%d件</small></a>' % (cf, e(cat.replace("スタッフ", "")), len(bycat[cat])))
    feat_links = []
    for fname, label, lead, fn in FEATURES:
        hit = [j for j in jobs if fn(j)]
        if len(hit) < 3:
            continue
        list_page(fname, "%sのお仕事" % label, lead + "。", hit, label,
                  "%sの工場求人（%d件）｜京栄センター" % (label, len(hit)),
                  "%sの工場・製造のお仕事%d件。寮付きを中心に全国から掲載。ご紹介は無料です。" % (label, len(hit)))
        feat_links.append('<a href="%s">%s<small>%s・%d件</small></a>' % (fname, e(label), e(lead), len(hit)))
    pay_links = []
    for fname, label, fn in PAYS:
        hit = [j for j in jobs if fn(j)]
        if len(hit) < 3:
            continue
        list_page(fname, "%sのお仕事" % label, "%sの工場・製造のお仕事です。" % label, hit, label,
                  "%sの工場求人（%d件）｜京栄センター" % (label, len(hit)),
                  "%sの工場・製造のお仕事%d件。寮付きを中心に全国から掲載。ご紹介は無料です。" % (label, len(hit)))
        pay_links.append('<a href="%s">%s<small>%d件</small></a>' % (fname, e(label), len(hit)))

    # トップページ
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
    body = (
        '<section class="hero"><h1>寮付き・住み込みの工場のお仕事</h1>'
        '<p>全国の工場・製造のお仕事を毎日更新。履歴書なしで相談でき、最短で当日・翌日に入寮できます。ご紹介は無料です。</p>'
        '<div class="stats"><div><b>%s</b>掲載中</div><div><b>%s</b>寮付き</div><div><b>%s</b>寮費無料</div></div>'
        '<a class="apply" href="%s">LINE・電話で無料相談</a>'
        '<a class="tel" href="tel:%s">📞 %s<small>%s（通話無料）</small></a></section>'
        '<div class="card" id="area"><h2>勤務地から探す</h2>%s</div>'
        '<div class="card"><h2>職種から探す</h2><div class="tiles">%s</div></div>'
        '<div class="card" id="kodawari"><h2>こだわり条件から探す</h2><div class="tiles">%s</div></div>'
        '<div class="card"><h2>給与から探す</h2><div class="tiles">%s</div></div>'
        '<div class="card"><h2>京栄センターのサポート</h2><ul class="sup2">%s</ul></div>'
        '<h2>月収の高いお仕事</h2><div class="list">%s</div><a class="more" href="k-m35.html">月収35万円以上のお仕事をすべて見る</a>'
        '<div class="card" id="flow"><h2>相談から入寮までの流れ</h2><ol class="steps">%s</ol><a class="apply" href="%s">まずは無料で相談する</a></div>'
        '<div class="card" id="faq"><h2>よくある質問</h2>%s</div>'
        '<div class="card co"><h2>会社紹介</h2><dl><dt>会社名</dt><dd>株式会社京栄センター</dd><dt>本社</dt><dd>%s</dd>'
        '<dt>拠点</dt><dd>%s</dd><dt>事業内容</dt><dd>製造系の人材サービス（有料職業紹介）</dd>'
        '<dt>許可番号</dt><dd>有料職業紹介事業 23-ユ-301956</dd><dt>電話</dt><dd>%s（%s）</dd></dl></div>'
        '<div class="dock"><a class="apply" href="%s">LINE・電話で無料相談</a></div>'
    ) % ("{:,}".format(n_all), "{:,}".format(n_dorm), "{:,}".format(n_free), top_oubo, TEL.replace("-", ""), TEL, TEL_HOURS,
         regions, "".join(cat_links), "".join(feat_links), "".join(pay_links),
         "".join("<li>✔ %s</li>" % e(x) for x in SUPPORT), "".join(item(j) for j in jobs[:20]),
         "".join("<li><b>%s</b><span>%s</span></li>" % (e(a), e(b)) for a, b in FLOW), top_oubo, faq_html,
         e(HQ), e(OFFICES), TEL, TEL_HOURS, top_oubo)
    faq_ld = {"@context": "https://schema.org", "@type": "FAQPage",
              "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in FAQ]}
    org_ld = {"@context": "https://schema.org", "@type": "Organization", "name": "株式会社京栄センター",
              "url": "https://kyoeicenter.com/", "telephone": "+81-120-938-046",
              "address": {"@type": "PostalAddress", "streetAddress": "名駅4丁目14-8", "addressLocality": "名古屋市中村区",
                          "addressRegion": "愛知県", "addressCountry": "JP"}}
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as f:
        f.write(page("寮付き・住み込みの工場求人｜京栄センター",
                     "寮付き・住み込みの工場・製造のお仕事を全国から%d件掲載。履歴書なしで相談OK、最短当日・翌日入寮。赴任の交通費や携帯の手続きまでサポート。ご紹介は無料です。" % n_all,
                     BASE, body, [faq_ld, org_ld]))
    with open(os.path.join(out, "404.html"), "w", encoding="utf-8") as f:
        f.write(page("この求人は掲載を終了しました｜京栄センター", "この求人は掲載を終了しました。", BASE + "404.html",
                     '<div class="card"><h1>この求人は掲載を終了しました</h1><p>募集が終わったか、内容が変わった可能性があります。</p>'
                     '<p><a href="%s">ほかの寮付きのお仕事を見る</a></p></div>' % BASE, None, BASE))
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
        json.dump(d, open(sys.argv[3], "w"))
        print("増えた求人 %d件 ／ 終わった求人 %d件 ／ まだ知らせていない求人 %d件（今日 %d件送る）" % (len(d["added"]), len(d["removed"]), len(rest), len(back)))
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
        print("求人ページ %d件、都道府県ページ %d件を作りました。" % (n, p))


if __name__ == "__main__":
    main()
