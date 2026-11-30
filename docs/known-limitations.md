# Known limitations

## Recipe search: exact ingredient matching

**What it is.** Recipe search (UC-07, UC-08) compares ingredient names exactly,
after `normalize_ingredient()` has lowercased, trimmed and singularized them. A
recipe ingredient matches only if its normalized name is identical to one the user
has.

**User-visible example.** A user who enters `onion` does not match a recipe that
lists `chopped onion` or `red onion`. That ingredient shows as missing, and the
recipe ranks lower than it should, or not at all.

### Live-data analysis (2026-11-25)

Run on the full TheMealDB dataset: **790 recipes, 8,152 ingredient rows.** For each
pantry word, the table compares recipes found by exact match with the extra
recipes that matching on the *last word* of the name would add.

| Word | Recipes, exact match | Extra recipes, last word only | Main last-word-only names (rows) |
|---|---|---|---|
| egg | 218 | +4 | free-range egg (3), flax egg (1) |
| tomato | 67 | +64 | cherry (17), tinned (14), plum (12), chopped (12) tomato |
| onion | 251 | +90 | spring onion (66), red onion (39), chopped onion (3) |
| garlic | 237 | +5 | minced garlic (4), pickled garlic (1) |
| chicken | 21 | +0 | (none) |
| butter | 177 | +52 | unsalted (32), melted (15), peanut (8), salted (5) butter |
| milk | 120 | +61 | coconut (40), condensed (11), whole (7) milk |
| rice | 35 | +32 | basmati (11), jasmine (9), paella (5), sushi (3) rice |

Exact matching misses many recipes: for tomato and rice it finds only about half.

### Why last-word matching was rejected

- **False positives.** Different ingredients would match: coconut milk (40 rows)
  and condensed milk (11) for milk, peanut butter (8) and vegan butter (1) for
  butter, flax egg (1) for egg.
- **It still misses the real problem cases**, where the ingredient is not the last
  word: garlic clove (56 rows) is garlic, and chicken breast (27), chicken thigh
  (24) and chicken leg (6) are chicken. Last-word matching finds no extra chicken
  recipes at all.

### Possible future work

Most misses are preparation or variety words, not different ingredients. A
better fix is to extend the shared `normalize_ingredient()`, with the team's
agreement:

- strip a tested list of preparation words: chopped, diced, minced, melted,
  tinned, salted/unsalted, free-range;
- add a few aliases, such as garlic clove → garlic.

Changing the shared function, rather than search alone, keeps recipe search, the
pantry and shopping lists consistent. The recipe data would then need to be
loaded again so stored names are re-normalized.

## Recipe filters: meal type and vegetarian tags

TheMealDB gives each recipe a single category, so the loader has to guess
whatever that category doesn't say (#44).

**Vegetarian and Vegan recipes default to the main meal type.** This is an
assumption: most of these recipes are main dishes, but a vegetarian breakfast or
dessert is still filed under main. Without the default, these recipes had no meal
type, so any meal type + diet filter returned nothing.

**Other recipes are tagged vegetarian by keywords.** A recipe outside the
Vegetarian and Vegan categories is tagged vegetarian when it has ingredients and
neither its ingredient names nor its title contain a meat or fish word (the
lists are in `app/themealdb.py`). Words match only as whole words, so "graham"
doesn't count as "ham", and accents are ignored, so "jamón" counts as "jamon".

- Cheeses usually made with animal rennet (parmesan, manchego, gruyère) count as
  vegetarian; mincemeat does not.
- Goat cheese is a known false negative: the word "goat" blocks the tag.
- TheMealDB sometimes leaves the meat or fish out of a recipe's ingredients
  ("Cubano pork belly", "Sushi"). Only the title check catches these, so a recipe
  whose title doesn't name its meat or fish would be tagged wrongly.

On the live data (2026-11-29), this tags 270 more recipes as vegetarian (377 in
total), with no known false positives.

## Recipe details: serving size and cooking times

The Recipe model has `servings`, `prep_time_minutes` and `cook_time_minutes`
columns, but TheMealDB does not provide this data, so they stay empty and the
recipe details page (UC-09) does not show them. Spoonacular has these fields,
but its free tier has a small daily quota and its recipes do not share ids with
TheMealDB, so switching would mean replacing the dataset and the loader. Filling
these columns from a source that provides them is future work.

## Diet filter options

TheMealDB has no data for diets such as gluten-free or dairy-free, so the diet
filter (UC-10) offers vegetarian and vegan only. More options need a data source
that includes that information.
