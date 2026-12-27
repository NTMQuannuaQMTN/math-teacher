"""Combinatorics solver guidance: counting, pigeonhole, invariants, parity, case analysis, constructions."""

GUIDANCE = """Combinatorics:
- Define precisely what is being counted; apply the rule of sum / rule of product with each case named.
- Pigeonhole (Dirichlet): name the pigeons and the holes and the count that forces the conclusion.
- Invariants: state the quantity, prove it is unchanged by every allowed move, compare start and target.
- Extremal or "maximum" problems need both a bound and a construction that attains it.
- Draw small boards/tables as LaTeX arrays when they make the argument clearer.
- Do not use graph theory vocabulary; describe the situation with people, cells, games directly.
- Probability (lớp 9): list the sample space Ω = {…} and its size, state that the outcomes are equally likely
  ("đồng khả năng"), list the outcomes favourable to the event, then P(A) = (favourable)/(total) as a reduced
  fraction. No formulas beyond counting.
- Double counting: state the two counts and the equation at once ("đếm số cặp quen nhau theo hai cách: $4a = 3b$"),
  then what it gives ("$4a \\vdots 3$, mà $(4; 3) = 1$ nên $a \\vdots 3$").
- A construction for a whole family ("với mọi n ≥ …"): transform one known example (add the same number to every
  entry, multiply every entry) and say why each condition still holds, instead of solving for new entries.
- Statistics: frequency and relative frequency, e.g. "tần số tương đối của nhóm [12; 16) là 75/300.100% = 25%".
"""
