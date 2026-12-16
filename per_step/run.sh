#!/bin/sh
# Writes results.csv (30 seeds per row). Takes a few minutes on one core.
cd "$(dirname "$0")"
gcc -O3 -march=native -o per_step per_step.c -lm || exit 1
echo "self_weights,N,a,lambda,seeds,before,continue,freeze,erase_learn,never_learn,seeds_continue_eq_freeze" > results.csv
for a in 6e-7 1e-6 3e-6; do
  for l in 0 0.01; do
    printf 'no,'  >> results.csv; ./per_step 100 $a $l 30      >> results.csv
    printf 'yes,' >> results.csv; ./per_step 100 $a $l 30 self >> results.csv
  done
done
rm per_step
