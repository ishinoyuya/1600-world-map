"""
1600年の世界地図(aourednik/historical-basemaps由来のGeoJSON)を読み込み、
経緯度(lon/lat)を正距円筒図法でx,yに投影して、ゲーム用データ(../js/data.js)に変換する。

他の年代版と同様、このデータセットには北米先住民の諸部族・オーストラリア先住民の
細分領域・シベリアや南米などの狩猟採集民の領域など、国家と呼べない領域が
638件中560件以上含まれる。そのため実在した国家・帝国・植民地・副王領だけを
明示的に選ぶ「採用リスト方式」にする。

なお、このデータセットには南米(ペルー副王領・ポルトガル領ブラジルなど)が
1600年時点の地物として収録されておらず、南北アメリカのピース数が
他の年代版に比べてかなり少なくなる(ヌエバ・エスパーニャ副王領と
カリブ海の島のみ)。

- 同名の複数featureは1つの国(MultiPolygon)にまとめる
- 日付変更線問題は「最大の一塊(陸地)」のbboxを当たり判定・ラベル位置の基準にする
- 採用しなかった領域は操作不可の背景land(neutral)として残す
- 全ランド(採用+非採用)をshapelyでunionし、外周(海岸線)だけを抽出してoutlineとする
"""
import json
import math
import os
from collections import defaultdict

from shapely.geometry import shape
from shapely.ops import unary_union

BASE = os.path.dirname(__file__)

# 実在した国家・帝国・植民地・副王領のみを採用(638件中75件)。
INCLUDE_NAMES = {
    "Tsardom of Muscovy", "Sweden", "Poland-Llituania", "Denmark-Norway",
    "Holy Roman Empire", "France", "Spain", "England and Ireland", "Scotland",
    "Prussia", "Habsburg Netherlands", "Dutch Republic", "Swiss Confederation",
    "Papal States", "Venice", "Florence", "Milan", "Sicily", "Sardinia",
    "Savoy", "Naples", "Genoa", "Crimean Khanate",
    "Bornu-Kanem", "Ethiopia", "Madagascar", "Watassid Morocco", "Darfur",
    "Luba", "Adal", "Senegal", "Lunda", "Hausa States", "Mwenemutapa",
    "Wadai", "Bagirmi", "Congo", "Benin", "Songhai",
    "Vice Royalty of New Spain", "Cuba (Spain)", "Hispaniola (Spain)",
    "Ottoman Empire", "Safavid Empire", "Tibet", "Oman", "Mughal Empire",
    "Quazaq Khanate", "Khiva Khanate", "Nogai Horde", "Vijayanagara",
    "Rajputana", "Bengal", "Bijapur", "Golkonda", "Ahmadnagar", "Orissa",
    "Saylan",
    "Ming Chinese Empire", "Japan (Warring States)", "Korea", "Đại Việt",
    "Ayutthaya", "Cambodia", "Laos", "Lan Na", "Shan states", "Pegu",
    "Malacca", "Aceh",
    "Tuʻi Tonga Empire",
}

