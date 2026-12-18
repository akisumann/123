#!/usr/bin/env python3
"""戦闘判定のダイスを実際に振るツール(`rules/03_combat_system.md`)。

戦闘は毎ターン「スキルLv d ステータスランク」を実際に振り、数値を明示してから
描写する決まりだが、ここが最も省略されやすい。ステータス表とスキル表を
`characters/npcs/`から読み、出目を一つずつ表示するので、雰囲気で数字を作れなくなる。

出目は毎回変わる本物の乱数(街の配置と違い、戦闘は再現しない)。

使い方:
    python3 tools/battle_roll.py --enemy 骨鳴り墓原 \\
        --act 天雷:超遠隔照準:DEX --act ツバキ:鎖鎌術:DEX --act 氷室:氷装甲:DEF
    python3 tools/battle_roll.py --enemy 50 --act 唯一:広範囲斬撃:DMG --mob 30x3
    python3 tools/battle_roll.py --who 天雷          # その人のステータスとスキルを一覧

`--enemy`は**舞台の名前で指定するのが基本**(赤牙森林・骨鳴り墓原など)。敵戦況値は
敵の見た目ではなく舞台のLv帯で決まるため(rules/03「敵戦況値は舞台のLv帯に合わせて
選ぶ」)、「大型だから80」と分類から入ると、中級の採取地へ上位の数字を置く事故が起きる。
"""
from __future__ import annotations
import argparse
import os
import random
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NPC_DIR = os.path.join(ROOT, "characters", "npcs")
# 主人公(rules/12「置き場所」)。NPC名簿とは別の場所に置かれるが、判定は同じように振る
PC_DIR = os.path.join(ROOT, "characters")

RANK_DIE = {"S": 7, "A": 6, "B": 5, "C": 4, "D": 3, "E": 2, "F": 1}
STATS = ["HP", "MP", "DMG", "DEF", "IQ", "SPD", "DEX"]
# 旧名との対応(ATK→DMG、INT→IQ)。旧表記のファイル・指定も同じものとして読む
STAT_ALIAS = {"ATK": "DMG", "INT": "IQ"}

# 敵戦況値の目安(rules/03)
ENEMY_LEVEL = {"小型魔物の群れ": 30, "通常モンスター集団": 50, "大型魔物": 80,
               "強力なボス": 120, "災害級存在": 200}

# 舞台のLv帯から引く用(rules/03「敵戦況値は舞台のLv帯に合わせて選ぶ」)。
# 敵の見た目(大型/群れ)ではなく、舞台のLv帯が敵戦況値を決める。
ZONE_LEVEL = {"さざめき平原": 30, "赤牙森林": 50, "灰岩峡谷": 80, "骨鳴り墓原": 100,
              # ダンジョンは階層で帯が変わる(rules/03「舞台ごとの対応」)。名前だけなら依頼が出る範囲の上側で引く
              "黒硝子遺跡": 50, "忘れられた鉱山": 80, "星喰いの地下神殿": 100,
              "Lv20": 30, "Lv30": 50, "Lv45": 80, "Lv60": 100}
# レベル別モブダイス(rules/03「名前なしの味方」)
MOB_DICE = [(20, 3, 3), (30, 3, 4), (40, 4, 4), (45, 4, 5), (50, 5, 5)]


def char_files() -> list[str]:
    """NPC(characters/npcs/)と主人公(characters/pc_*.md)のファイル。"""
    files = [os.path.join(NPC_DIR, fn) for fn in sorted(os.listdir(NPC_DIR)) if fn.endswith(".md")]
    files += [os.path.join(PC_DIR, fn) for fn in sorted(os.listdir(PC_DIR))
              if fn.startswith("pc_") and fn.endswith(".md")]
    return files


# (推奨下限, 推奨上限)。個々の階や異常個体は --band で指定する。
BANDS = {"さざめき平原": (10, 20), "赤牙森林": (25, 35), "灰岩峡谷": (40, 50),
         "骨鳴り墓原": (55, 65), "黒硝子遺跡": (20, 30), "忘れられた鉱山": (35, 45),
         "星喰いの地下神殿": (60, 70), "捨石丘陵": (10, 20), "雷鳴山地": (25, 35),
         "大モグラ坑道浅層": (20, 30), "大モグラ坑道中層": (35, 45), "大モグラ坑道深層": (50, 60)}
