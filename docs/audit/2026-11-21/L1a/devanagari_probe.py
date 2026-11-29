"""L1a Part A: how the shared text normalisation treats Hindi (Devanagari). Offline, no network, no model."""
import os, sys
sys.path.insert(0, os.getcwd())
from graph.normal import Normal
from graph.questions.dedupe import QuestionDeduper, _WORD, StemHash
from graph.validators.base import TextRules

print("Normal.text on Devanagari (vowel signs and virama are not \\w, so they become spaces):")
for s in ["जल चक्र", "वाष्पीकरण", "संघनन", "वर्षण", "जल", "जाल", "जील", "कक्षा"]:
    print(f"  {s!r:14} -> {Normal.text(s)!r}")
print("distinct names that collide:", Normal.text("जाल") == Normal.text("जील"), "(जाल net / जील)")
print("TextRules.mentions(text without the concept, concept):")
print("  hi:", TextRules.mentions("बादल बनते हैं और वर्षा होती है", "वाष्पीकरण"), " (expected False)")
print("  en:", TextRules.mentions("Clouds form and rain falls", "evaporation"), " (expected False)")
print("catch-all rule on non-English options:")
for o in ["उपर्युक्त सभी", "इनमें से कोई नहीं", "todas las anteriores", "toutes les réponses ci-dessus", "Both of them are equal"]:
    print(f"  {o!r:34} rejected={bool(TextRules.CATCH_ALL.search(o))}")
pairs = [("जल चक्र में वाष्पीकरण किस कारण से होता है?", "जल चक्र में संघनन किस कारण से होता है?"),
         ("बादल बनने की प्रक्रिया को क्या कहते हैं?", "पानी के भाप बनने की प्रक्रिया को क्या कहते हैं?"),
         ("What is the process of cloud formation called?", "What is the process of water turning into vapour called?")]
d = QuestionDeduper()
print("retake dedupe (Jaccard of _WORD tokens; NEAR = 0.8):")
for a, b in pairs:
    wa, wb = (frozenset(_WORD.findall(StemHash.normalise(x))) for x in (a, b))
    print(f"  {round(len(wa & wb) / len(wa | wb), 2)} dropped={bool(d.fresh([{'question': b}], [a]).dropped)} :: {b}")
