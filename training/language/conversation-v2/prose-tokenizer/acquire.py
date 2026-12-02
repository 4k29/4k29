"""Collect fixed original revisions using the prior study's public reader."""
from concurrent.futures import ThreadPoolExecutor
import runpy
from common import BASE, save

get = runpy.run_path(str(BASE / 'prose-context-fit/acquire.py'))['get']
TITLES = '''おにぎり 茶漬け おから 卵焼き 卵かけご飯 目玉焼き 白玉団子 ずんだ 餡 湯豆腐 冷奴 豆乳 湯葉 高野豆腐 油揚げ 厚揚げ 豆腐よう 卵豆腐 塩蔵 干物 一夜干し 燻製 ジャム 砂糖漬け 甘露煮 酸洗い 砥石 包丁研ぎ 料理ばさみ 菜箸 すり鉢 すりこぎ おろし金 鬼おろし 麺棒 ケトル サイフォン コーヒードリッパー コーヒーミル 急須 片口 徳利 常夜灯 間接照明 電気スタンド テーブルクロス 風呂敷 手ぬぐい 落とし蓋 折り紙 紙飛行機 ブックカバー しおり 紙袋 牛乳パック 葉書 切手 万華鏡 シャボン玉 凧 編み物 鍵針 毛糸 棒針 刺し子 刺繍 キルト パッチワーク フェアアイル 洋裁 和裁 糸巻き 洗濯板 洗濯ばさみ 布巾 灰汁 石鹸 湯たんぽ 火鉢 行火 足湯 手水鉢 枯山水 飛石 敷石 竹垣 生垣 盆栽 苔玉 生け花 押し花 ドライフラワー 水耕栽培 挿し木 間引き 支柱 接ぎ木 花瓶 植木鉢 プランター じょうろ スコップ 雨水 植物標本 夏野菜 菜園 家庭菜園 円筒埴輪 土偶 陶板 木彫り 寄木細工 指物 組子細工 欅 杉板 木ねじ 木槌 金槌 釘抜き のこぎり 糸鋸 かんな 墨壺 下げ振り 錐 たがね 藁葺き 水槽 楽譜 音叉 拍子木 カホン ハーモニカ バスドラム 木魚 竹簡 絵馬 短冊 俳句 川柳 ちぎり絵 切り絵 ペーパークラフト 便箋 封筒 筆箱 ガラスペン ペン先 色紙 透明水彩 不透明水彩 木炭紙 筆洗 額縁 ガラス工芸 吹きガラス ビードロ ステンドグラス 砂絵 砂型 鋳型'''.split()

if __name__ == '__main__':
    with ThreadPoolExecutor(max_workers=10) as pool:
        rows = list(pool.map(get, TITLES))
    save('ACQUIRED.json', rows)
    print('Revision sources:', sum('paragraphs' in row for row in rows))
