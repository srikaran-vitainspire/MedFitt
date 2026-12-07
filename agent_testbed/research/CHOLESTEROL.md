# High cholesterol: exercise research (3 Dec 2026, fix 22)

Why: "high cholesterol" in the health history (and "dyslipidemia" in visit
text) gives `high_cholesterol`, which can become the main condition (fix 19).
We had no research line for it.

Not clinically reviewed. Exercise doesn't replace cholesterol medicine; the
doctor decides.

## What the research says

| Source | What it found |
|---|---|
| **Kodama 2007**, Archives of Internal Medicine: 25 trials | Walking-type (aerobic) training raised good (HDL) cholesterol by about 2.5 mg/dL. There seems to be a minimum amount: about 120 minutes a week (as the authors reported). Longer sessions helped most. |

The effect is small. Bad (LDL) cholesterol changes little with exercise
alone, so our line only claims HDL.

## Our lines (`backend/data/exercise_benefits.csv`)

| Exercises | Line |
|---|---|
| Walking, Marching, Seated Marching, Running | regular walking-type exercise raises good (HDL) cholesterol a little, about 2.5 mg/dL, from about 2 hours a week |

No strength line yet: the evidence we found was weaker (to look at later).

## Sources

- Kodama S. et al. Effect of aerobic exercise training on serum levels of high-density lipoprotein cholesterol: a meta-analysis. Arch Intern Med 2007;167(10):999–1008. [PubMed 17533202](https://pubmed.ncbi.nlm.nih.gov/17533202/)
