"""Small reproducible transcript checks. Use blind labels before revealing order."""

import random
import sys

from app.modules.clipping.services import rank

CASES = [
    (
        "Gaming",
        "action",
        [
            "At sunrise the squad crossed the river and picked up the supplies we needed.",
            "The enemy closed off the river so our squad escaped through a drainage pipe.",
            "The final scoreboard listed the names of every team that entered the tournament.",
        ],
    ),
    (
        "Technology",
        "demo",
        [
            "The new model arrives in a cardboard box with two different charging cables.",
            "The laptop ran cooler because raising the back gave the fans a clear intake.",
            "We placed the two review units together and took pictures of them outside.",
        ],
    ),
    (
        "Gaming",
        "resolve",
        [
            "A grenade broke the door and the entire squad ran upstairs to the roof.",
            "The enemy surrounded our last player but she escaped and won the round.",
            "We found our first upgrade after the captain opened the second supply chest.",
        ],
    ),
    (
        "Technology",
        "context",
        [
            "The presenter placed a phone on the desk and opened the weather widget.",
            "We reduced startup time because the app now loads photos after you sign in.",
            "The home screen has a small icon with a green border and white letters.",
        ],
    ),
    (
        "Gaming",
        "action",
        [
            "हम सुबह नदी के पास रुके और अपनी टीम के साथ खाना खाया।",
            "दुश्मन ने पुल पर हमला किया तो हम सुरंग से बच निकले।",
            "हमने शाम को अपने दोस्तों के साथ सारे नक्शे दोबारा देखे।",
        ],
    ),
    (
        "Technology",
        "demo",
        [
            "Aaj humne naye phone ka box khola aur andar ka saara samaan dekha.",
            "Battery saver se screen ki brightness kam hui isliye phone do ghante aur chala.",
            "Naye phone ke saath hume ek cover aur ek charging cable mili.",
        ],
    ),
]


def pairs():
    rng = random.Random(42)
    for i, (niche, code, lines) in enumerate(CASES, 1):
        cues = [dict(start=12 * j, end=12 * j + 9.5, text=line) for j, line in enumerate(lines)]
        frames = [dict(level=0.02, motion=4, faces=[], cut=False) for _ in range(36)]
        options = dict(genre="Commentary", length=10, limit=3, brief={"category": niche})
        order = [False, True]
        rng.shuffle(order)
        print(i, niche, code)
        for label, enabled in zip("AB", order, strict=True):
            results = rank(
                frames, cues, len(frames), options | dict(personalize=enabled, creatorRules=[code])
            )
            print(
                label,
                enabled if "--reveal" in sys.argv else "",
                lines[round(results[0]["start"] / 12)] if results else "abstain",
            )


if __name__ == "__main__":
    pairs()