ZONE_LEVEL.update({"捨石丘陵": 30, "雷鳴山地": 50, "大モグラ坑道浅層": 50,
                   "大モグラ坑道中層": 80, "大モグラ坑道深層": 100})
BANDS.update({k: (int(k[2:]),) * 2 for k in ZONE_LEVEL if k.startswith("Lv")})


def parse_band(value):
    m = re.fullmatch(r"(\d+)(?:[-〜～](\d+))?", value)
    if m:
        lo, hi = int(m[1]), int(m[2] or m[1])
        if 1 <= lo <= hi <= 100:
            return lo, hi
    raise argparse.ArgumentTypeError("舞台のLv帯は 25-35 または 30 の形式で指定")


def adjusted_faces(faces, level, band):
    if not band:
        return faces
    lo, hi = band
    return max(1, faces + max(0, level - hi) // 10 - max(0, lo - level) // 10)


def character(query):
    from check_character_stats import find_member_windows, member_label, parse_stats
    matches, exact = [], []
    for path in char_files():
        with open(path, encoding="utf-8") as f:
            text = f.read()
        windows = find_member_windows(text)
        for lv, start, end in windows:
            label = member_label(text, start) if len(windows) > 1 else text.splitlines()[0]
            if query and (query in label or (len(windows) == 1 and query in os.path.basename(path))):
                matches.append((path, int(lv), text[start:end]))
                name = label.split("：")[-1].lstrip("# ").split("(")[0]
                if query in (name, name.split("・")[0]):
                    exact.append(matches[-1])
    matches = exact or matches
    if len(matches) != 1:
        raise ValueError(f"{query}：人物の該当件数 {len(matches)}。個人名を確認してください")
    path, level, section = matches[0]
    stats, _ = parse_stats(section)
    skills = {}
    for m in re.finditer(r"◇\s*(.+?)[\s　]+Lv(\d+)", section):
        skills[m[1].strip()] = int(m[2])
    table = re.search(r"(?m)^\| *スキル名 *\| *Lv *\|.*\n((?:\|.*\n?)+)", section)
    if table:
        for m in re.finditer(r"(?m)^\| *([^|\n]+?) *\| *(?:Lv)?(\d+) *\|", table[1]):
            skills[m[1].strip()] = int(m[2])
    return path, level, stats, skills


def roll(count: int, faces: int) -> tuple[list[int], int]:
    dice = [random.randint(1, faces) for _ in range(count)]
    return dice, sum(dice)


def mob_dice(level: int) -> tuple[int, int]:
    return min(MOB_DICE, key=lambda row: abs(level - row[0]))[1:]


def resolve_act(spec, bonus, band=None):
    parts = spec.split(":")
    if len(parts) != 3 or not all(parts):
        raise ValueError(f"{spec}：書式は 名前:スキル名:ステータス")
    who, skill_q, stat = parts
    stat = STAT_ALIAS.get(stat.upper(), stat.upper())
    _, level, stats, skills = character(who)
    if stats.get(stat) not in RANK_DIE:
        raise ValueError(f"{who}：ステータス{stat}が読めません")
    hit = [skill_q] if skill_q in skills else [k for k in skills if skill_q in k]
    if len(hit) != 1:
        raise ValueError(f"{who}：スキル「{skill_q}」の該当件数 {len(hit)}。所持：{'／'.join(skills)}")
    skill = hit[0]
    lv, rank = skills[skill], stats[stat]
    faces = adjusted_faces(RANK_DIE[rank], level, band)
    dice, total = roll(lv, faces)
    add = bonus.get(who, 0)
    line = (f"- {who}(Lv{level})　{skill}Lv{lv} × {stat}:{rank} → {lv}d{faces}"
            f" = {dice} = {total}")
    if add:
        line += f"　(補正+{add}) = {total + add}"
    return line, total + add


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--act", action="append", default=[],
                    help="行動 `名前:スキル名:ステータス`(複数可)")
    ap.add_argument("--mob", action="append", default=[],
                    help="名前なしの味方 `Lv30x3` の形式(複数可)")
    ap.add_argument("--enemy", default="", help="舞台名または敵戦況値。数値の場合は --band でLv帯を指定")
    ap.add_argument("--bonus", action="append", default=[],
                    help="`名前:+5:理由` ユーザー発案の戦術ボーナス(複数可)")
    ap.add_argument("--who", default="", help="その人物のステータスとスキルを一覧する")
    ap.add_argument("--band", type=parse_band, help="舞台のLv帯。例 25-35、単体なら 40")
    args = ap.parse_args()

    band = args.band or BANDS.get(args.enemy)
    enemy = ZONE_LEVEL.get(args.enemy) or ENEMY_LEVEL.get(args.enemy)
    if args.enemy and not enemy:
        if not args.enemy.isdecimal() or int(args.enemy) <= 0:
            ap.error("舞台名または正の敵戦況値を指定してください")
        enemy = int(args.enemy)
    if args.who:
        try:
            path, level, stats, skills = character(args.who)
        except ValueError as e:
            ap.error(str(e))
        print(f"# {os.path.basename(path)} Lv{level}（補正前）")
        print("ステータス:" + "　".join(f"{k}:{v}(d{RANK_DIE[v]})" for k, v in stats.items()))
        print("スキル:" + "　".join(f"{k}Lv{v}" for k, v in skills.items()))
        return 0

    bonus: dict[str, int] = {}
    reasons = []
    for b in args.bonus:
        p = b.split(":")
        if len(p) < 2 or not re.fullmatch(r"[+]?\d+", p[1]) or p[0] in bonus:
            ap.error("戦術加点は一人一回、名前:+5:理由 の形式で指定してください")
        if not any(act.startswith(p[0] + ":") for act in args.act):
            ap.error(f"加点対象の行動がありません：{p[0]}")
        bonus[p[0]] = int(p[1])
        reasons.append(f"{p[0]}:+{bonus[p[0]]}" + (f"({p[2]})" if len(p) > 2 else ""))

    actors = [act.split(":")[0] for act in args.act]
    if len(set(actors)) != len(actors):
        ap.error("一人の行動は1ターンにつき一つです")
    lines, total = [], 0
    for spec in args.act:
        try:
            line, value = resolve_act(spec, bonus, band)
        except ValueError as e:
            ap.error(str(e))
        lines.append(line)
        total += value
    for spec in args.mob:
        m = re.fullmatch(r"(?:Lv)?(\d+)[x×](\d+)", spec, re.I)
        if not m or not 1 <= int(m[1]) <= 100 or int(m[2]) < 1:
            ap.error("モブは Lv30x3 の形式で指定してください")
        lv, num = int(m.group(1)), int(m.group(2))
        n, f = mob_dice(lv)
        f = adjusted_faces(f, lv, band)
        dice, value = roll(n * num, f)
        lines.append(f"- モブ Lv{lv}×{num}体 → {n * num}d{f} = {dice} = {value}")
        total += value

    print("【このターンの判定】(`rules/03_combat_system.md`)")
    print(f"舞台Lv{band[0]}〜{band[1]}（面数補正込み）" if band else "舞台Lv未指定のため補正なし。指定は --band 25-35 など")
    print("\n".join(lines))
    if reasons:
        print("補正の内訳:" + "／".join(reasons))
    print(f"\n味方の戦況変化値 合計 = {total}")

    if args.enemy:
        if args.enemy in ZONE_LEVEL:
            label = f"{args.enemy}のLv帯相当"
        elif args.enemy in ENEMY_LEVEL:
            label = args.enemy
        else:
            label = f"敵戦況値{enemy}"
        diff = total - enemy
        ratio = abs(diff) / enemy if enemy else 0
        size = "小さい" if ratio < 0.25 else ("中程度" if ratio < 0.75 else "大きい")
        print(f"敵戦況値 = {enemy}({label})")
        print(f"差分 = {diff:+d}　差分は敵戦況値の{ratio * 100:.0f}%＝{size}")
        print("""
差分の読み方(rules/03。ダメージではなく戦況の動き方):
- 小さい…戦況はほとんど変化しない。軽い攻防や小さな有利・不利程度。
- 中程度…戦況が明確に変化する。押し返す、負傷する、包囲される、突破口を開くなど。
- 大きい…戦局が大きく動く。敵主力の崩壊、撤退、制圧、討伐など決定的な出来事。
※上の割合は読み違え防止の目安で、描写の規模は差分の大小に対応させること。
※敵戦況値は敵の見た目(大型/群れ)ではなく**舞台のLv帯**で決める(rules/03)。
　Lv10〜20＝30／Lv21〜35＝50／Lv36〜50＝80／Lv51〜70＝100。
　装備自体の加点はない。観覧中の戦術加点はユーザー発案時のみ。
　Lv帯を超える数字を置く時は「その地域に本来いない異常個体」として描写すること。""")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