NAME_JA = {
    "Tsardom of Muscovy": "モスクワ大公国(ロシア)", "Sweden": "スウェーデン",
    "Poland-Llituania": "ポーランド・リトアニア", "Denmark-Norway": "デンマーク＝ノルウェー",
    "Holy Roman Empire": "神聖ローマ帝国", "France": "フランス", "Spain": "スペイン",
    "England and Ireland": "イングランド・アイルランド王国", "Scotland": "スコットランド王国",
    "Prussia": "プロイセン公国", "Habsburg Netherlands": "スペイン領ネーデルラント",
    "Dutch Republic": "ネーデルラント連邦共和国(オランダ)", "Swiss Confederation": "スイス誓約同盟",
    "Papal States": "教皇領", "Venice": "ヴェネツィア共和国", "Florence": "トスカーナ大公国(フィレンツェ)",
    "Milan": "ミラノ公国", "Sicily": "シチリア王国", "Sardinia": "サルデーニャ王国",
    "Savoy": "サヴォイア公国", "Naples": "ナポリ王国", "Genoa": "ジェノヴァ共和国",
    "Crimean Khanate": "クリミア・ハン国",
    "Bornu-Kanem": "ボルヌ帝国", "Ethiopia": "エチオピア", "Madagascar": "マダガスカル",
    "Watassid Morocco": "モロッコ(ワッタース朝)", "Darfur": "ダルフール・スルタン国",
    "Luba": "ルバ王国", "Adal": "アダル・スルタン国", "Senegal": "セネガル",
    "Lunda": "ルンダ王国", "Hausa States": "ハウサ諸王国", "Mwenemutapa": "ムタパ王国",
    "Wadai": "ワダイ王国", "Bagirmi": "バギルミ王国", "Congo": "コンゴ王国",
    "Benin": "ベナン王国", "Songhai": "ソンガイ帝国",
    "Vice Royalty of New Spain": "ヌエバ・エスパーニャ副王領",
    "Cuba (Spain)": "キューバ(西)", "Hispaniola (Spain)": "イスパニョーラ(西)",
    "Ottoman Empire": "オスマン帝国", "Safavid Empire": "サファヴィー朝(ペルシア)",
    "Tibet": "チベット", "Oman": "オマーン", "Mughal Empire": "ムガル帝国",
    "Quazaq Khanate": "カザフ・ハン国", "Khiva Khanate": "ヒヴァ・ハン国",
    "Nogai Horde": "ノガイ・オルダ", "Vijayanagara": "ヴィジャヤナガル王国",
    "Rajputana": "ラージプート諸王国", "Bengal": "ベンガル・スルタン国",
    "Bijapur": "ビジャープル王国", "Golkonda": "ゴールコンダ王国",
    "Ahmadnagar": "アフマドナガル王国", "Orissa": "オリッサ王国", "Saylan": "セイロン",
    "Ming Chinese Empire": "明", "Japan (Warring States)": "日本(戦国時代)",
    "Korea": "朝鮮", "Đại Việt": "大越(ベトナム)", "Ayutthaya": "アユタヤ王朝(シャム)",
    "Cambodia": "カンボジア", "Laos": "ラーンサーン王国(ラオス)", "Lan Na": "ランナー王国",
    "Shan states": "シャン諸国", "Pegu": "ペグー王朝(ビルマ)", "Malacca": "マラッカ王国",
    "Aceh": "アチェ・スルタン国",
    "Tuʻi Tonga Empire": "トゥイ・トンガ帝国",
}

# 地域モード用の区分。モスクワ大公国のみヨーロッパと東アジア・東南アジアの
# 両方に属する(他の年代版のロシアと同じ扱い)。
REGIONS = {
    "europe": [
        "Sweden", "Poland-Llituania", "Denmark-Norway", "Holy Roman Empire",
        "France", "Spain", "England and Ireland", "Scotland", "Prussia",
        "Habsburg Netherlands", "Dutch Republic", "Swiss Confederation",
        "Papal States", "Venice", "Florence", "Milan", "Sicily", "Sardinia",
        "Savoy", "Naples", "Genoa", "Crimean Khanate", "Tsardom of Muscovy",
    ],
    "africa": [
        "Bornu-Kanem", "Ethiopia", "Madagascar", "Watassid Morocco", "Darfur",
        "Luba", "Adal", "Senegal", "Lunda", "Hausa States", "Mwenemutapa",
        "Wadai", "Bagirmi", "Congo", "Benin", "Songhai",
    ],
    "americas": [
        "Vice Royalty of New Spain", "Cuba (Spain)", "Hispaniola (Spain)",
    ],
    "wsasia": [
        "Ottoman Empire", "Safavid Empire", "Tibet", "Oman", "Mughal Empire",
        "Quazaq Khanate", "Khiva Khanate", "Nogai Horde", "Vijayanagara",
        "Rajputana", "Bengal", "Bijapur", "Golkonda", "Ahmadnagar", "Orissa",
        "Saylan",
    ],
    "easia": [
        "Ming Chinese Empire", "Japan (Warring States)", "Korea", "Đại Việt",
        "Ayutthaya", "Cambodia", "Laos", "Lan Na", "Shan states", "Pegu",
        "Malacca", "Aceh", "Tsardom of Muscovy",
    ],
    "oceania": [
        "Tuʻi Tonga Empire",
    ],
}
COUNTRY_REGIONS = {}
for region, names in REGIONS.items():
    for n in names:
        COUNTRY_REGIONS.setdefault(n, []).append(region)

