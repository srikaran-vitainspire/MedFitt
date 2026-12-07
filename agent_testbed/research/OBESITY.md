# Obesity: exercise research

Researched 2026-12-03 for fix 21 (`fixes/21_research_only_whys.md`): the
"Weight: …" line under an exercise is shown only when this research backs
it. Part A is what the evidence says; Part B is the lines we took into
`backend/data/exercise_benefits.csv`. POC values from research, to confirm
with a clinician like the rest of that file.

Scope reminder: obesity in our app is found from the BMI (30 or above) or
the doctor's words; it shapes the plan only through the safety rules (no
floor or high-impact exercise at BMI 30+). Weight loss itself needs diet as
well as exercise; we say nothing about diet.

## Part A: what the evidence says

### How much activity, and what it does to weight

**ACSM position stand 2009** (Donnelly et al., *Medicine & Science in Sports
& Exercise* 41(2):459–471; PubMed 19127177):

- 150–250 minutes a week of moderate activity: **only modest weight loss**.
- More than 250 minutes a week: linked to **clinically significant weight
  loss**.
- Resistance (strength) training alone does little for weight, but it adds
  lean (muscle) mass.

### Belly fat, even without weight loss

**Vissers et al. 2013** (meta-analysis, *PLoS ONE*; PubMed 23409182):
aerobic exercise **without a diet** reduced visceral (belly) fat in
overweight and obese adults, even after 12 weeks; moderate or high intensity
helped most. So walking is worth it even when the scale doesn't move.

### Keeping muscle while losing weight

**Sardeli et al. 2018** (meta-analysis of 6 trials, *Nutrients* 10(4):423;
PMC5946208): in older adults with obesity on a calorie-restricted diet,
diet alone tended to lose muscle; **adding resistance training prevented
that muscle loss**. A 2023 network meta-analysis in adults near retirement
age with overweight or obesity found the same direction (diet plus
resistance or mixed exercise best).

### What has no obesity evidence

Balance, breathing, stretching and mobility exercises: no evidence that they
help weight or body fat. Small core and hand exercises are not the
whole-body strength training the trials used.

## Part B: our lines (`data/exercise_benefits.csv`, condition `obesity`)

| Exercises | Line |
|---|---|
| Walking, March in Place, Seated March, Running | walking-type exercise at 150-250 minutes a week gives modest weight loss, more than 250 minutes gives more, and it lowers belly fat even when weight doesn't change |
| Sit to Stand, Calf Raise, Seated Knee Extension, Standing Hip Abduction, Mini Squat, Glute Bridge, Wall Push-up | strength exercise does little for weight on its own, but it keeps muscle while losing weight with diet |

No lines for balance, breathing, stretch, mobility, Dead Bug, Wall Pelvic
Tilt or Towel Squeeze.

## Sources

1. Donnelly JE et al. ACSM Position Stand: Appropriate physical activity
   intervention strategies for weight loss and prevention of weight regain
   for adults. Med Sci Sports Exerc. 2009;41(2):459–471.
   https://pubmed.ncbi.nlm.nih.gov/19127177/
2. Vissers D et al. The effect of exercise on visceral adipose tissue in
   overweight adults: a systematic review and meta-analysis. PLoS One.
   2013;8(2):e56415. https://pubmed.ncbi.nlm.nih.gov/23409182/
3. Sardeli AV et al. Resistance training prevents muscle loss induced by
   caloric restriction in obese elderly individuals: a systematic review and
   meta-analysis. Nutrients. 2018;10(4):423.
   https://pmc.ncbi.nlm.nih.gov/articles/PMC5946208/
