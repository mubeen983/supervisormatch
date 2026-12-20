"""Generate a small SYNTHETIC dataset in OpenAlex snapshot format, for tests and
for trying the pipeline offline. It is fake data: never report results from it.

  python scripts/make_synthetic.py --out data/synthetic --works 4000
"""
import argparse
import gzip
import json
import random
from pathlib import Path

TOPICS = {
    "T10001": ("Natural Language Processing", "1702", "language model transformer text translation tokens corpus sentiment"),
    "T10002": ("Computer Vision", "1707", "image segmentation detection convolutional pixels video recognition camera"),
    "T10003": ("Reinforcement Learning", "1702", "policy reward agent environment exploration markov robot control"),
    "T10004": ("Network Security", "1705", "intrusion malware attack encryption privacy anomaly firewall threat"),
    "T10005": ("Federated Learning", "1702", "federated clients privacy aggregation edge devices communication heterogeneous"),
}
INSTITUTIONS = [
    ("I1", "Lahore University of Management Sciences", "PK"), ("I2", "NUST Islamabad", "PK"),
    ("I3", "COMSATS University", "PK"), ("I4", "Technical University of Munich", "DE"),
    ("I5", "University of Toronto", "CA"), ("I6", "Monash University", "AU"),
    ("I7", "KAIST", "KR"), ("I8", "University of Edinburgh", "GB"), ("I9", "Stanford University", "US"),
]
FILLER = "we propose novel method results show approach performance dataset experiments evaluation".split()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/synthetic")
    ap.add_argument("--works", type=int, default=4000)
    ap.add_argument("--authors", type=int, default=400)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    rng = random.Random(a.seed)

    authors = []
    for i in range(a.authors):
        start = rng.randint(2008, 2022)
        pk = i < a.authors * 0.4
        home = rng.choice(INSTITUTIONS[:3]) if pk else rng.choice(INSTITUTIONS[3:])
        moved = pk and rng.random() < 0.35
        authors.append({
            "id": f"A{1000 + i}", "name": f"Researcher {i}", "topic": rng.choice(list(TOPICS)),
            "start": start, "home": home,
            "abroad": rng.choice(INSTITUTIONS[3:]) if moved else None,
            "move": rng.randint(start + 1, 2025) if moved else None,
            "senior": rng.random() < 0.3,
        })

    def inst(au, year):
        return au["abroad"] if au["move"] and year >= au["move"] else au["home"]

    out = Path(a.out) / "works"
    out.mkdir(parents=True, exist_ok=True)
    with gzip.open(out / "part_000.gz", "wt") as fh:
        for w in range(a.works):
            lead = rng.choice(authors)
            year = rng.randint(lead["start"], 2026)
            team = [x for x in rng.sample(authors, 6) if x["topic"] == lead["topic"]][:3]
            seniors = [x for x in authors if x["senior"] and x["topic"] == lead["topic"]]
            last = rng.choice(seniors) if seniors else lead
            members = [lead] + [x for x in team if x not in (lead, last)] + ([last] if last is not lead else [])
            tid = lead["topic"]
            tname, sub, words = TOPICS[tid]
            text = rng.sample(words.split(), 5) + [rng.choice(words.split() + FILLER) for _ in range(40)]
            abstract = {}
            for k, wd in enumerate(text):
                abstract.setdefault(wd, []).append(k)
            ships = []
            for k, au in enumerate(members):
                iid, iname, cc = inst(au, year)
                ships.append({
                    "author_position": "first" if k == 0 else ("last" if k == len(members) - 1 else "middle"),
                    "author": {"id": f"https://openalex.org/{au['id']}", "display_name": au["name"], "orcid": None},
                    "institutions": [{"id": f"https://openalex.org/{iid}", "display_name": iname,
                                      "country_code": cc, "type": "education"}],
                    "is_corresponding": k == len(members) - 1,
                })
            fh.write(json.dumps({
                "id": f"https://openalex.org/W{100000 + w}", "title": " ".join(text[:5]).title(),
                "publication_year": year, "cited_by_count": int(rng.expovariate(1 / 15)),
                "type": "article", "language": "en", "abstract_inverted_index": abstract,
                "publication_date": f"{year}-06-01", "doi": None,
                "primary_topic": {"id": f"https://openalex.org/{tid}", "display_name": tname, "score": 0.99,
                                  "subfield": {"id": f"https://openalex.org/subfields/{sub}", "display_name": "AI"},
                                  "field": {"id": "https://openalex.org/fields/17", "display_name": "Computer Science"},
                                  "domain": {"id": "https://openalex.org/domains/3", "display_name": "Physical Sciences"}},
                "authorships": ships,
            }) + "\n")
    print(f"wrote {a.works} synthetic works to {out}")


if __name__ == "__main__":
    main()
