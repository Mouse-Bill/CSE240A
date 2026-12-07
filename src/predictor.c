//========================================================//
//  predictor.c                                           //
//  Source file for the Branch Predictor                  //
//                                                        //
//  Implement the various branch predictors below as      //
//  described in the README                               //
//========================================================//
#include <stdio.h>
#include <string.h>
#include "predictor.h"

//
// TODO:Student Information
//
const char *studentName = "NAME";
const char *studentID   = "PID";
const char *email       = "EMAIL";

//------------------------------------//
//      Predictor Configuration       //
//------------------------------------//

// Handy Global for use in output routines
const char *bpName[4] = { "Static", "Gshare",
                          "Tournament", "Custom" };

int ghistoryBits; // Number of bits used for Global History
int lhistoryBits; // Number of bits used for Local History
int pcIndexBits;  // Number of bits used for PC index
int bpType;       // Branch Prediction Type
int verbose;

static uint32_t globalHistory;
static uint32_t globalMask;
static uint32_t localMask;
static uint32_t pcMask;
static uint8_t *globalCounters;
static uint8_t *localCounters;
static uint8_t *choiceCounters;
static uint32_t *localHistories;

static size_t
table_size(int bits, size_t entrySize)
{
  if (bits < 0 || bits > 32 || bits >= (int)(sizeof(size_t) * 8) ||
      ((size_t)1 << bits) > SIZE_MAX / entrySize) {
    fprintf(stderr, "Unsupported predictor width: %d\n", bits);
    exit(EXIT_FAILURE);
  }
  return (size_t)1 << bits;
}

static void *
allocate_table(size_t entries, size_t entrySize)
{
  void *table = calloc(entries, entrySize);
  if (table == NULL) {
    fprintf(stderr, "Could not allocate predictor table\n");
    exit(EXIT_FAILURE);
  }
  return table;
}

static uint8_t *
counter_table(size_t entries, uint8_t initial)
{
  uint8_t *table = allocate_table(entries, sizeof(*table));
  memset(table, initial, entries);
  return table;
}

static uint8_t
direction(uint8_t counter)
{
  return counter >= WT ? TAKEN : NOTTAKEN;
}

static void
train_counter(uint8_t *counter, uint8_t outcome)
{
  if (outcome == TAKEN && *counter < ST)
    ++*counter;
  else if (outcome == NOTTAKEN && *counter > SN)
    --*counter;
}

static uint32_t
gshare_index(uint32_t pc)
{
  return (pc ^ globalHistory) & globalMask;
}

/* Six tagged banks, indexed by progressively longer global histories. */
enum {
  BANKS = 6,
  INDEX_BITS = 9,
  TAG_BITS = 10,
  BANK_SIZE = 1 << INDEX_BITS,
  BASE_SIZE = 1 << 12,
  CUSTOM_COUNTER_MASK = 7,
  USE_SHIFT = 3,
  USE_MASK = 3 << USE_SHIFT,
  VALID_BIT = 1 << 5,
  TAG_SHIFT = 6,
  AGE_PERIOD = 1 << 18
};

static const unsigned historyLength[BANKS] = {4, 8, 16, 32, 64, 128};
static uint16_t tagged[BANKS][BANK_SIZE];
/* Four 2-bit base counters per byte. */
static uint8_t baseCounters[BASE_SIZE / 4];
static uint64_t customHistory[2];
static uint16_t indexHistory[BANKS];
static uint16_t tagHistory[BANKS];
static uint32_t ageClock;
static uint8_t alternatePreference;

typedef struct {
  uint16_t *entry[BANKS];
  uint16_t tag[BANKS];
  uint32_t baseIndex;
  int provider;
  uint8_t alternate;
  uint8_t primary;
  uint8_t prediction;
} CustomLookup;

static uint8_t
base_counter(uint32_t index)
{
  return (baseCounters[index / 4] >> (2 * (index % 4))) & 3u;
}

