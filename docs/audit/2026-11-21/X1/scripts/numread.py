from graph.questions.types import NumericalType
t = NumericalType()
for s in ["1,5", "1 000", "1,000", "−3", "-3", "3.", ".5", "5 steps", "1/2", "about 5", "5-6", "2e3", "1e400", "nan", "٣", "1.5.2", "12 3", " 7 "]:
    print(repr(s), "->", t.number(s))