# 地図上のラベル用の短縮表記(長すぎてピース内に収まらない名前だけ上書き)
LABEL_JA_SHORT = {
    "Tsardom of Muscovy": "モスクワ大公国", "Poland-Llituania": "ポーランド",
    "England and Ireland": "イングランド", "Habsburg Netherlands": "スペイン領ネーデルラント",
    "Dutch Republic": "ネーデルラント", "Crimean Khanate": "クリミア・ハン国",
    "Watassid Morocco": "モロッコ", "Vice Royalty of New Spain": "ヌエバスペイン",
    "Hispaniola (Spain)": "イスパニョーラ", "Safavid Empire": "サファヴィー朝",
    "Vijayanagara": "ヴィジャヤナガル", "Rajputana": "ラージプート",
    "Japan (Warring States)": "日本(戦国)", "Laos": "ラーンサーン",
    "Tuʻi Tonga Empire": "トンガ帝国",
}


def project(lon, lat):
    return (lon, -lat)


def ring_area_and_bbox(ring):
    area = 0.0
    minx = miny = float("inf")
    maxx = maxy = float("-inf")
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]
        area += x1 * y2 - x2 * y1
        minx = min(minx, x1); maxx = max(maxx, x1)
        miny = min(miny, y1); maxy = max(maxy, y1)
    return abs(area) / 2.0, (minx, miny, maxx, maxy)


def largest_part(proj_polygons):
    """複数島/飛び地からなる国の中で最大の陸塊(外周ring)の面積とbboxを返す"""
    best_area, best_bbox = -1.0, None
    for poly in proj_polygons:
        outer = poly[0]
        area, bbox = ring_area_and_bbox(outer)
        if area > best_area:
            best_area, best_bbox = area, bbox
    return best_area, best_bbox


def total_area(proj_polygons):
    total = 0.0
    for poly in proj_polygons:
        outer_area, _ = ring_area_and_bbox(poly[0])
        hole_area = sum(ring_area_and_bbox(r)[0] for r in poly[1:])
        total += outer_area - hole_area
    return total


def point_in_polygons(pt, proj_polygons):
    x, y = pt
    for poly in proj_polygons:
        crossings = 0
        for ring in poly:
            n = len(ring)
            for i in range(n):
                x1, y1 = ring[i]
                x2, y2 = ring[(i + 1) % n]
                if (y1 > y) != (y2 > y):
                    xin = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
                    if x < xin:
                        crossings += 1
        if crossings % 2 == 1:
            return True
    return False


