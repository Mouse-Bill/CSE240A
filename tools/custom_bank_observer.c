/* Build this observer in place of predictor.c for diagnostic runs. */
#define init_predictor init_unobserved
#define train_predictor train_unobserved
#include "../src/predictor.c"
#undef train_predictor
#undef init_predictor

static unsigned long long finalSource[BANKS + 1], primarySource[BANKS + 1];
static unsigned long long fullOnlyCorrect, shortOnlyCorrect, bothWrong;

static void
print_observations(void)
{
  for (int i = 0; i <= BANKS; ++i)
    fprintf(stderr, "%llu %llu ", finalSource[i], primarySource[i]);
  fprintf(stderr, "%llu %llu %llu\n", fullOnlyCorrect, shortOnlyCorrect, bothWrong);
}

static int
observed_source(const CustomLookup *lookup, int limit)
{
  int primary = -1;
  int alternate = -1;
  for (int bank = 0; bank < limit; ++bank) {
    uint16_t entry = *lookup->entry[bank];
    if ((entry & VALID_BIT) && (entry >> TAG_SHIFT) == lookup->tag[bank]) {
      alternate = primary;
      primary = bank;
    }
  }
  if (primary >= 0) {
    uint16_t entry = *lookup->entry[primary];
    if (!(entry & USE_MASK) && weak_tagged_counter(entry) &&
        alternatePreference >= 8)
      return alternate;
  }
  return primary;
}

static uint8_t
observed_direction(const CustomLookup *lookup, int source)
{
  return source < 0 ? direction(base_counter(lookup->baseIndex))
                    : tagged_direction(*lookup->entry[source]);
}

static void
observe(const CustomLookup *lookup, uint8_t outcome)
{
  int full = observed_source(lookup, BANKS);
  int shortSource = observed_source(lookup, 4);
  if (observed_direction(lookup, full) != lookup->prediction)
    abort();
#ifdef CSE240A_RECORD_BANK_EVENTS
  /* The runner separates these fixed-width events from the summary. */
  fputc('0' + 2 * (full + 1) + outcome, stderr);
#endif
  ++finalSource[full + 1];
  ++primarySource[lookup->provider + 1];

  int fullCorrect = lookup->prediction == outcome;
  int shortCorrect = observed_direction(lookup, shortSource) == outcome;
  fullOnlyCorrect += fullCorrect && !shortCorrect;
  shortOnlyCorrect += shortCorrect && !fullCorrect;
  bothWrong += !shortCorrect && !fullCorrect;
}

void
init_predictor(void)
{
  init_unobserved();
  if (bpType == CUSTOM && atexit(print_observations) != 0)
    abort();
}

void
train_predictor(uint32_t pc, uint8_t outcome)
{
  if (bpType == CUSTOM) {
    CustomLookup lookup = custom_lookup(pc);
    observe(&lookup, outcome);
  }
  train_unobserved(pc, outcome);
}