static void
train_base(uint32_t index, uint8_t outcome)
{
  unsigned shift = 2 * (index % 4);
  uint8_t *packed = &baseCounters[index / 4];
  uint8_t counter = base_counter(index);
  train_counter(&counter, outcome);
  *packed = (*packed & ~(3u << shift)) | (counter << shift);
}

static uint8_t
tagged_direction(uint16_t entry)
{
  return (entry & CUSTOM_COUNTER_MASK) >= 4 ? TAKEN : NOTTAKEN;
}

static int
weak_tagged_counter(uint16_t entry)
{
  unsigned counter = entry & CUSTOM_COUNTER_MASK;
  return counter == 3 || counter == 4;
}

static CustomLookup
custom_lookup(uint32_t pc)
{
  CustomLookup lookup;
  uint32_t address = pc ^ (pc >> 13);
  lookup.baseIndex = address & (BASE_SIZE - 1);
  lookup.provider = -1;
  lookup.primary = direction(base_counter(lookup.baseIndex));
  lookup.alternate = lookup.primary;

  for (int bank = 0; bank < BANKS; ++bank) {
    uint32_t index = (address ^ (address >> (bank + 1)) ^
                      indexHistory[bank]) & (BANK_SIZE - 1);
    lookup.entry[bank] = &tagged[bank][index];
    lookup.tag[bank] = (address ^ (address >> 7) ^
                        tagHistory[bank]) & ((1u << TAG_BITS) - 1);
    uint16_t entry = *lookup.entry[bank];
    if ((entry & VALID_BIT) && (entry >> TAG_SHIFT) == lookup.tag[bank]) {
      lookup.alternate = lookup.primary;
      lookup.primary = tagged_direction(entry);
      lookup.provider = bank;
    }
  }

  lookup.prediction = lookup.primary;
  if (lookup.provider >= 0) {
    uint16_t entry = *lookup.entry[lookup.provider];
    if (!(entry & USE_MASK) && weak_tagged_counter(entry) &&
        alternatePreference >= 8)
      lookup.prediction = lookup.alternate;
  }
  return lookup;
}

static uint16_t
fold_outcome(uint16_t fold, unsigned width, unsigned length,
             unsigned outgoing, uint8_t outcome)
{
  /* Rotate the fold and XOR out the bit leaving the history window. */
  return (((fold << 1) | (fold >> (width - 1))) ^
          (outgoing << (length % width)) ^ outcome) & ((1u << width) - 1);
}

static void
custom_update_history(uint8_t outcome)
{
  for (int bank = 0; bank < BANKS; ++bank) {
    unsigned last = historyLength[bank] - 1;
    unsigned outgoing = (customHistory[last / 64] >> (last % 64)) & 1u;
    indexHistory[bank] = fold_outcome(indexHistory[bank], INDEX_BITS,
                                      historyLength[bank], outgoing, outcome);
    tagHistory[bank] = fold_outcome(tagHistory[bank], TAG_BITS,
                                    historyLength[bank], outgoing, outcome);
  }
  customHistory[1] = (customHistory[1] << 1) | (customHistory[0] >> 63);
  customHistory[0] = (customHistory[0] << 1) | outcome;
}

