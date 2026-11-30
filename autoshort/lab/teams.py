"""Swappable team sets for the fortune format (12 zodiac signs, 16 MBTI types).

A team set is only data: names, colours and the title text. The simulation in
fortune_war.py works with any number of teams, so adding a new set (blood types,
Chinese zodiac, ...) means adding one TeamSet here.
"""
from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class Member:
    name: str
    color: tuple[int, int, int]
    icon: str = ""  # drawn in the team's ball on the ranking (zodiac symbol, or short label)


@dataclass(frozen=True)
class TeamSet:
    key: str
    label: str  # e.g. "12星座"
    members: tuple[Member, ...]


ZODIAC = TeamSet("zodiac", "12星座", (
    Member("おひつじ座", (255, 72, 72), "♈"),
    Member("おうし座", (120, 200, 80), "♉"),
    Member("ふたご座", (255, 220, 60), "♊"),
    Member("かに座", (190, 200, 230), "♋"),
    Member("しし座", (255, 150, 30), "♌"),
    Member("おとめ座", (255, 150, 200), "♍"),
    Member("てんびん座", (110, 230, 210), "♎"),
    Member("さそり座", (150, 40, 170), "♏"),
    Member("いて座", (90, 120, 255), "♐"),
    Member("やぎ座", (150, 110, 70), "♑"),
    Member("みずがめ座", (40, 200, 255), "♒"),
    Member("うお座", (200, 140, 255), "♓"),
))

MBTI = TeamSet("mbti", "MBTI16タイプ", (
    # Analysts (purple), diplomats (green), sentinels (blue), explorers (yellow), with shades.
    Member("INTJ", (150, 90, 220), "NT"),
    Member("INTP", (190, 140, 255), "NT"),
    Member("ENTJ", (120, 60, 180), "NT"),
    Member("ENTP", (225, 120, 240), "NT"),
    Member("INFJ", (60, 170, 90), "NF"),
    Member("INFP", (130, 220, 110), "NF"),
    Member("ENFJ", (40, 210, 170), "NF"),
    Member("ENFP", (190, 240, 90), "NF"),
    Member("ISTJ", (50, 110, 220), "ST"),
    Member("ISFJ", (100, 180, 255), "SF"),
    Member("ESTJ", (30, 70, 160), "ST"),
    Member("ESFJ", (60, 220, 240), "SF"),
    Member("ISTP", (240, 190, 40), "ST"),
    Member("ISFP", (255, 140, 60), "SF"),
    Member("ESTP", (255, 80, 70), "ST"),
    Member("ESFP", (255, 120, 180), "SF"),
))

TEAM_SETS = {"zodiac": ZODIAC, "mbti": MBTI}

# One-line fortunes, by how well the sign did. Short enough for one line on screen.
FORTUNES_GOOD = (
    "思いがけない幸運が舞い込む日",
    "願いごとが叶いやすい一日",
    "直感を信じると大成功",
    "人気運が最高潮！",
    "新しい挑戦が大当たり",
    "金運アップ！うれしい臨時収入",
    "笑顔が最高の幸運を呼ぶ",
    "何をやってもうまくいく日",
)
FORTUNES_MID = (
    "コツコツ続けると報われる",
    "友だちとの会話にヒントあり",
    "いつもと違う道で小さな発見",
    "早起きすると運気上昇",
    "身の回りの整理で気分スッキリ",
    "温かい飲み物でほっとひと息",
    "感謝の言葉が運を開く",
    "好きな音楽で運気チャージ",
    "丁寧な言葉づかいが吉",
    "ランチは新しいお店が吉",
)
FORTUNES_LOW = (
    "焦らずゆっくりが吉",
    "出かける前に忘れ物チェック",
    "無理せず早めに休もう",
    "うっかりミスに気をつけて",
    "深呼吸すれば大丈夫",
    "人の話を最後まで聞くと吉",
    "明日に向けて力をためる日",
)


def fortunes_for(n: int, seed: int) -> list[str]:
    """One distinct line per rank: the top quarter good, the bottom quarter gentle warnings."""
    rng = random.Random(seed + 77_000)
    top = max(1, round(n / 4))
    low = max(1, round(n / 4))
    mid = n - top - low
    return (rng.sample(FORTUNES_GOOD, top) + rng.sample(FORTUNES_MID, mid) + rng.sample(FORTUNES_LOW, low))
