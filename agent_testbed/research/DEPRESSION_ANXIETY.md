# Depression and anxiety: exercise research (3 Dec 2026, fix 22)

Why: "Depression" and "Anxiety Disorder" are doctor-recorded conditions in
our clinic data (Top 20 list: depression 7 patients, anxiety 4). A
doctor-recorded condition becomes the main condition (fix 19), but we had no
research lines for them, so every exercise said "safe for it, but not aimed
at it". The research is in fact strong.

Not clinically reviewed. Exercise never replaces treatment for depression or
anxiety; the doctor decides.

## What the research says

| Source | What it found | Strength |
|---|---|---|
| **Noetel 2024**, BMJ, network meta-analysis: 218 trials, 14,170 people with depression | Walking or jogging: moderate fall in depression symptoms (g −0.62 vs active controls); yoga −0.55; **strength training** also helped and, with yoga, was the easiest to keep up. More effort (intensity) helped more. The authors suggest exercise as a core treatment alongside therapy and medicine. | Strong for walking; moderate for strength. Critics note the trials are mixed. |
| **Singh 2023**, BJSM, overview of 97 reviews (1,039 trials, 128,119 people) | Physical activity: medium fall in depression (−0.43), **anxiety (−0.42)** and distress (−0.60) compared with usual care; higher intensity better; programmes of 12 weeks or less worked best. | Strong (many reviews) |
| **Gordon 2017**, Sports Medicine: 16 trials, 922 people | **Strength training** lowered anxiety symptoms a small-to-moderate amount (d 0.31); more in healthy people (0.50) than in people with an illness (0.19). | Moderate |
| **Fincham 2023**, Scientific Reports: 12 trials, 785 adults | **Breathing exercises** (breathwork): small-to-medium fall in stress (g −0.35), with small-to-medium effects on anxiety and low mood. Most trials at moderate risk of bias: read with caution. | Low to moderate |

## Our lines (`backend/data/exercise_benefits.csv`)

| Condition | Exercises | Line |
|---|---|---|
| depression | Walking, Marching, Seated Marching, Running | walking or jogging lowered depression symptoms a moderate amount in trials; more effort helped more |
| depression | the 7 strength exercises | strength training lowered depression symptoms in trials, and people kept it up well |
| anxiety | Walking, Marching, Seated Marching, Running | regular physical activity gave a medium fall in anxiety symptoms in trials; more effort helped more |
| anxiety | the 7 strength exercises | strength training gave a small-to-moderate fall in anxiety symptoms in trials |
| both | Slow, Belly, Pursed-lip Breathing | breathing exercises gave a small fall in stress, anxiety and low mood in small trials |

The 7 strength exercises are the same as for obesity: Sit to Stand, Calf
Raise, Seated Knee Straightening, Side Leg Raise, Mini Squat, Glute Bridge,
Wall Push-up. No lines for balance, stretches or circles: no evidence found.

## Open (for the doctor)

- The safety grid ranks for depression and anxiety are the default order
  (Glute Bridge and Dead Bug, floor exercises, rank high). Not changed here.
- Low mood can make starting hard: start small (our doses already do).

## Sources

- Noetel M. et al. Effect of exercise for depression: systematic review and network meta-analysis of randomised controlled trials. BMJ 2024;384:e075847. [PMC10870815](https://pmc.ncbi.nlm.nih.gov/articles/PMC10870815/)
- Singh B. et al. Effectiveness of physical activity interventions for improving depression, anxiety and distress: an overview of systematic reviews. Br J Sports Med 2023;57:1203–1209. [PMC10579187](https://pmc.ncbi.nlm.nih.gov/articles/PMC10579187/)
- Gordon B.R. et al. The effects of resistance exercise training on anxiety: a meta-analysis and meta-regression analysis of randomized controlled trials. Sports Med 2017;47:2521–2532. [PubMed 28819746](https://pubmed.ncbi.nlm.nih.gov/28819746/)
- Fincham G.W. et al. Effect of breathwork on stress and mental health: a meta-analysis of randomised-controlled trials. Sci Rep 2023;13:432. [PMC9828383](https://pmc.ncbi.nlm.nih.gov/articles/PMC9828383/)