static void
custom_train(uint32_t pc, uint8_t outcome)
{
  CustomLookup lookup = custom_lookup(pc);
  if (lookup.provider < 0) {
    train_base(lookup.baseIndex, outcome);
  } else {
    uint16_t *provider = lookup.entry[lookup.provider];
    uint16_t entry = *provider;
    unsigned counter = entry & CUSTOM_COUNTER_MASK;
    if (lookup.primary != lookup.alternate) {
      if (!(entry & USE_MASK) && weak_tagged_counter(entry)) {
        if (lookup.alternate == outcome && alternatePreference < 15)
          ++alternatePreference;
        else if (lookup.primary == outcome && alternatePreference > 0)
          --alternatePreference;
      }
      if (lookup.primary == outcome && (entry & USE_MASK) != USE_MASK)
        entry += 1u << USE_SHIFT;
      else if (lookup.primary != outcome && (entry & USE_MASK))
        entry -= 1u << USE_SHIFT;
    }
    if (outcome == TAKEN && counter < CUSTOM_COUNTER_MASK)
      ++counter;
    else if (outcome == NOTTAKEN && counter > 0)
      --counter;
    *provider = (entry & ~CUSTOM_COUNTER_MASK) | counter;
  }

  if (lookup.prediction != outcome) {
    int first = lookup.provider + 1;
    if (first + 1 < BANKS && (ageClock & 3u) == 0)
      ++first;
    for (int bank = first; bank < BANKS; ++bank) {
      uint16_t *entry = lookup.entry[bank];
      if (!(*entry & USE_MASK)) {
        *entry = (lookup.tag[bank] << TAG_SHIFT) | VALID_BIT |
                 (outcome == TAKEN ? 4u : 3u);
        break;
      }
      *entry -= 1u << USE_SHIFT;
    }
  }

  ageClock = (ageClock + 1) & (AGE_PERIOD - 1);
  if (ageClock == 0) {
    for (int bank = 0; bank < BANKS; ++bank) {
      for (unsigned index = 0; index < BANK_SIZE; ++index) {
        uint16_t *entry = &tagged[bank][index];
        if (*entry & USE_MASK)
          *entry -= 1u << USE_SHIFT;
      }
    }
  }
  custom_update_history(outcome);
}

void
init_predictor(void)
{
  free(globalCounters);
  free(localCounters);
  free(choiceCounters);
  free(localHistories);
  globalCounters = NULL;
  localCounters = NULL;
  choiceCounters = NULL;
  localHistories = NULL;
  globalHistory = 0;

  if (bpType == GSHARE || bpType == TOURNAMENT) {
    size_t entries = table_size(ghistoryBits, sizeof(*globalCounters));
    globalMask = entries - 1;
    globalCounters = counter_table(entries, WN);
    if (bpType == TOURNAMENT) {
      size_t patterns = table_size(lhistoryBits, sizeof(*localCounters));
      size_t branches = table_size(pcIndexBits, sizeof(*localHistories));
      localMask = patterns - 1;
      pcMask = branches - 1;
      localCounters = counter_table(patterns, WN);
      localHistories = allocate_table(branches, sizeof(*localHistories));
      choiceCounters = counter_table(entries, WN);
    }
  } else if (bpType == CUSTOM) {
    memset(tagged, 0, sizeof(tagged));
    memset(baseCounters, WN * 0x55, sizeof(baseCounters));
    memset(customHistory, 0, sizeof(customHistory));
    memset(indexHistory, 0, sizeof(indexHistory));
    memset(tagHistory, 0, sizeof(tagHistory));
    ageClock = 0;
    alternatePreference = 8;
  }
}

uint8_t
make_prediction(uint32_t pc)
{
  switch (bpType) {
    case STATIC:
      return TAKEN;
    case GSHARE:
      return direction(globalCounters[gshare_index(pc)]);
    case TOURNAMENT:
      if (choiceCounters[globalHistory] >= WT)
        return direction(localCounters[localHistories[pc & pcMask]]);
      return direction(globalCounters[globalHistory]);
    case CUSTOM:
      return custom_lookup(pc).prediction;
    default:
      return NOTTAKEN;
  }
}

void
train_predictor(uint32_t pc, uint8_t outcome)
{
  switch (bpType) {
    case GSHARE:
      train_counter(&globalCounters[gshare_index(pc)], outcome);
      break;
    case TOURNAMENT: {
      uint32_t *history = &localHistories[pc & pcMask];
      uint8_t *local = &localCounters[*history];
      uint8_t *global = &globalCounters[globalHistory];
      uint8_t localPrediction = direction(*local);
      if (localPrediction != direction(*global)) {
        /* Taken-side chooser states favor local. */
        train_counter(&choiceCounters[globalHistory], localPrediction == outcome);
      }
      train_counter(local, outcome);
      train_counter(global, outcome);
      *history = ((*history << 1) | outcome) & localMask;
      break;
    }
    case CUSTOM:
      custom_train(pc, outcome);
      return;
    default:
      return;
  }
  globalHistory = ((globalHistory << 1) | outcome) & globalMask;
}
