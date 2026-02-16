"""Debug title matching."""
import re

# YouTube Studio titles (dirty)
yt_titles = [
    "0:24\n      \n    \n  \n\n  \n  \n\n  \n  \n\n\n            Cringe Reaction WTF!",
    "41:47\n      \n    \n  \n\n  \n  \n\n  \n  \n\n\n            How a $10 Gas Station Supplement Ruined His Life",
    "0:21\n      \n    \n  \n\n  \n  \n\n  \n  \n\n\n            Pulled Over & Insurance FAIL! (Reaction)",
    "1:24\n      \n    \n  \n\n  \n  \n\n  \n  \n\n\n            Bathroom Caught! Cringe Reaction",
]

# DB content names
db_names = [
    "Cringe Reaction WTF!.mp4",
    "Bathroom Caught! Cringe Reaction.mp4",
    "Pulled Over & Insurance FAIL! (Reaction)",
    ".mp4",  # Gas Station Supplement has empty filename
]

def clean_title(vtitle):
    """Clean the YouTube Studio title."""
    vtitle_clean = vtitle
    vtitle_clean = re.sub(r'^[\d:]+\s*', '', vtitle_clean)
    vtitle_clean = ' '.join(vtitle_clean.split()).strip()
    return vtitle_clean.lower()

print("=== Cleaned YouTube titles ===")
for t in yt_titles:
    print(f"  '{clean_title(t)}'")

print("\n=== DB content names (lower) ===")
for n in db_names:
    cleaned = n.replace('.mp4', '').replace('.mkv', '').replace('.mov', '').lower().strip()
    print(f"  '{cleaned}'")

print("\n=== Matching test ===")
for yt in yt_titles:
    yt_clean = clean_title(yt)
    print(f"\nYouTube: '{yt_clean}'")

    for db in db_names:
        db_clean = db.replace('.mp4', '').replace('.mkv', '').replace('.mov', '').lower().strip()

        # Check substring
        if yt_clean in db_clean or db_clean in yt_clean:
            print(f"  -> SUBSTRING MATCH: '{db_clean}'")
            break

        # Check word overlap
        yt_words = set(w for w in yt_clean.split() if len(w) > 3)
        db_words = set(w for w in db_clean.split() if len(w) > 3)
        if yt_words and db_words:
            overlap = len(yt_words & db_words)
            if overlap >= min(2, len(yt_words)):
                print(f"  -> WORD OVERLAP ({overlap}): '{db_clean}'")
                print(f"     yt_words={yt_words}")
                print(f"     db_words={db_words}")
                break
    else:
        print(f"  -> NO MATCH")
