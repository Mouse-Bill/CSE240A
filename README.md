# CSE240A Branch Predictor Project

## Table of Contents
- [CSE240A Branch Predictor Project](#cse240a-branch-predictor-project)
  - [Table of Contents](#table-of-contents)
  - [Introduction](#introduction)
  - [Code Integrity](#code-integrity)
  - [Get Started](#get-started)
  - [Traces](#traces)
  - [Running Your Predictor](#running-your-predictor)
  - [Implementing the Predictors](#implementing-the-predictors)
    - [Gshare](#gshare)
    - [Tournament](#tournament)
    - [Custom](#custom)
    - [Things to Note](#things-to-note)
  - [Grading](#grading)
    - [Grading the Custom Predictor](#grading-the-custom-predictor)
  - [Report Guidelines](#report-guidelines)
  - [Turn-in Instructions](#turn-in-instructions)

## Introduction

As we’ve discussed in class, branch prediction is critical to performance in modern processors. An accurate branch predictor ensures that the front-end of the machine is capable of feeding the back-end with correct-path instructions. Beyond its criticality in processor execution, branch prediction is an interesting problem: how do you make accurate predictions on little data using small, fast hardware structures?

For this project, you will be implementing various branch predictors in a simulated environment. We have provided a starting framework to help you design your predictors. The framework (`main.c`) handles command-line switches as well as reading in the trace files. You will implement your predictors by completing all of the TODOs in the `predictor.c` file. We strongly recommend keeping your changes confined to `predictor.c` so your implementation stays clean and easy to inspect if source code is requested later.

For additional background, refer to the **Lecture 8** video/notes and the **TA discussion session** recording posted on the course website.

## Code Integrity

Please make sure you do not copy a single line of code from any source outside your team—not from other students/teams, not from the web, not from anywhere. We have very sophisticated tools to detect plagiarism. This is a graduate class and we have the highest expectations for academic integrity. Violations will result in severe disciplinary action, including dismissal from the program.

## Get Started

We provide a starting framework (including test traces) on GitHub. You can clone it with:

```bash
git clone [https://github.com/prannoy/CSE240A.git](https://github.com/prannoy/CSE240A.git)
```

Alternatively, you can download it directly from [the GitHub page](https://github.com/prannoy/CSE240A.git).

You have the option to write your project in C, C++, or Python. We only provide a framework written in C and strongly recommend using it. If you choose another supported language, you will need to implement the trace reading and evaluation harness yourself, ensuring that the predictor behavior and reported metrics match the specification in this document.

## Traces

These predictors make predictions based on traces of real programs. Each line in a trace file contains the address of a branch in hex as well as its outcome (`Not Taken = 0`, `Taken = 1`):

```text
<Address> <Outcome>
Sample Trace from int_1:

0x40d7f9 0
0x40d81e 1
0x40d7f9 1
0x40d81e 0
```

We provide **6 test traces** with the starter code for development and final evaluation. We also strongly encourage you to create small custom traces to aid in debugging.

## Running Your Predictor

To build your predictor, run `make` in the `src/` directory of the project. You can then run the program on an uncompressed trace as follows:

```bash
./predictor <options> [<trace>]
```

If no trace file is provided, the predictor will read input from `STDIN`. Because the provided traces are large when uncompressed, they are distributed compressed with `bzip2`. To run your predictor on a compressed trace, use:

```bash
bunzip2 -kc trace.bz2 | ./predictor <options>
```

The available `<options>` are:

```text
  --help       Print usage message
  --verbose    Outputs all predictions made by your
               mechanism (useful for local debugging).
  --<type>     Branch prediction scheme. Available
               types are:
        static
        gshare:<# ghistory>
        tournament:<# ghistory>:<# lhistory>:<# index>
        custom
```

For example, to run a Gshare predictor with 10 bits of history on `int_1.bz2`:

```bash
bunzip2 -kc ../traces/int_1.bz2 | ./predictor --gshare:10
```

## Implementing the Predictors

There are 3 functions that need to be implemented in `predictor.c`: **`init_predictor`**, **`make_prediction`**, and **`train_predictor`**.

```c
void init_predictor();
```
This runs before any predictions are made. Initialize any data structures or state needed for the selected branch predictor `bpType`. All command-line switches are set prior to this function being called.

```c
uint8_t make_prediction(uint32_t pc);
```
Given the PC of a branch, return a prediction of `TAKEN` or `NOTTAKEN`, which will be checked in the main execution loop. Consider separating each predictor's logic into helper functions for readability.

```c
void train_predictor(uint32_t pc, uint8_t outcome);
```
Called immediately after a prediction is made so you can update your predictor's internal state based on the true outcome of the branch.

### Gshare

```text
Configuration:
    ghistoryBits    // Length of Global History kept
```

The Gshare predictor XORs the global history register with the lower bits (same length as `ghistoryBits`) of the branch PC. This XORed value indexes into a 1D Branch History Table (BHT) of 2-bit saturating counters.

### Tournament

```text
Configuration:
    ghistoryBits    // Length of Global History kept
    lhistoryBits    // Length of Local History kept in the PHT
    pcIndexBits     // Number of PC bits used to index the PHT
```

Implement the Tournament Predictor popularized by the Alpha 21264, with one key modification: **all underlying counters must be 2-bit saturating counters** (do NOT use the 3-bit counters used in one of the structures of the original Alpha 21264). Refer to the Alpha 21264 paper for the general architecture. `ghistoryBits` sizes the global and choice predictors, while `lhistoryBits` and `pcIndexBits` size the local predictor.

### Custom

Design your own branch predictor. The two requirements are:
1. Total stored state must **not exceed `(64K + 256)` bits** (i.e., `65,792` bits, **not** bytes).
2. Your custom predictor must outperform both the Gshare and Tournament baselines (see [Grading the Custom Predictor](#grading-the-custom-predictor)).

You must explicitly document and calculate the exact bit usage of every data structure in your custom predictor inside your final report.

### Things to Note

- All history registers must be initialized to `NOTTAKEN` (`0`).
- History registers must be updated by shifting new outcomes into the **least significant bit (LSB)** position:
  ```text
  Ex. 4 bits of history, outcome of next branch is NT
    T NT T NT   <<  NT
    Result: NT T NT NT
  ```
- All 2-bit predictors must be initialized to **`WN` (Weakly Not Taken)** and follow these state transitions:
  ```text
          NT      NT      NT
        ----->  ----->  ----->
      ST      WT      WN      SN
        <-----  <-----  <-----
          T       T       T
  ```
- The **Choice Predictor** in the Tournament predictor must be initialized to **Weakly select the Global Predictor**.

## Grading

The project is worth **100 points total** (**32% of the course grade**), split evenly between implementation results and the final report:

1. **Project Implementation — 50 points** *(graded based on the accuracy/misprediction numbers reported in your final report)*
   - **Gshare:** 10 points (correctness compared to the reference implementation)
   - **Tournament:** 10 points (correctness compared to the reference implementation)
   - **Custom Predictor:** 30 points (see breakdown below)
2. **Final Report — 50 points**
   - Completeness across all required subheadings
   - Clear explanation, analysis, and accurate reporting of all experimental results and memory calculations

### Grading the Custom Predictor

Your custom predictor will be evaluated against two baseline configurations across **all 6 provided traces**:
- **Gshare baseline:** `--gshare:13` (13 bits of global history; the largest Gshare fitting a 16 Kbit budget)
- **Tournament baseline:** `--tournament:9:10:10` (9 bits of global history, 10 bits of local history, 10 PC index bits; ~14 Kbits)

**Points breakdown (30 points total):**
- **15 points** for beating `--gshare:13` on **all 6 traces** (**7.5 points** for beating it on at least 3 traces)
- **15 points** for beating `--tournament:9:10:10` on **all 6 traces** (**7.5 points** for beating it on at least 3 traces)

**Memory Constraint:** Your custom predictor must use no more than **`64K + 256` bits** (`65,792` bits) of storage, and you must clearly show the exact memory calculation in your report.

## Report Guidelines

Follow the formatting instructions provided under **Projects** on the class website, and keep your report to **4–6 pages**. Make sure to include all of the following sections (you may add additional subheadings if helpful):

1. **Introduction**
   - Briefly introduce branch prediction: why it is used, how it works, its advantages, disadvantages, and current trends.
   - Give a high-level overview of what you did in this project.
2. **Implementation**
   - For each predictor below, explain its **working mechanism, advantages, disadvantages, and historical evolution**:
     - **(i) G-Share**
     - **(ii) Tournament**
     - **(iii) Custom Predictor** *(must also include a clear breakdown of total memory usage proving it stays within `64K + 256` bits)*
3. **Observation**
   - Tabulate the accuracy (and/or misprediction rate) obtained for **every trace** across **each of the 3 predictors**.
   - Perform a comparative study across the implementations, draw conclusions from your observations, and explain the underlying reasons for the performance differences.
   - Include graphs or charts to illustrate trends clearly.
4. **Results and Conclusion**
   - Summarize the final results, briefly interpret your key findings, and conclude by recapping the overall work completed.
5. **References**
   - Cite all papers, lectures, and resources used in completing the project.

## Turn-in Instructions

**DUE: Dec 9, 2026 — Submissions after 11:59:59 PM are considered late.**  
*(A submission at 12:00:01 AM is considered late.)*

- **What to submit:** Upload your **Project Report** to **Gradescope**.
- **Team submissions:** If you are working in a team, only **one** report needs to be submitted per team (make sure all team members are added on Gradescope).
- **Source code policy:** Submitting source code is **not** required. However, keep your complete, runnable codebase archived—the course staff may request your source code later if the report alone is not sufficient to determine your grade.