def dist_point_segment(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    if dx == 0 and dy == 0:
        return math.hypot(px - x1, py - y1)
    t = ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    cx, cy = x1 + t * dx, y1 + t * dy
    return math.hypot(px - cx, py - cy)


def min_dist_to_boundary(pt, proj_polygons):
    x, y = pt
    best = float("inf")
    for poly in proj_polygons:
        for ring in poly:
            n = len(ring)
            for i in range(n):
                x1, y1 = ring[i]
                x2, y2 = ring[(i + 1) % n]
                d = dist_point_segment(x, y, x1, y1, x2, y2)
                if d < best:
                    best = d
    return best


def visual_center(proj_polygons, search_bbox):
    """search_bbox(=最大陸塊のbbox)の範囲内だけをグリッド探索して、
    ポリゴン内部で最も縁から遠い点を求める(飛び地・日付変更線越えでも暴走しない)"""
    minx, miny, maxx, maxy = search_bbox
    best_pt = [(minx + maxx) / 2, (miny + maxy) / 2]
    best_score = -1.0

    def search(cx0, cy0, cx1, cy1, steps):
        nonlocal best_pt, best_score
        for i in range(steps + 1):
            for j in range(steps + 1):
                x = cx0 + (cx1 - cx0) * i / steps
                y = cy0 + (cy1 - cy0) * j / steps
                if point_in_polygons((x, y), proj_polygons):
                    d = min_dist_to_boundary((x, y), proj_polygons)
                    if d > best_score:
                        best_score = d
                        best_pt = [x, y]

    search(minx, miny, maxx, maxy, 20)
    span_x, span_y = (maxx - minx), (maxy - miny)
    for factor in (0.22, 0.07):
        wx, wy = max(span_x * factor, 1e-6), max(span_y * factor, 1e-6)
        bx, by = best_pt
        search(bx - wx, by - wy, bx + wx, by + wy, 12)

    return best_pt


def multipolygon_to_proj_polygons(coords):
    """GeoJSON MultiPolygonのcoordinatesを投影済み[[ring,...],...]に変換"""
    polygons = []
    for poly in coords:
        rings = [[project(lon, lat) for lon, lat in ring] for ring in poly]
        polygons.append(rings)
    return polygons


def boundary_to_polylines(geom, min_area=0.0):
    """shapelyのunion結果(Polygon/MultiPolygon)のboundaryを、
    キャンバス描画用の点列リストに変換する(内部境界=国境は含まれない)。
    min_area未満の小片(bufferで埋めきれなかった隙間の残骸など)は除外する。"""
    lines = []

    def add_ring(coords):
        lines.append([list(project(lon, lat)) for lon, lat in coords])

    polys = geom.geoms if geom.geom_type == "MultiPolygon" else [geom]
    for poly in polys:
        if poly.area < min_area:
            continue
        add_ring(list(poly.exterior.coords))
        for interior in poly.interiors:
            add_ring(list(interior.coords))
    return lines


def main():
    src = json.load(open(os.path.join(BASE, "world_1600.geojson"), encoding="utf-8"))
    feats = src["features"]

    named = defaultdict(list)  # name -> list of raw MultiPolygon coordinate lists
    named_props = {}
    all_shapes = []

    for f in feats:
        name = f["properties"].get("NAME")
        coords = f["geometry"]["coordinates"]  # 全featureがMultiPolygon
        if name:
            named[name].append(coords)
            named_props[name] = f["properties"]
        all_shapes.append(shape(f["geometry"]))

    missing_ja = []
    countries_out = []
    excluded_polygons = []  # 採用しなかった領域も陸地としては背景に残す
    for name, coord_groups in named.items():
        merged_coords = [poly for group in coord_groups for poly in group]
        proj_polygons = multipolygon_to_proj_polygons(merged_coords)

        if name not in INCLUDE_NAMES:
            excluded_polygons.append(proj_polygons)
            continue

        if name not in NAME_JA:
            missing_ja.append(name)

        area = total_area(proj_polygons)
        _, main_bbox = largest_part(proj_polygons)
        minx, miny, maxx, maxy = main_bbox
        centroid = [(minx + maxx) / 2, (miny + maxy) / 2]
        label_pt = visual_center(proj_polygons, main_bbox)

        props = named_props[name]
        countries_out.append({
            "id": name,
            "name": name,
            "nameJa": NAME_JA.get(name, name),
            "labelJa": LABEL_JA_SHORT.get(name, NAME_JA.get(name, name)),
            "regions": COUNTRY_REGIONS.get(name, []),
            "abbrev": props.get("ABBREVN") or name,
            "polygons": proj_polygons,
            "bbox": [minx, miny, maxx, maxy],
            "centroid": centroid,
            "labelPoint": label_pt,
            "area": area,
        })

    countries_out.sort(key=lambda c: -c["area"])

    # NAMEなしのfeatureは元々存在しない(このデータセットは全featureにNAMEがある)。
    # 不採用の国はすべて excluded_polygons に入っている。
    neutral_out = excluded_polygons

    # 全ランドをunionして海岸線(=国境を含まない外周)を抽出。
    # このデータセットは隣接国同士の境界が厳密に一致していない(小さな隙間がある)ため、
    # 素直にunionすると隙間の分だけ大量の細切れポリゴン(ノイズ線)が残ってしまう。
    # 一度太らせてからunionし、同じ分だけ痩せさせる("buffer-unbuffer")ことで
    # 小さな隙間を埋めてから外周を抽出する。
    buf = 0.2
    grown = [s.buffer(buf, join_style=2) for s in all_shapes]
    world_union = unary_union(grown).buffer(-buf, join_style=2)
    outline = boundary_to_polylines(world_union, min_area=0.3)

    data = {
        "countries": countries_out,
        "neutralLand": neutral_out,
        "outline": outline,
    }

    out_dir = os.path.join(BASE, "..", "js")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "data.js")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("// 自動生成ファイル (convert.py で生成) 手動編集しないこと\n")
        f.write("const GAME_DATA = ")
        json.dump(data, f, ensure_ascii=False)
        f.write(";\n")

    print(f"countries: {len(countries_out)}")
    print(f"excluded (kept as background): {len(excluded_polygons)}")
    print(f"neutral land pieces: {len(neutral_out)}")
    print(f"outline polylines: {len(outline)}")
    print(f"wrote {out_path}")
    if missing_ja:
        print(f"WARNING: missing NAME_JA for {len(missing_ja)}: {missing_ja}")
    missing_region = [c["name"] for c in countries_out if not c["regions"]]
    if missing_region:
        print(f"WARNING: missing region assignment for {len(missing_region)}: {missing_region}")
    unknown_include = INCLUDE_NAMES - set(named.keys())
    if unknown_include:
        print(f"WARNING: INCLUDE_NAMES not found in source data: {sorted(unknown_include)}")


if __name__ == "__main__":
    main()
